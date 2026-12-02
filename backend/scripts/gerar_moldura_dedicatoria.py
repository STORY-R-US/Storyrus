"""Gera as molduras da página de dedicatória (PT, ES e EN) a partir da arte aprovada.

A arte veio do André em 02/12/2026 com o título "Dedicatoria" (sem acento).
- ES: a arte como veio.
- PT: mesma arte com o acento de "Dedicatória" desenhado no "o".
- EN: o título trocado por "Dedication" em Dancing Script Bold (Google Fonts, OFL),
  a fonte mais próxima da letra original.

A arte ocupa 90% da página para que estrelas e corações fiquem longe do corte
(5 mm de sangria de cada lado). O fundo em volta é a cor do fundo da arte.

Uso (na pasta backend):
    python scripts/gerar_moldura_dedicatoria.py --fonte-en /caminho/DancingScript.ttf
"""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ASSETS = Path(__file__).resolve().parents[1] / "app" / "assets" / "dedication"
SOURCE = ASSETS / "arte-original.png"
PAGE_PX = 1316  # mesmo TARGET_PX do book_render
ART_SCALE = 0.9
FEATHER_PX = 24
BACKGROUND = (253, 253, 253)
TITLE_INK = (46, 83, 112)


def _clean_source(path: Path) -> Image.Image:
    art = Image.open(path).convert("RGB")
    draw = ImageDraw.Draw(art)
    w, h = art.size
    # Sobras cinza de recorte nos cantos da direita (não fazem parte do desenho).
    draw.rectangle((w - 9, 0, w, 8), fill=BACKGROUND)
    draw.rectangle((w - 9, h - 12, w, h), fill=BACKGROUND)
    return art


def _accent_pt(art: Image.Image, sx: float, sy: float) -> None:
    """Acento agudo no "o" de Dedicatoria, no mesmo traço e cor da letra."""
    ss = 4
    w, h = art.size
    mask = Image.new("L", (w * ss, h * ss), 0)
    draw = ImageDraw.Draw(mask)
    # Coordenadas na arte original (773 x 771): o "o" vai de x 426 a 445, topo em y 97.
    start = (435.0 * sx * ss, 94.5 * sy * ss)
    end = (441.8 * sx * ss, 86.6 * sy * ss)
    steps = 80
    for i in range(steps + 1):
        t = i / steps
        x = start[0] + (end[0] - start[0]) * t
        y = start[1] + (end[1] - start[1]) * t
        radius = (1.55 + 0.85 * t) * sx * ss
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=255)
    mask = mask.resize((w, h), Image.Resampling.LANCZOS)
    art.paste(Image.new("RGB", (w, h), TITLE_INK), (0, 0), mask)


def _title_en(art: Image.Image, sx: float, sy: float, font_path: Path) -> None:
    """Troca "Dedicatoria" por "Dedication", na mesma linha de base e centro."""
    draw = ImageDraw.Draw(art)
    draw.rectangle((248 * sx, 72 * sy, 518 * sx, 137 * sy), fill=BACKGROUND)

    def font(size: int) -> ImageFont.FreeTypeFont:
        loaded = ImageFont.truetype(str(font_path), size)
        try:
            loaded.set_variation_by_axes([700])
        except (OSError, ValueError):
            pass
        return loaded

    probe = font(100)
    left, top, right, bottom = draw.textbbox((0, 0), "d", font=probe)
    # Altura do "d" na arte original: 46 px (y 76 a 122).
    size = round(100 * (46 * sy) / (bottom - top))
    title_font = font(size)
    left, _, right, _ = draw.textbbox((0, 0), "Dedication", font=title_font, anchor="ls")
    center_x, baseline = 382.5 * sx, 122 * sy
    draw.text(
        (center_x - (left + right) / 2, baseline),
        "Dedication",
        font=title_font,
        fill=TITLE_INK,
        anchor="ls",
        stroke_width=1,
        stroke_fill=TITLE_INK,
    )


def build(language: str, font_en: Path | None) -> Image.Image:
    source = _clean_source(SOURCE)
    art_px = round(PAGE_PX * ART_SCALE)
    sx, sy = art_px / source.width, art_px / source.height
    art = source.resize((art_px, art_px), Image.Resampling.LANCZOS)
    if language == "pt":
        _accent_pt(art, sx, sy)
    elif language == "en":
        if font_en is None:
            raise SystemExit("Informe --fonte-en (Dancing Script) para gerar a versão em inglês")
        _title_en(art, sx, sy, font_en)
    page = Image.new("RGB", (PAGE_PX, PAGE_PX), BACKGROUND)
    offset = (PAGE_PX - art_px) // 2
    page.paste(art, (offset, offset), _feather(art_px, FEATHER_PX))
    return page


def _feather(side: int, width: int) -> Image.Image:
    """Máscara que some nas bordas da arte, para não aparecer emenda no fundo."""
    mask = Image.new("L", (side, side), 0)
    draw = ImageDraw.Draw(mask)
    for step in range(width):
        draw.rectangle(
            (step, step, side - 1 - step, side - 1 - step), outline=round(255 * step / width)
        )
    draw.rectangle((width, width, side - 1 - width, side - 1 - width), fill=255)
    return mask


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fonte-en", type=Path, help="DancingScript[wght].ttf do Google Fonts")
    args = parser.parse_args()
    for language in ("pt", "es", "en"):
        target = ASSETS / f"moldura-{language}.png"
        build(language, args.fonte_en).save(target, "PNG", optimize=True)
        print(target)


if __name__ == "__main__":
    main()
