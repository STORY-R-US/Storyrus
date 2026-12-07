"""Story R Us creation contract. Prompts stay server-side; state survives reloads."""

from __future__ import annotations

import re
import unicodedata

from fastapi import HTTPException

from app.services import cartoon_style, illustrative_style

VERSION = 1
LANGUAGES = {"pt-BR": "PORTUGUES", "en": "INGLES", "es": "ESPANHOL"}
TYPOGRAPHY = (
    "Tipografia unica em toda a serie: rounded sans-serif Nunito, Medium/SemiBold, "
    "Bold no titulo, cor #172A3A. Sem cursiva, manuscrita, serifada ou Comic Sans."
)
IDENTITY = (
    "IDENTIDADE: fotografias ORIGINAIS vencem a ficha visual, que vence a capa aprovada; "
    "geracoes anteriores servem apenas para continuidade. Preserve formato do rosto, "
    "olhos e sua cor e tamanho natural, sobrancelhas, nariz, boca, sorriso, bochechas, "
    "cabelo, textura, comprimento, linha do cabelo, pele, etnia, idade e proporcoes. "
    "Sem crianca generica, embelezar, envelhecer, rejuvenescer ou aumentar olhos/cabeca. "
    "Animais reais: mesma raca, porte, cor, pelagem, manchas, focinho, olhos e orelhas. "
    "Animais inventados: mesma aparencia definida na ficha visual em todas as cenas. "
    "Antes de gerar confira rosto, olhos, cabelo, idade, pele, animal, titulo, "
    "tipografia, figurino e paleta. Anatomia natural, sem dedos/bracos extras. "
    "Sem marca d'agua, collage, painel ou grade."
)


# Livros novos têm 20 páginas de miolo; os criados antes de 24/11/2026 continuam com 16.
LEGACY_PAGES = 16
BOOK_PAGES = (16, 20)


def page_count(project) -> int:
    """Páginas do miolo deste livro, gravadas na criação (sem registro: 16)."""
    value = (getattr(project, "book_profile", None) or {}).get("page_count")
    return value if value in BOOK_PAGES else LEGACY_PAGES


def enabled(project) -> bool:
    return bool((project.book_profile or {}).get("version") == VERSION)


def test_mode(project) -> bool:
    from app.config import settings

    return settings.skip_openai or bool((project.book_profile or {}).get("test_mode"))


def require_real_preview(project) -> None:
    if (project.book_profile or {}).get("credits_fallback"):
        raise HTTPException(409, "Refaça a prévia com IA antes de aprovar ou continuar o livro.")


def update(project, **values) -> dict:
    profile = {**(project.book_profile or {}), **values}
    project.book_profile = profile
    return profile


def adopt_current_editorial_draft(project):
    """An explicit unpaid preview retry may refresh generated drafts, never supplied text."""
    from app.services import editorial_profile

    profile = project.book_profile or {}
    if (
        profile.get("editorial", {}).get("version") not in {"2026-11-05.1", "2026-11-05.2"}
        or editorial_profile.CURRENT_VERSION not in {"2026-11-05.2", "2026-11-05.3"}
        or profile.get("editorial", {}).get("version") == editorial_profile.CURRENT_VERSION
        or (project.purchase_flow or {}).get("preview_approved_at")
    ):
        return False
    if profile.get("editorial", {}).get("version") == "2026-11-05.2":
        update(project, editorial=editorial_profile.snapshot())
        return True
    supplied = {lang: dict(values) for lang, values in profile.get("supplied_locales", {}).items()}
    for lang, locale in profile.get("locales", {}).items():
        records = profile.get("text_record", {}).get(lang, {})
        for key in ("title", "left", "right"):
            record = records.get(key)
            if key in locale and (not record or record.get("origin") == "user_supplied"):
                supplied.setdefault(lang, {})[key] = locale[key]
    update(
        project,
        editorial=editorial_profile.snapshot(),
        locales={},
        scene_plans={},
        preview_actions={},
        scene_world=None,
        supplied_locales=supplied,
        text_record={},
    )
    return True


def photo_manifest(project, photos):
    extras = [ec for ec in project.extra_characters or [] if ec.get("storage_key")]
    main_count = len(photos) - len(extras)
    return [
        {"index": i, "name": project.child_name, "role": "original_photo"}
        for i in range(main_count)
    ] + [
        {"index": main_count + i, "name": ec.get("name"), "role": "original_photo"}
        for i, ec in enumerate(extras)
    ]


