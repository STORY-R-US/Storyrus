"""PDFs da gráfica em 300 dpi e contracapa no idioma do livro (06/12/2026)."""

from __future__ import annotations

import io

import pytest
from PIL import Image, ImageChops, ImageDraw
from pypdf import PdfReader

from app.workers import book_render, lining, print_margins, print_shop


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


def test_extension_canvas_keeps_the_art_in_the_middle_with_a_clear_border():
    art = Image.new("RGB", (1316, 1316), (240, 200, 60))
    raw = io.BytesIO()
    art.save(raw, "PNG")
    canvas, mask = print_shop.extension_canvas(raw.getvalue(), trim_mm=200)
    image = Image.open(io.BytesIO(canvas))
    assert image.mode == "RGBA" and image.size == (1024, 1024)
    inner = round(1024 * 210 / 250)
    offset = (1024 - inner) // 2
    assert image.getpixel((512, 512))[3] == 255
    assert image.getpixel((offset + 2, offset + 2))[3] == 255
    assert image.getpixel((offset - 3, 512))[3] == 0
    assert image.getpixel((5, 5))[3] == 0
    assert mask == canvas


def test_extension_moved_by_the_ai_is_put_back_in_place():
    """A IA às vezes devolve a cena ampliada e deslocada: ela volta para o lugar."""
    from pathlib import Path

    raw = (
        Path(__file__).resolve().parents[1]
        / "app/assets/composition_examples/catalog/family-cover.jpg"
    ).read_bytes()
    canvas, _ = print_shop.extension_canvas(raw, trim_mm=200)
    seed = Image.open(io.BytesIO(canvas)).convert("RGB")
    big = seed.resize((int(1024 * 1.12),) * 2, Image.Resampling.LANCZOS)
    x, y = (big.width - 1024) // 2 - 18, (big.height - 1024) // 2 + 12
    moved = io.BytesIO()
    big.crop((x, y, x + 1024, y + 1024)).save(moved, "PNG")
    before = print_shop.extension_mismatch(moved.getvalue(), raw, trim_mm=200)
    aligned = print_shop.align_extension(moved.getvalue(), canvas)
    after = print_shop.extension_mismatch(aligned, raw, trim_mm=200)
    assert before > print_shop.EXTENSION_MAX_DIFF
    assert after < 5
    # Imagem lisa (sem pontos para casar): volta como veio.
    flat = _art((90, 90, 90), side=1024)
    assert print_shop.align_extension(flat, canvas) == flat


