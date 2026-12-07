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
# 07/12/2026 (André): padrão do livro "Meu pai, meu herói" — STORY ★R US com
# estrelas, "livros personalizados", e o QR com a estrela num cartão branco com
# "visite nosso site / storyrus.ai" — tudo empilhado no centro, embaixo.
BRAND_INK = (33, 37, 61)
BRAND_STAR = (247, 202, 88)
BRAND_FONT = _ASSETS / "editorial/2026-11-05.3/fonts/Nunito-Black.ttf"
QR_H = _ASSETS / "brand/qr-storyrus-h.png"
BACK_BRAND_BOTTOM = 0.07
BACK_QR_SIDE = 0.13
BACK_WORD_SIZE = 0.052


def _star_mask(side: int, *, points: int = 5, inner: float = 0.5, round_px: int = 0):
    """Estrela de pontas arredondadas (máscara L, suavizada)."""
    import math

    from PIL import ImageFilter

    scale = 4
    big = side * scale
    mask = Image.new("L", (big, big), 0)
    radius = big / 2 * 0.98
    pts = []
    for index in range(points * 2):
        r = radius if index % 2 == 0 else radius * inner
        angle = -math.pi / 2 + index * math.pi / points
        pts.append((big / 2 + r * math.cos(angle), big / 2 + r * math.sin(angle) + big * 0.03))
    ImageDraw.Draw(mask).polygon(pts, fill=255)
    if round_px:
        # Arredonda as pontas sem afinar a estrela: fecha (cresce e encolhe) e suaviza.
        mask = mask.filter(ImageFilter.GaussianBlur(round_px * scale)).point(
            lambda value: 255 if value > 70 else 0
        )
    return mask.resize((side, side), Image.Resampling.LANCZOS)