# Filtro de pessoa repetida (pedido do André, 25/11): na mesma imagem, e em cada
# página do livro aberto, cada pessoa aparece uma vez só. Páginas diferentes
# do livro aberto podem mostrar a mesma pessoa.
NO_DUPLICATE_PEOPLE = (
    "\nNO DUPLICATE PEOPLE: inside this one image, and inside each single page of an open "
    "book, every real person appears exactly once. Never draw the same person twice in the "
    "same scene, not as a twin, a reflection, a background copy, a second smaller version or "
    "a photo on the wall. Count the people before finishing: the number of people in each "
    "scene must match the cast, with one body per person."
)


def multi_photo_note(photos) -> str:
    """Tell the image model how to use several original photos of the cast."""
    count = len(photos or [])
    if count < 2:
        return NO_DUPLICATE_PEOPLE
    return NO_DUPLICATE_PEOPLE + (
        f"\nMULTIPLE ORIGINAL PHOTOS: the {count} original identity photographs may show the "
        "same real person more than once, in different angles, expressions, lighting or "
        "moments. Photos of the same person are ONE individual: study all of them together "
        "to reproduce that person's face shape, eyes, eyebrows, nose, mouth, smile, skin "
        "tone, hair colour, texture and length, body proportions and distinguishing marks "
        "more faithfully than a single photo allows. When photos disagree, prefer the "
        "sharpest, best-lit, most frontal view of the face and use the others for extra "
        "detail. Draw each real person exactly once per scene: never create twins, "
        "duplicates or a second child because someone appears in several photos, and never "
        "blend two different people into one face."
    )


_TITLE_LINE = re.compile(r"(?im)^(?:t[íi]tulo|title)\s*:[^\n]*")


def retitle(text: str, title: str) -> str:
    """Troca só a linha de título e conserva o restante da história.

    O título da capa ilustrativa vem em duas linhas ('NOME\nTítulo'); na história ele
    fica numa linha só, senão a 2ª linha vira texto solto antes da Página 1.
    """
    line = "Título: " + " ".join((title or "").split())
    body = text.strip()
    if not body:
        return line
    if _TITLE_LINE.match(body):
        return _TITLE_LINE.sub(line, text, count=1)
    return f"{line}\n\n{body}"


def apply_title(project, title: str) -> None:
    """Grava o título na ficha, nos idiomas e na história, sem voltar a etapa."""
    from app.services import purchase_flow

    title = title.strip()
    profile = project.book_profile or {}
    if illustrative_style.enabled(profile):
        title = illustrative_style.personalized_title(title, project.child_name)
    locales = {
        lang: {**locale, "title": title} if isinstance(locale, dict) else locale
        for lang, locale in (profile.get("locales") or {}).items()
    }
    stories = {
        lang: retitle(text, title) if isinstance(text, str) else text
        for lang, text in (profile.get("stories") or {}).items()
    }
    update(project, title=title, locales=locales, stories=stories)
    if isinstance(project.story_text, str) and project.story_text.strip():
        project.story_text = retitle(project.story_text, title)
    purchase_flow.update(project, title=title)


def require_stage(project, *stages: str) -> None:
    if enabled(project) and (project.book_profile or {}).get("stage") not in stages:
        raise HTTPException(409, "Conclua e aprove a etapa atual antes de continuar")


def capitalize_child_name(name: str | None) -> str | None:
    """A primeira letra de cada parte do nome fica maiúscula. O resto permanece como foi escrito."""
    text = " ".join((name or "").split())
    if not text:
        return None
    words = []
    for word in text.split(" "):
        parts = []
        for part in word.split("-"):
            chars = list(part)
            for index, char in enumerate(chars):
                if char.isalpha():
                    chars[index] = char.upper()
                    break
            parts.append("".join(chars))
        words.append("-".join(parts))
    return " ".join(words)


_PAGE_MARK = re.compile(r"(?im)^P[aá]gina\s+(\d+)\s*:\s*")


