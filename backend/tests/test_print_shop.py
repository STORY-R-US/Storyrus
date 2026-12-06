"""PDFs da gráfica em 300 dpi e contracapa no idioma do livro (06/12/2026)."""

from __future__ import annotations

import io

import pytest
from PIL import Image, ImageChops
from pypdf import PdfReader

from app.workers import book_render, print_shop


def _art(color=(40, 120, 200), side=1316) -> bytes:
    image = Image.new("RGB", (side, side), color)
    for x in range(side // 3):
        image.putpixel((x, x), (250, 30, 30))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def _mm(points: float) -> float:
    return round(float(points) * 25.4 / 72, 1)


def _image_size(page) -> tuple[int, int]:
    image = page.images[0].image
    return image.size


def test_hard_cover_has_2cm_bleed_and_300_dpi():
    blob = print_shop.covers_pdf(_art(), _art((200, 80, 40)), size_cm=20, cover_type="hard")
    pdf = PdfReader(io.BytesIO(blob))
    assert len(pdf.pages) == 2
    for page in pdf.pages:
        assert _mm(page.mediabox.width) == 240.0
        assert _mm(page.mediabox.height) == 240.0
        assert _image_size(page) == (print_shop.px(240), print_shop.px(240))


def test_soft_cover_keeps_5mm_bleed():
    blob = print_shop.covers_pdf(_art(), _art(), size_cm=20, cover_type="soft")
    page = PdfReader(io.BytesIO(blob)).pages[0]
    assert _mm(page.mediabox.width) == 210.0


def test_hard_cover_with_spine_is_one_sheet():
    blob = print_shop.covers_pdf(
        _art(), _art((200, 80, 40)), size_cm=20, cover_type="hard", spine_mm=12
    )
    pdf = PdfReader(io.BytesIO(blob))
    assert len(pdf.pages) == 1
    assert _mm(pdf.pages[0].mediabox.width) == 20 + 200 + 12 + 200 + 20
    assert _mm(pdf.pages[0].mediabox.height) == 240.0


def test_cover_face_keeps_the_art_and_extends_the_edges():
    art = Image.open(io.BytesIO(_art()))
    face = print_shop.cover_face(_art(), trim_mm=200, bleed_mm=20)
    assert face.size == (print_shop.px(240), print_shop.px(240))
    margin = (print_shop.px(240) - print_shop.px(210)) // 2
    middle = face.crop((margin, margin, margin + print_shop.px(210), margin + print_shop.px(210)))
    small = middle.resize(art.size)
    # A arte continua no centro; a borda de fora não fica branca.
    assert ImageChops.difference(small, art).getbbox() is not None
    assert face.getpixel((2, 2)) != (255, 255, 255)
    assert abs(face.getpixel((margin + 50, margin + 400))[2] - 200) < 25


def test_cover_bleed_never_mirrors_the_title():
    """06/12/2026 (Ana): o nome não pode aparecer de cabeça para baixo na dobra."""
    art = Image.new("RGB", (1316, 1316), (240, 200, 60))
    for x in range(400, 900):
        for y in range(60, 160):  # "título" perto do topo, fora da faixa da borda
            art.putpixel((x, y), (20, 30, 160))
    raw = io.BytesIO()
    art.save(raw, "PNG")
    face = print_shop.cover_face(raw.getvalue(), trim_mm=200, bleed_mm=20)
    margin = (print_shop.px(240) - print_shop.px(210)) // 2
    above = face.crop((0, 0, face.width, margin))
    assert min(pixel[0] for pixel in above.getdata()) > 150  # nada do azul do título
    assert face.getpixel((face.width // 2, 5))[0] > 200  # continua o fundo amarelo


def test_interior_is_300_dpi_with_dedication_first():
    blob = print_shop.interior_pdf(
        [_art(), _art((10, 200, 10))], dedication="Para Lia.", size_cm=20, language="es"
    )
    pdf = PdfReader(io.BytesIO(blob))
    assert len(pdf.pages) == 3
    assert _mm(pdf.pages[0].mediabox.width) == 210.0
    assert _image_size(pdf.pages[1]) == (print_shop.px(210), print_shop.px(210))


@pytest.mark.parametrize(
    "cover_type,spine,expected",
    [
        ("hard", None, "SR-1_01_Capa_e_Contracapa_Separadas_Sangria_2cm_300dpi.pdf"),
        ("hard", 12, "SR-1_01_Capa_Lombada_12mm_Contracapa_Sangria_2cm_300dpi.pdf"),
        ("soft", None, "SR-1_01_Capa_e_Contracapa_Separadas_Sangria_5mm_300dpi.pdf"),
    ],
)
def test_file_names_say_bleed_and_resolution(cover_type, spine, expected):
    cover, interior = print_shop.file_names("SR-1", cover_type=cover_type, spine_mm=spine)
    assert cover == expected
    assert interior == "SR-1_02_Miolo_Dedicatoria_Sangria_5mm_300dpi.pdf"


def test_shop_email_note_describes_the_files():
    from app.services.transactional_email import _shop_files_note

    sheet = _shop_files_note("X_01_Capa_Lombada_12mm_Contracapa_Sangria_2cm_300dpi.pdf")
    assert "lombada de 12 mm" in sheet and "2 cm" in sheet and "300 dpi" in sheet
    loose = _shop_files_note("X_01_Capa_e_Contracapa_Separadas_Sangria_2cm_300dpi.pdf")
    assert "páginas separadas" in loose and "2 cm" in loose
    old = _shop_files_note("X_01_Capa_e_Contracapa_Separadas_Sangria_5mm.pdf")
    assert "300 dpi" not in old


@pytest.mark.parametrize(
    "language,words",
    [
        ("es", ("LIBROS PERSONALIZADOS", "VISITA NUESTRO SITIO")),
        ("en", ("PERSONALIZED BOOKS", "VISIT OUR WEBSITE")),
        ("pt-BR", ("LIVROS PERSONALIZADOS", "VISITE NOSSO SITE")),
        (None, ("LIVROS PERSONALIZADOS", "VISITE NOSSO SITE")),
    ],
)
def test_back_cover_text_follows_the_book_language(language, words):
    assert book_render.back_cover_text(language) == words


def test_back_cover_brand_sits_low_with_a_thin_white_outline():
    """06/12/2026 (Ana): logo e QR code embaixo, fora dos personagens."""
    sky = _art((40, 120, 200), side=1024)
    back = Image.open(io.BytesIO(book_render.back_cover(sky, "es"))).convert("RGB")
    band = back.crop((0, 760, 1024, 1024))
    assert (255, 255, 255) in set(band.getdata())
    assert (23, 42, 58) in set(band.getdata())
    # O contorno é fino: o branco não vira uma faixa sobre a arte.
    whites = sum(1 for pixel in band.getdata() if pixel == (255, 255, 255))
    assert whites < 1024 * 264 * 0.12
    # A marca fica a ~1 cm do corte de baixo e o resto da arte fica intacto.
    original = Image.open(io.BytesIO(sky)).convert("RGB")
    top = (0, 0, 1024, 760)
    assert ImageChops.difference(original.crop(top), back.crop(top)).getbbox() is None
    floor = (0, 1024 - 70, 1024, 1024)
    assert ImageChops.difference(original.crop(floor), back.crop(floor)).getbbox() is None


def test_back_cover_language_changes_only_the_words():
    sky = _art((40, 120, 200), side=1024)
    es = Image.open(io.BytesIO(book_render.back_cover(sky, "es")))
    pt = Image.open(io.BytesIO(book_render.back_cover(sky, "pt-BR")))
    assert ImageChops.difference(es, pt).getbbox() is not None