def _star_r(side: int) -> Image.Image:
    """Estrela amarela com o R branco (o R da marca)."""
    layer = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    layer.paste(
        BRAND_STAR + (255,), (0, 0), _star_mask(side, inner=0.62, round_px=max(1, side // 12))
    )
    font = ImageFont.truetype(str(BRAND_FONT), max(8, int(side * 0.52)))
    draw = ImageDraw.Draw(layer)
    box = draw.textbbox((0, 0), "R", font=font)
    x = (side - (box[2] - box[0])) / 2 - box[0]
    y = (side - (box[3] - box[1])) / 2 - box[1] + side * 0.03
    draw.text((x, y), "R", font=font, fill=(255, 255, 255))
    return layer


def _spaced(draw, text, font, letter: float) -> float:
    return sum(draw.textlength(char, font=font) for char in text) + letter * (len(text) - 1)


def _draw_spaced(draw, text, font, x: float, y: float, letter: float, fill, stroke=0):
    for char in text:
        draw.text(
            (x, y), char, font=font, fill=fill, stroke_width=stroke, stroke_fill=(255, 255, 255)
        )
        x += draw.textlength(char, font=font) + letter


def _wordmark(width: int, tagline: str) -> Image.Image:
    """STORY ★R US com "livros personalizados" embaixo e estrelinhas em volta."""
    size = max(14, int(width * BACK_WORD_SIZE))
    font = ImageFont.truetype(str(BRAND_FONT), size)
    tag_font = ImageFont.truetype(str(BRAND_FONT), max(9, int(size * 0.3)))
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    star = int(size * 1.5)
    gap = int(size * 0.02)
    story = probe.textlength("STORY", font=font)
    us = probe.textlength("US", font=font)
    word_w = int(story + gap + star + gap + us)
    letter = size * 0.05
    tag_w = int(_spaced(probe, tagline, tag_font, letter))
    stroke = _outline(width)
    margin = int(size * 0.9)
    w = max(word_w, tag_w) + margin * 2
    h = int(star + size * 0.25 + tag_font.size * 1.4) + margin
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    x0 = (w - word_w) / 2
    top = margin // 2
    cap = probe.textbbox((0, 0), "S", font=font)
    text_y = top + (star - (cap[3] - cap[1])) / 2 - cap[1]
    draw.text(
        (x0, text_y),
        "STORY",
        font=font,
        fill=BRAND_INK,
        stroke_width=stroke,
        stroke_fill=(255, 255, 255),
    )
    layer.alpha_composite(_star_r(star), (int(x0 + story + gap), top))
    draw.text(
        (x0 + story + gap + star + gap, text_y),
        "US",
        font=font,
        fill=BRAND_INK,
        stroke_width=stroke,
        stroke_fill=(255, 255, 255),
    )
    tag_y = top + star + size * 0.12
    _draw_spaced(draw, tagline, tag_font, (w - tag_w) / 2, tag_y, letter, BRAND_INK, stroke)
    # Estrelinhas em volta, como no livro de referência.
    for fx, fy, fs in (
        (0.07, 0.22, 0.62),
        (0.93, 0.16, 0.5),
        (0.12, 0.8, 0.36),
        (0.88, 0.76, 0.42),
    ):
        side = max(6, int(size * fs))
        small = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        small.paste(
            BRAND_STAR + (235,), (0, 0), _star_mask(side, inner=0.5, round_px=max(1, side // 14))
        )
        layer.alpha_composite(small, (int(w * fx - side / 2), int(h * fy - side / 2)))
    return layer


def _qr_card(width: int, visit: str) -> Image.Image:
    """QR com a estrela do R no centro, num cartão branco com o site embaixo."""
    qr_side = max(40, int(width * BACK_QR_SIDE))
    pad = max(6, int(qr_side * 0.11))
    small = ImageFont.truetype(str(FONT), max(8, int(qr_side * 0.105)))
    site = ImageFont.truetype(str(BRAND_FONT), max(10, int(qr_side * 0.2)))
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    letter = small.size * 0.12
    small_w = _spaced(probe, visit, small, letter)
    site_w = probe.textlength("storyrus.ai", font=site)
    card_w = int(max(qr_side, small_w, site_w) + pad * 2)
    card_h = int(pad + qr_side + pad * 0.7 + small.size * 1.25 + site.size * 1.15 + pad * 0.6)
    card = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle(
        (0, 0, card_w - 1, card_h - 1), radius=int(pad * 1.4), fill=(255, 255, 255, 250)
    )
    qr = Image.open(QR_H).convert("RGBA").resize((qr_side, qr_side), Image.Resampling.NEAREST)
    qx = (card_w - qr_side) // 2
    card.alpha_composite(qr, (qx, pad))
    # Estrela com o R no centro do QR (QR com correção alta: aguenta o miolo coberto).
    star = int(qr_side * 0.27)
    plate = Image.new("RGBA", (star, star), (0, 0, 0, 0))
    plate.paste(
        (255, 255, 255, 255), (0, 0), _star_mask(star, inner=0.62, round_px=max(1, star // 12))
    )
    center = (qx + (qr_side - star) // 2, pad + (qr_side - star) // 2)
    grown = plate.resize((int(star * 1.18),) * 2, Image.Resampling.LANCZOS)
    card.alpha_composite(grown, (center[0] - int(star * 0.09), center[1] - int(star * 0.09)))
    card.alpha_composite(_star_r(star), center)
    y = pad + qr_side + pad * 0.7
    _draw_spaced(draw, visit, small, (card_w - small_w) / 2, y, letter, BRAND_INK)
    y += small.size * 1.25
    draw.text(((card_w - site_w) / 2, y), "storyrus.ai", font=site, fill=BRAND_INK)
    return card


def back_cover(data: bytes, language: str | None = None) -> bytes:
    """Marca da contracapa no padrão do "Meu pai, meu herói", no centro de baixo.

    De cima para baixo: STORY ★R US com estrelinhas e "livros personalizados",
    e o cartão branco com o QR (estrela do R no meio) e "visite nosso site /
    storyrus.ai", no idioma do livro, a ~1 cm do corte de baixo.
    """
    image = Image.open(io.BytesIO(data)).convert("RGBA")
    width, height = image.size
    tagline, visit = back_cover_text(language)
    card = _qr_card(width, visit)
    mark = _wordmark(width, tagline)
    card_top = height - int(height * BACK_BRAND_BOTTOM) - card.height
    mark_top = card_top - mark.height + int(mark.height * 0.12)
    # Halo claro e suave atrás da marca, para ler sobre fundo escuro.
    from PIL import ImageFilter

    halo = Image.new("L", (width, height), 0)
    word_box = (
        (width - mark.width) // 2 + mark.width // 8,
        mark_top + mark.height // 6,
        (width + mark.width) // 2 - mark.width // 8,
        mark_top + mark.height - mark.height // 6,
    )
    ImageDraw.Draw(halo).rounded_rectangle(word_box, radius=mark.height // 3, fill=165)
    halo = halo.filter(ImageFilter.GaussianBlur(max(4, mark.height // 4)))
    glow = Image.new("RGBA", (width, height), (255, 255, 255, 0))
    glow.putalpha(halo)
    image.alpha_composite(glow)
    image.alpha_composite(mark, ((width - mark.width) // 2, mark_top))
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
