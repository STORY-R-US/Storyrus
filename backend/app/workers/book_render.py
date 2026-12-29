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
# 15/12/2026 (Ana, card "LOGO FINAL APROVADO OPCAO - A"): logo novo, com o livro
# aberto no lugar da estrela do R. 16/12/2026 (André): "o logo não é azul é só esse",
# ou seja, o logo A nas cores dele (versão de fundo claro), igual em todos os livros.
# 24/12/2026 (card da Ana): "livros personalizados" no azul do "US", só na contracapa.
# Uma arte por idioma (brand/contracapa-marca-*.png); a posição e o tamanho seguem
# os da referência, em larguras do logo (W).
BRAND_INK = (33, 37, 61)
BRAND_TAG_FONT = _ASSETS / "fonts/Poppins-Medium.ttf"
BRAND_SITE_FONT = _ASSETS / "editorial/2026-11-05.3/fonts/Nunito-Black.ttf"
BRAND_MARK = {code: _ASSETS / f"brand/contracapa-marca-{code}.png" for code in ("pt", "es", "en")}
# Na arte do logo: largura total e das letras, e o canto das letras (mesma unidade).
_MARK_VIEW, _MARK_WORD, _MARK_ORIGIN = 836.0, 824.14, (6.0, 76.0)
_MARK_SPARKS = 0.21  # faixa de cima da arte, só com as luzinhas
BRAND_BOOK_R = _ASSETS / "brand/contracapa-livro-r.png"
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


def _book_r(side: int) -> Image.Image:
    """O livro aberto do logo, com o R."""
    return Image.open(BRAND_BOOK_R).convert("RGBA").resize((side, side), Image.Resampling.LANCZOS)