def replace_story_page(text: str, page_no: int, verse: str) -> str:
    """Troca só o verso de uma página e conserva o restante da história."""
    matches = list(_PAGE_MARK.finditer(text or ""))
    for index, match in enumerate(matches):
        if int(match.group(1)) != page_no:
            continue
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        gap = "\n\n" if end < len(text) else ""
        return f"{text[: match.end()]}{verse.strip()}{gap}{text[end:]}"
    raise HTTPException(409, "Esta página não está na história.")


def undo_page_change(project, page_no: int) -> None:
    """Devolve a página ao texto anterior e tira a marca de alteração."""
    profile = project.book_profile or {}
    if profile.get("stage") != "story_ready":
        raise HTTPException(409, "A história precisa estar em revisão para desfazer.")
    revisions = {
        language: dict(pages)
        for language, pages in (profile.get("page_revisions") or {}).items()
        if isinstance(pages, dict)
    }
    key = str(page_no)
    if not any(key in pages for pages in revisions.values()):
        raise HTTPException(409, "Esta página não tem alteração para desfazer.")
    stories = dict(profile.get("stories") or {})
    for language, pages in revisions.items():
        if key not in pages:
            continue
        previous = str(pages.pop(key) or "").strip()
        stories[language] = replace_story_page(stories.get(language) or "", page_no, previous)
    revisions = {language: pages for language, pages in revisions.items() if pages}
    update(project, stories=stories, page_revisions=revisions)
    primary = project.language or "pt-BR"
    if primary in stories:
        project.story_text = stories[primary]


def initial_profile(body) -> dict:
    from app.config import settings
    from app.services import editorial_profile

    languages = [
        lang for lang in LANGUAGES if lang in (body.languages or [body.language or "pt-BR"])
    ]
    if (body.language or "pt-BR") not in languages:
        raise HTTPException(400, "Inclua o idioma principal nos idiomas do livro")
    profile = {
        "version": VERSION,
        "stage": "ficha",
        "natural_cover_framing": 1,
        "illustrative_style": illustrative_style.VERSION,
        "title": illustrative_style.personalized_title(body.title, body.child_name),
        "gender": body.gender,
        "languages": [body.language or "pt-BR"],
        "editorial": editorial_profile.snapshot(),
        "current_page": 0,
        "page_count": settings.book_pages if settings.book_pages in BOOK_PAGES else LEGACY_PAGES,
        "theme_description": (body.theme_description or body.theme or "").strip(),
        "characters": (body.characters or "").strip(),
    }
    costume = (getattr(body, "costume", None) or "").strip()
    if costume:
        profile["costume"] = costume
    return profile


def validate_ficha(project, photos: list) -> None:
    profile = project.book_profile or {}
    missing = []
    for label, value in (
        ("nome", (project.child_name or "").strip()),
        ("idade", project.child_age is not None),
        ("genero", profile.get("gender")),
        ("tema", project.theme),
        ("estilo", project.style in {"realistic", "cartoon"}),
        ("capa", project.cover_type in {"hard", "soft"}),
        ("tamanho", project.book_size in {"M", "P"}),
        ("idioma", profile.get("languages")),
        ("foto", photos),
    ):
        if not value:
            missing.append(label)
    if missing:
        raise HTTPException(400, "Complete a ficha: " + ", ".join(missing))
    for extra in project.extra_characters or []:
        if not extra.get("storage_key"):
            raise HTTPException(
                400, f"Envie a foto de {extra.get('name') or 'cada personagem extra'}"
            )


def filename(language: str, kind: str, title: str) -> str:
    slug = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", slug).strip("_")[:120] or "Livro"
    return f"{LANGUAGES[language]}_{kind}_{slug}.png"


def art_direction(style: str | None) -> str:
    if style == "cartoon":
        return cartoon_style.DIRECTION
    return (
        "Realista premium: fotografia editorial suavemente ilustrada, pele e cabelo naturais, luz suave, "
        "profundidade fotografica, composicao comercial elegante. Sem plastico, CGI ou filtro."
    )


def format_directive(project, *, physical: bool = False) -> str:
    cm = 15 if project.book_size == "P" else 20
    if physical:
        return (
            f"Livro fisico {cm}x{cm} cm, paginas quadradas iguais, cantos suavemente "
            f"arredondados, capa {'dura' if project.cover_type == 'hard' else 'flexivel'}."
        )
    return (
        f"FORMATO: quadrado {cm}x{cm} cm, corte reto, arte ate a borda, "
        "sangria 5 mm para fora; rosto, maos e texto a 5 mm para dentro do corte e da dobra. "
        "Sem cantos arredondados na arte impressa."
    )


