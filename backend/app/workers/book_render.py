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
DEDICATION_TEXT_BOX = (0.21, 0.31, 0.79, 0.645)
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


BACK_COVER_TEXT = {
    "pt": ("LIVROS PERSONALIZADOS", "VISITE NOSSO SITE"),
    "es": ("LIBROS PERSONALIZADOS", "VISITA NUESTRO SITIO"),
    "en": ("PERSONALIZED BOOKS", "VISIT OUR WEBSITE"),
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


# Faixa da marca na contracapa (frações da página com 5 mm de sangria).
# 06/12/2026 (Ana): logo e QR code descem para baixo, fora dos personagens.
BACK_BRAND_HEIGHT = 0.15
BACK_BRAND_BOTTOM = 0.075  # ~1 cm dentro do corte


def _left(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    x: int,
    y: int,
    *,
    stroke: int = 0,
):
    draw.text(
        (x, y),
        text,
        font=font,
        fill=NAVY,
        stroke_width=stroke,
        stroke_fill=(255, 255, 255),
    )


def back_cover(data: bytes, language: str | None = None) -> bytes:
    """Marca, textos e QR numa faixa baixa da contracapa, no idioma do livro.

    06/12/2026: a Ana pediu o logo e o QR code embaixo, sem cobrir os
    personagens. A faixa fica centrada: logo à esquerda, textos no meio e QR à
    direita, a ~1 cm do corte de baixo. Cada peça leva um contorno branco fino
    para não se confundir com o fundo da arte (pedido do André).
    """
    image = Image.open(io.BytesIO(data)).convert("RGB")
    width, height = image.size
    stroke = _outline(width)
    tagline, visit = back_cover_text(language)
    band = max(1, int(height * BACK_BRAND_HEIGHT))
    bottom = height - int(height * BACK_BRAND_BOTTOM)
    top = bottom - band
    gap = int(width * 0.03)

    logo = _logo()
    logo_h = band
    logo_w = max(1, int(logo.width * logo_h / logo.height))
    logo = logo.resize((logo_w, logo_h), Image.Resampling.LANCZOS)
    pad = stroke + 1
    padded = Image.new("RGBA", (logo_w + pad * 2, logo_h + pad * 2), (0, 0, 0, 0))
    padded.paste(logo, (pad, pad))
    logo = _outlined(padded, stroke)

    qr_side = int(band * 0.92)
    qr = Image.open(QR).convert("RGBA").resize((qr_side, qr_side), Image.Resampling.NEAREST)

    draw = ImageDraw.Draw(image)
    tag = ImageFont.truetype(str(FONT), max(12, width // 36))
    small = ImageFont.truetype(str(FONT), max(11, width // 42))
    site = ImageFont.truetype(str(FONT), max(14, width // 26))
    text_w = int(
        max(
            draw.textlength(tagline, font=tag),
            draw.textlength(visit, font=small),
            draw.textlength("storyrus.ai", font=site),
        )
    )
    total = logo_w + gap + text_w + gap + qr_side
    x = (width - total) // 2

    image.paste(logo, (x - pad, top - pad), logo)
    x += logo_w + gap
    line_gap = int(height * 0.012)
    block = tag.size + line_gap + small.size + 2 + site.size
    y = top + max(0, (band - block) // 2)
    _left(draw, tagline, tag, x, y, stroke=stroke)
    y += tag.size + line_gap
    _left(draw, visit, small, x, y, stroke=stroke)
    _left(draw, "storyrus.ai", site, x, y + small.size + 2, stroke=stroke)
    x += text_w + gap
    qr_y = top + (band - qr_side) // 2
    draw.rectangle(
        (x - stroke, qr_y - stroke, x + qr_side - 1 + stroke, qr_y + qr_side - 1 + stroke),
        fill=(255, 255, 255),
    )
    image.paste(qr, (x, qr_y), qr)
    out = io.BytesIO()
    image.save(out, "PNG")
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


def dedication_page(text: str, language: str | None = None) -> bytes:
    """Página 1 do miolo: a arte da dedicatória com o texto do cliente no meio."""
    image = Image.open(io.BytesIO(dedication_frame(language))).convert("RGB")
    draw = ImageDraw.Draw(image)
    body = (text or "").strip()
    if body:
        x0, y0, x1, y1 = (int(TARGET_PX * v) for v in DEDICATION_TEXT_BOX)
        column, room = x1 - x0, y1 - y0
        largest, smallest = int(TARGET_PX * 0.036), int(TARGET_PX * 0.022)
        for size in range(largest, smallest - 1, -1):
            font = ImageFont.truetype(str(FONT), size)
            lines = _wrap(draw, body, font, column)
            ascent, descent = font.getmetrics()
            step = int(size * 1.45)
            block = step * (len(lines) - 1) + ascent + descent
            if block <= room and all(draw.textlength(line, font=font) <= column for line in lines):
                break
        y = y0 + max(0, (room - block) // 2)
        for line in lines:
            draw.text((TARGET_PX / 2, y), line, font=font, fill=DEDICATION_INK, anchor="ma")
            y += step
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
