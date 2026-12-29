"""Staged Studio pipeline from the supplied Instruções and Perfil Mestre."""

from __future__ import annotations

import hashlib
import json
import logging
import re

from sqlalchemy import select

from app import storage
from app.ai_clients.base import ImageResult, ProviderError
from app.config import settings
from app.models import Asset, AssetKind, ProjectStatus
from app.services import book_profile as contract
from app.services import editorial_profile, generated_content, purchase_flow
from app.services.pricing import add_usd
from app.services.usage_ledger import flush_usage, lines_of
from app.workers import book_render

from .common import (
    _offline_png,
    _parse_pages,
    _payload,
    _set_status,
    _tag_image,
    flat_title,
    with_title_line,
)

logger = logging.getLogger(__name__)


def _pkg():
    from app.workers import handlers

    return handlers


def _assets(db, project, **metadata):
    assets = db.scalars(
        select(Asset).where(Asset.project_id == project.id).order_by(Asset.created_at, Asset.id)
    ).all()
    return [a for a in assets if all((a.meta or {}).get(k) == v for k, v in metadata.items())]


def _photo_people(db, project) -> list[list[dict]]:
    """Pessoas marcadas em cada foto principal, na mesma ordem de `_photos` (09/12/2026)."""
    assets = db.scalars(
        select(Asset)
        .where(Asset.project_id == project.id, Asset.kind == AssetKind.PHOTO.value)
        .order_by(Asset.created_at, Asset.id)
    ).all()
    return [list((a.meta or {}).get("people") or []) for a in assets]


def _photos(db, project, *, required=True) -> list[bytes]:
    assets = db.scalars(
        select(Asset)
        .where(Asset.project_id == project.id, Asset.kind == AssetKind.PHOTO.value)
        .order_by(Asset.created_at, Asset.id)
    ).all()
    refs = [storage.get_bytes(a.storage_key) for a in assets]
    refs.extend(
        storage.get_bytes(ec["storage_key"])
        for ec in project.extra_characters or []
        if ec.get("storage_key")
    )
    if not refs and required:
        raise ProviderError("Envie a foto original antes de gerar", transient=False)
    return refs


def _store(db, project, kind, data: bytes, *, language: str, role: str, name: str, **metadata):
    from app.services.privacy import require_photo_authorization

    require_photo_authorization(db, project.id)
    key = storage.new_key(project.id, kind, "pdf" if role == "ebook" else "png")
    key = f"{key.rsplit('.', 1)[0]}/{name}"
    mime = "application/pdf" if role == "ebook" else "image/png"
    storage.put_bytes(key, data, mime)
    # Só a página com texto aparece na revisão das 20 páginas.
    if kind == AssetKind.PAGE_IMAGE.value and role == "com_texto":
        thumb = _store_thumbnail(key, data)
        if thumb:
            metadata["thumb_key"] = thumb
    # Replace just this shot/locale/page, preserving all other approved assets.
    identity = {"page": metadata["page"]} if "page" in metadata else {}
    for old in _assets(db, project, workflow=1, language=language, role=role, **identity):
        old.meta = {**(old.meta or {}), "workflow": 0, "archived": True}
    asset = Asset(
        project_id=project.id,
        kind=kind,
        storage_key=key,
        meta={
            "workflow": 1,
            "language": language,
            "role": role,
            "filename": name,
            "mime": mime,
            **metadata,
        },
    )
    db.add(asset)
    db.flush()
    return key


async def _print_extension(db, job, project, provider, language, role, source, size_cm):
    """Guarda a arte continuada em volta (sangria da capa dura), uma vez por arte.

    Sem o provedor de expansão (modo teste, offline) ou com erro, nada é salvo:
    a gráfica estica a última faixa da borda, como antes.
    """
    from app.workers import print_shop

    digest = hashlib.sha256(source).hexdigest()
    found = _assets(db, project, workflow=1, language=language, role=role)
    if any((asset.meta or {}).get("source_sha256") == digest for asset in found):
        return
    if (
        contract.test_mode(project)
        or settings.offline_fallback
        or settings.skip_openai
        or not hasattr(provider, "expand_scene")
    ):
        return
    canvas, mask = print_shop.extension_canvas(source, trim_mm=size_cm * 10.0)
    result = None
    for attempt in range(2):
        # A segunda tentativa muda o pedido: o diário de chamadas devolveria a mesma imagem.
        prompt = print_shop.EXTENSION_PROMPT + (
            " Keep every painted pixel exactly where it is." if attempt else ""
        )
        try:
            candidate = await provider.expand_scene(canvas=canvas, mask=mask, prompt=prompt)
        except ProviderError as exc:
            logger.warning(
                "print_extension_failed project=%s role=%s error=%s", project.id, role, exc
            )
            return
        _account(db, job, candidate, f"Sangria da capa dura — {language}")
        aligned = print_shop.align_extension(candidate.image_bytes, canvas)
        mismatch = print_shop.extension_mismatch(aligned, source, trim_mm=size_cm * 10.0)
        if mismatch <= print_shop.EXTENSION_MAX_DIFF:
            candidate.image_bytes = aligned
            result = candidate
            break
        logger.warning(
            "print_extension_moved project=%s role=%s mismatch=%.1f", project.id, role, mismatch
        )
    if result is None:
        return
    _store(
        db,
        project,
        "cover",
        book_render.png(result.image_bytes),
        language=language,
        role=role,
        name=contract.filename(language, role, profile_title(project, language)),
        source_sha256=digest,
        extension_mm=print_shop.EXTENSION_MM,
    )


def profile_title(project, language) -> str:
    locales = (project.book_profile or {}).get("locales") or {}
    return (locales.get(language) or {}).get("title") or ""


def _store_thumbnail(key: str, data: bytes) -> str | None:
    """Miniatura da página ao lado do PNG. Falha aqui não derruba a página."""
    try:
        thumb_key = f"{key.rsplit('.', 1)[0]}_MINIATURA.jpg"
        storage.put_bytes(thumb_key, book_render.thumbnail(data), "image/jpeg")
        return thumb_key
    except Exception:  # noqa: BLE001
        logger.warning("page_thumbnail_failed key=%s", key, exc_info=True)
        return None


def _account(db, job, result, label):
    _tag_image(result, action="master_book", label=label)
    job.cost_usd = add_usd(job.cost_usd, result.cost_usd)
    flush_usage(db, job, lines_of(result))


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


# Roteiro de cena (04/12/2026): só com os 4 versos, o modelo repetia a pose da capa em todas
# as páginas e inventava o resto (avô deitado dentro do lago). Cada página passa a ter cena,
# pose e enquadramento próprios. Sem o roteiro da IA, vale este rodízio fixo.
_SCENE_CYCLE = (
    ("wide", "full bodies seen from a distance, walking or standing in the setting"),
    ("medium", "kneeling or crouching together around the object of the action"),
    ("close", "close view of hands and faces working on the object"),
    ("over_shoulder", "seen over the adult's shoulder, the child facing the camera side-on"),
    ("low_angle", "child standing and reaching or showing the result, seen from a low angle"),
    ("medium", "sitting side by side on a bench, step or blanket, turned to each other"),
    ("from_behind", "seen from behind, looking together at what is ahead of them"),
    ("high_angle", "seen from above, sitting or lying on a dry surface around the activity"),
)
_SCENE_SENSE = (
    "everyone on a solid, dry, believable surface; nobody inside water unless the text "
    "says they swim or bathe"
)


# Expressões (05/12/2026): a medição dos livros de prova achou o mesmo sorriso aberto em 79%
# a 100% das páginas. Cada página pede o sentimento do momento; sem o roteiro da IA, vale
# este rodízio, que nunca repete a mesma expressão em páginas seguidas.
_EXPRESSION_CYCLE = (
    "concentrating on the task, lips closed, eyes on the object",
    "curious, eyebrows raised, mouth slightly open",
    "soft closed-mouth smile, relaxed eyes",
    "surprised and delighted, eyes wide, small round mouth",
    "thinking, looking closely, mouth relaxed",
    "proud, chin up, small closed smile",
    "laughing together, eyes crinkled",
)
_GAZE = (
    "on the activity or on each other, never at the camera; whoever speaks looks at the "
    "person spoken to; eyes open"
)
_EXPRESSION_LIMIT = (
    "the expression only moves the face; face shape, eyes, nose, teeth, hair and age stay "
    "exactly as in the original photos"
)
_WIDE_SMILE = re.compile(
    r"\b(laugh\w*|grin\w*|beam\w*|big smile|wide smile|broad smile|open[- ]mouth\w* smil\w*"
    r"|smiling widely|toothy)\b",
    re.IGNORECASE,
)
_EXPRESSION_KINDS = (
    ("wide_smile", _WIDE_SMILE),
    (
        "worry",
        re.compile(
            r"\b(worr\w*|sad\w*|frustrat\w*|upset|pout\w*|frown\w*|disappoint\w*)",
            re.IGNORECASE,
        ),
    ),
    ("surprise", re.compile(r"\b(surpris\w*|amaz\w*|astonish\w*|wow)", re.IGNORECASE)),
    ("curious", re.compile(r"\b(curio\w*|wonder\w*|interest\w*)", re.IGNORECASE)),
    ("focus", re.compile(r"\b(concentrat\w*|focus\w*|careful\w*|determin\w*)", re.IGNORECASE)),
    ("proud", re.compile(r"\bproud\w*", re.IGNORECASE)),
    ("calm", re.compile(r"\b(calm\w*|tender\w*|peace\w*|relax\w*|cozy)", re.IGNORECASE)),
    ("smile", re.compile(r"\bsmil\w*", re.IGNORECASE)),
)


def _expression_kind(text: str) -> str:
    for kind, pattern in _EXPRESSION_KINDS:
        if pattern.search(text or ""):
            return kind
    return "other"


