"""Foto em sangria com o texto desenhado por cima: miolo, capa e contracapa."""

from __future__ import annotations

import io
import itertools
import math
from collections.abc import Iterable
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

_ASSETS = Path(__file__).resolve().parents[1] / "assets"
FONT = _ASSETS / "fonts/Nunito-SemiBold.ttf"
COVER_FONT = _ASSETS / "fonts/Fredoka-Bold.ttf"
DEDICATION_FRAMES = _ASSETS / "dedication"
# Área livre da arte, entre o título e os enfeites de baixo (frações da página).
# 08/12/2026 (Ana e André): texto maior, totalmente centralizado na página (na
# vertical e na horizontal, entre o título "Dedicatória" e os enfeites de baixo) e
# com assinatura.
DEDICATION_TEXT_BOX = (0.2, 0.26, 0.8, 0.74)
SIGNATURE_FONT = _ASSETS / "fonts/DancingScript-Bold.ttf"
SIGNATURE_MARKS = ("—", "–", "-")
DEDICATION_INK = (34, 66, 96)
LOGO = _ASSETS / "brand/logo.png"
QR = _ASSETS / "brand/qr-storyrus.png"
INK = "#172A3A"
NAVY = (23, 42, 58)
GOLD = (244, 196, 48)
BLEED_MM = 5
# Mesma definição do PDF de referência: 210 mm com a foto em cerca de 159 dpi.
TARGET_PX = 1316


def editorial_text(data: bytes, *, title=None, left=None, right=None) -> bytes:
    """Exact preview text in the bundled Nunito SemiBold, on reserved art areas."""
    image = Image.open(io.BytesIO(data)).convert("RGB")
    draw = ImageDraw.Draw(image)
    width, height = image.size
    blocks = (
        [(title, width * 0.1, width * 0.8, True)]
        if title is not None
        else [
            (left, width * 0.03, width * 0.42, False),
            (right, width * 0.53, width * 0.42, False),
        ]
    )
    for text, x, column, centered in blocks:
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Texto congelado ausente")
        for size in range(max(16, int(height / (14 if centered else 25))), 7, -1):
            font = ImageFont.truetype(str(FONT), size)
            lines = _wrap(draw, text, font, int(column))
            step = int(size * 1.2)
            if len(lines) * step <= height * 0.28 and all(
                draw.textlength(line, font=font) <= column for line in lines
            ):
                break
        else:
            raise ValueError("Texto não cabe integralmente na área reservada")
        for index, line in enumerate(lines):
            offset = (column - draw.textlength(line, font=font)) / 2 if centered else 0
            draw.text((x + offset, height * 0.06 + index * step), line, font=font, fill=INK)
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


PREVIEW_MARK = {"en": "PREVIEW", "es": "VISTA PREVIA"}


def preview_word(language: str | None) -> str:
    """Palavra da marca d'água no idioma da prévia."""
    return PREVIEW_MARK.get((language or "pt").split("-")[0].lower(), "PRÉVIA")


