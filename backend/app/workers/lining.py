"""Guardas da capa dura e reverso da capa flexível: estampa clara do tema da história.

28/12/2026 (André): os livros-prova do Chile (Natal e Abuelo) são o formato final. A guarda
leva figuras da história, bem claras, como marca-d'água (24/12/2026), sem logo e sem texto.
Substitui a folha branca com o logo (17/12/2026).

As figuras prontas e a lista de temas ficam em `assets/linings`. Cada livro do catálogo tem
o seu tema; livro livre ou modelo novo é reconhecido pelas palavras do título e do tema.
"""

from __future__ import annotations

import json
import random
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw

ASSETS = Path(__file__).resolve().parents[1] / "assets/linings"
DPI = 300
DEFAULT_THEME = "historias"
# Quanto da cor original fica: 25%, o resto vai para o branco.
STRENGTH = 0.25
COLUMNS = 5  # por página
BLEED_MM = 5.0
# Capa flexível: sobra para a lombada (até 10 mm) além da sangria dos lados.
SPINE_ROOM_MM = 20.0
SPINE_GAP_MM = 3.0  # lombada estimada (20 páginas), para a estampa ficar no meio da página


def _px(mm: float) -> int:
    return round(mm / 25.4 * DPI)


@lru_cache(maxsize=1)
def _config() -> dict:
    return json.loads((ASSETS / "themes.json").read_text(encoding="utf-8"))


def _plain(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in folded if not unicodedata.combining(ch)).lower()


# Palavra curta só vale inteira ("mar" não pode achar "Mariana" nem "Marcela").
_WHOLE = 5


def _hits(text: str, words: list[str]) -> int:
    found = set(re.findall(r"[a-z]+(?:-[a-z]+)?", _plain(text)))
    return sum(
        any(word == key or (len(key) >= _WHOLE and word.startswith(key)) for word in found)
        for key in words
    )


def theme_from_words(*texts: str | None) -> str:
    """Tema com mais palavras no texto; o primeiro texto que tiver alguma decide."""
    words = _config()["words"]
    for text in texts:
        scores = {theme: _hits(text or "", keys) for theme, keys in words.items()}
        best = max(scores, key=scores.__getitem__)
        if scores[best]:
            return best
    return DEFAULT_THEME


def theme_for(project) -> str:
    """Tema da estampa: o do livro do catálogo, ou o das palavras do livro."""
    profile = project.book_profile if isinstance(project.book_profile, dict) else {}
    design = profile.get("book_design") if isinstance(profile.get("book_design"), dict) else {}
    model = re.fullmatch(r"catalog-(?:realistic|cartoon)-(\d+)", str(design.get("id") or ""))
    if model:
        theme = _config()["catalog"].get(model.group(1))
        if theme:
            return theme
    # O nome da criança não conta ("Flor", "Luna", "Estrela" não são o tema do livro).
    name = _plain(getattr(project, "child_name", None) or "").strip()

    def clean(value) -> str:
        text = _plain(str(value or ""))
        return re.sub(rf"\b{re.escape(name)}\b", " ", text) if name else text

    return theme_from_words(
        clean(profile.get("title")),
        clean(profile.get("theme_description")),
        clean(getattr(project, "theme", None)),
        clean(getattr(project, "child_interest", None)),
    )


def _light(value: int) -> int:
    return round(255 - (255 - value) * STRENGTH)


def _floor(value: int) -> int:
    return max(value, _light(0))


def _tint(color: str) -> tuple[int, ...]:
    """Cor do tema já clareada."""
    return tuple(_light(value) for value in ImageColor.getrgb(color))


@lru_cache(maxsize=16)
def _figure(name: str) -> Image.Image:
    # Clareia a figura, e não a folha pronta: uma folha de 300 dpi a menos na memória.
    with Image.open(ASSETS / f"{name}.png") as image:
        red, green, blue, alpha = image.convert("RGBA").split()
    return Image.merge("RGBA", (*(band.point(_light) for band in (red, green, blue)), alpha))


def _place(sheet: Image.Image, name: str, x_mm: float, y_mm: float, angle: float, scale: float):
    figure = _figure(name)
    if scale != 1:
        side = round(figure.width * scale)
        figure = figure.resize((side, side), Image.Resampling.LANCZOS)
    # O Pillow gira ao contrário do relógio; o desenho original gira a favor.
    figure = figure.rotate(-angle, resample=Image.Resampling.BICUBIC)
    # O giro escurece um pouco o contorno: nada passa do tom mais forte da estampa.
    *colors, alpha = figure.split()
    figure = Image.merge("RGBA", (*(band.point(_floor) for band in colors), alpha))
    x = round(x_mm / 25.4 * DPI - figure.width / 2)
    y = round(y_mm / 25.4 * DPI - figure.height / 2)
    sheet.paste(figure, (x, y), figure)


def _page(sheet: Image.Image, theme: dict, left_mm: float, trim_mm: float, seed: int) -> None:
    """Uma página da estampa. Nenhuma figura cai na dobra nem nos lados."""
    dice = random.Random(seed)
    draw = ImageDraw.Draw(sheet)
    step = trim_mm / COLUMNS
    size = trim_mm / 200.0
    big, small = theme["big"], theme["small"]
    for column in range(COLUMNS):
        center = left_mm + column * step + step / 2
        for row in range(-1, COLUMNS + 1):
            y = BLEED_MM + row * step + (step / 2 if column % 2 == 0 else step)
            figure = big[(column * 3 + row * 2 + seed) % len(big)]
            _place(sheet, figure, center, y, dice.uniform(-9, 9), 0.98 * size)
            detail = small[(column + row * 3 + seed) % len(small)]
            _place(sheet, detail, center, y + step / 2, dice.uniform(-16, 16), size)
        if column:
            for spot in range(2 * COLUMNS + 1):
                x = _px(left_mm + column * step)
                y = _px(BLEED_MM + spot * step / 2 + step / 4)
                dot = _px((0.62 if spot % 2 else 0.9) * size)
                draw.ellipse((x - dot, y - dot, x + dot, y + dot), fill=_tint(theme["dots"]))


def sheet_size_mm(trim_mm: float, *, soft_cover: bool) -> tuple[float, float]:
    wide = trim_mm * 2 + (SPINE_ROOM_MM if soft_cover else BLEED_MM * 2)
    return wide, trim_mm + BLEED_MM * 2


def sheet(theme_name: str, *, trim_mm: float, soft_cover: bool, last: bool = False) -> Image.Image:
    """Folha de duas páginas abertas com a estampa clara, em 300 dpi.

    Capa dura: uma guarda (dobra no centro), com 5 mm de sangria; `last` é a do final, com as
    figuras em outra ordem. Capa flexível: o lado de dentro da capa, com sobra para a lombada.
    """
    themes = _config()["themes"]
    theme = themes.get(theme_name) or themes[DEFAULT_THEME]
    wide, high = sheet_size_mm(trim_mm, soft_cover=soft_cover)
    image = Image.new("RGB", (_px(wide), _px(high)), _tint(theme["background"]))
    gap = SPINE_GAP_MM if soft_cover else 0.0
    seed = 3 if last else 0
    _page(image, theme, wide / 2 - gap / 2 - trim_mm, trim_mm, seed)
    _page(image, theme, wide / 2 + gap / 2, trim_mm, seed + 1)
    return image
