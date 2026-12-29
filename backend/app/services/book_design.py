"""One frozen, complete catalog design shared by every stage of a book."""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

from fastapi import HTTPException

from app.services import book_profile, cartoon_style, illustrative_style

ROOT = Path(__file__).resolve().parents[1] / "assets/composition_examples"
CURRENT_CATALOG_VERSION = 11
CATALOG_VERSIONS = frozenset({4, 5, 6, 7, 8, 9, 10, 11})


def _signature(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


@lru_cache(maxsize=8)
def definitions(version=1):
    if version not in {1, 2, 3, *CATALOG_VERSIONS}:
        raise HTTPException(409, "Versão do padrão visual indisponível")
    return json.loads((ROOT / f"book-designs-v{version}.json").read_text(encoding="utf-8"))


def _reference_path(design, stage):
    role = stage if stage in {"cover", "holding"} else "page"
    if design.get("reference_files"):
        return ROOT / design["reference_files"][role]
    family = design["reference_set"]
    suffix = "png" if family == "adventure" else "jpg"
    return ROOT / "catalog" / f"{family}-{role}.{suffix}"


def reference(design, stage):
    return _reference_path(design, stage).read_bytes()


# A referência de miolo do catálogo costuma ser a FOTO de um livro aberto sobre a mesa
# (2:1, capa, lombada e vinco). Numa página plana, o modelo às vezes copiava esse livro
# para dentro da arte (04/12/2026, Abuelo pág. 2). Para página plana mandamos só o miolo
# de UMA página, sem capa, vinco nem mesa.
SPREAD_ASPECT = 1.6
PAGE_CROP = {"gutter": 0.12, "outer": 0.12, "top": 0.06, "bottom": 0.09}


def open_spread(path):
    """Separate the two pages from the square product photo for the illustration model."""
    from PIL import Image

    with Image.open(path) as source:
        if str(path).endswith("-page-20261217.webp") and source.width == source.height:
            # This batch centers the open book across the middle of the square.
            # Exclude the table and outer edge of the binding on all four sides.
            side = round(source.width * 0.46)
            left = (source.width - 2 * side) // 2
            top = (source.height - side) // 2
            return source.crop((left, top, left + 2 * side, top + side)).convert("RGB")
        return source.convert("RGB")


@lru_cache(maxsize=32)
def _single_page(path, side):
    import io

    image = open_spread(path)
    width, height = image.size
    half = width / 2
    left = half + PAGE_CROP["gutter"] * half if side == "right" else PAGE_CROP["outer"] * half
    right = (
        width - PAGE_CROP["outer"] * half if side == "right" else half - PAGE_CROP["gutter"] * half
    )
    box = (left, PAGE_CROP["top"] * height, right, height - PAGE_CROP["bottom"] * height)
    buffer = io.BytesIO()
    image.crop(tuple(round(value) for value in box)).save(buffer, "PNG")
    return buffer.getvalue()


def page_reference(design):
    """Referência de acabamento para UMA página plana, nunca a foto do livro aberto."""
    from PIL import Image

    path = _reference_path(design, "page")
    with Image.open(path) as image:
        width, height = image.size
    if width < SPREAD_ASPECT * height and not path.name.endswith("-page-20261217.webp"):
        return path.read_bytes()
    interior = design.get("interior") or {}
    # Nos modelos de texto à direita, a ilustração fica na página esquerda.
    original_mode = interior.get("catalog_mode") or interior.get("mode")
    if path.name == "cartoon-8-page-20261217.webp":
        # Amor de Bisavó has its new illustration on the right.
        original_mode = "text_left"
    return _single_page(str(path), "left" if original_mode == "text_right" else "right")


def snapshot(model_id, *, version=None):
    if version is None:
        version = (
            CURRENT_CATALOG_VERSION
            if model_id.startswith("catalog-")
            else 3
            if model_id == "adventure"
            else 1
        )
    data = definitions(version)
    if model_id in data.get("unavailable", {}):
        raise HTTPException(
            409,
            "Este modelo está indisponível: cadastre a referência do miolo antes de personalizar",
        )
    if model_id not in data["models"]:
        raise HTTPException(400, "Escolha um padrão do Catálogo disponível")
    model = json.loads(json.dumps(data["models"][model_id]))
    model.update(id=model_id, version=data["version"])
    model["reference_sha256"] = {
        role: hashlib.sha256(reference(model, role)).hexdigest()
        for role in ("cover", "page", "holding")
    }
    return {**model, "sha256": _signature(model)}


# Regra do produto (André, 03/12/2026): toda página do miolo tem a ilustração e o seu
# trecho juntos, com o texto no alto e centralizado (como nos livros-modelo "Avo" e
# "Natal" de 20 páginas). Nenhum livro usa mais página só de texto + página só de imagem.
STANDARD_INTERIOR = {
    "mode": "two_scenes",
    # 28/12/2026 (André): o texto nasce a uns 14 mm do corte (a arte passa 5 mm dele). A IA
    # costuma escrever um pouco acima do pedido; com 0.055 ele chegava a encostar no corte.
    "region": [0.09, 0.09, 0.91, 0.345],
    "alignment": "center",
    "font_ratio": 0.038,
    "description": (
        "Every interior page is one full-bleed story scene with its own short passage. "
        "The passage sits centered near the top, in naturally quiet scenery (sky, wall, "
        "soft background), and the characters and action fill the lower part of the page. "
        "The page is trimmed after printing: the first line starts about 9% below the top edge "
        "and no letter comes closer than 9% to any edge, with plain scenery continuing past it. "
        "Never a text-only page, never an illustration-only page, no box, band or panel "
        "behind the text."
    ),
}


def standard_interior(design):
    """Mesmo padrão de página para todos os modelos; o snapshot gravado fica intacto."""
    if not design or not design.get("interior"):
        return design
    catalog_interior = design["interior"]
    if catalog_interior.get("description") == STANDARD_INTERIOR["description"]:
        return design
    normalized = {**design, "interior": {**STANDARD_INTERIOR}}
    if catalog_interior.get("mode") != "two_scenes":
        normalized["interior"]["catalog_mode"] = catalog_interior.get("mode")
    if design.get("preview_interior"):
        normalized["preview_interior"] = {**STANDARD_INTERIOR}
    return normalized


def resolve(profile):
    stored = profile.get("book_design")
    if not stored:
        return None
    if stored != snapshot(stored.get("id"), version=stored.get("version", 1)):
        raise HTTPException(
            409, "O padrão visual deste livro foi alterado; escolha novamente antes de gerar"
        )
    return standard_interior(stored)


def select(project, requested):
    resolve(project.book_profile or {})  # valida o snapshot gravado
    # Compara e grava sempre o snapshot original do catálogo; o miolo padronizado
    # (standard_interior) é só a leitura.
    previous = (project.book_profile or {}).get("book_design")
    if requested == "auto" and previous and previous["style"] == project.style:
        return standard_interior(previous)
    if requested == "auto":
        requested = "cartoon" if project.style == "cartoon" else "adventure"
    # The Studio resends the selected ID when resuming a project. Its frozen
    # version remains authoritative; only a new selection/project adopts the current version.
    design = (
        previous
        if previous and requested == previous["id"] and previous.get("version") in CATALOG_VERSIONS
        else snapshot(requested)
    )
    if design["style"] != project.style:
        raise HTTPException(400, "Escolha um padrão do Catálogo compatível com o estilo do livro")
    if previous != design:
        # Changing the design invalidates the old cover decision, not the user's text.
        book_profile.update(
            project, book_design=design, cover_calibration=None, visual_master_preset=None
        )
    if design.get("title_templates") and project.book_profile.get("stage") == "ficha":
        titles = {
            language: literal.replace(
                (design.get("example_names") or {}).get(language)
                or design.get("example_name")
                or "\0",
                project.child_name or "",
            )
            for language, literal in design["title_templates"].items()
        }
        if illustrative_style.enabled(project.book_profile):
            titles = {
                language: illustrative_style.personalized_title(title, project.child_name)
                for language, title in titles.items()
            }
        # The catalog supplies an initial suggestion, never a lock on user copy.
        literal = (project.book_profile.get("title") or "").strip()
        language = project.language or "pt-BR"
        if literal and literal not in {
            titles.get(language),
            design["title_templates"].get(language),
        }:
            titles = {language: literal for language in titles}
        supplied = {
            language: {**values, "title": titles[language]} if language in titles else values
            for language, values in project.book_profile.get("supplied_locales", {}).items()
        }
        for language, title in titles.items():
            supplied[language] = {**supplied.get(language, {}), "title": title}
        book_profile.update(
            project,
            title=titles.get(project.language or "pt-BR"),
            supplied_locales=supplied,
            locales={
                language: {**values, "title": titles[language]} if language in titles else values
                for language, values in project.book_profile.get("locales", {}).items()
            },
        )
    return standard_interior(design)


def apply_policy(design, policy):
    cover, interior = design["cover"], design["interior"]
    policy["visual"]["artDirection"] = design["finish"]
    policy["typography"].update(
        coverPlacement=cover["placement"],
        coverAlignment=cover["alignment"],
        titleWidthRatio=cover["font_ratio"],
        longTitleWidthRatio=cover["long_font_ratio"],
        bodyAlignment=interior["alignment"],
        bodyWidthRatio=interior["font_ratio"],
    )
    policy["referenceComposition"].update(
        coverRegion=cover["region"], bodyRegion=interior["region"]
    )
    policy["typography"].update(design.get("typography", {}))
    policy["visual"].update(design.get("visual", {}))
    if design["style"] == "cartoon":
        policy["visual"]["artDirection"] = cartoon_style.DIRECTION + " " + design["finish"]
    return policy


def preview_interior(design):
    """Preview both story moments without changing existing paid-page contracts."""
    interior = design["interior"]
    if interior.get("description") == STANDARD_INTERIOR["description"]:
        return interior
    if design.get("preview_interior"):
        return design["preview_interior"]
    if design["id"] == "family":
        return {
            **interior,
            "mode": "two_scenes",
            "region": [0.08, 0.055, 0.92, 0.33],
            "description": "Two facing illustrated pages. Each page has its own sequential story passage in quiet upper scenery and a distinct meaningful action with the project's characters below. No text over characters and neither page is illustration-only or text-only.",
        }
    return interior


def prompt(design, role, action, *, text_region=None, integrated=False):
    interior = design["interior"]
    if role in {"open_book", "preview_page"}:
        interior = preview_interior(design)
    cover_direction = ""
    if design["id"] == "family" and role == "cover":
        cover_direction = (
            "AMOR DE BISAVÓ COVER COMPOSITION: compose the title as an integral part of "
            "the finished cover image, in the upper-right natural scenery, with harmonious "
            "color, contrast and generous breathing room. "
            + (
                "Render the exact approved title together with the finished illustration. Reserve the "
                if integrated
                else "The server adds the exact approved title after illustration; do not draw lettering in this art stage. Reserve the "
            )
            + "entire measured text_region plus a clear margin as quiet continuous scenery. "
            "Keep EVERY character completely outside this title area, including hair, face, "
            "body, clothing, arms and hands. Reframe or reposition the characters naturally "
            "on the left and below the title area rather than placing text over them. "
            "Continue the same illustrated background behind the title: no separate label, "
            "panel, banner, box or blank strip. "
        )
    layout = (
        {"cover": design["cover"]}
        if role == "cover"
        else {"holding": design["holding"]}
        if role == "holding"
        else {"interior": interior}
        if role != "back_cover"
        else {}
    )
    return (
        "COMPLETE CATALOG BOOK DESIGN — authoritative for the whole book. "
        "Use this one design for cover, typography, interior, binding and held-book presentation. "
        "Do not combine layouts or finishes from unrelated examples. Original project photos alone "
        "define the cast and identity. The catalog book defines structure, not its names, words or props. "
        "Any approved project cover defines wardrobe, palette and setting for all following pages. "
        "Generate ONLY the requested role, never combine cover and interior in one image. "
        "The actual requested theme and action alone define story objects and setting. "
        "Never import people, scenery or story props from catalog examples. "
        + (
            "READING PAGE DETAIL: preserve the catalog's quiet reading-page layout. "
            "Use discreet thematic details only near outer edges, keeping the entire "
            "reading rectangle clear; never insert a narrative scene or people there. "
            if role == "reading_page"
            else "SCENE DETAIL AND DEPTH: stage a medium-wide scene with a readable foreground, "
            "middle ground and distant background. Include three to five specific, story-relevant "
            "environmental details, varied natural materials and coherent contact shadows; "
            "avoid an empty generic backdrop, flat stock-photo lighting or a tight portrait crop. "
            "Keep material detail in the selected catalog's own finish: illustrated models stay "
            "illustrated, photographic models keep natural texture without plastic skin or halos. "
            "Maintain the approved wardrobe, palette and recurring setting details across pages, "
            "while varying the action and camera angle. Preserve complete faces, hair and hats. "
            "Distribute detail around the action, never inside the measured lettering reserve: "
            "that reserve remains calm, naturally continuous scenery, not a blank band or blur. "
        )
        + (
            "HELD BOOK DETAIL: show tactile board edges, fine layered paper, a distinct "
            "hinge, contact shadows under fingers and soft directional light. Keep the "
            "surroundings recognizable with a few relevant furnishings or outdoor details; "
            "use gentle depth of field, not a featureless blurred background. "
            + (
                "Render the entire approved cover on ONE FRONT BOARD only, never across "
                "the spine or both boards; use separate complementary plain rear bookcloth. "
                "Preserve the front cover with coherent lighting and "
                "perspective; preserve its literal text and artwork. No temporary markers. "
                if integrated
                else "Only the front print plane carries the temporary marker; preserve realistic "
                "skin, hair, fabric and unmarked rear-board material. "
            )
            if role == "holding"
            else ""
        )
        + (
            "COVER ONLY: ONE single square front-cover face, not an open book, spread, "
            "front-and-back pair, diptych, gutter, central fold or two facing pages. "
            if role == "cover"
            else ""
        )
        + (
            "PAGE LAYOUT OVERRIDE: the catalog interior reference may show a text-only "
            "reading page beside an illustration-only page. Ignore that split. Every page "
            "of this book is ONE full-bleed story scene with its own short passage centered "
            "near the top over calm scenery, and the characters and action below. "
            if interior.get("catalog_mode") and role not in {"cover", "holding", "back_cover"}
            else ""
        )
        + cover_direction
        + json.dumps(
            {
                "design_id": design["id"],
                "design_sha256": design["sha256"],
                "role": role,
                **layout,
                "finish": design["finish"],
                "typography": design.get("typography", {}),
                "text_region": text_region,
                "current_action": action,
            },
            ensure_ascii=False,
        )
    )


def pair_content(design, number, passages):
    """Keep every literal passage once across a two-page catalog spread."""
    mode = design["interior"]["mode"]
    if mode == "two_scenes":
        return "scene", passages[number - 1], [number]
    first = ((number - 1) // 2) * 2
    text_page = first + (1 if mode == "text_left" else 2)
    return (
        ("reading", "\n\n".join(passages[first : first + 2]), [first + 1, first + 2])
        if number == text_page
        else ("illustration", "", [first + 1, first + 2])
    )