def preview_watermark(data: bytes, language: str | None = None) -> bytes:
    """Repete a marca na imagem da prévia. O original do livro não passa por aqui."""
    base = Image.open(io.BytesIO(data)).convert("RGBA")
    width, height = base.size
    stamp = Image.new("RGBA", (width * 3, height * 3), (0, 0, 0, 0))
    draw = ImageDraw.Draw(stamp)
    font = ImageFont.truetype(str(FONT), max(28, min(width, height) // 12))
    label = f"{preview_word(language)}  ·  storyrus.ai"
    span = int(draw.textlength(label, font=font)) + font.size // 2
    step_y = int(font.size * 1.7)
    y = 0
    row = 0
    while y < stamp.height:
        x = -(span // 2) if row % 2 else 0
        while x < stamp.width:
            draw.text((x + 1, y + 1), label, font=font, fill=(23, 42, 58, 150))
            draw.text((x, y), label, font=font, fill=(255, 255, 255, 180))
            x += span
        y += step_y
        row += 1
    stamp = stamp.rotate(-24, resample=Image.Resampling.BICUBIC, expand=True)
    left = max(0, (stamp.width - width) // 2)
    top = max(0, (stamp.height - height) // 2)
    stamp = stamp.crop((left, top, left + width, top + height))
    marked = Image.alpha_composite(base, stamp).convert("RGB")
    out = io.BytesIO()
    marked.save(out, "PNG")
    return out.getvalue()


THUMB_EDGE = 480


def thumbnail(data: bytes, *, edge: int = THUMB_EDGE) -> bytes:
    """Miniatura JPEG para a revisão das 20 páginas (o PNG inteiro tem ~1,5 MB)."""
    with Image.open(io.BytesIO(data)) as source:
        image = source.convert("RGB")
        image.thumbnail((edge, edge), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        image.save(out, "JPEG", quality=80, optimize=True, progressive=True)
        return out.getvalue()


def png(data: bytes, *, spread: bool = False, square: bool = False) -> bytes:
    with Image.open(io.BytesIO(data)) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
        # Normalize physical scene geometry without stretching the book.
        if spread:
            width, height = image.size
            target = (width, width // 2) if width < height * 2 else (height * 2, height)
            image = ImageOps.fit(image, target)
        elif square:
            side = max(image.size)
            image = ImageOps.fit(image, (side, side))
        out = io.BytesIO()
        image.save(out, "PNG")
        return out.getvalue()


def with_text(data: bytes, stanza: str, *, size_cm: int = 20, page: int = 1) -> bytes:
    """Verso no céu, como o miolo: bloco azul, sem faixa e sem número de página.

    Página ímpar fica à direita; par, à esquerda. A foto embaixo do bloco não muda.
    """
    image = Image.open(io.BytesIO(data)).convert("RGB")
    width, height = image.size
    margin = int(width * ((BLEED_MM + 5) / (size_cm * 10 + BLEED_MM * 2)))
    column = int(width * 0.42)
    on_right = page % 2 == 1
    x0 = width - margin - column if on_right else margin
    words = [line for line in stanza.splitlines() if line.strip()] or [stanza]
    draw = ImageDraw.Draw(image)
    ceiling = int(height * 0.46)
    for font_size in range(max(18, width // 22), 11, -1):
        font = ImageFont.truetype(str(FONT), font_size)
        lines: list[str] = []
        for verse in words:
            line = ""
            for word in verse.split():
                candidate = f"{line} {word}".strip()
                if line and draw.textlength(candidate, font=font) > column:
                    lines.append(line)
                    line = word
                else:
                    line = candidate
            if line:
                lines.append(line)
        step = int(font_size * 1.28)
        if margin + len(lines) * step <= ceiling:
            break
    else:
        raise ValueError("Estrofe nao cabe na area segura da pagina")
    for index, line in enumerate(lines):
        draw.text((x0, margin + index * step), line, font=font, fill=INK)
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def front_cover(data: bytes, title: str) -> bytes:
    """Título no céu da capa, em Fredoka azul-marinho, sem faixa sobre a foto."""
    image = Image.open(io.BytesIO(data)).convert("RGB")
    width, height = image.size
    draw = ImageDraw.Draw(image)
    max_width = int(width * 0.78)
    top = int(height * 0.07)
    ceiling = int(height * 0.38)
    font, lines, gap = _fit_title(draw, title, max_width, ceiling - top)
    block = len(lines) * (font.size + gap)
    y = top
    center = width // 2
    _star(draw, center - max_width // 2, y + font.size // 2, width // 28)
    _star(draw, center + max_width // 2, y + block // 2, width // 34)
    _star(draw, center, y + block + width // 40, width // 42)
    for line in lines:
        drawn = draw.textlength(line, font=font)
        draw.text(((width - drawn) / 2, y), line, font=font, fill=NAVY)
        y += font.size + gap
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


# 07/12/2026: contracapa no padrão do "Meu pai, meu herói" (André), embaixo.
BACK_COVER_TEXT = {
    "pt": ("LIVROS PERSONALIZADOS", "VISITE NOSSO SITE"),
    "es": ("LIBROS PERSONALIZADOS", "VISÍTANOS EN"),
    "en": ("PERSONALIZED BOOKS", "VISIT US AT"),
}


def back_cover_text(language: str | None) -> tuple[str, str]:
    code = (language or "pt").split("-")[0].lower()
    return BACK_COVER_TEXT.get(code, BACK_COVER_TEXT["pt"])


def _outline(width: int) -> int:
    """Contorno branco fino (≈0,4 mm na página de 20 cm) que separa a marca do céu."""
    return max(1, round(width / 650))


def _outlined(layer: Image.Image, stroke: int) -> Image.Image:
    """Mesma figura com um contorno branco de `stroke` px ao redor da parte visível."""
    from PIL import ImageFilter

    alpha = layer.getchannel("A").point(lambda value: 255 if value > 40 else 0)
    grown = alpha.filter(ImageFilter.MaxFilter(stroke * 2 + 1))
    framed = Image.new("RGBA", layer.size, (255, 255, 255, 0))
    framed.putalpha(grown)
    framed.alpha_composite(layer)
    return framed


# Marca da contracapa (frações da largura da arte, que tem 5 mm de sangria).
# 07/12/2026 (André): copiar o logo do livro "Meu pai, meu herói", embaixo.
# As estrelas e os rastros dourados são os do próprio livro de referência
# (brand/contracapa-estrelas.png e brand/contracapa-estrela-r.png, ampliados);
# as letras são Fredoka Bold e Poppins Medium, como lá. As medidas abaixo vêm
# da referência, em larguras de "STORY ★R US" (W) a partir do canto de cima,
# à esquerda, das letras.
BRAND_INK = (33, 37, 61)
BRAND_WORD_FONT = _ASSETS / "fonts/Fredoka-Bold.ttf"
BRAND_TAG_FONT = _ASSETS / "fonts/Poppins-Medium.ttf"
BRAND_SITE_FONT = _ASSETS / "editorial/2026-11-05.3/fonts/Nunito-Black.ttf"
BRAND_DECO = _ASSETS / "brand/contracapa-estrelas.png"
BRAND_STAR_R = _ASSETS / "brand/contracapa-estrela-r.png"
QR_H = _ASSETS / "brand/qr-storyrus-h.png"
BACK_BRAND_BOTTOM = 0.07  # do corte de baixo até o cartão do QR
BACK_WORD_WIDTH = 0.34  # W em relação à largura da arte
_REF_W = 239.0  # W na imagem de referência, em px
_REF_ORIGIN = (129.0, 102.0)  # canto das letras na referência


def _ref(value: float) -> float:
    """Medida da referência (px) em larguras W."""
    return value / _REF_W


def _spaced(draw, text, font, letter: float) -> float:
    return sum(draw.textlength(char, font=font) for char in text) + letter * (len(text) - 1)


def _draw_spaced(draw, text, font, x: float, y: float, letter: float, fill, stroke=0):
    for char in text:
        draw.text((x, y), char, font=font, fill=fill, stroke_width=stroke, stroke_fill=fill)
        x += draw.textlength(char, font=font) + letter


def _fit_font(path, text: str, width: float, probe) -> ImageFont.FreeTypeFont:
    size = 100
    for _ in range(3):
        font = ImageFont.truetype(str(path), size)
        size = max(6, round(size * width / max(1.0, probe.textlength(text, font=font))))
    return ImageFont.truetype(str(path), size)


def _star_r(side: int) -> Image.Image:
    """A estrela do R da referência, com o R branco em Fredoka."""
    star = Image.open(BRAND_STAR_R).convert("RGBA").resize((side, side), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(star)
    font = ImageFont.truetype(str(BRAND_WORD_FONT), 100)
    box = draw.textbbox((0, 0), "R", font=font)
    # Na referência o R ocupa 27/62 da altura da caixa, centrado em (30; 34)/62.
    font = ImageFont.truetype(
        str(BRAND_WORD_FONT), max(6, round(100 * side * 27 / 62 / (box[3] - box[1])))
    )
    box = draw.textbbox((0, 0), "R", font=font)
    x = side * 30 / 62 - (box[0] + box[2]) / 2
    y = side * 34 / 62 - (box[1] + box[3]) / 2
    bold = max(1, round(side * 0.012))
    draw.text(
        (x, y), "R", font=font, fill=(255, 255, 255), stroke_width=bold, stroke_fill=(255, 255, 255)
    )
    return star


def _wordmark(width: int, tagline: str) -> tuple[Image.Image, float]:
    """STORY ★R US, "livros personalizados", estrelas e rastros da referência.

    Devolve a camada e onde ficam as letras nela (x, y do canto das letras).
    """
    unit = width * BACK_WORD_WIDTH
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    deco_box = (45.0, 36.0, 460.0, 212.0)
    deco_w = round(unit * _ref(deco_box[2] - deco_box[0]))
    deco_h = round(unit * _ref(deco_box[3] - deco_box[1]))
    layer = (
        Image.open(BRAND_DECO).convert("RGBA").resize((deco_w, deco_h), Image.Resampling.LANCZOS)
    )
    ox = unit * _ref(_REF_ORIGIN[0] - deco_box[0])
    oy = unit * _ref(_REF_ORIGIN[1] - deco_box[1])

    def at(x: float, y: float) -> tuple[float, float]:
        return (ox + unit * _ref(x - _REF_ORIGIN[0]), oy + unit * _ref(y - _REF_ORIGIN[1]))

    text = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(text)
    font = _fit_font(BRAND_WORD_FONT, "STORY", unit * _ref(128), probe)
    box = probe.textbbox((0, 0), "STORY", font=font)
    stroke = max(1, round(unit * 0.0035))  # as letras da referência são um pouco mais grossas
    x, y = at(129, 102)
    draw.text(
        (x - box[0], y - box[1]),
        "STORY",
        font=font,
        fill=BRAND_INK,
        stroke_width=stroke,
        stroke_fill=BRAND_INK,
    )
    us_box = probe.textbbox((0, 0), "US", font=font)
    x, _ = at(315, 102)
    draw.text(
        (x - us_box[0], y - box[1]),
        "US",
        font=font,
        fill=BRAND_INK,
        stroke_width=stroke,
        stroke_fill=BRAND_INK,
    )
    # Tagline: Poppins Medium espaçada, de x 151 a 345 e topo em y 146.
    tag_font = ImageFont.truetype(str(BRAND_TAG_FONT), 100)
    cap = probe.textbbox((0, 0), "L", font=tag_font)
    tag_font = ImageFont.truetype(
        str(BRAND_TAG_FONT), max(6, round(100 * unit * _ref(8.5) / (cap[3] - cap[1])))
    )
    cap = probe.textbbox((0, 0), "L", font=tag_font)
    target = unit * _ref(194)
    plain = _spaced(probe, tagline, tag_font, 0)
    letter = max(0.0, (target - plain) / max(1, len(tagline) - 1))
    tag_w = _spaced(probe, tagline, tag_font, letter)
    cx, ty = at(248, 146)
    _draw_spaced(
        draw,
        tagline,
        tag_font,
        cx - tag_w / 2,
        ty - cap[1],
        letter,
        BRAND_INK,
        max(0, round(unit * 0.0008)),
    )
    # Contorno claro e fino em volta das letras, como no livro.
    from PIL import ImageFilter

    rim = text.getchannel("A").filter(ImageFilter.MaxFilter(max(3, round(unit * 0.008) | 1)))
    rim = rim.filter(ImageFilter.GaussianBlur(max(1, unit * 0.0015)))
    white = Image.new("RGBA", layer.size, (255, 255, 255, 0))
    white.putalpha(rim.point(lambda v: v * 70 // 100))
    layer.alpha_composite(white)
    layer.alpha_composite(text)
    side = round(unit * _ref(62))
    sx, sy = at(255, 82)
    layer.alpha_composite(_star_r(side), (round(sx), round(sy)))
    return layer, (ox, oy)


def _qr_card(width: int, visit: str) -> Image.Image:
    """Cartão branco da referência: QR com a estrela do R, "visite nosso site" e o site."""
    unit = width * BACK_WORD_WIDTH
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    card_w = round(unit * _ref(142))
    card_h = round(unit * _ref(153))
    card = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle(
        (0, 0, card_w - 1, card_h - 1), radius=round(card_w * 0.1), fill=(255, 255, 255, 255)
    )
    qr_side = round(unit * _ref(98))
    qx = (card_w - qr_side) // 2
    qy = round(unit * _ref(185 - 177))
    qr = Image.open(QR_H).convert("RGBA").resize((qr_side, qr_side), Image.Resampling.NEAREST)
    card.alpha_composite(qr, (qx, qy))
    # Estrela do R no meio do QR, sobre uma folga branca (QR com correção alta).
    star = round(qr_side * 0.36)
    cxq, cyq = qx + qr_side // 2, qy + qr_side // 2
    plate = _star_r(star).getchannel("A").resize((round(star * 1.2),) * 2, Image.Resampling.LANCZOS)
    plate = plate.point(lambda v: 255 if v > 20 else 0)
    card.paste((255, 255, 255, 255), (cxq - plate.width // 2, cyq - plate.height // 2), plate)
    card.alpha_composite(_star_r(star), (cxq - star // 2, cyq - star // 2))
    # "VISITE NOSSO SITE": Poppins, letra de 7/142 do cartão, topo em 294.
    small = ImageFont.truetype(str(BRAND_TAG_FONT), 100)
    cap = probe.textbbox((0, 0), "V", font=small)
    small = ImageFont.truetype(
        str(BRAND_TAG_FONT), max(6, round(100 * unit * _ref(7.2) / (cap[3] - cap[1])))
    )
    cap = probe.textbbox((0, 0), "V", font=small)
    letter = small.size * 0.1
    small_w = _spaced(probe, visit, small, letter)
    _draw_spaced(
        draw,
        visit,
        small,
        (card_w - small_w) / 2,
        unit * _ref(294 - 177) - cap[1],
        letter,
        BRAND_INK,
    )
    # "storyrus.ai": Nunito Black, 92/142 do cartão, topo do "t" em 306.
    site = _fit_font(BRAND_SITE_FONT, "storyrus.ai", unit * _ref(92), probe)
    box = probe.textbbox((0, 0), "storyrus.ai", font=site)
    draw.text(
        ((card_w - (box[2] - box[0])) / 2 - box[0], unit * _ref(306 - 177) - box[1]),
        "storyrus.ai",
        font=site,
        fill=BRAND_INK,
    )
    return card


def back_cover(data: bytes, language: str | None = None) -> bytes:
    """Logo do livro "Meu pai, meu herói" no centro de baixo da contracapa.

    De cima para baixo: estrelas e rastros dourados, STORY ★R US, "livros
    personalizados" e o cartão branco com o QR e "visite nosso site /
    storyrus.ai", no idioma do livro, sobre o brilho claro da referência.
    """
    import numpy as np

    image = Image.open(io.BytesIO(data)).convert("RGBA")
    width, height = image.size
    unit = width * BACK_WORD_WIDTH
    tagline, visit = back_cover_text(language)
    card = _qr_card(width, visit)
    mark, (ox, oy) = _wordmark(width, tagline)
    card_top = height - round(height * BACK_BRAND_BOTTOM) - card.height
    letters_top = card_top - unit * _ref(177 - 102)
    letters_left = width / 2 - unit * _ref(248 - 129)
    # Brilho claro da referência: forte atrás das letras e em volta do cartão.
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    cx = width / 2
    wy = letters_top + unit * _ref(118 - 102)
    gy = card_top + card.height / 2
    # 07/12 (André): "menos esfumaçado" — brilho mais fraco e mais curto.
    glow = 0.5 * np.exp(-(((xx - cx) / (unit * 0.6)) ** 2 + ((yy - wy) / (unit * 0.3)) ** 2))
    glow = np.maximum(
        glow, 0.3 * np.exp(-(((xx - cx) / (unit * 0.38)) ** 2 + ((yy - gy) / (unit * 0.38)) ** 2))
    )
    # Some sem degrau: o brilho chega a zero antes de subir para a parte de cima.
    glow = np.clip((glow - 0.03) / 0.97, 0, 1)
    light = Image.new("RGBA", (width, height), (255, 252, 246, 0))
    light.putalpha(Image.fromarray((glow * 255).astype(np.uint8), "L"))
    image.alpha_composite(light)
    image.alpha_composite(mark, (round(letters_left - ox), round(letters_top - oy)))
    image.alpha_composite(card, ((width - card.width) // 2, card_top))
    out = io.BytesIO()
    image.convert("RGB").save(out, "PNG")
    return out.getvalue()


def pdf(
    cover: bytes,
    pages: Iterable[bytes],
    back: bytes,
    *,
    size_cm: int,
    page_count: int | None = None,
) -> bytes:
    """Capa, miolo (16 ou 20 páginas) e contracapa, cada uma em sangria de 5 mm.

    `pages` pode ser um gerador (com `page_count`): cada página é lida e
    gravada no PDF uma de cada vez, sem segurar o miolo inteiro na memória.
    """
    count = len(pages) if page_count is None else page_count  # type: ignore[arg-type]
    if count not in (16, 20):
        raise ValueError("O miolo precisa ter exatamente 16 ou 20 paginas")
    return _pages_pdf(itertools.chain([cover], pages, [back]), size_cm=size_cm)


def covers_pdf(back: bytes, front: bytes, *, size_cm: int, title: str = "") -> bytes:
    """Contracapa e capa em páginas separadas, na ordem do PDF de referência."""
    return _pages_pdf([back, front], size_cm=size_cm, title=title)


def shop_pdfs(
    front: bytes,
    back: bytes,
    pages: list[bytes],
    *,
    dedication: str | None,
    dedication_included: bool = False,
    size_cm: int,
    title: str = "",
    language: str | None = None,
) -> tuple[bytes, bytes]:
    """Capa/contracapa separadas e miolo sem espelhamento, dedicatória e sangria."""
    covers = covers_pdf(back, front, size_cm=size_cm, title=title)
    interior = interior_pdf(
        pages,
        dedication=dedication,
        dedication_included=dedication_included,
        language=language,
        size_cm=size_cm,
        title=title,
    )
    return covers, interior


def interior_pdf(
    pages: list[bytes],
    *,
    dedication: str | None,
    size_cm: int,
    title: str = "",
    dedication_included: bool = False,
    language: str | None = None,
) -> bytes:
    """Preserve page orientation and literal text; dedication opens the interior."""

    # Encode a single print page at a time instead of retaining the entire
    # high-resolution interior alongside its originals and the finished PDF.
    def frames():
        if not dedication_included:
            yield dedication_page(dedication or "", language)
        for raw in pages:
            yield _print_page(raw)

    return _pages_pdf(frames(), size_cm=size_cm, title=title)


def _print_page(raw: bytes) -> bytes:
    with Image.open(io.BytesIO(raw)) as source, source.convert("RGB") as rgb:
        with rgb.resize((TARGET_PX, TARGET_PX), Image.Resampling.LANCZOS) as image:
            with io.BytesIO() as out:
                image.save(out, "PNG")
                return out.getvalue()


def _page_badge(image: Image.Image, number: int) -> None:
    """Número no canto inferior esquerdo. O espelho da página ímpar leva o número à direita."""
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(str(FONT), max(22, TARGET_PX // 46))
    label = str(number)
    text_w = draw.textlength(label, font=font)
    pad_x = int(font.size * 0.72)
    pad_y = int(font.size * 0.38)
    width = int(text_w + pad_x * 2)
    height = font.size + pad_y * 2
    margin = int(TARGET_PX * (14 / 210))
    x0 = margin
    y0 = image.height - margin - height
    draw.rounded_rectangle(
        (x0, y0, x0 + width, y0 + height), radius=height / 2, fill=(255, 255, 255)
    )
    draw.text((x0 + pad_x, y0 + pad_y * 0.45), label, font=font, fill=NAVY)


def dedication_frame(language: str | None = None) -> bytes:
    """Arte aprovada da dedicatória (02/12/2026), sem o texto, no idioma do livro."""
    code = (language or "pt").split("-")[0].lower()
    path = DEDICATION_FRAMES / f"moldura-{code if code in {'en', 'es'} else 'pt'}.png"
    with Image.open(path) as frame, frame.convert("RGB") as rgb:
        image = (
            rgb
            if rgb.size == (TARGET_PX, TARGET_PX)
            else rgb.resize((TARGET_PX, TARGET_PX), Image.Resampling.LANCZOS)
        )
        out = io.BytesIO()
        image.save(out, "PNG")
        return out.getvalue()


def _dedication_signature(text: str) -> tuple[str, str]:
    """Separa a assinatura: última linha começando com travessão ("— Matteo")."""
    lines = [line.rstrip() for line in (text or "").strip().splitlines()]
    while lines and not lines[-1].strip():
        lines.pop()
    if len(lines) >= 2:
        last = lines[-1].strip()
        if last[:1] in SIGNATURE_MARKS and last[1:].strip():
            return "\n".join(lines[:-1]).strip(), last[1:].strip()
    return "\n".join(lines).strip(), ""


def dedication_page(text: str, language: str | None = None) -> bytes:
    """Página 1 do miolo: a arte da dedicatória com o texto do cliente no meio.

    O texto fica o maior possível e centrado no espaço livre da moldura. Uma
    última linha com travessão ("— Matteo") vira a assinatura, manuscrita,
    embaixo do texto.
    """
    image = Image.open(io.BytesIO(dedication_frame(language))).convert("RGB")
    draw = ImageDraw.Draw(image)
    body, signature = _dedication_signature(text)
    if body or signature:
        x0, y0, x1, y1 = (int(TARGET_PX * v) for v in DEDICATION_TEXT_BOX)
        column, room = x1 - x0, y1 - y0
        largest, smallest = int(TARGET_PX * 0.048), int(TARGET_PX * 0.024)
        verses = [v.strip() for v in body.splitlines() if v.strip()]
        # Prefere o maior tamanho em que cada verso cabe numa linha só (sem
        # palavra sozinha na linha de baixo); se não der, quebra os versos.
        whole = max(
            (
                size
                for size in range(largest, smallest - 1, -1)
                if all(
                    draw.textlength(v, font=ImageFont.truetype(str(FONT), size)) <= column
                    for v in verses
                )
            ),
            default=largest,
        )
        for size in range(min(largest, whole), smallest - 1, -1):
            font = ImageFont.truetype(str(FONT), size)
            lines = _wrap(draw, body, font, column) if body else []
            ascent, descent = font.getmetrics()
            step = int(size * 1.42)
            block = step * (len(lines) - 1) + ascent + descent if lines else 0
            sign_font = ImageFont.truetype(str(SIGNATURE_FONT), int(size * 1.55))
            sign_h = 0
            if signature:
                box = draw.textbbox((0, 0), signature, font=sign_font)
                sign_h = (box[3] - box[1]) + (int(size * 0.9) if lines else 0)
            fits = all(draw.textlength(line, font=font) <= column for line in lines)
            if signature:
                fits = fits and draw.textlength(signature, font=sign_font) <= column
            if block + sign_h <= room and fits:
                break
        y = y0 + max(0, (room - block - sign_h) // 2)
        for line in lines:
            draw.text((TARGET_PX / 2, y), line, font=font, fill=DEDICATION_INK, anchor="ma")
            y += step
        if signature:
            if lines:
                y += ascent + descent - step + int(size * 0.9)
            box = draw.textbbox((0, 0), signature, font=sign_font)
            draw.text(
                (TARGET_PX / 2 - (box[0] + box[2]) / 2, y - box[1]),
                signature,
                font=sign_font,
                fill=DEDICATION_INK,
            )
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def _pages_pdf(frames: Iterable[bytes], *, size_cm: int, title: str = "") -> bytes:
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen.canvas import Canvas

    # 20 cm de corte + 5 mm de sangria de cada lado = 210 mm.
    side = (size_cm * 10 + BLEED_MM * 2) * 72 / 25.4
    output = io.BytesIO()
    canvas = Canvas(output, pagesize=(side, side))
    if title:
        canvas.setTitle(f"STORY R US - {title}")
    canvas.setAuthor("STORY R US")
    for data in frames:
        with Image.open(io.BytesIO(data)) as original, original.convert("RGB") as rgb:
            frame = (
                rgb.resize((TARGET_PX, TARGET_PX), Image.Resampling.LANCZOS)
                if rgb.size != (TARGET_PX, TARGET_PX)
                else rgb
            )
            with frame, io.BytesIO() as encoded:
                frame.save(encoded, "JPEG", quality=92)
                encoded.seek(0)
                canvas.drawImage(ImageReader(encoded), 0, 0, side, side)
        canvas.showPage()
    canvas.save()
    return output.getvalue()


def _fit_title(draw: ImageDraw.ImageDraw, title: str, max_width: int, max_height: int):
    for font_size in range(max(28, max_width // 6), 15, -2):
        font = ImageFont.truetype(str(COVER_FONT), font_size)
        lines = _wrap(draw, title, font, max_width)
        gap = max(2, int(font_size * 0.12))
        if len(lines) * (font_size + gap) <= max_height:
            return font, lines, gap
    font = ImageFont.truetype(str(COVER_FONT), 16)
    return font, _wrap(draw, title, font, max_width), 2


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int):
    lines: list[str] = []
    for verse in [part.strip() for part in text.splitlines() if part.strip()] or [text]:
        line = ""
        for word in verse.split():
            candidate = f"{line} {word}".strip()
            if draw.textlength(candidate, font=font) <= max_width:
                line = candidate
            else:
                if line:
                    lines.append(line)
                line = word
        if line:
            lines.append(line)
    return lines or [text]


def _centered(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    y: int,
    width: int,
    *,
    stroke: int = 0,
):
    drawn = draw.textlength(text, font=font)
    draw.text(
        ((width - drawn) / 2, y),
        text,
        font=font,
        fill=NAVY,
        stroke_width=stroke,
        stroke_fill=(255, 255, 255),
    )


def _star(draw: ImageDraw.ImageDraw, cx: int, cy: int, radius: int) -> None:
    points = []
    for step in range(10):
        angle = -math.pi / 2 + step * math.pi / 5
        arm = radius if step % 2 == 0 else radius * 0.42
        points.append((cx + arm * math.cos(angle), cy + arm * math.sin(angle)))
    draw.polygon(points, fill=GOLD)


def _logo() -> Image.Image:
    image = Image.open(LOGO).convert("RGBA")
    pixels = []
    for red, green, blue, alpha in image.getdata():
        if red < 22 and green < 22 and blue < 22:
            pixels.append((red, green, blue, 0))
        else:
            pixels.append((red, green, blue, alpha))
    image.putdata(pixels)
    return image