def test_hard_cover_bleed_is_the_picture_extended_when_available():
    """07/12/2026 (Ana): a sangria é a imagem maior, não a borda esticada."""
    art = Image.new("RGB", (1316, 1316), (240, 200, 60))
    raw = io.BytesIO()
    art.save(raw, "PNG")
    extended = Image.new("RGB", (1024, 1024), (30, 140, 90))  # cena continuada (verde)
    ext = io.BytesIO()
    extended.save(ext, "PNG")
    face = print_shop.cover_face(raw.getvalue(), trim_mm=200, bleed_mm=20, extended=ext.getvalue())
    assert face.size == (print_shop.px(240), print_shop.px(240))
    corner = face.getpixel((10, 10))
    assert corner[1] > 100 and corner[0] < 100  # verde da expansão, não o amarelo esticado
    middle = face.getpixel((face.width // 2, face.height // 2))
    assert middle[0] > 200 and middle[2] < 120  # a arte original no centro
    trim_edge = print_shop.px(20) + 2
    assert face.getpixel((trim_edge, face.height // 2))[0] > 200  # dentro do corte, a arte
    # Sem expansão, continua a borda esticada (sem espelho).
    plain = print_shop.cover_face(raw.getvalue(), trim_mm=200, bleed_mm=20)
    assert plain.getpixel((10, 10))[0] > 200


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


def _story_page(
    top_mm: float | None, *, left_mm: float | None = None, right_mm: float | None = None
) -> Image.Image:
    """Página de 210 mm com duas linhas em azul-marinho, a primeira a `top_mm` da borda."""
    from PIL import ImageFont

    side = 1316
    page = Image.new("RGB", (side, side), (250, 226, 190))
    draw = ImageDraw.Draw(page)
    draw.rectangle((0, side * 0.45, side, side), fill=(150, 40, 45))
    draw.rectangle((0, side - 12, side, side), fill=(20, 160, 60))
    if top_mm is not None:
        font = ImageFont.truetype(str(book_render.BRAND_SITE_FONT), round(side * 0.045))
        x = side * 0.25 if left_mm is None else left_mm * side / 210
        y = top_mm * side / 210
        lines = ("Meme apaga la lámpara", "y Tata enchufa las luces.")
        if right_mm is not None:
            x = side * (1 - right_mm / 210) - max(font.getlength(line) for line in lines)
        for line in lines:
            box = draw.textbbox((0, 0), line, font=font)
            draw.text((x - box[0], y - box[1]), line, font=font, fill=(14, 20, 62))
            y += side * 0.06
    return page


def _text_margins(page: Image.Image) -> tuple[float, float, float]:
    left, top, right, _ = print_margins.text_box_mm(page, 210)
    return left - 5, top - 5, 205 - right


def _safe(page: Image.Image) -> Image.Image:
    return print_margins.keep_text_inside(page, trim_mm=200, bleed_mm=5)


@pytest.mark.parametrize("top_mm", [3.4, 5.2, 7.0, 9.0, 12.0, 16.0])
def test_interior_text_is_12mm_from_the_cut(top_mm):
    """Formato final (28/12/2026): 12,5 mm, até na página escrita fora do corte."""
    page = _story_page(top_mm)
    assert _text_margins(page)[1] == pytest.approx(top_mm - 5, abs=0.3)
    fixed = _safe(page)
    assert fixed.size == page.size
    assert min(_text_margins(fixed)) >= 12.2


@pytest.mark.parametrize(
    "place", [{"left_mm": 6.0}, {"left_mm": 9.5}, {"right_mm": 6.0}, {"right_mm": 9.5}]
)
def test_interior_text_never_touches_the_spine_or_the_side(place):
    """18/12/2026: no Abuelo, o texto das págs. 4 e 14 ficou a ~5 mm da lombada."""
    page = _story_page(20.0, **place)
    assert min(_text_margins(page)) < 8
    assert min(_text_margins(_safe(page))) >= 12.2


def test_interior_bleed_is_the_scene_itself_never_a_mirror():
    """21/12/2026 (André): a sangria é a continuação da imagem."""
    page = _story_page(9.0)
    ImageDraw.Draw(page).rectangle((0, 0, page.width, 6), fill=(30, 90, 200))
    fixed = _safe(page)
    # A borda do arquivo continua sendo a borda da arte, em cima e embaixo.
    assert fixed.getpixel((page.width // 2, 1))[2] > 150
    assert fixed.getpixel((page.width // 2, page.height - 2))[1] > 120
    # E a faixa azul de cima aparece uma vez só.
    column = [fixed.getpixel((page.width // 2, y)) for y in range(int(page.height * 0.07))]
    blue = [pixel[2] > 150 and pixel[0] < 100 for pixel in column]
    assert sum(a != b for a, b in zip(blue, blue[1:], strict=False)) == 1


def test_interior_text_never_shows_mirrored_in_the_bleed():
    fixed = _safe(_story_page(3.4))
    top = print_margins.text_box_mm(fixed, 210)[1]
    strip = fixed.crop((0, 0, fixed.width, int((top - 1) * fixed.height / 210)))
    assert min(pixel[0] for pixel in strip.getdata()) > 200


def test_interior_scene_gives_way_a_little():
    """O resto da cena cede no máximo 6%, e a letra não muda de tamanho."""
    page = _story_page(9.0)
    fixed = _safe(page)
    before, after = (print_margins.text_box_mm(image, 210) for image in (page, fixed))
    assert after[3] - after[1] == pytest.approx(before[3] - before[1], abs=0.4)
    assert after[2] - after[0] == pytest.approx(before[2] - before[0], abs=0.4)


@pytest.mark.parametrize("top_mm", [17.8, 25.0, None])
def test_interior_page_with_safe_text_or_no_text_is_not_changed(top_mm):
    page = _story_page(top_mm)
    assert _safe(page) is page


def test_interior_pdf_uses_the_safe_area_and_marks_the_cut():
    raw = io.BytesIO()
    _story_page(5.2).save(raw, "PNG")
    blob = print_shop.interior_pdf(
        [_art(), raw.getvalue()], dedication=None, size_cm=20, dedication_included=True
    )
    pages = PdfReader(io.BytesIO(blob)).pages
    assert min(_text_margins(pages[1].images[0].image.convert("RGB"))) >= 12.2
    for page in pages:
        assert [_mm(v) for v in page.trimbox] == [5.0, 5.0, 205.0, 205.0]


def test_dedication_page_is_never_moved():
    text = "Para los mejores abuelos del mundo.\n— Matteo"
    raw = book_render.dedication_page(text, "es")
    blob = print_shop.interior_pdf([raw], dedication=None, size_cm=20, dedication_included=True)
    printed = PdfReader(io.BytesIO(blob)).pages[0].images[0].image.convert("RGB")
    plain = Image.open(io.BytesIO(raw)).convert("RGB").resize(printed.size)
    assert max(ImageChops.difference(plain, printed).resize((60, 60)).getextrema())[1] < 25


def test_soft_cover_title_gets_room_without_mirroring():
    """18/12/2026: a capa flexível não tinha folga nenhuma para o título."""
    side = 1316
    cover = Image.new("RGB", (side, side), (120, 190, 240))
    mark = [round(v * side / 210) for v in (60, 9, 150, 30)]
    ImageDraw.Draw(cover).rectangle(mark, fill=(14, 20, 62))
    raw = io.BytesIO()
    cover.save(raw, "PNG")

    def title_top(safe_area):
        face = print_shop.cover_face(raw.getvalue(), trim_mm=200, bleed_mm=5, safe_area=safe_area)
        assert face.size == (print_shop.px(210), print_shop.px(210))
        dark = face.convert("L").point(lambda v: 255 if v < 80 else 0).getbbox()
        return dark[1] * 25.4 / print_shop.DPI - 5

    assert title_top(False) == pytest.approx(4, abs=0.3)
    assert title_top(True) >= 10


def test_dedication_watermark_is_the_approved_logo():
    """17/12/2026 (André): o logo novo também na dedicatória, bem claro e nas cores dele."""
    for code in ("pt", "es", "en"):
        frame = Image.open(io.BytesIO(book_render.dedication_frame(code))).convert("RGB")
        side = frame.width
        area = frame.crop((int(side * 0.27), int(side * 0.4), int(side * 0.73), int(side * 0.58)))
        pixels = list(area.getdata())
        assert min(min(p) for p in pixels) > 225  # marca-d'água: não briga com o texto
        assert any(r - b > 8 for r, _, b in pixels)  # dourado do livro
        assert any(b - r > 6 for r, _, b in pixels)  # azul de "US"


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


THEMES = lining._config()["themes"]


@pytest.mark.parametrize("theme", sorted(THEMES))
def test_every_lining_theme_is_light_and_complete(theme):
    """24/12/2026 (André): "esse estilo marca d'água, bem clarinho"."""
    for name in (*THEMES[theme]["big"], *THEMES[theme]["small"]):
        assert (lining.ASSETS / f"{name}.png").is_file()
    sheet = lining.sheet(theme, trim_mm=150, soft_cover=False)
    assert min(low for low, _ in sheet.getextrema()) >= 190  # clara: 25% da cor
    assert len(set(sheet.resize((60, 30)).getdata())) > 20  # tem estampa
    fold = sheet.crop((sheet.width // 2 - 20, 0, sheet.width // 2 + 20, sheet.height))
    assert max(high - low for low, high in fold.getextrema()) < 25  # nada cai na dobra


@pytest.mark.parametrize("soft,width_mm", [(False, 410), (True, 420)])
def test_lining_sheet_has_the_size_the_print_shop_asked(soft, width_mm):
    sheet = lining.sheet("natal", trim_mm=200, soft_cover=soft)
    assert sheet.size == (print_shop.px(width_mm), print_shop.px(210))


def _book(design=None, **fields):
    from types import SimpleNamespace

    profile = {"title": fields.pop("title", ""), "theme_description": fields.pop("about", "")}
    if design:
        profile["book_design"] = {"id": design}
    base = {"book_profile": profile, "child_name": "Matteo", "theme": None, "child_interest": None}
    return SimpleNamespace(**{**base, **fields})


def test_lining_follows_the_catalog_book():
    """Natal e Abuelo são os livros-modelo; os dois estilos levam a mesma estampa."""
    for style in ("realistic", "cartoon"):
        assert lining.theme_for(_book(f"catalog-{style}-9")) == "natal"
        assert lining.theme_for(_book(f"catalog-{style}-30")) == "nautico"
        assert lining.theme_for(_book(f"catalog-{style}-18")) == "dinossauros"


def test_every_catalog_book_has_a_lining_theme():
    """Modelo novo, ainda sem tema na lista, usa as palavras do título."""
    from app.services import book_design

    config = lining._config()
    assert set(config["catalog"].values()) | set(config["words"]) <= set(THEMES)
    assert lining.DEFAULT_THEME in THEMES
    models = book_design.definitions(book_design.CURRENT_CATALOG_VERSION)["models"]
    for model in models:
        assert lining.theme_for(_book(model, title="Um livro novo")) in THEMES
    assert lining.theme_for(_book("catalog-realistic-999", title="O Natal do Leo")) == "natal"


@pytest.mark.parametrize(
    "title,about,name,theme",
    [
        ("O foguete do Matteo", "", "Matteo", "espaco"),
        ("La Navidad de Sofía", "", "Sofía", "natal"),
        ("Leo and the Dinosaur Egg", "", "Leo", "dinossauros"),
        ("O dia especial de Lia", "um passeio na praia com a vovó", "Lia", "praia"),
        ("Marcela e Mariana", "", "Marcela", "historias"),  # "mar" não está no nome
        ("As aventuras de Luna", "", "Luna", "aventura"),  # o nome não decide o tema
        ("", "", "Lia", "historias"),
    ],
)
def test_lining_of_a_free_book_follows_its_words(title, about, name, theme):
    assert lining.theme_for(_book(title=title, about=about, child_name=name)) == theme


def test_lining_files_follow_the_cover_type():
    def files(cover_type, size_cm=20):
        return print_shop.lining_files(
            "SR-1", theme="natal", cover_type=cover_type, size_cm=size_cm
        )

    hard = files("hard")
    assert [name for name, _ in hard] == [
        "SR-1_03_Guarda_Inicio_Sangria_5mm_300dpi.pdf",
        "SR-1_04_Guarda_Final_Sangria_5mm_300dpi.pdf",
    ]
    assert hard[0][1] != hard[1][1]
    soft = files("soft")
    assert [name for name, _ in soft] == ["SR-1_05_Reverso_Capa_Flexivel_Sangria_5mm_300dpi.pdf"]
    for blob, width in ((hard[0][1], 410), (soft[0][1], 420), (files("hard", 15)[0][1], 310)):
        page = PdfReader(io.BytesIO(blob)).pages[0]
        assert _mm(page.mediabox.width) == pytest.approx(width, abs=0.1)
        assert len(blob) < 1_500_000  # não pesa no e-mail da gráfica
    guard = PdfReader(io.BytesIO(hard[0][1])).pages[0]
    assert [_mm(v) for v in guard.trimbox] == [5.0, 5.0, 405.0, 205.0]


@pytest.mark.parametrize("cover_type,wide", [("hard", [1, 22]), (None, [1, 22]), ("soft", [1])])
def test_complete_book_opens_and_closes_with_the_lining(cover_type, wide):
    """Livro completo na ordem dos livros-prova: capa, guarda, miolo, guarda, contracapa."""
    opening, closing = book_render.lining_spreads(
        _book("catalog-realistic-9"), cover_type=cover_type, size_cm=20
    )
    page = _art(side=200)
    blob = book_render.pdf(page, [page] * 20, page, size_cm=20, opening=opening, closing=closing)
    pages = PdfReader(io.BytesIO(blob)).pages
    assert len(pages) == 22 + len(wide)
    widths = [_mm(p.mediabox.width) for p in pages]
    assert [n for n, width in enumerate(widths) if width > 400] == wide
    assert {width for width in widths if width < 400} == {210.0}


def test_shop_email_note_explains_the_lining_files():
    from app.services.transactional_email import _shop_files_note

    cover = "X_01_Capa_e_Contracapa_Separadas_Sangria_2cm_300dpi.pdf"
    for cover_type, words in (
        ("hard", "guardas do início e do final"),
        ("soft", "reverso da capa"),
    ):
        names = [
            name
            for name, _ in print_shop.lining_files(
                "X", theme="nautico", cover_type=cover_type, size_cm=20
            )
        ]
        assert words in _shop_files_note(cover, names)
    assert "guardas" not in _shop_files_note(cover)


def _approved_book(monkeypatch, cover_type):
    """Livro aprovado de mentira, com capa, contracapa e 20 páginas."""
    from types import SimpleNamespace

    from app import storage

    def asset(key, **meta):
        return SimpleNamespace(storage_key=key, meta={"workflow": 1, "language": "es", **meta})

    rows = [asset("capa", role="01_CAPA"), asset("costas", role="04_CONTRACAPA")]
    rows += [asset(f"p{n}", role="com_texto", page=n) for n in range(1, 21)]
    monkeypatch.setattr(storage, "get_bytes", lambda key: key.encode())
    db = SimpleNamespace(scalars=lambda _query: SimpleNamespace(all=lambda: rows))
    project = SimpleNamespace(
        id="livro",
        language="es",
        dedication="Para Lia.",
        book_profile={"title": "Livro", "dedication_page": 1, "page_count": 20},
        book_size="M",
        cover_type=cover_type,
        story_text="",
    )
    return db, project, SimpleNamespace(code="SR-1", book_size="M", cover_type=cover_type)


@pytest.mark.parametrize("cover_type,count", [("hard", 4), ("soft", 3)])
def test_heavy_book_keeps_300_dpi_and_the_right_bleed(monkeypatch, cover_type, count):
    """17/12/2026: o livro pesado demais para o e-mail caía nos arquivos antigos (5 mm)."""
    from app.services import transactional_email

    tried = []

    def heavy(*_args, quality, **_kwargs):
        tried.append(quality)
        size = {88: 1.01, 82: 0.8, 75: 0.7}[quality]
        return b"c", b"m" * int(transactional_email.SHOP_ATTACHMENTS_MAX_BYTES * size)

    monkeypatch.setattr(print_shop, "shop_pdfs", heavy)
    files = transactional_email._shop_pdfs(*_approved_book(monkeypatch, cover_type))
    assert tried == [88, 82]
    assert len(files) == count
    assert all("300dpi" in name for name, _ in files)
    assert ("Sangria_2cm" in files[0][0]) == (cover_type == "hard")
    # Este livro de mentira não tem a cena continuada pela IA: a capa dura avisa.
    assert ("BORDA_ESTICADA" in files[0][0]) == (cover_type == "hard")


def test_lining_error_never_stops_the_book(monkeypatch):
    from types import SimpleNamespace

    from app.services import transactional_email

    def broken(*_args, **_kwargs):
        raise OSError("arte do logo indisponível")

    monkeypatch.setattr(print_shop, "lining_files", broken)
    project = SimpleNamespace(language="es", book_profile={"title": "Livro"}, story_text="")
    order = SimpleNamespace(code="SR-1")
    assert transactional_email._shop_lining(project, order, cover_type="hard", size_cm=20) == []


def test_shop_email_note_describes_the_files():
    from app.services.transactional_email import _shop_files_note

    sheet = _shop_files_note("X_01_Capa_Lombada_12mm_Contracapa_Sangria_2cm_300dpi.pdf")
    assert "lombada de 12 mm" in sheet and "2 cm" in sheet and "300 dpi" in sheet
    loose = _shop_files_note("X_01_Capa_e_Contracapa_Separadas_Sangria_2cm_300dpi.pdf")
    assert "páginas separadas" in loose and "2 cm" in loose
    assert "ATENÇÃO" not in loose
    name, _ = print_shop.file_names("X", cover_type="hard", spine_mm=None, stretched=True)
    assert name == "X_01_Capa_e_Contracapa_Separadas_Sangria_2cm_BORDA_ESTICADA_300dpi.pdf"
    assert "ATENÇÃO" in _shop_files_note(name) and "2 cm" in _shop_files_note(name)
    old = _shop_files_note("X_01_Capa_e_Contracapa_Separadas_Sangria_5mm.pdf")
    assert "300 dpi" not in old


@pytest.mark.parametrize(
    "language,words",
    [
        ("es", ("LIBROS PERSONALIZADOS", "VISÍTANOS EN")),
        ("en", ("PERSONALIZED BOOKS", "VISIT US AT")),
        ("pt-BR", ("LIVROS PERSONALIZADOS", "VISITE NOSSO SITE")),
        (None, ("LIVROS PERSONALIZADOS", "VISITE NOSSO SITE")),
    ],
)
def test_back_cover_text_follows_the_book_language(language, words):
    assert book_render.back_cover_text(language) == words


def test_back_cover_brand_uses_the_approved_logo_at_the_bottom():
    """16/12/2026 (André): o logo A nas cores dele, com o livro dourado no R, e o QR
    no cartão branco, no centro de baixo."""
    sky = _art((120, 170, 220), side=1024)
    back = Image.open(io.BytesIO(book_render.back_cover(sky, "es"))).convert("RGB")
    original = Image.open(io.BytesIO(sky)).convert("RGB")
    # Mudança visível (o brilho claro some aos poucos e não conta).
    diff = ImageChops.difference(original, back).convert("L").point(lambda v: 255 if v > 24 else 0)
    bbox = diff.getbbox()
    # Só a parte de baixo muda, no centro, a ~1,4 cm do corte.
    assert bbox[1] > 430 and bbox[3] < 1024 - 65
    assert bbox[0] > 150 and bbox[2] < 1024 - 150
    colors = set(back.crop(bbox).getdata())
    assert book_render.BRAND_INK in colors  # QR e textos do cartão
    assert (255, 255, 255) in colors  # cartão do QR e R do livro
    # Dourado do livro e azul-marinho das letras do logo A.
    assert any(r > 230 and 180 < g < 225 and b < 130 for r, g, b in colors)
    assert any(r < 45 and 40 < g < 65 and 90 < b < 125 for r, g, b in colors)


def test_back_cover_qr_still_reads_with_the_book_in_the_middle():
    import cv2
    import numpy as np

    card = book_render._qr_card(1316, "VISÍTANOS EN")
    flat = Image.new("RGB", (card.width + 80, card.height + 80), (255, 255, 255))
    flat.paste(card, (40, 40), card)
    image = cv2.cvtColor(np.array(flat), cv2.COLOR_RGB2BGR)
    assert cv2.QRCodeDetector().detectAndDecode(image)[0] == "https://storyrus.ai"


def test_back_cover_brand_is_the_same_in_every_book():
    """16/12/2026 (André): "a contracapa tem que ser igual a todas". O cartão do QR
    sai idêntico, no mesmo lugar, e o logo também, seja qual for a arte do livro."""
    backs = [
        Image.open(io.BytesIO(book_render.back_cover(_art(color, side=1024), "pt-BR")))
        for color in ((120, 170, 220), (120, 70, 35), (235, 235, 230))
    ]
    card = book_render._qr_card(1024, book_render.back_cover_text("pt-BR")[1])
    left = (1024 - card.width) // 2
    top = 1024 - round(1024 * book_render.BACK_BRAND_BOTTOM) - card.height
    inside = (left + 20, top + 20, left + card.width - 20, top + card.height - 20)
    # Letras do logo: os pixels cheios da marca têm a mesma cor em todas.
    mark, (ox, oy) = book_render._wordmark(1024, "pt-BR")
    unit = 1024 * book_render.BACK_WORD_WIDTH
    x = round(512 - unit * book_render._ref(248 - 129) - ox)
    y = round(top - unit * book_render._ref(177 - 102) - oy)
    solid = mark.getchannel("A").point(lambda value: 255 if value == 255 else 0)
    assert solid.getbbox() is not None
    empty = Image.new("RGB", mark.size)
    for other in backs[1:]:
        assert ImageChops.difference(backs[0].crop(inside), other.crop(inside)).getbbox() is None
        box = (x, y, x + mark.width, y + mark.height)
        logos = [Image.composite(back.crop(box), empty, solid) for back in (backs[0], other)]
        assert ImageChops.difference(*logos).getbbox() is None


def test_back_cover_language_changes_only_the_words():
    sky = _art((40, 120, 200), side=1024)
    es = Image.open(io.BytesIO(book_render.back_cover(sky, "es")))
    pt = Image.open(io.BytesIO(book_render.back_cover(sky, "pt-BR")))
    assert ImageChops.difference(es, pt).getbbox() is not None


def test_dedication_is_centered_bigger_and_signed():
    """08/12/2026 (Ana): texto maior, centrado na moldura e com assinatura."""
    text = "Para los mejores abuelos del mundo,\ncon un cariño inmenso.\n— Matteo"
    body, signature = book_render._dedication_signature(text)
    assert body == "Para los mejores abuelos del mundo,\ncon un cariño inmenso."
    assert signature == "Matteo"
    # Sem travessão, nada vira assinatura.
    assert book_render._dedication_signature("Para a Lila,\ncom amor da mamãe.")[1] == ""
    frame = Image.open(io.BytesIO(book_render.dedication_frame("es"))).convert("RGB")
    signed = Image.open(io.BytesIO(book_render.dedication_page(text, "es"))).convert("RGB")
    plain = Image.open(io.BytesIO(book_render.dedication_page(body, "es"))).convert("RGB")
    side = signed.width
    box = ImageChops.difference(frame, signed).getbbox()
    # O bloco (texto + assinatura) fica centrado no espaço livre da moldura.
    x0, y0, x1, y1 = (side * v for v in book_render.DEDICATION_TEXT_BOX)
    middle = (box[1] + box[3]) / 2
    assert abs(middle - (y0 + y1) / 2) < side * 0.02
    # André, 08/12: totalmente centralizada, na vertical e na horizontal da página.
    assert abs(middle - side / 2) < side * 0.02
    assert abs((box[0] + box[2]) / 2 - side / 2) < side * 0.01
    assert box[1] >= y0 and box[3] <= y1
    # A assinatura acrescenta uma linha embaixo do texto.
    assert box[3] > ImageChops.difference(frame, plain).getbbox()[3]


def _title_cover() -> bytes:
    from PIL import ImageFont

    side = 1316
    cover = Image.new("RGB", (side, side), (120, 190, 240))
    draw = ImageDraw.Draw(cover)
    font = ImageFont.truetype(str(book_render.COVER_FONT), round(side * 0.1))
    small = ImageFont.truetype(str(book_render.COVER_FONT), round(side * 0.05))
    draw.text((side / 2, side * 9 / 210), "MATTEO", font=font, fill=(14, 20, 62), anchor="mt")
    draw.text(
        (side / 2, side * 38 / 210), "mi puerto seguro", font=small, fill=(14, 20, 62), anchor="mt"
    )
    out = io.BytesIO()
    cover.save(out, "PNG")
    return out.getvalue()


@pytest.mark.parametrize("bleed", [5.0, 20.0])
def test_cover_title_is_12mm_from_the_cut(bleed):
    """Título da capa do Abuelo no formato final: 12,5 mm (antes 4,2 mm)."""
    raw = _title_cover()
    scene, _ = print_shop.extension_canvas(raw, trim_mm=200)
    extended = scene if bleed > 5 else None
    face = print_shop.cover_face(
        raw, trim_mm=200, bleed_mm=bleed, extended=extended, safe_area=True
    )
    assert face.width == print_shop.px(200 + bleed * 2)
    box = print_margins.text_box_mm(face, 200 + bleed * 2, title=True)
    assert box[1] - bleed == pytest.approx(12.5, abs=0.4)


def test_front_cover_keeps_the_title_inside_the_safe_area():
    """07/12/2026: o título do Natal ficava 3 mm fora do corte. Título de cor que a busca
    não acha também desce; a contracapa não muda."""
    trim, bleed = 200.0, 20.0
    art = Image.new("RGB", (1024, 1024), (120, 170, 220))
    ImageDraw.Draw(art).rectangle((0, 0, 1023, 20), fill=(200, 20, 20))  # "título" no topo
    raw = io.BytesIO()
    art.save(raw, "PNG")
    canvas, _ = print_shop.extension_canvas(raw.getvalue(), trim_mm=trim)
    plain = print_shop.cover_face(raw.getvalue(), trim_mm=trim, bleed_mm=bleed, extended=canvas)
    safe = print_shop.cover_face(
        raw.getvalue(), trim_mm=trim, bleed_mm=bleed, extended=canvas, safe_area=True
    )
    assert safe.size == plain.size

    def red_top(face):
        rows = [
            y
            for y in range(face.height)
            if face.getpixel((face.width // 2, y))[0] > 150
            and face.getpixel((face.width // 2, y))[2] < 100
        ]
        return min(rows)

    cut_top = print_shop.px(bleed)
    # Sem a área segura o "título" começa 5 mm antes do corte; com ela, dentro.
    assert red_top(plain) < cut_top
    assert red_top(safe) > cut_top + print_shop.px(2)
