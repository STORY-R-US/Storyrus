"""PDFs da gráfica em 300 dpi: capa com sangria de capa dura e miolo com 5 mm.

Mesmo formato dos livros de prova do Chile (06/12/2026):
- capa e contracapa: corte + sangria de capa (2 cm na capa dura, que dobra no
  papelão). A arte vem com 5 mm de sangria; o resto é a última faixa da
  borda esticada, sem espelhar nem desfocar (o título não se repete na dobra);
- miolo: corte + 5 mm, dedicatória na primeira página, sem espelhar;
- com a lombada informada (`PRINT_SPINE_MM`), a capa dura sai numa lâmina só:
  contracapa + lombada + capa.

As artes nascem com ~1316 px. Aqui são ampliadas para 300 dpi reais
(LANCZOS + nitidez leve); o detalhe fino continua o da arte de origem.
"""

from __future__ import annotations

import io
import os
import tempfile
from collections.abc import Iterable, Iterator

from PIL import Image, ImageFilter, ImageOps

from app.workers import book_render

DPI = 300
ART_BLEED_MM = 5.0
# JPEG dentro do PDF: o e-mail da gráfica tem limite de anexo (Resend, 40 MB
# depois do base64). 88 mantém a página limpa a 300 dpi com ~1 MB por página.
JPEG_QUALITY = 88


def px(mm: float) -> int:
    return round(mm / 25.4 * DPI)


def _pt(mm: float) -> float:
    return mm * 72 / 25.4


def _sharp(image: Image.Image) -> Image.Image:
    return image.filter(ImageFilter.UnsharpMask(radius=1.6, percent=55, threshold=2))


def _upscale(raw: bytes, side_px: int) -> Image.Image:
    with Image.open(io.BytesIO(raw)) as source:
        rgb = ImageOps.exif_transpose(source).convert("RGB")
    if rgb.size != (side_px, side_px):
        rgb = ImageOps.fit(rgb, (side_px, side_px), Image.Resampling.LANCZOS)
    return _sharp(rgb)


