"""Approved 30/11 direction, frozen on new projects without migrating paid books."""

import re

VERSION = "illustrative-2026-11-30"


def enabled(profile):
    return profile.get("illustrative_style") == VERSION


def personalized_title(title, name):
    """Keep the complete supplied title; add the uppercase name only when absent."""
    title = (title or "").strip()
    name = " ".join((name or "").split())
    if not title or not name:
        return title
    match = re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", title, re.IGNORECASE)
    if match:
        return title[: match.start()] + name.upper() + title[match.end() :]
    return name.upper() + "\n" + title


def cast_rule():
    return (
        "Only the protagonist and explicitly requested real companions; ignore photo "
        "background people. One clearly fictional cute 3D thematic mascot is allowed when "
        "appropriate, never an invented real relative, friend or pet. Keep its approved "
        "design consistent; omit mascots for themes where they would be distracting."
    )


def direction(profile, style, role):
    if not enabled(profile):
        return ""
    common = (
        "\nAPPROVED ILLUSTRATIVE DIRECTION 2026-11-30: this explicit direction overrides "
        "older catalog instructions requesting a plain photograph or an empty setting. "
        "NO LOGO, brand mark or watermark. Preserve recognizable faces, age, skin tone, "
        "wardrobe and the exact supplied title. In COVER TITLES, the uppercase child's name comes first "
        "when not already part of that title; never drop or abbreviate the title itself. "
        "Use Meu Pai, Meu Heroi heavy rounded solid deep-navy cover lettering, with "
        "comfortable lighter rounded body text; no serif substitution or mixed title colors. "
        "Across PT, EN and ES preserve the same scene, cast, mascot, clothing, framing, "
        "props and lighting; change only language. An approved cover locks this story world. "
        "Do not import a sample book's characters or objects into unrelated themes. "
    )
    if role in {"holding", "reading_photo"}:
        return common + (
            "READING EXTERIOR: people and surroundings remain photographic, including for "
            "Cartoon books. Reproduce the EXACT approved localized cover on the square front "
            "board. Illustrative mascots belong to the printed artwork, not to the real room. "
            "Use a warm thematic reading setting with meaningful objects and natural depth."
        )
    if role in {"reading", "reading_page"}:
        return common + (
            "QUIET READING PAGE: preserve the selected reading layout. Theme details stay "
            "at the edges, outside the text; no mascot or scene behind the passage."
        )
    finish = (
        "CARTOON: Amor de Bisavo soft volumetric 3D animation, rounded expressive faces, "
        "illustrated hair and smooth drawn skin; clearly cartoon, retaining identity and age. "
        if style == "cartoon"
        else "REALISTA: recognizable lifelike humans with natural facial proportions, only "
        "a light cinematic illustration finish. No enlarged eyes or plastic human skin. "
        "A cute clearly drawn 3D thematic companion may contrast with the realistic child. "
    )
    return (
        common
        + finish
        + (
            "Stage a story moment: show the protagonist interacting with a meaningful element "
            "of the requested scene through action, gaze, gesture or expression. Give the "
            "environment a visible response when appropriate, with coherent scale, contact, "
            "shadows and depth. Preserve tender, quiet moments and the requested poses. "
            "Avoid a generic portrait with unrelated decorations. Do not require an animal. "
            "Build a warm, lively setting with 3–6 meaningful theme objects distributed through "
            "foreground, action and background, clear luminous color and coherent sunny light "
            "when appropriate. Indoors is welcome: make it expressive and personal, never "
            "empty, cold or generic. Include at most one original cute animated companion when "
            "it supports the theme (for example a lamb, water droplet or counting teddy), "
            "without inventing real family members. Define its appearance once and preserve it. "
            "Use only explicitly supplied short thematic messages, translated with the scene; "
            "do not invent extra slogans. Keep text, faces, hair and actions unobstructed; no "
            "clutter, stickers, text boxes or blank title bands. Cover square; an open book has "
            "two equally sized square pages, a physical spread approximately 2:1, with distinct "
            "coherent actions rather than a repeated cover crop."
        )
    )


def review_criteria(style, role):
    """Review the same story and rendering requirements used to generate the scene."""
    if role == "reading_page":
        return "Keep the quiet reading area clear. Do not require people or a narrative scene. "
    finish = (
        "Preserve the recognizable child in the soft, volumetric 3D Cartoon finish of Amor de Bisavo. "
        if style == "cartoon"
        else "Preserve photographic faces and natural proportions in a lightly illustrated setting. "
    )
    return (
        "VISUAL STORY CHECK: "
        + finish
        + "Check the requested action, expression and interaction with the theme. "
        "Reject clear style swaps, generic unrelated portraits, pasted-on props, invented cast, "
        "or a logo added to the artwork. Accept quiet scenes and indoor settings. "
        "Never require a mascot, extra lettering or a fixed number of props. "
    )


# Only these instructions may be reused. Never promote free-form review text
# (which may include a name, words from a page or a photo description) to a rule.
REPAIR_GUIDES = {
    "identity": (
        r"ident|\bface|rosto|rostro|cabelo|cabello|hair|\bidade|\bedad|parecen|semblan|likeness",
        "Match each face individually to the original photos, including hairline and age.",
    ),
    "lettering": (
        r"letra|t[ií]tul|title|\btext|\bword|pala[vb]ra|letter|acent|ortograf|spelling|glyph",
        "Rebuild the affected words from the literal copy. Check every accent and keep all letters visible.",
    ),
    "anatomy": (
        r"anatom|finger|dedo|\bhand|mão|\bmanos?\b|braço|brazo|limb|propor",
        "Trace each visible limb to its owner and check every hand and point of contact.",
    ),
    "layout": (
        r"página|page|dobra|lombada|spine|wrap|vinco|corte|crop|layout|sobrepo|overlap",
        "Check all edges and folds. Keep meaningful content inside its intended surface.",
    ),
    "wardrobe": (
        r"wardrobe|outfit|roupa|\bropa|figurino|vestu[aá]rio|vestimenta|atuendo|garment|clothing",
        "Check garment colors and accessories against the approved story outfit for each character.",
    ),
    "binding": (
        r"lombada|spine|wrap|vinco|gutter|encuadern|lomo del libro|binding",
        "Check the spine and both boards in perspective. Keep front artwork on the front only.",
    ),
    "cast": (
        r"extra (child|person|character)|elenco|cast member|personaje extra|pessoa extra|personagem extra",
        "Count the requested participants and match each to the right reference. Omit bystanders.",
    ),
    "scene": (
        r"cen[aá]|scene|pose|intera|\bação|\bacción|action|fundo|fondo|background|estilo|style",
        "Anchor the requested action to its surroundings, matching the requested style, light and perspective.",
    ),
}


def repair_categories(issues):
    text = " ".join(map(str, issues))
    return [key for key, (pattern, _) in REPAIR_GUIDES.items() if re.search(pattern, text, re.I)]


def guidance(keys):
    tips = [tip for key, (_, tip) in REPAIR_GUIDES.items() if key in keys]
    return "\nCheck where applicable, without adding content: " + " ".join(tips) if tips else ""


def prevention(keys, role):
    # A flat, text-only page must not acquire people. An illustration must not
    # acquire lettering. The person holding a book has their own real outfit.
    applicable = set(REPAIR_GUIDES).intersection(keys)
    if role == "reading_page":
        applicable.intersection_update({"lettering", "layout"})
    if role == "illustration_page":
        applicable.discard("lettering")
    if role not in {"holding", "open_book"}:
        applicable.discard("binding")
    if role == "holding":
        applicable.discard("wardrobe")
    return guidance(applicable)