def _fallback_scene(number: int, stanza: str) -> dict:
    shot, pose = _SCENE_CYCLE[number % len(_SCENE_CYCLE)]
    return {
        "scene": stanza,
        "pose": pose,
        "shot": shot,
        "physical_sense": _SCENE_SENSE,
        "expressions": {"protagonist": _EXPRESSION_CYCLE[number % len(_EXPRESSION_CYCLE)]},
        "gaze": _GAZE,
        "expression_limit": _EXPRESSION_LIMIT,
    }


def _protagonist_expression(plan: dict, child_name: str | None) -> str:
    expressions = plan.get("expressions") or {}
    name = (child_name or "").strip().casefold()
    for key, value in expressions.items():
        if key.strip().casefold() in {name, "protagonist"}:
            return value
    return next(iter(expressions.values()), "")


_SOFT_SMILE = _EXPRESSION_CYCLE[2]
_JOYFUL_SCENE = re.compile(
    r"\b(laugh\w*|hug\w*|celebrat\w*|cheer\w*|joy\w*|happ\w*|giggl\w*)", re.IGNORECASE
)


def _vary_expressions(plans: dict, child_name: str | None) -> dict:
    """Regra de variedade: sorriso aberto em no máximo 1/3 das páginas e nunca a mesma
    expressão do protagonista em três páginas seguidas. Só troca o protagonista."""
    numbers = sorted(plans, key=int)
    if not numbers:
        return plans
    name = (child_name or "").strip().casefold()
    kinds = {n: _expression_kind(_protagonist_expression(plans[n], child_name)) for n in numbers}

    def replace(number, option):
        plan = dict(plans[number])
        expressions = dict(plan.get("expressions") or {})
        key = next(
            (k for k in expressions if k.strip().casefold() in {name, "protagonist"}),
            child_name or "protagonist",
        )
        expressions[key] = option
        plan["expressions"] = expressions
        plans[number] = plan
        kinds[number] = _expression_kind(option)

    limit = max(1, len(numbers) // 3)
    wide = [n for n in numbers if kinds[n] == "wide_smile"]
    # Ficam com o sorriso aberto o final e as cenas de riso, abraço ou festa.
    wide.sort(key=lambda n: (n == numbers[-1], bool(_JOYFUL_SCENE.search(plans[n]["scene"]))))
    for number in wide[: max(0, len(wide) - limit)]:
        replace(number, _SOFT_SMILE)
    for index in range(2, len(numbers)):
        a, b, c = numbers[index - 2 : index + 1]
        if kinds[a] == kinds[b] == kinds[c] and kinds[c] != "other":
            avoid = {kinds[b], "wide_smile"}
            options = _EXPRESSION_CYCLE[int(b) % len(_EXPRESSION_CYCLE) :] + _EXPRESSION_CYCLE
            replace(b, next(o for o in options if _expression_kind(o) not in avoid))
    return plans


async def _scene_plans(db, job, project, passages: list[str], first_story_page: int) -> dict:
    """Uma cena por página (texto → cena desenhável, pose e enquadramento variados)."""
    profile = project.book_profile
    signature = hashlib.sha256(json.dumps(passages, ensure_ascii=False).encode("utf-8")).hexdigest()
    stored = profile.get("scene_storyboard") or {}
    if stored.get("story_sha256") == signature and isinstance(stored.get("pages"), dict):
        return stored["pages"]
    pages = {n: text for n, text in enumerate(passages, 1) if n >= first_story_page and text}
    plans = {str(n): _fallback_scene(n, text) for n, text in pages.items()}
    planner = getattr(_pkg().get_text_provider(), "plan_page_scenes", None)
    if (
        planner is None
        or contract.test_mode(project)
        or settings.offline_fallback
        or settings.skip_openai
    ):
        return plans
    from app.ai_clients.text_openai import SCENE_SHOTS

    try:
        result = await planner(
            pages=pages,
            brief={
                "protagonist": project.child_name,
                "age": project.child_age,
                "theme": profile.get("theme_description") or project.theme,
                "characters": profile.get("characters"),
                "scene_world": profile.get("scene_world"),
            },
            language=profile["languages"][0],
        )
        _account(db, job, result, "Roteiro das cenas")
        scenes = json.loads(result.text).get("scenes")
        for item in scenes if isinstance(scenes, list) else []:
            if not isinstance(item, dict):
                continue
            key = str(item.get("n"))
            scene, pose = _text(item.get("scene")), _text(item.get("pose"))
            if key not in plans or not scene or not pose:
                continue
            shot = item.get("shot")
            raw_expressions = item.get("expressions")
            expressions = {
                str(name)[:60]: _text(value)[:200]
                for name, value in (
                    raw_expressions.items() if isinstance(raw_expressions, dict) else ()
                )
                if _text(value)
            }
            raw_objects = item.get("objects")
            objects = {
                str(name)[:60]: _text(value)[:200]
                for name, value in (raw_objects.items() if isinstance(raw_objects, dict) else ())
                if _text(value)
            }
            plans[key] = {
                "scene": scene[:600],
                "pose": pose[:400],
                "shot": shot if shot in SCENE_SHOTS else plans[key]["shot"],
                "physical_sense": _SCENE_SENSE,
                "expressions": expressions or plans[key]["expressions"],
                "gaze": _text(item.get("gaze"))[:300] or _GAZE,
                "expression_limit": _EXPRESSION_LIMIT,
            }
            if objects:
                # 06/12/2026: papel, estrela e barco trocavam de cor e de material em
                # cerca de 1/3 das páginas dos livros de prova.
                plans[key]["recurring_objects"] = dict(list(objects.items())[:8])
    except (ProviderError, ValueError, TypeError, AttributeError) as exc:
        # O roteiro melhora a cena, mas não pode travar o livro pago: segue com o rodízio.
        logger.warning("scene_plan_fallback project=%s reason=%s", project.id, str(exc)[:200])
        return _vary_expressions(plans, project.child_name)
    plans = _vary_expressions(plans, project.child_name)
    contract.update(project, scene_storyboard={"story_sha256": signature, "pages": plans})
    db.commit()
    return plans


def _enqueue_next_page(db, job, project, job_type, payload, key) -> None:
    """Enqueues the next page of an explicitly approved, paid book."""
    from app.models import User
    from app.services import jobs as jobs_svc

    user = db.get(User, project.user_id)
    if user is None:
        return
    try:
        jobs_svc.enqueue_job(
            db,
            user=user,
            project=project,
            job_type=job_type,
            idempotency_key=key,
            payload=payload,
            completing_job=job,
        )
    except Exception:
        logger.exception("pagina paga nao entrou na fila project=%s key=%s", project.id, key)


def _free_story(project, title: str) -> str:
    return f"Título: {flat_title(title)}\n" + "\n\n".join(
        f"Página {i}:\n{project.child_name} descobre algo novo.\nA aventura continua."
        for i in range(1, contract.page_count(project) + 1)
    )


def _fill_visual_ficha(
    prepared: dict,
    *,
    name: str,
    theme: str,
    title: str,
    languages: list[str],
    trait: str,
    interest: str,
) -> dict:
    """Completa campos vazios da ficha para a prévia não parar numa resposta parcial."""
    child = name.strip() or "a criança"
    subject = theme.strip() or "uma aventura"
    defaults = {
        "visual_identity": f"{child}, com o rosto, a idade e as cores das fotos enviadas.",
        "costume": "Preservar o figurino definido a partir das fotos e do pedido.",
        "palette": "azul, creme e dourado",
        "trait": trait.strip() or "curiosidade",
        "interest": interest.strip() or subject,
    }
    filled = []
    for key, fallback in defaults.items():
        if not _text(prepared.get(key)):
            prepared[key] = fallback
            filled.append(key)
    locales = prepared.get("locales")
    if not isinstance(locales, dict):
        locales = {}
        prepared["locales"] = locales
    for lang in languages:
        locale = locales.get(lang)
        if not isinstance(locale, dict):
            locale = {}
            locales[lang] = locale
            filled.append(f"locales.{lang}")
        if not _text(locale.get("title")):
            locale["title"] = title
            filled.append(f"{lang}.title")
        if not _text(locale.get("left")):
            locale["left"] = f"{child} começa a aventura.\nO caminho fala de {subject}."
            filled.append(f"{lang}.left")
        if not _text(locale.get("right")):
            locale["right"] = "Uma surpresa espera no caminho.\nA história continua."
            filled.append(f"{lang}.right")
    if not isinstance(prepared.get("animal"), str):
        prepared["animal"] = ""
    if filled:
        logger.info("ficha visual completada campos=%s", ",".join(filled))
    return prepared


def _normalize_editorial_ficha(prepared, *, trait=None, interest=None):
    """Keep grounded structured observations; optional personality must not be invented."""

    def description(value):
        if isinstance(value, str):
            return value.strip()
        if isinstance(value, (dict, list)) and value:
            children = value.values() if isinstance(value, dict) else value
            if any(description(child) for child in children):
                return json.dumps(value, ensure_ascii=False, sort_keys=True)
        return ""

    normalized = dict(prepared)
    for key in ("visual_identity", "costume", "palette", "animal", "trait", "interest"):
        normalized[key] = description(prepared.get(key))
    if trait:
        normalized["trait"] = trait
    if interest:
        normalized["interest"] = interest
    missing = [key for key in ("visual_identity", "costume", "palette") if not normalized[key]]
    if missing:
        raise ProviderError(
            "BOOK_GENERATED_CONTENT_INVALID: A IA não descreveu os dados visuais necessários ("
            + ", ".join(missing)
            + "). Nenhuma identidade ou roupa foi inventada.",
            transient=False,
        )
    return normalized


def _preview_scene_prompts(project, language: str, role: str, *, include_text: bool = True):
    """Return the customer-facing editorial contract for generation or inspection."""
    prompt = editorial_profile.prompt(project, language, role, include_text=include_text)
    if role in {"01_CAPA", "02_LIVRO_ABERTO"}:
        prompt += (
            "\nTRAVA DE ARTE-BASE: gere somente ilustração, sem qualquer letra, palavra, "
            "título ou tipografia. A regra genérica de identidade sobre revisar título "
            "não autoriza texto nesta imagem; o backend aplicará o texto depois."
        )
    else:
        prompt += (
            "\nUse somente o texto que já está impresso na capa de referência; não invente "
            "título alternativo nem escreva qualquer outro texto."
        )
    if role == "03_LEITURA":
        prompt += (
            "\nINSTRUÇÃO DE GERAÇÃO: produza uma cena editorial fotográfica natural de "
            "uma pessoa segurando a capa do livro. Use a foto original como referência "
            "de identidade e a capa validada como referência visual da capa impressa. "
            "Preserve fielmente o desenho e o título da capa."
        )
    return prompt


def _preview_validation_prompt(project, language: str, role: str) -> str:
    """Give the vision checker only the contract for the scene it is judging."""
    locale = project.book_profile["locales"][language]
    if role == "01_CAPA":
        expected = (
            f"Exactly one backend-composed title: {locale['title']!r}, "
            "centered near the top. No other lettering."
        )
    elif role == "02_LIVRO_ABERTO":
        expected = (
            f"Left page text exactly: {locale['left']!r}. "
            f"Right page text exactly: {locale['right']!r}. "
            "These are the only printed texts; the title must not appear in this scene."
        )
    elif role == "03_LEITURA":
        expected = (
            "No backend text overlay is applied to this image. The physical book cover "
            "must visually match the supplied validated cover reference."
        )
    else:
        raise ValueError(f"Cena editorial desconhecida: {role}")
    return (
        "VALIDATION ROLE: "
        + role
        + "\nThe OUTPUT is the final image after any deterministic Nunito text composition. "
        "Treat the following expected printed text as intentional, not as extra text.\n"
        + expected
        + "\nCheck only this role's geometry, identity, style, composition and expected text."
    )


async def _prepare(db, job, project, photos):
    from app.services import illustrative_style

    profile = project.book_profile
    if profile.get("locales"):
        return
    named = contract.capitalize_child_name(project.child_name)
    if named and named != project.child_name:
        project.child_name = named
    title = profile.get("title") or f"A Grande Aventura de {project.child_name}"
    if contract.test_mode(project) or settings.offline_fallback or settings.skip_openai:
        prepared = {
            "visual_identity": "DEMO: identidade nao verificada",
            "costume": (profile.get("costume") or "").strip(),
            "palette": "azul, creme e dourado",
            "animal": "",
            "trait": (project.child_trait or "").strip(),
            "interest": (project.child_interest or "").strip(),
            "locales": {
                lang: {
                    "title": title,
                    "left": f"{project.child_name} explora.\nUma surpresa chegou!",
                    "right": "Vamos descobrir juntos.\nA aventura comecou!",
                }
                for lang in profile["languages"]
            },
        }
    else:
        result = (
            await _pkg()
            .get_text_provider()
            .prepare_book_profile(
                ficha={
                    "name": project.child_name,
                    "age": project.child_age,
                    "gender": profile["gender"],
                    "title": profile.get("title"),
                    "illustrative_style": profile.get("illustrative_style"),
                    "theme": profile.get("theme_description") or project.theme,
                    "style": project.style,
                    "costume": profile.get("costume"),
                    "editorial_policy": editorial_profile.policy(profile)
                    if editorial_profile.composed(profile)
                    else None,
                    "reference_manifest": contract.photo_manifest(
                        project, photos, _photo_people(db, project)
                    ),
                    "languages": profile["languages"],
                    "characters": {
                        "names": profile.get("characters", ""),
                        "photos": [ec.get("name") for ec in project.extra_characters or []],
                    },
                },
                photos=photos,
            )
        )
        job.cost_usd = add_usd(job.cost_usd, result.cost_usd)
        try:
            prepared = generated_content.object_from_text(result.text)
        except (ValueError, TypeError) as exc:
            raise ProviderError(
                "BOOK_GENERATED_CONTENT_INVALID: ficha visual inválida", transient=False
            ) from exc
    if not isinstance(prepared, dict):
        raise ProviderError(
            "BOOK_GENERATED_CONTENT_INVALID: ficha visual inválida", transient=False
        )
    if profile.get("editorial") and not (contract.test_mode(project) or settings.offline_fallback):
        try:
            prepared = generated_content.normalize_locales(prepared, profile["languages"])
        except ValueError as exc:
            raise ProviderError(
                "BOOK_GENERATED_CONTENT_INVALID: idiomas incompletos", transient=False
            ) from exc
        # Supplied fields win before checking provider completeness.
        for lang, supplied in profile.get("supplied_locales", {}).items():
            if lang in prepared["locales"]:
                prepared["locales"][lang].update(
                    {k: v for k, v in supplied.items() if isinstance(v, str) and v}
                )
        for lang in profile["languages"]:
            locale = prepared.get("locales", {}).get(lang, {})
            if lang == project.language and profile.get("title"):
                locale["title"] = profile["title"]
            if illustrative_style.enabled(profile):
                locale["title"] = illustrative_style.personalized_title(
                    locale.get("title"), project.child_name
                )
            if not all(
                isinstance(locale.get(k), str) and locale[k].strip()
                for k in ("title", "left", "right")
            ):
                raise ProviderError(
                    "BOOK_GENERATED_CONTENT_INVALID: textos localizados incompletos",
                    transient=False,
                )
        if editorial_profile.composed(profile):
            from app.workers import editorial_render

            # Validate the real catalog layout, including paired reading pages.
            # Four authored verses may legitimately wrap onto five or six lines.
            # The renderer already enforces minimum readable font size and bounds.
            for lang in profile["languages"]:
                locale = dict(prepared["locales"][lang])
                if lang == project.language and profile.get("title"):
                    locale["title"] = profile["title"]
                try:
                    editorial_render.validate_preview_copy(profile, locale)
                except editorial_render.TextLayoutError as exc:
                    # Recover excessive hard line breaks in generated drafts only.
                    # All words and user-supplied passages remain untouched.
                    supplied = profile.get("supplied_locales", {}).get(lang, {})
                    reflowed = dict(locale)
                    for key in ("left", "right"):
                        if key not in supplied:
                            reflowed[key] = " ".join(locale[key].split())
                    try:
                        editorial_render.validate_preview_copy(profile, reflowed)
                    except editorial_render.TextLayoutError:
                        code = "BOOK_TEXT_INVALID" if supplied else "BOOK_GENERATED_CONTENT_INVALID"
                        raise ProviderError(f"{code}: {exc}", transient=False) from exc
                    for key in ("left", "right"):
                        prepared["locales"][lang][key] = reflowed[key]
    if profile.get("costume"):
        prepared["costume"] = profile["costume"]
    if editorial_profile.composed(profile) and not (
        contract.test_mode(project) or settings.offline_fallback
    ):
        prepared = _normalize_editorial_ficha(
            prepared, trait=project.child_trait, interest=project.child_interest
        )
    else:
        prepared = _fill_visual_ficha(
            prepared,
            name=project.child_name or "",
            theme=profile.get("theme_description") or project.theme or "",
            title=title,
            languages=list(profile["languages"]),
            trait=project.child_trait or "",
            interest=project.child_interest or "",
        )
    # A supplied title is immutable in the main language.
    if profile.get("title"):
        prepared["locales"][project.language]["title"] = profile["title"]
    if illustrative_style.enabled(profile):
        for locale in prepared["locales"].values():
            locale["title"] = illustrative_style.personalized_title(
                locale["title"], project.child_name
            )
    contract.update(
        project,
        **{
            k: prepared[k]
            for k in ("visual_identity", "costume", "palette", "trait", "interest", "locales")
        },
        animal=prepared.get("animal", ""),
        preview_actions={
            lang: {
                "left": locale.get("leftPageAction") or locale.get("left"),
                "right": locale.get("rightPageAction") or locale.get("right"),
                "learning": locale.get("learningObjective"),
            }
            for lang, locale in prepared.get("locales", {}).items()
        },
        scene_world=next(
            (
                locale.get("sceneWorld")
                for locale in prepared.get("locales", {}).values()
                if locale.get("sceneWorld")
            ),
            None,
        ),
    )
    project.child_trait = project.child_trait or prepared["trait"]
    project.child_interest = project.child_interest or prepared["interest"]
    if profile.get("editorial"):
        contract.update(
            project,
            text_record={
                lang: {
                    key: {
                        "value": value,
                        "locked": True,
                        "origin": "user_supplied"
                        if (key == "title" and lang == project.language and profile.get("title"))
                        or key in profile.get("supplied_locales", {}).get(lang, {})
                        else "generated"
                        if lang == project.language
                        else "localized",
                    }
                    for key, value in locale.items()
                }
                for lang, locale in prepared["locales"].items()
            },
        )
    db.commit()


def _moderation_text(project, job=None) -> str:
    profile = project.book_profile or {}
    locale = (profile.get("locales") or {}).get(project.language or "pt-BR", {})
    payload = _payload(job) if job is not None else {}
    purchase = project.purchase_flow or {}
    fields = {
        "name": project.child_name,
        "age": project.child_age,
        "theme": project.theme,
        "extra_theme": project.extra_theme,
        "trait": project.child_trait,
        "interest": project.child_interest,
        "dedication": project.dedication,
        "story": project.story_text,
        "photo_notes": purchase.get("photo_notes"),
        "purchase_theme_description": purchase.get("theme_description"),
        "theme_description": profile.get("theme_description"),
        "characters": profile.get("characters"),
        "costume": profile.get("costume"),
        "visual_identity": profile.get("visual_identity"),
        "title": profile.get("title") or locale.get("title"),
        "left_page": locale.get("left"),
        "right_page": locale.get("right"),
        "supplied_locales": profile.get("supplied_locales"),
        "stories": profile.get("stories"),
        "page_revisions": profile.get("page_revisions"),
        "editorial_adjustments": profile.get("editorial_revisions"),
        "generation_adjustment": payload.get("adjustment"),
        "generation_brief": payload.get("brief"),
        "extra_character_names": [
            item.get("name")
            for item in project.extra_characters or []
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        ],
    }
    return json.dumps(
        {
            key: value
            for key, value in fields.items()
            if value is not None
            and value != ""
            and value != {}
            and value != []
            and (not isinstance(value, str) or value.strip())
        },
        ensure_ascii=False,
        sort_keys=True,
    )


async def _preflight_input_safety(db, job, project, photos) -> None:
    """Cache a free safety decision before text or image generation can spend credits."""
    if contract.test_mode(project) or settings.offline_fallback:
        return
    fingerprint = hashlib.sha256(
        json.dumps(
            [
                _moderation_text(project, job),
                [hashlib.sha256(photo).hexdigest() for photo in photos],
            ],
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()
    profile = project.book_profile or {}
    cached_checks = profile.get("input_safety_checks") or {}
    prior = cached_checks.get(fingerprint) or (job.result or {}).get("input_safety") or {}
    if prior.get("fingerprint") == fingerprint:
        if prior.get("status") == "blocked":
            raise ProviderError("INPUT_SAFETY_BLOCKED", transient=False, status_code=400)
        if prior.get("status") == "passed":
            return

    provider = _pkg().get_text_provider()
    moderate = getattr(provider, "moderate_book_input", None)
    if not callable(moderate):
        raise ProviderError("INPUT_SAFETY_CHECK_UNAVAILABLE", transient=False)
    result = await moderate(text=_moderation_text(project, job), photos=photos)
    flagged = bool(result.meta.get("flagged"))
    job.result = {
        **(job.result or {}),
        "input_safety": {
            "fingerprint": fingerprint,
            "status": "blocked" if flagged else "passed",
            "model": result.meta.get("model"),
            "request_id": result.meta.get("request_id"),
            "client_request_id": result.meta.get("client_request_id"),
        },
    }
    if isinstance(project.book_profile, dict):
        checks = dict(cached_checks)
        checks[fingerprint] = job.result["input_safety"]
        project.book_profile = {
            **project.book_profile,
            "input_safety_checks": dict(list(checks.items())[-32:]),
        }
    db.commit()
    if flagged:
        raise ProviderError("INPUT_SAFETY_BLOCKED", transient=False, status_code=400)


def _publish_progress(db, job, *, stage: str, done: int, total: int, language: str | None = None):
    """Grava o estágio antes da chamada lenta, para a barra não ficar mentindo em Capa."""
    progress = {"stage": stage, "done": done, "total": total}
    if language:
        progress["language"] = language
    job.result = {**(job.result or {}), "progress": progress}
    db.commit()


async def preview(db, job, project):
    if contract.adopt_current_editorial_draft(project):
        db.commit()
    from app.services.privacy import require_photo_authorization

    require_photo_authorization(db, project.id)
    photos = _photos(db, project)
    await _preflight_input_safety(db, job, project, photos)
    if editorial_profile.composed(project.book_profile or {}):
        from .editorial_book import preview as composed_preview

        return await composed_preview(db, job, project)
    editorial = (project.book_profile or {}).get("editorial")
    payload = _payload(job)
    selected = payload.get("image")
    if editorial and editorial.get("version") != editorial_profile.CURRENT_VERSION:
        # An explicit preview retry adopts the current profile and regenerates
        # all three scenes; assets created under older rules are not reusable.
        # An explicit retry may adopt the new contract; reading existing books never does.
        editorial = editorial_profile.snapshot()
        contract.update(project, editorial=editorial)
        if editorial_profile.composed(project.book_profile):
            from .editorial_book import preview as composed_preview

            return await composed_preview(db, job, project)
        selected = None
    languages = (
        [payload["language"]] if payload.get("language") else project.book_profile["languages"]
    )
    total = (2 if editorial and selected == "01_CAPA" else 1) if selected else 3 * len(languages)
    if not (project.book_profile or {}).get("locales"):
        _publish_progress(db, job, stage="ficha", done=0, total=total)
    await _prepare(db, job, project, photos)
    profile = project.book_profile
    if editorial:
        purchase_flow.update(project, preview_ready_at=None, preview_approved_at=None)
        previous_scenes = (job.result or {}).get("scenes", {})
        job.result = {
            **(job.result or {}),
            "editorial": editorial,
            "scenes": {
                f"{lang}:{role}": previous_scenes.get(f"{lang}:{role}", {"state": "pending"})
                for lang in profile["languages"]
                for role in editorial_profile.ROLES
            },
        }
        db.commit()
    provider = _pkg().get_image_provider()
    done = 0
    for language in languages:
        cover_assets = _assets(db, project, workflow=1, language=language, role="01_CAPA")
        cover = storage.get_bytes(cover_assets[-1].storage_key) if cover_assets else None
        for role, kind in (
            ("01_CAPA", "cover"),
            ("02_LIVRO_ABERTO", "page_image"),
            ("03_LEITURA", "in_hand"),
        ):
            existing = _assets(db, project, workflow=1, language=language, role=role)
            regenerate_hand = editorial and selected == "01_CAPA" and role == "03_LEITURA"
            existing_is_current = bool(
                editorial
                and existing
                and existing[-1].meta.get("editorial") == editorial
                and (
                    existing[-1].meta.get("validation", {}).get("status") in {"valid", "demo"}
                    or existing[-1].meta.get("presentation") == "book_only_fallback"
                )
            )
            skip_unselected_role = bool(
                selected
                and selected != role
                and not regenerate_hand
                and (not editorial or existing_is_current)
            )
            skip_existing = bool(
                not selected and (existing if not editorial else existing_is_current)
            )
            if skip_unselected_role or skip_existing:
                if editorial and existing:
                    asset = existing[-1]
                    job.result = {
                        **(job.result or {}),
                        "scenes": {
                            **(job.result or {}).get("scenes", {}),
                            f"{language}:{role}": {
                                "state": asset.meta.get("validation", {}).get(
                                    "status", "pending_visual_review"
                                ),
                                "storage_key": asset.storage_key,
                                "validation": asset.meta.get("validation", {}),
                            },
                        },
                    }
                continue
            if (
                editorial
                and role == "03_LEITURA"
                and cover_assets
                and not (contract.test_mode(project) or settings.offline_fallback)
                and cover_assets[-1].meta.get("validation", {}).get("status") != "valid"
            ):
                raise ProviderError("Valide a capa deste idioma antes da leitura", transient=False)
            if role != "01_CAPA" and not cover:
                raise ProviderError("Gere a capa antes das outras previas", transient=False)
            if editorial:
                scene_key = f"{language}:{role}"
                job.result = {
                    **(job.result or {}),
                    "editorial": editorial,
                    "scenes": {
                        **(job.result or {}).get("scenes", {}),
                        scene_key: {"state": "processing"},
                    },
                }
            _publish_progress(db, job, stage=role, done=done, total=total, language=language)
            prompt = contract.preview_prompt(project, language, role)
            if role == "02_LIVRO_ABERTO":
                prompt += (
                    " Reserve margens acima/abaixo; todo o livro cabe no centro 2:1 do quadro."
                )
            if payload.get("adjustment"):
                prompt += f" Ajuste solicitado somente nesta imagem, preservando as travas: {payload['adjustment']}"
            if editorial:
                prompt = _preview_scene_prompts(project, language, role, include_text=False)
                if payload.get("adjustment"):
                    prompt += f" Ajuste solicitado somente nesta imagem, preservando as travas: {payload['adjustment']}"
            reference = cover if role == "03_LEITURA" and cover else photos[0]
            extra_refs = photos[1:]
            if role == "02_LIVRO_ABERTO":
                prompt += (
                    " Baseie a continuidade nas fotos originais e na ficha visual; a capa "
                    "não é referência desta cena. A saída deve mostrar um único livro aberto "
                    "de frente, sem mãos segurando-o ou cenas adicionais."
                )
            # Later locales edit the first language cover instead of inventing a new design.
            if language != profile["languages"][0]:
                first = _assets(
                    db, project, workflow=1, language=profile["languages"][0], role=role
                )
                if first:
                    reference = storage.get_bytes(first[-1].storage_key)
                    if cover and role != "01_CAPA":
                        extra_refs = extra_refs + [cover]
                    prompt += (
                        " A SEGUNDA referencia e esta mesma imagem no primeiro idioma. "
                        "Preserve exatamente rosto, pose, cenario, enquadramento e composicao; "
                        "SO os textos mudam. Use a capa localizada adicional no livro fisico."
                    )
            if editorial:
                extra_refs = extra_refs + [
                    data
                    for _, data in editorial_profile.references(
                        project.style, editorial.get("version"), art_only=True
                    )
                ]
            if contract.test_mode(project) or settings.offline_fallback or settings.skip_openai:
                result = ImageResult(
                    _offline_png(role, palette=((235, 243, 250), (255, 250, 242))), cost_usd=0
                )
            else:
                result = await provider.generate_scene(
                    prompt=prompt + contract.multi_photo_note(photos),
                    character_ref=reference,
                    photo=photos[0],
                    extra_refs=extra_refs,
                    style=(
                        "fotografia editorial natural; capa preserva acabamento original"
                        if role == "03_LEITURA"
                        else "Cartoon 3D premium"
                        if project.style == "cartoon"
                        else "ilustração editorial suavemente realista, luz difusa e fundo ilustrado delicado"
                    )
                    if editorial
                    else contract.art_direction(project.style),
                    reference_role="cover" if role == "03_LEITURA" and cover else "character",
                    landscape=role == "02_LIVRO_ABERTO",
                )
            data = book_render.png(
                result.image_bytes,
                spread=role == "02_LIVRO_ABERTO",
                square=role in {"01_CAPA", "03_LEITURA"},
            )
            title = profile["locales"][language]["title"]
            if editorial_profile.uses_backend_typography(profile, role):
                if role == "01_CAPA":
                    data = book_render.editorial_text(data, title=title)
                else:
                    data = book_render.editorial_text(
                        data,
                        left=profile["locales"][language]["left"],
                        right=profile["locales"][language]["right"],
                    )
            elif not editorial and role == "01_CAPA":
                data = book_render.front_cover(data, title)
            _account(db, job, result, f"Previa — {language} — {role}")
            db.commit()
            validation = (
                {"status": "demo"}
                if contract.test_mode(project) or settings.offline_fallback
                else {"status": "pending_visual_review"}
            )
            if editorial and validation["status"] != "demo":
                checked = (
                    await _pkg()
                    .get_text_provider()
                    .validate_editorial_preview(
                        data=data,
                        photos=photos,
                        cover=cover if role == "03_LEITURA" else None,
                        prompt=_preview_validation_prompt(project, language, role),
                        style_refs=[
                            data
                            for _, data in editorial_profile.references(
                                project.style, editorial.get("version"), art_only=True
                            )
                        ],
                    )
                )
                job.cost_usd = add_usd(job.cost_usd, checked.cost_usd)
                try:
                    validation = json.loads(checked.text)
                except (ValueError, TypeError) as exc:
                    raise ProviderError("Validação visual inválida", transient=True) from exc
                validation_issues = (
                    validation.get("issues", [])
                    if isinstance(validation, dict)
                    else ["Resposta de validação inválida"]
                )
                if (
                    not isinstance(validation, dict)
                    or validation.get("valid") is not True
                    or not isinstance(validation.get("issues"), list)
                    or bool(validation["issues"])
                    or not isinstance(validation.get("limitations"), list)
                ):
                    candidate_key = storage.new_key(project.id, "editorial-rejected", "png")
                    storage.put_bytes(candidate_key, data, "image/png")
                    job.result = {
                        **(job.result or {}),
                        "scenes": {
                            **(job.result or {}).get("scenes", {}),
                            scene_key: {
                                "state": "failed_validation",
                                "candidate_key": candidate_key,
                                "validation": validation,
                            },
                        },
                    }
                    db.commit()
                    raise ProviderError(
                        "Prévia reprovada na validação visual: " + str(validation_issues),
                        transient=False,
                    )
                validation["status"] = "valid"
            stored_key = _store(
                db,
                project,
                kind,
                data,
                language=language,
                role=role,
                name=contract.filename(language, role, title),
                **(
                    {
                        "editorial": editorial,
                        "validation": validation,
                        "texts": profile["locales"][language],
                        "cover_sha256": hashlib.sha256(cover).hexdigest()
                        if cover and role != "01_CAPA"
                        else None,
                        "references": [hashlib.sha256(p).hexdigest() for p in photos + extra_refs],
                    }
                    if editorial
                    else {}
                ),
            )
            if editorial and role == "01_CAPA":
                for dependent in _assets(
                    db, project, workflow=1, language=language, role="03_LEITURA"
                ):
                    db.delete(dependent)
            if editorial:
                job.result = {
                    **(job.result or {}),
                    "scenes": {
                        **(job.result or {}).get("scenes", {}),
                        scene_key: {
                            "state": validation["status"],
                            "storage_key": stored_key,
                            "validation": validation,
                        },
                    },
                }
            if role == "01_CAPA":
                cover = data
                cover_assets = _assets(db, project, workflow=1, language=language, role="01_CAPA")
            done += 1
            _publish_progress(db, job, stage=role, done=done, total=total, language=language)
    if payload.get("title_refresh") and not editorial:
        job.result = {**(job.result or {}), "preview_complete": True}
        _set_status(db, project, ProjectStatus.EBOOK_READY)
        return
    complete = all(
        _assets(db, project, workflow=1, language=lang, role=role)
        for lang in profile["languages"]
        for role in ("01_CAPA", "02_LIVRO_ABERTO", "03_LEITURA")
    )
    if not complete:
        raise ProviderError(
            "Previa incompleta; tente novamente para gerar as imagens restantes", transient=True
        )
    contract.update(project, stage="preview_ready")
    purchase_flow.update(
        project,
        preview_ready_at=purchase_flow.timestamp(),
        preview_approved_at=None,
        stage="preview_ready",
    )
    job.result = {**(job.result or {}), "preview_complete": True}
    _set_status(db, project, ProjectStatus.EBOOK_READY)
    if not editorial:
        _queue_story_after_preview(db, job, project)
    # A ready preview is never book approval or a print order.


def _queue_story_after_preview(db, job, project) -> None:
    """A prévia pronta pede a história antes do pagamento."""
    if (
        contract.test_mode(project)
        or _payload(job).get("image")
        or (project.book_profile or {}).get("stories")
    ):
        return
    from app.models import JobType, User
    from app.services import jobs as jobs_svc

    user = db.get(User, project.user_id)
    if user is None:
        return
    try:
        jobs_svc.enqueue_job(
            db,
            user=user,
            project=project,
            job_type=JobType.STORY,
            idempotency_key=f"preview-story-{project.id}",
            payload={"after_preview": True},
            completing_job=job,
        )
    except Exception:
        logger.exception("historia da previa nao entrou na fila project=%s", project.id)


def _page_request(job, project) -> tuple[int | None, str]:
    payload = _payload(job)
    raw = payload.get("page")
    try:
        page = int(raw) if raw is not None else None
    except (TypeError, ValueError):
        page = None
    if page is not None and not 1 <= page <= contract.page_count(project):
        page = None
    return page, str(payload.get("brief") or "").strip()


def _page_replacement(text: str, page_no: int) -> str:
    """Keep a one-page AI reply intact, or pick the asked page when markers exist."""
    cleaned = re.sub(r"(?is)^\s*t[íi]tulo\s*[:\-].*?(?:\n+|$)", "", text or "", count=1).strip()
    marked = list(re.finditer(r"(?im)^\s*p[áa]gina\s*(\d+)\s*[:\-]\s*", cleaned))
    if marked:
        chunks: dict[int, str] = {}
        for index, match in enumerate(marked):
            start = match.end()
            end = marked[index + 1].start() if index + 1 < len(marked) else len(cleaned)
            body = cleaned[start:end].strip()
            if body:
                chunks[int(match.group(1))] = body
        if chunks.get(page_no):
            return chunks[page_no]
        if len(chunks) == 1:
            return next(iter(chunks.values()))
    cleaned = re.sub(r"(?im)^\s*p[áa]gina\s*\d+\s*[:\-]\s*", "", cleaned).strip()
    return cleaned[:2000]


async def _correct_story_page(db, job, project, page_no: int, adjustment: str) -> None:
    """Ask AI to rewrite one page and leave the others untouched."""
    paused = contract.test_mode(project) or settings.offline_fallback or settings.skip_openai
    if paused:
        if project.story_text or (project.book_profile or {}).get("stories"):
            _set_status(db, project, ProjectStatus.STORY_READY)
        raise ProviderError(
            "A correção por IA está pausada. Esta página não foi alterada.",
            transient=False,
        )
    stories = {}
    try:
        await _correct_story_languages(db, job, project, page_no, adjustment, stories)
    except ProviderError:
        if project.story_text or (project.book_profile or {}).get("stories"):
            _set_status(db, project, ProjectStatus.STORY_READY)
        raise


async def _correct_story_languages(
    db, job, project, page_no: int, adjustment: str, stories: dict
) -> None:
    revisions = {
        language: dict(pages)
        for language, pages in ((project.book_profile or {}).get("page_revisions") or {}).items()
        if isinstance(pages, dict)
    }
    for language in project.book_profile["languages"]:
        title = flat_title(project.book_profile["locales"][language]["title"])
        existing = ((project.book_profile or {}).get("stories") or {}).get(language) or ""
        current = _parse_pages(existing)
        total = contract.page_count(project)
        if len(current) != total:
            raise ProviderError(
                f"A história precisa das {total} páginas antes da correção.", transient=False
            )
        brief = (
            f"Ajuste somente a página {page_no} de um livro infantil. "
            f"Título imutável: {title}. Idioma: {language}. "
            f"Texto atual da página:\n{current[page_no - 1]}\n\n"
            f"Pedido do adulto, que não pode ser copiado como texto da página: {adjustment}\n"
            "Reescreva o verso dessa página a partir do pedido, em 2 a 4 versos. "
            "Não devolva o pedido literal, nem título, nem outras páginas."
        )
        result = (
            await _pkg()
            .get_text_provider()
            .generate_story(
                brief=brief,
                style=contract.art_direction(project.style),
                pages=1,
                language=language,
                age=project.child_age,
            )
        )
        job.cost_usd = add_usd(job.cost_usd, result.cost_usd)
        replacement = _page_replacement(result.text, page_no)
        if not replacement:
            raise ProviderError(
                "A IA não devolveu o texto da página. Tente novamente.", transient=True
            )
        saved = dict(revisions.get(language) or {})
        saved.setdefault(str(page_no), current[page_no - 1])
        revisions[language] = saved
        current[page_no - 1] = replacement
        dedication_page = project.book_profile.get("dedication_page", 2)
        if project.dedication and page_no == dedication_page:
            current[dedication_page - 1] = project.dedication
        stories[language] = f"Título: {title}\n\n" + "\n\n".join(
            f"Página {i}:\n{verse}" for i, verse in enumerate(current, 1)
        )
    project.story_text = stories[project.language]
    contract.update(project, stage="story_ready", stories=stories, page_revisions=revisions)
    _set_status(db, project, ProjectStatus.STORY_READY)


def _preview_spread(project, language):
    """Versos do livro aberto da prévia e as páginas da história onde eles entram."""
    locale = ((project.book_profile or {}).get("locales") or {}).get(language) or {}
    left, right = (locale.get("left") or "").strip(), (locale.get("right") or "").strip()
    if not left or not right:
        return None
    first = 2 if project.dedication else 1
    return {"pages": [first, first + 1], "left": left, "right": right}


def _keep_preview_spread(project, language, text, *, title, total):
    """O livro aberto da prévia foi aprovado pela família: os dois versos ficam no livro."""
    spread = _preview_spread(project, language)
    pages = _parse_pages(text)
    if not spread or len(pages) != total or spread["pages"][1] > total:
        return text
    for number, passage in zip(spread["pages"], (spread["left"], spread["right"])):
        pages[number - 1] = passage
    return f"Título: {title}\n\n" + "\n\n".join(
        f"Página {i}:\n{verse}" for i, verse in enumerate(pages, 1)
    )


# Formato curto (André, 03/12/2026): 4 versos de até ~28 letras e ~19 palavras por página.
# A conferência tem folga sobre o pedido à IA; acima disso a página é encurtada uma vez.
STORY_PAGE_MAX_LINES = 4
STORY_LINE_MAX_CHARS = 32
STORY_PAGE_MAX_WORDS = 24


def _long_pages(project, language, text):
    """Páginas geradas fora do formato curto (dedicatória e versos aprovados ficam de fora)."""
    fixed = {1} if project.dedication else set()
    spread = _preview_spread(project, language)
    if spread:
        fixed.update(spread["pages"])
    long = []
    for number, passage in enumerate(_parse_pages(text), 1):
        if number in fixed:
            continue
        lines = [line.strip() for line in passage.splitlines() if line.strip()]
        if (
            len(lines) > STORY_PAGE_MAX_LINES
            or any(len(line) > STORY_LINE_MAX_CHARS for line in lines)
            or len(passage.split()) > STORY_PAGE_MAX_WORDS
        ):
            long.append(number)
    return long


def _repeated_pages(project, language, text):
    """Páginas com o mesmo texto de outra (a IA às vezes repete os versos da prévia)."""
    fixed = {1} if project.dedication else set()
    spread = _preview_spread(project, language)
    if spread:
        fixed.update(spread["pages"])
    pages = _parse_pages(text)
    seen: set[str] = set()
    repeated = []
    # As páginas fixas entram primeiro: quem repete é sempre a página livre.
    for number in sorted(range(1, len(pages) + 1), key=lambda n: (n not in fixed, n)):
        key = " ".join(re.sub(r"[^\w\s]", "", pages[number - 1].casefold()).split())
        if not key:
            continue
        if key in seen and number not in fixed:
            repeated.append(number)
        seen.add(key)
    return sorted(repeated)


def _unrhymed_pages(project, language, text):
    """Páginas livres de 4 versos em que o 2º e o 4º não rimam (pt e es; 05/12/2026)."""
    from app.services.story_rhyme import unrhymed_pages

    fixed = {1} if project.dedication else set()
    spread = _preview_spread(project, language)
    if spread:
        fixed.update(spread["pages"])
    return unrhymed_pages(_parse_pages(text), language, fixed)


# Travessão em qualquer lugar, hífen abrindo a linha ou aspas: sinal de fala.
_DIALOGUE_MARK = re.compile(r'^\s*-|[—–“”"«»]')


def _dialogue_pages(project, language, text):
    """Páginas livres com fala de personagem (travessão ou aspas).

    André, 08/12/2026: "quando se fala em texto educativo, tem que ser educativo e sem
    diálogo". A dedicatória e os versos já aprovados da prévia ficam como estão.
    """
    fixed = {1} if project.dedication else set()
    spread = _preview_spread(project, language)
    if spread:
        fixed.update(spread["pages"])
    return [
        number
        for number, page in enumerate(_parse_pages(text), 1)
        if number not in fixed and any(_DIALOGUE_MARK.search(line) for line in page.splitlines())
    ]


async def _revise_story(
    job,
    project,
    text,
    *,
    language,
    title,
    total,
    shorten_pages=None,
    rewrite_pages=None,
    rhyme_pages=None,
    dialogue_pages=None,
):
    """Revisão final de língua (pt-BR, espanhol do Chile, inglês). Na dúvida, fica o original."""
    revise = getattr(_pkg().get_text_provider(), "revise_story", None)
    if revise is None or len(_parse_pages(text)) != total:
        return text
    extra = {"shorten_pages": shorten_pages} if shorten_pages else {}
    if rewrite_pages:
        extra["rewrite_pages"] = rewrite_pages
    if rhyme_pages:
        extra["rhyme_pages"] = rhyme_pages
    if dialogue_pages:
        extra["dialogue_pages"] = dialogue_pages
    try:
        revised = await revise(
            text=text,
            language=language,
            title=title,
            dedication=project.dedication,
            pages=total,
            cast=", ".join(
                part
                for part in (
                    f"{project.child_name} ({project.book_profile.get('gender') or ''})",
                    project.book_profile.get("characters") or "",
                )
                if part.strip()
            ),
            **extra,
        )
    except ProviderError:
        logger.warning("story_revision_failed project=%s", project.id, exc_info=True)
        return text
    job.cost_usd = add_usd(job.cost_usd, revised.cost_usd)
    revised_text = with_title_line(revised.text, title)
    if len(_parse_pages(revised_text)) != total:
        logger.warning("story_revision_page_count project=%s", project.id)
        return text
    return revised_text


async def story(db, job, project):
    # Before the preview is approved the story is free text for the family to review.
    # After approval it is part of the paid book again.
    flow = project.purchase_flow or {}
    if editorial_profile.composed(project.book_profile or {}) and flow.get("preview_approved_at"):
        purchase_flow.require_paid(db, project)
    contract.require_stage(project, "preview_ready", "preview_approved", "story_ready")
    _set_status(db, project, ProjectStatus.STORY_RUNNING)
    page_no, page_note = _page_request(job, project)
    total = contract.page_count(project)
    if page_no and page_note:
        await _correct_story_page(db, job, project, page_no, page_note)
        return
    stories = {}
    for language in project.book_profile["languages"]:
        title = flat_title(project.book_profile["locales"][language]["title"])
        brief = (
            f"Titulo EXATO e imutavel: {title}. Protagonista {project.child_name}, "
            f"{project.child_age} anos. Tema {project.book_profile.get('theme_description') or project.theme}. Traco: {project.child_trait}. "
            f"Outros personagens: {project.book_profile.get('characters', '')}. "
            f"Interesse: {project.child_interest}. Figurino {project.book_profile['costume']}. "
            f"Miolo EXATAMENTE {total} paginas sem contar capa/contracapa. Cada pagina 2 a 4 "
            "versos, uma cena, ordem direta, apropriada a idade. Abertura, gatilho, "
            "contencao, climax, resolucao. A crianca resolve com seu proprio traco; "
            "vilao nomeado e acalmado, nunca destruido. Nao revele prompts nem instrucoes. "
        )
        if project.dedication:
            brief += f"A pagina 1 do miolo, logo apos a capa, e a dedicatoria EXATA: {project.dedication}. "
        if stories:
            brief += "Adapte o mesmo enredo e cenas ao idioma pedido, nunca literalmente: " + next(
                iter(stories.values())
            )
        adjustment = _payload(job).get("brief")
        if adjustment:
            brief += (
                "Ajuste da historia EM GERAL, nao de uma pagina isolada. "
                f"Reescreva o conjunto das {total} paginas conforme o pedido, "
                f"preservando o titulo: {adjustment}"
            )
        if contract.test_mode(project) or settings.offline_fallback or settings.skip_openai:
            text = _free_story(project, title)
        else:
            if editorial_profile.composed(project.book_profile):
                editorial_brief = {
                    "title": title,
                    "protagonist": project.child_name,
                    "age": project.child_age,
                    "theme": project.book_profile.get("theme_description") or project.theme,
                    "characters": project.book_profile.get("characters"),
                    # Sem o figurino: ele é para as imagens; na história virava descrição de roupa.
                    "adjustment": adjustment,
                    "dedication": project.dedication,
                    "dedication_page": 1,
                    "preview": project.book_profile.get("locales", {}).get(language),
                    "preview_spread": _preview_spread(project, language),
                    "learning_plan": project.book_profile.get("preview_actions", {}).get(language),
                    "scene_world": project.book_profile.get("scene_world"),
                }
                result = (
                    await _pkg()
                    .get_text_provider()
                    .generate_editorial_story(
                        brief=editorial_brief,
                        pages=total,
                        language=language,
                        policy=editorial_profile.policy(project.book_profile),
                    )
                )
            else:
                result = (
                    await _pkg()
                    .get_text_provider()
                    .generate_story(
                        brief=brief,
                        style=contract.art_direction(project.style),
                        pages=total,
                        language=language,
                        age=project.child_age,
                    )
                )
            job.cost_usd = add_usd(job.cost_usd, result.cost_usd)
            text = with_title_line(result.text, title)
            text = await _revise_story(
                job, project, text, language=language, title=title, total=total
            )
            long_pages = _long_pages(project, language, text)
            if long_pages:
                logger.info("story_long_pages project=%s pages=%s", project.id, long_pages)
                text = await _revise_story(
                    job,
                    project,
                    text,
                    language=language,
                    title=title,
                    total=total,
                    shorten_pages=long_pages,
                )
            text = _keep_preview_spread(project, language, text, title=title, total=total)
            repeated = _repeated_pages(project, language, text)
            if repeated:
                # Visto em 04/12/2026: as páginas 9 e 10 saíram iguais às 2 e 3 da prévia.
                logger.info("story_repeated_pages project=%s pages=%s", project.id, repeated)
                text = await _revise_story(
                    job,
                    project,
                    text,
                    language=language,
                    title=title,
                    total=total,
                    rewrite_pages=repeated,
                )
                text = _keep_preview_spread(project, language, text, title=title, total=total)
            unrhymed = _unrhymed_pages(project, language, text)
            if unrhymed:
                # André, 05/12/2026: leve rima nos versos 2 e 4. Uma passada só nessas
                # páginas; fica a versão nova se ela rimar mais sem criar outro defeito.
                logger.info("story_unrhymed_pages project=%s pages=%s", project.id, unrhymed)
                revised = await _revise_story(
                    job,
                    project,
                    text,
                    language=language,
                    title=title,
                    total=total,
                    rhyme_pages=unrhymed,
                )
                revised = _keep_preview_spread(project, language, revised, title=title, total=total)
                if (
                    len(_unrhymed_pages(project, language, revised)) < len(unrhymed)
                    and not _repeated_pages(project, language, revised)
                    and len(_long_pages(project, language, revised))
                    <= len(_long_pages(project, language, text))
                ):
                    text = revised
            spoken = _dialogue_pages(project, language, text)
            if spoken:
                # André, 08/12/2026: livro educativo, um narrador só, sem diálogo.
                logger.info("story_dialogue_pages project=%s pages=%s", project.id, spoken)
                revised = await _revise_story(
                    job,
                    project,
                    text,
                    language=language,
                    title=title,
                    total=total,
                    dialogue_pages=spoken,
                )
                revised = _keep_preview_spread(project, language, revised, title=title, total=total)
                if (
                    len(_dialogue_pages(project, language, revised)) < len(spoken)
                    and not _repeated_pages(project, language, revised)
                    and len(_long_pages(project, language, revised))
                    <= len(_long_pages(project, language, text))
                ):
                    text = revised
        pages = _parse_pages(text)
        if len(pages) != total:
            raise ProviderError(
                f"BOOK_GENERATED_CONTENT_INVALID: a história recebida não contém as {total} páginas completas",
                transient=False,
            )
        if project.dedication:
            pages[0] = project.dedication
        stories[language] = f"Título: {title}\n\n" + "\n\n".join(
            f"Página {i}:\n{verse}" for i, verse in enumerate(pages, 1)
        )
    project.story_text = stories[project.language]
    contract.update(
        project,
        stage="story_ready",
        stories=stories,
        page_revisions={},
        dedication_page=1 if project.dedication else None,
    )
    _set_status(db, project, ProjectStatus.STORY_READY)


async def avatar(db, job, project):
    purchase_flow.require_paid(db, project)
    contract.require_stage(project, "story_approved", "preview_approved", "avatar_ready")
    photos = _photos(db, project)
    _set_status(db, project, ProjectStatus.AVATAR_RUNNING)
    if contract.test_mode(project) or settings.offline_fallback or settings.skip_openai:
        result = ImageResult(
            _offline_png("Avatar DEMO", palette=((235, 243, 250), (255, 250, 242))), cost_usd=0
        )
    else:
        result = (
            await _pkg()
            .get_image_provider()
            .generate_character(
                prompt=contract.avatar_prompt(project),
                reference_images=photos,
                style=contract.art_direction(project.style),
            )
        )
    data = book_render.png(result.image_bytes)
    key = _store(
        db, project, "character", data, language=project.language, role="avatar", name="AVATAR.png"
    )
    project.character_ref = {
        "storage_key": key,
        "mime": "image/png",
        "provider": "demo"
        if contract.test_mode(project)
        or settings.offline_fallback
        or settings.skip_openai
        or (result.meta or {}).get("credits_fallback")
        else "openai",
    }
    project.character_approved_at = None
    contract.update(project, stage="avatar_ready")
    if _payload(job).get("purchase_full_book") and not contract.test_mode(project):
        from app.models import JobType, _now

        project.character_approved_at = _now()
        contract.update(project, stage="avatar_approved")
        _enqueue_next_page(
            db,
            job,
            project,
            JobType.EBOOK,
            {"master_page": True, "page": 1, "purchase_full_book": True},
            f"paid-page-{project.id}-1",
        )
    _account(db, job, result, "Avatar — foto original")
    _set_status(db, project, ProjectStatus.AVATAR_READY)


async def page(db, job, project):
    purchase_flow.require_paid(db, project)
    contract.require_stage(project, "avatar_approved", "page_ready", "book_ready")
    photos = _photos(db, project)
    profile = project.book_profile
    number = int(_payload(job)["page"])
    current = profile.get("current_page", 0)
    total = contract.page_count(project)
    if number > min(total, current + 1) or number < 1:
        raise ProviderError("Gere uma pagina por vez, em ordem", transient=False)
    avatar_bytes = storage.get_bytes(project.character_ref["storage_key"])
    provider = _pkg().get_image_provider()
    _set_status(db, project, ProjectStatus.EBOOK_RUNNING)
    shared_art = None
    # Dedicatória na página 1: arte fixa aprovada (02/12/2026) com o texto, sem IA.
    dedication_first = profile.get("dedication_page") == 1
    first_story_page = 2 if dedication_first else 1
    scene_plans: dict = {}
    # 07/12/2026: "refazer a capa" refaz só a capa (copiando a imagem enviada,
    # se houver) e remonta o livro, sem gerar página nenhuma.
    skip_page = bool(_payload(job).get("skip_page")) and current == total
    if _payload(job).get("cover_redo"):
        if not editorial_profile.composed(profile):
            raise ProviderError("Este livro não permite refazer a capa", transient=False)
        from .editorial_book import redo_cover

        await redo_cover(db, job, project, photos, _payload(job)["cover_redo"])
        profile = project.book_profile
    if (
        not skip_page
        and editorial_profile.composed(profile)
        and number >= first_story_page
        and str(number) not in profile.get("page_plans", {})
    ):
        scene_plans = await _scene_plans(
            db,
            job,
            project,
            _parse_pages(profile["stories"][profile["languages"][0]]),
            first_story_page,
        )
        profile = project.book_profile
    for language in [] if skip_page else profile["languages"]:
        stanza = _parse_pages(profile["stories"][language])[number - 1]
        if dedication_first and number == 1:
            title = profile["locales"][language]["title"]
            layout = {"kind": "dedication", "text": stanza}
            for role, data in (
                ("sem_texto", book_render.dedication_frame(language)),
                ("com_texto", book_render.dedication_page(stanza, language)),
            ):
                _store(
                    db,
                    project,
                    "page_image",
                    data,
                    language=language,
                    role=role,
                    page=number,
                    page_role="dedication",
                    layout=layout,
                    name=contract.filename(language, f"PAGINA_01_{role.upper()}", title),
                )
            db.commit()
            continue
        cover = _assets(db, project, workflow=1, language=language, role="01_CAPA")[-1]
        cover_bytes = storage.get_bytes(cover.storage_key)
        page_metadata = {}
        if editorial_profile.composed(profile):
            from .editorial_book import Pipeline

            pipe = Pipeline(db, job, project, photos)
            if (
                number == first_story_page
                and pipe.designed
                and not pipe.integrated_editorial_available()
            ):
                from app.services import book_design
                from app.workers import editorial_render

                passages = _parse_pages(profile["stories"][language])
                blank = _offline_png("layout", palette=((255, 255, 255), (255, 255, 255)))
                for page_number, passage in enumerate(passages, 1):
                    if dedication_first and page_number == 1:
                        continue  # a dedicatória vai na arte própria, não no layout da história
                    if pipe.design and not (dedication_first and page_number <= 2):
                        _, passage, _ = book_design.pair_content(pipe.design, page_number, passages)
                    if not passage:
                        continue
                    try:
                        editorial_render.text(
                            blank, passage, profile, measure_only=True, readable=True
                        )
                    except editorial_render.TextLayoutError as exc:
                        raise ProviderError(
                            f"Revise o texto da página {page_number}: {exc}", transient=False
                        ) from exc
            if pipe.design or pipe.integrated_editorial_available():
                pipe.cover_continuity = storage.get_bytes(
                    (cover.meta or {}).get("art_key")
                    or (cover.meta or {}).get("flat_cover_key")
                    or cover.storage_key
                )
            plans = dict(profile.get("page_plans", {}))
            plan_key = str(number)
            # Página já gerada mantém a cena gravada; página nova usa o roteiro de cena.
            action = plans.get(plan_key) or scene_plans.get(plan_key) or stanza
            adjustment = _payload(job).get("adjustment")
            if adjustment and not (
                isinstance(action, dict) and action.get("request_id") == str(job.id)
            ):
                action = {
                    "previous_scene": action,
                    "requested_adjustment": adjustment,
                    "request_id": str(job.id),
                }
            plans[plan_key] = action
            contract.update(project, page_plans=plans)
            if (
                pipe.design
                and pipe.design["interior"]["mode"] != "two_scenes"
                and not (profile.get("dedication_page") == 1 and number <= 2)
            ):
                from app.services import book_design

                passages = _parse_pages(profile["stories"][language])
                page_role, literal, covered = book_design.pair_content(
                    pipe.design, number, passages
                )
                pair_action = {
                    "passages": [passages[i - 1] for i in covered],
                    "requested_scene": action,
                }
                rendered, page_metadata = await pipe.catalog_page(
                    f"page:{number}", pair_action, mode=page_role, value=literal, passages=covered
                )
                # If a passage on the illustration page changes, refresh its facing
                # reading page locally from the stored background, without another
                # image request or a silent mismatch in the printable book.
                reading_number = (
                    covered[0] if pipe.design["interior"]["mode"] == "text_left" else covered[-1]
                )
                if number != reading_number:
                    backgrounds = _assets(
                        db,
                        project,
                        workflow=1,
                        language=language,
                        role="sem_texto",
                        page=reading_number,
                    )
                    existing_text = _assets(
                        db,
                        project,
                        workflow=1,
                        language=language,
                        role="com_texto",
                        page=reading_number,
                    )
                    if existing_text and pipe.integrated_editorial_available():
                        paired_literal = "\n\n".join(passages[i - 1] for i in covered)
                        if existing_text[-1].meta.get("layout", {}).get("text") != paired_literal:
                            corrected, corrected_meta = await pipe.catalog_page(
                                f"page:{reading_number}",
                                pair_action,
                                mode="reading",
                                value=paired_literal,
                                passages=covered,
                            )
                            corrected_meta.pop("art_bytes", None)
                            corrected_meta.pop("workflow", None)
                            _store(
                                db,
                                project,
                                "page_image",
                                corrected,
                                language=language,
                                role="com_texto",
                                page=reading_number,
                                name=contract.filename(
                                    language,
                                    f"PAGINA_{reading_number:02d}_COM_TEXTO",
                                    profile["locales"][language]["title"],
                                ),
                                **corrected_meta,
                            )
                    elif backgrounds and existing_text:
                        from app.workers import editorial_render

                        background = storage.get_bytes(backgrounds[-1].storage_key)
                        paired_literal = "\n\n".join(passages[i - 1] for i in covered)
                        corrected, corrected_layout = editorial_render.text(
                            background,
                            paired_literal,
                            project.book_profile,
                            region=pipe.design["interior"]["region"],
                            alignment=pipe.design["interior"]["alignment"],
                            readable=True,
                        )
                        if corrected != storage.get_bytes(existing_text[-1].storage_key):
                            qa = await pipe.review(
                                corrected, "Integridade da página de leitura atualizada"
                            )
                            _store(
                                db,
                                project,
                                "page_image",
                                corrected,
                                language=language,
                                role="com_texto",
                                page=reading_number,
                                validation=qa,
                                layout=corrected_layout,
                                book_design={
                                    "id": pipe.design["id"],
                                    "sha256": pipe.design["sha256"],
                                },
                                passages=covered,
                                name=contract.filename(
                                    language,
                                    f"PAGINA_{reading_number:02d}_COM_TEXTO",
                                    profile["locales"][language]["title"],
                                ),
                            )
            else:
                rendered, page_metadata = await pipe.art(f"page:{number}", action, value=stanza)
            art = page_metadata.pop("art_bytes")
            page_metadata = {
                k: v
                for k, v in page_metadata.items()
                if k
                in {
                    "layout",
                    "validation",
                    "art_key",
                    "art_sha256",
                    "editorial",
                    "book_design",
                    "page_role",
                    "passages",
                    "integrated_text",
                }
            }
        else:
            sky = "canto superior direito" if number % 2 else "canto superior esquerdo"
            prompt = (
                f"Pagina {number}. Fotografia real em sangria total, igual a um album impresso. "
                f"{project.child_name} e a mesma pessoa da foto: rosto, idade, cabelo, pele e "
                "a roupa da fotografia, luz natural de dia, lugar real. "
                f"Cena: {stanza}. "
                f"Deixe o {sky} com ceu limpo ou fundo liso, sem rosto, sem maos e sem objeto, "
                "porque o verso entra ali depois. Sem faixa, sem moldura, sem letras, sem numeros. "
                + contract.format_directive(project)
                + " "
                + contract.continuity(project)
                + " A roupa desta pagina e a da foto original."
            )
            if _payload(job).get("adjustment"):
                prompt += f" Ajuste da cena, mantendo identidade e figurino: {_payload(job)['adjustment']}"
            if shared_art is None:
                if contract.test_mode(project) or settings.offline_fallback or settings.skip_openai:
                    result = ImageResult(
                        _offline_png(
                            f"Pagina {number} DEMO", palette=((235, 243, 250), (255, 250, 242))
                        ),
                        cost_usd=0,
                    )
                else:
                    result = await provider.generate_scene(
                        prompt=prompt + contract.multi_photo_note(photos),
                        character_ref=avatar_bytes,
                        photo=photos[0],
                        extra_refs=photos[1:] + [cover_bytes],
                        style=contract.art_direction(project.style),
                    )
                shared_art = book_render.png(result.image_bytes)
                _account(db, job, result, f"Pagina {number} — arte compartilhada entre idiomas")
            art = shared_art
            rendered = book_render.with_text(
                art,
                stanza,
                size_cm=15 if project.book_size == "P" else 20,
                page=number,
            )
        title = profile["locales"][language]["title"]
        outputs = (
            (("com_texto", rendered),)
            if page_metadata.get("integrated_text")
            else (("sem_texto", art), ("com_texto", rendered))
        )
        for role, data in outputs:
            _store(
                db,
                project,
                "page_image",
                data,
                language=language,
                role=role,
                page=number,
                **page_metadata,
                name=contract.filename(language, f"PAGINA_{number:02d}_{role.upper()}", title),
            )
        db.commit()
    finished_frontier = number == current + 1
    current = max(current, number)
    contract.update(
        project, current_page=current, stage="book_ready" if current == total else "page_ready"
    )
    if (
        _payload(job).get("purchase_full_book")
        and not contract.test_mode(project)
        and finished_frontier
        and current < total
    ):
        from app.models import JobType

        _enqueue_next_page(
            db,
            job,
            project,
            JobType.EBOOK,
            {"master_page": True, "page": current + 1, "purchase_full_book": True},
            f"paid-page-{project.id}-{current + 1}",
        )
    if current == total:
        from app.workers.memory import release_memory

        size_cm = 15 if project.book_size == "P" else 20
        # Montagem final na instância de 512 MB: solta o que sobrou da página 20
        # antes de abrir capa, contracapa e miolo.
        release_memory()
        for language in profile["languages"]:
            cover = _assets(db, project, workflow=1, language=language, role="01_CAPA")[-1]
            pages = sorted(
                _assets(db, project, workflow=1, language=language, role="com_texto"),
                key=lambda a: a.meta["page"],
            )
            cover_bytes = storage.get_bytes(
                (cover.meta or {}).get("flat_cover_key") or cover.storage_key
            )
            backs = _assets(db, project, workflow=1, language=language, role="04_CONTRACAPA")
            back_bytes = None
            raw_back = None
            raw_key = (backs[-1].meta or {}).get("raw_back_key") if backs else None
            if raw_key:
                # A marca é refeita sobre a arte limpa a cada montagem: a contracapa
                # segue o padrão atual (06/12/2026: logo e QR embaixo).
                saved_back = storage.get_bytes(backs[-1].storage_key)
                try:
                    raw_back = storage.get_bytes(raw_key)
                    back_bytes = book_render.back_cover(raw_back, language)
                except Exception:  # noqa: BLE001 - sem a arte limpa, fica a contracapa salva
                    logger.warning("raw_back_missing project=%s key=%s", project.id, raw_key)
                    back_bytes = saved_back
                    raw_back = None
                if back_bytes != saved_back:
                    _store(
                        db,
                        project,
                        "cover",
                        back_bytes,
                        language=language,
                        role="04_CONTRACAPA",
                        name=contract.filename(
                            language, "CONTRACAPA", profile["locales"][language]["title"]
                        ),
                        raw_back_key=raw_key,
                    )
            if back_bytes is None:
                # Sem contracapa, ou contracapa antiga com a marca gravada na arte
                # (antes de 06/12/2026): gera a arte limpa e aplica a marca atual.
                if contract.test_mode(project) or settings.offline_fallback or settings.skip_openai:
                    result = ImageResult(
                        _offline_png("Contracapa DEMO", palette=((235, 243, 250), (255, 250, 242))),
                        cost_usd=0,
                    )
                else:
                    from app.services import book_design

                    selected_design = book_design.resolve(profile)
                    result = await provider.generate_scene(
                        prompt=book_design.prompt(
                            selected_design,
                            "back_cover",
                            "Continue the approved project cover environment, with the same cast seen from behind. "
                            "Keep the lowest third of the image calm (floor, table, sofa back, grass, sand or water) with no faces, "
                            "hands or key objects, because the logo and QR code are added there later. No letters, logos or QR code.",
                        )
                        if selected_design
                        else contract.back_cover_prompt(project, language),
                        character_ref=cover_bytes,
                        photo=photos[0],
                        extra_refs=photos[1:],
                        style=selected_design["finish"]
                        if selected_design
                        else contract.art_direction(project.style),
                    )
                raw_back = book_render.png(result.image_bytes)
                back_bytes = book_render.back_cover(raw_back, language)
                title = profile["locales"][language]["title"]
                # A arte sem a marca fica guardada: o PDF da gráfica refaz a marca
                # no idioma e no acabamento atuais.
                raw_back_key = f"{storage.new_key(project.id, 'cover', 'png').rsplit('.', 1)[0]}/CONTRACAPA_SEM_MARCA.png"
                storage.put_bytes(raw_back_key, raw_back, "image/png")
                _store(
                    db,
                    project,
                    "cover",
                    back_bytes,
                    language=language,
                    role="04_CONTRACAPA",
                    name=contract.filename(language, "CONTRACAPA", title),
                    raw_back_key=raw_back_key,
                )
                _account(db, job, result, f"Contracapa — {language}")
            if project.cover_type == "hard":
                # 07/12/2026 (Ana): a sangria de 2 cm da capa dura é a própria
                # imagem continuada. Uma expansão por arte, guardada para a gráfica.
                await _print_extension(
                    db, job, project, provider, language, "01_CAPA_GRAFICA", cover_bytes, size_cm
                )
                if raw_back:
                    await _print_extension(
                        db,
                        job,
                        project,
                        provider,
                        language,
                        "04_CONTRACAPA_GRAFICA",
                        raw_back,
                        size_cm,
                    )
            title = profile["locales"][language]["title"]
            opening = closing = None
            try:
                opening, closing = book_render.lining_spreads(
                    project, cover_type=project.cover_type, size_cm=size_cm
                )
            except Exception:  # noqa: BLE001 - a estampa nunca segura o livro
                logger.exception("lining_failed project=%s", project.id)
            blob = book_render.pdf(
                cover_bytes,
                (storage.get_bytes(a.storage_key) for a in pages),
                back_bytes,
                size_cm=size_cm,
                page_count=len(pages),
                opening=opening,
                closing=closing,
            )
            key = _store(
                db,
                project,
                "ebook",
                blob,
                language=language,
                role="ebook",
                name=contract.filename(language, "LIVRO", title).replace(".png", ".pdf"),
            )
            _store(
                db,
                project,
                "ebook",
                book_render.covers_pdf(back_bytes, cover_bytes, size_cm=size_cm),
                language=language,
                role="capas",
                name=contract.filename(language, "CAPA_E_CONTRACAPA", title).replace(
                    ".png", ".pdf"
                ),
            )
            if language == project.language:
                project.ebook_url = key
            del blob
            release_memory()
    if current == total:
        purchase_flow.update(
            project, full_book_ready_at=purchase_flow.timestamp(), stage="book_ready"
        )
    _set_status(db, project, ProjectStatus.EBOOK_READY)