def _extend(art: Image.Image, margin: int) -> Image.Image:
    """Aumenta a arte `margin` px por lado esticando a última faixa da borda.

    06/12/2026 (Ana): a borda espelhada repetia o título de cabeça para baixo
    na dobra da capa dura ("MATTEO" invertido em cima). Agora só a faixa mais
    externa da arte (~0,6 mm) é esticada para fora, sem desfocar (pedido do
    André): continua a cor do fundo, sem repetir nome, rosto ou objeto.
    """
    if margin <= 0:
        return art
    width, height = art.size
    edge = max(2, margin // 24)
    full = Image.new("RGB", (width + margin * 2, height + margin * 2))
    full.paste(art, (margin, margin))
    stretch = Image.Resampling.BILINEAR
    sides = (
        ((0, 0, width, edge), (width, margin), (margin, 0)),
        ((0, height - edge, width, height), (width, margin), (margin, margin + height)),
        ((0, 0, edge, height), (margin, height), (0, margin)),
        ((width - edge, 0, width, height), (margin, height), (margin + width, margin)),
        ((0, 0, edge, edge), (margin, margin), (0, 0)),
        ((width - edge, 0, width, edge), (margin, margin), (margin + width, 0)),
        ((0, height - edge, edge, height), (margin, margin), (0, margin + height)),
        (
            (width - edge, height - edge, width, height),
            (margin, margin),
            (margin + width, margin + height),
        ),
    )
    for box, size, where in sides:
        full.paste(art.crop(box).resize(size, stretch), where)
    return full


def cover_bleed_mm(cover_type: str | None) -> float:
    from app.config import settings

    if cover_type == "hard":
        return float(settings.print_hard_cover_bleed_mm or ART_BLEED_MM)
    return float(settings.print_bleed_mm or ART_BLEED_MM)


def cover_face(raw: bytes, *, trim_mm: float, bleed_mm: float) -> Image.Image:
    """Uma face da capa (capa ou contracapa) com a sangria pedida, em 300 dpi."""
    art_mm = trim_mm + ART_BLEED_MM * 2
    art = _upscale(raw, px(art_mm))
    target = px(trim_mm + bleed_mm * 2)
    extra = target - art.width
    if extra <= 0:
        return ImageOps.fit(art, (target, target), Image.Resampling.LANCZOS)
    full = _extend(art, (extra + 1) // 2)
    cut = (full.width - target) // 2
    return full.crop((cut, cut, cut + target, cut + target))


def _spread(
    back: bytes, front: bytes, *, trim_mm: float, bleed_mm: float, spine_mm: float
) -> Image.Image:
    """Contracapa + lombada + capa numa lâmina só (capa dura com lombada informada)."""
    back_face = cover_face(back, trim_mm=trim_mm, bleed_mm=bleed_mm)
    front_face = cover_face(front, trim_mm=trim_mm, bleed_mm=bleed_mm)
    bleed, trim, spine = px(bleed_mm), px(trim_mm), px(spine_mm)
    height = back_face.height
    sheet = Image.new("RGB", (bleed * 2 + trim * 2 + spine, height))
    # Lombada: continua a borda de dentro de cada face, desfocada.
    strip = Image.new("RGB", (max(1, spine), height))
    half = max(1, spine // 2)
    # Só a coluna da borda de cada face é esticada (sem espelhar o conteúdo).
    edge = max(2, px(1))
    left = back_face.crop((bleed + trim - edge, 0, bleed + trim, height))
    right = front_face.crop((bleed, 0, bleed + edge, height))
    strip.paste(left.resize((half, height), Image.Resampling.BILINEAR), (0, 0))
    if spine - half > 0:
        strip.paste(right.resize((spine - half, height), Image.Resampling.BILINEAR), (half, 0))
    strip = strip.filter(ImageFilter.GaussianBlur(radius=max(2, spine // 4)))
    sheet.paste(back_face.crop((0, 0, bleed + trim, height)), (0, 0))
    sheet.paste(strip, (bleed + trim, 0))
    sheet.paste(front_face.crop((bleed, 0, bleed * 2 + trim, height)), (bleed + trim + spine, 0))
    return sheet


def _pdf(frames: Iterable[Image.Image], *, title: str, size_mm: tuple[float, float]) -> bytes:
    from reportlab.pdfgen.canvas import Canvas

    width, height = (_pt(size_mm[0]), _pt(size_mm[1]))
    output = io.BytesIO()
    canvas = Canvas(output, pagesize=(width, height))
    if title:
        canvas.setTitle(f"STORY R US - {title}")
    canvas.setAuthor("STORY R US")
    canvas.setSubject(f"{DPI} dpi")
    # O JPEG vai por arquivo: assim o ReportLab copia os bytes do JPEG para o
    # PDF sem descomprimir a página (a 300 dpi, descomprimir 21 páginas passa
    # dos 512 MB do servidor).
    with tempfile.TemporaryDirectory(prefix="grafica-") as folder:
        for number, frame in enumerate(frames):
            path = os.path.join(folder, f"{number:03d}.jpg")
            frame.save(path, "JPEG", quality=JPEG_QUALITY, dpi=(DPI, DPI))
            frame.close()
            canvas.setPageSize((width, height))
            canvas.drawImage(path, 0, 0, width, height)
            canvas.showPage()
        canvas.save()
    return output.getvalue()


def covers_pdf(
    back: bytes,
    front: bytes,
    *,
    size_cm: int,
    cover_type: str | None,
    spine_mm: float | None = None,
    title: str = "",
) -> bytes:
    trim = size_cm * 10.0
    bleed = cover_bleed_mm(cover_type)
    if cover_type == "hard" and spine_mm and spine_mm > 0:
        sheet = _spread(back, front, trim_mm=trim, bleed_mm=bleed, spine_mm=spine_mm)
        return _pdf(
            [sheet], title=title, size_mm=(trim * 2 + spine_mm + bleed * 2, trim + bleed * 2)
        )
    faces = (cover_face(raw, trim_mm=trim, bleed_mm=bleed) for raw in (back, front))
    side = trim + bleed * 2
    return _pdf(faces, title=title, size_mm=(side, side))


def interior_pdf(
    pages: list[bytes],
    *,
    dedication: str | None,
    size_cm: int,
    title: str = "",
    dedication_included: bool = False,
    language: str | None = None,
) -> bytes:
    side_mm = size_cm * 10.0 + ART_BLEED_MM * 2

    def frames() -> Iterator[Image.Image]:
        if not dedication_included:
            yield _upscale(book_render.dedication_page(dedication or "", language), px(side_mm))
        for raw in pages:
            yield _upscale(raw, px(side_mm))

    return _pdf(frames(), title=title, size_mm=(side_mm, side_mm))


def file_names(code: str, *, cover_type: str | None, spine_mm: float | None) -> tuple[str, str]:
    bleed = cover_bleed_mm(cover_type)
    bleed_label = f"{bleed / 10:g}cm" if bleed >= 10 else f"{bleed:g}mm"
    if cover_type == "hard" and spine_mm and spine_mm > 0:
        cover = f"{code}_01_Capa_Lombada_{spine_mm:g}mm_Contracapa_Sangria_{bleed_label}_300dpi.pdf"
    else:
        cover = f"{code}_01_Capa_e_Contracapa_Separadas_Sangria_{bleed_label}_300dpi.pdf"
    return cover, f"{code}_02_Miolo_Dedicatoria_Sangria_5mm_300dpi.pdf"


def shop_pdfs(
    front: bytes,
    back: bytes,
    pages: list[bytes],
    *,
    dedication: str | None,
    dedication_included: bool = False,
    size_cm: int,
    cover_type: str | None,
    spine_mm: float | None = None,
    title: str = "",
    language: str | None = None,
) -> tuple[bytes, bytes]:
    covers = covers_pdf(
        back, front, size_cm=size_cm, cover_type=cover_type, spine_mm=spine_mm, title=title
    )
    interior = interior_pdf(
        pages,
        dedication=dedication,
        dedication_included=dedication_included,
        size_cm=size_cm,
        title=title,
        language=language,
    )
    return covers, interior