def continuity(project) -> str:
    p = project.book_profile or {}
    return (
        f"Ficha visual: {p.get('visual_identity', '')}. Figurino TRAVADO: {p.get('costume', '')}. "
        f"Paleta TRAVADA: {p.get('palette', '')}. Animal: {p.get('animal', '')}. "
        + IDENTITY
        + " "
        + TYPOGRAPHY
    )


def preview_prompt(project, language: str, kind: str) -> str:
    if (project.book_profile or {}).get("editorial"):
        from app.services import editorial_profile

        return editorial_profile.prompt(project, language, kind)
    p = project.book_profile
    locale = p["locales"][language]
    title = locale["title"]
    common = (
        continuity(project)
        + " "
        + art_direction(project.style)
        + " "
        + format_directive(project, physical=True)
    )
    if kind == "01_CAPA":
        return (
            "CAPA quadrada, fotografia real em sangria total, corte reto. "
            f"{project.child_name} em destaque, a mesma pessoa da foto, com a roupa da fotografia. "
            f"Cenario do tema {p.get('theme_description') or project.theme}. "
            "Ceu limpo no terco de cima, sem rosto e sem objeto, porque o titulo entra ali depois. "
            "Sem letras, sem logo, sem moldura e sem faixa. "
            + format_directive(project)
            + " "
            + continuity(project)
        )
    if kind == "02_LIVRO_ABERTO":
        return (
            "LIVRO FISICO ABERTO em proporcao total 2:1. Duas paginas QUADRADAS "
            "iguais lado a lado, dobra central natural, sem esticar/comprimir o conteudo. "
            "Livro ocupa o quadro. Cada lado tem ilustracao da MESMA crianca e 2 a 5 "
            "linhas de texto, margens amplas, longe da dobra/rostos. "
            f"Esquerda: «{locale['left']}». Direita: «{locale['right']}». " + common
        )
    return (
        f"A CRIANCA DA FOTO ORIGINAL, {project.child_name}, segura ou le seu proprio livro "
        "em ambiente acolhedor, com alegria e carinho. A referencia de CAPA deve ser "
        "impressa IDENTICA no livro fisico, nunca reinventada. "
        f"Titulo exato «{title}», livro quadrado claramente visivel. Enquadramento 1:1. " + common
    )


def back_cover_prompt(project, language: str) -> str:
    p = project.book_profile or {}
    return (
        "CONTRACAPA quadrada, fotografia real em sangria total, corte reto. "
        f"As mesmas pessoas da capa, {project.child_name}, vistas de costas, olhando a paisagem. "
        "Preservar figurino definido na ficha. Terco de baixo calmo: chao, mesa, encosto do sofa, "
        "grama, areia ou agua, sem rosto, sem mao e sem objeto importante, porque o logo e o QR "
        f"entram ali depois. Sem letras, sem logo e sem QR. Idioma {language}. "
        f"Tema: {p.get('theme_description') or project.theme}. "
        + format_directive(project)
        + " "
        + continuity(project)
    )


def avatar_prompt(project) -> str:
    if project.style == "cartoon":
        return (
            f"Retrato-base de {project.child_name}, {project.child_age} anos. "
            "Desenhe a pessoa original em meio corpo, fundo creme, sem texto ou moldura. "
            "Preserve identidade, idade e figurino da serie; nao copie o elenco da referencia de estilo. "
            + cartoon_style.DIRECTION
        )
    return (
        f"Retrato-base de {project.child_name}, {project.child_age} anos. Desenhe ESTA "
        "pessoa da foto, adulto continua adulto. Rosto reconhecivel; no realista, "
        "corpo ilustrado; no cartoon, corpo desenhado e rosto ainda derivado da foto. "
        "Meio corpo, cabeca natural, sem aumentar olhos. Fundo creme, sem texto, sem moldura. "
        "Preserve o figurino definido para a série. Trave rosto, cabelo, franja, testa, pele e idade. "
        "Proibido embelezar, envelhecer, chibi ou crianca generica. " + IDENTITY
    )