def _wordmark(width: int, language: str | None) -> tuple[Image.Image, float]:
    """STORY [livro com R] US e "livros personalizados" no idioma do livro.

    Devolve a camada e onde ficam as letras nela (x, y do canto das letras).
    """
    from PIL import ImageFilter

    unit = width * BACK_WORD_WIDTH
    code = (language or "pt").split("-")[0].lower()
    mark = Image.open(BRAND_MARK.get(code, BRAND_MARK["pt"])).convert("RGBA")
    mark_w = round(unit * _MARK_VIEW / _MARK_WORD)
    mark = mark.resize((mark_w, round(mark.height * mark_w / mark.width)), Image.Resampling.LANCZOS)
    # Contorno branco arredondado em volta das letras e do livro, para ler sobre qualquer
    # arte (no xadrez do Natal a segunda linha sumia). As luzinhas ficam sem contorno.
    solid = mark.getchannel("A").point(lambda v: 255 if v > 200 else 0)
    solid.paste(0, (0, 0, mark.width, round(mark.height * _MARK_SPARKS)))
    rim = solid.filter(ImageFilter.GaussianBlur(max(1, unit * 0.0065)))
    layer = Image.new("RGBA", mark.size, (255, 255, 255, 0))
    layer.putalpha(rim.point(lambda v: min(255, v * 5) * 94 // 100))
    layer.alpha_composite(mark)
    return layer, tuple(value * unit / _MARK_WORD for value in _MARK_ORIGIN)


# Cartão do QR (24/12/2026, André: "o quadrado do QR code está desproporcional"): a mesma
# folga em volta do QR. Medidas na unidade da referência (px, ver `_ref`).
QR_SIDE, QR_PAD, QR_GAP = 98.0, 12.0, 8.5
QR_VISIT, QR_LINE_GAP, QR_SITE, QR_BOTTOM = 7.2, 5.0, 88.0, 9.5


def _qr_card(width: int, visit: str) -> Image.Image:
    """Cartão branco: QR com o livro do R, "visite nosso site" e o site."""
    unit = width * BACK_WORD_WIDTH
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    qr_side = round(unit * _ref(QR_SIDE))
    pad = round(unit * _ref(QR_PAD))
    card_w = qr_side + pad * 2
    # "VISITE NOSSO SITE" em Poppins e "storyrus.ai" em Nunito Black.
    small = ImageFont.truetype(str(BRAND_TAG_FONT), 100)
    cap = probe.textbbox((0, 0), "V", font=small)
    small = ImageFont.truetype(
        str(BRAND_TAG_FONT), max(6, round(100 * unit * _ref(QR_VISIT) / (cap[3] - cap[1])))
    )
    cap = probe.textbbox((0, 0), "V", font=small)
    letter = small.size * 0.1
    site = _fit_font(BRAND_SITE_FONT, "storyrus.ai", unit * _ref(QR_SITE), probe)
    box = probe.textbbox((0, 0), "storyrus.ai", font=site)
    visit_top = pad + qr_side + unit * _ref(QR_GAP)
    site_top = visit_top + (cap[3] - cap[1]) + unit * _ref(QR_LINE_GAP)
    card_h = round(site_top + (box[3] - box[1]) + unit * _ref(QR_BOTTOM))
    card = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle(
        (0, 0, card_w - 1, card_h - 1), radius=round(card_w * 0.1), fill=(255, 255, 255, 255)
    )
    qr = Image.open(QR_H).convert("RGBA").resize((qr_side, qr_side), Image.Resampling.NEAREST)
    card.alpha_composite(qr, (pad, pad))
    # Livro do R no meio do QR, sobre uma folga branca (QR com correção alta).
    book = round(qr_side * 0.32)
    middle = pad + qr_side // 2
    mark = _book_r(book)
    plate = mark.getchannel("A").resize((round(book * 1.16),) * 2, Image.Resampling.LANCZOS)
    plate = plate.point(lambda v: 255 if v > 20 else 0)
    card.paste((255, 255, 255, 255), (middle - plate.width // 2, middle - plate.height // 2), plate)
    card.alpha_composite(mark, (middle - book // 2, middle - book // 2))
    visit_w = _spaced(probe, visit, small, letter)
    _draw_spaced(draw, visit, small, (card_w - visit_w) / 2, visit_top - cap[1], letter, BRAND_INK)
    draw.text(
        ((card_w - (box[2] - box[0])) / 2 - box[0], site_top - box[1]),
        "storyrus.ai",
        font=site,
        fill=BRAND_INK,
    )
    return card


def back_cover(data: bytes, language: str | None = None) -> bytes:
    """Logo novo no centro de baixo da contracapa.

    De cima para baixo: STORY [livro com R] US, "livros personalizados" e o
    cartão branco com o QR e "visite nosso site / storyrus.ai", no idioma do
    livro, sobre o brilho claro da referência.
    """
    import numpy as np

    image = Image.open(io.BytesIO(data)).convert("RGBA")
    width, height = image.size
    unit = width * BACK_WORD_WIDTH
    _, visit = back_cover_text(language)
    card = _qr_card(width, visit)
    mark, (ox, oy) = _wordmark(width, language)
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
    opening: bytes | None = None,
    closing: bytes | None = None,
) -> bytes:
    """Livro completo, na ordem de leitura: capa, guarda, miolo, guarda e contracapa.

    `opening` e `closing` são as folhas de duas páginas abertas (`lining_spreads`): na capa
    dura, a guarda do início e a do final; na capa flexível, só o reverso, depois da capa.
    `pages` (16 ou 20) pode ser um gerador (com `page_count`): cada página é lida e
    gravada no PDF uma de cada vez, sem segurar o miolo inteiro na memória.
    """
    count = len(pages) if page_count is None else page_count  # type: ignore[arg-type]
    if count not in (16, 20):
        raise ValueError("O miolo precisa ter exatamente 16 ou 20 paginas")
    before = [cover] if opening is None else [cover, opening]
    after = [back] if closing is None else [closing, back]
    return _pages_pdf(itertools.chain(before, pages, after), size_cm=size_cm)


def lining_spreads(project, *, cover_type: str | None, size_cm: int) -> tuple[bytes, bytes | None]:
    """Folhas de abertura e de fechamento do livro completo, no tema da história.

    Mesmo desenho dos arquivos da gráfica, na definição do PDF do livro. Livro só digital
    segue a capa dura: guarda no início e no final.
    """
    from app.workers import lining

    soft = cover_type == "soft"
    theme = lining.theme_for(project)

    def spread(*, last: bool = False) -> bytes:
        with lining.sheet(theme, trim_mm=size_cm * 10.0, soft_cover=soft, last=last) as sheet:
            width = round(sheet.width * TARGET_PX / sheet.height)
            with sheet.resize((width, TARGET_PX), Image.Resampling.LANCZOS) as small:
                out = io.BytesIO()
                small.save(out, "PNG")
                return out.getvalue()

    return spread(), None if soft else spread(last=True)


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
    import os
    import tempfile

    from reportlab.pdfgen.canvas import Canvas

    # 20 cm de corte + 5 mm de sangria de cada lado = 210 mm.
    side = (size_cm * 10 + BLEED_MM * 2) * 72 / 25.4
    output = io.BytesIO()
    canvas = Canvas(output, pagesize=(side, side))
    if title:
        canvas.setTitle(f"STORY R US - {title}")
    canvas.setAuthor("STORY R US")
    # O JPEG vai por arquivo: o ReportLab copia os bytes para o PDF sem descomprimir a
    # página (com 24 páginas, descomprimir passava de 300 MB no servidor de 512).
    with tempfile.TemporaryDirectory(prefix="livro-") as folder:
        for number, data in enumerate(frames):
            path = os.path.join(folder, f"{number:03d}.jpg")
            with Image.open(io.BytesIO(data)) as original, original.convert("RGB") as rgb:
                # Guarda e reverso são folhas de duas páginas abertas; o resto é quadrado.
                spread = rgb.width > rgb.height * 1.5
                width = round(rgb.width * TARGET_PX / rgb.height) if spread else TARGET_PX
                size = (width, TARGET_PX)
                frame = rgb.resize(size, Image.Resampling.LANCZOS) if rgb.size != size else rgb
                with frame:
                    frame.save(path, "JPEG", quality=92)
            wide = side * width / TARGET_PX
            canvas.setPageSize((wide, side))
            canvas.drawImage(path, 0, 0, wide, side)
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
