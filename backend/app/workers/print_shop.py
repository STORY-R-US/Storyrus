"""PDFs da gráfica em 300 dpi: capa com sangria de capa dura e miolo com 5 mm.

Mesmo formato dos livros de prova do Chile (06/12/2026):
- capa e contracapa: corte + sangria de capa (2 cm na capa dura, que dobra no
  papelão). A arte vem com 5 mm de sangria. 07/12/2026 (Ana): o resto é a
  própria imagem continuada, como se ela fosse maior (expansão por IA feita na
  montagem do livro). Sem a expansão, estica a última faixa da borda;
- miolo: corte + 5 mm, dedicatória na primeira página, sem espelhar, com o texto
  a pelo menos 5 mm do corte;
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
# Livro com arte muito detalhada passa do limite do e-mail: comprime um pouco mais, sem
# perder os 300 dpi nem a sangria certa (17/12/2026).
JPEG_QUALITIES = (JPEG_QUALITY, 82, 75)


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


# Expansão da capa: a IA continua a cena em volta da arte até `EXTENSION_MM`
# além do corte (2 cm da capa dura + 5 mm de folga), como se a imagem fosse maior.
EXTENSION_MM = 25.0
EXTENSION_SIDE = 1024
EXTENSION_PROMPT = (
    "Extend this picture outward: fill ONLY the transparent border so the image looks as if it "
    "had been painted larger from the start. Continue the same scene, objects, walls, sky, "
    "furniture, light, perspective, colors and illustration style seamlessly past every edge. "
    "Do not change, move or redraw anything already painted. No new people, faces, letters, "
    "logos, frames, borders, blurred strips, mirrored copies or repeated edges."
)


def extension_canvas(raw: bytes, *, trim_mm: float) -> tuple[bytes, bytes]:
    """Arte no centro de uma tela maior com a borda transparente (imagem e máscara)."""
    art = Image.open(io.BytesIO(raw)).convert("RGB")
    span = trim_mm + EXTENSION_MM * 2
    inner = round(EXTENSION_SIDE * (trim_mm + ART_BLEED_MM * 2) / span)
    canvas = Image.new("RGBA", (EXTENSION_SIDE, EXTENSION_SIDE), (0, 0, 0, 0))
    offset = (EXTENSION_SIDE - inner) // 2
    canvas.paste(art.resize((inner, inner), Image.Resampling.LANCZOS), (offset, offset))
    out = io.BytesIO()
    canvas.save(out, "PNG")
    data = out.getvalue()
    return data, data


# Diferença média (0–255, imagens suavizadas) aceita entre a arte e o miolo da
# expansão, na faixa da emenda. Acima disso a IA moveu a cena: fica a borda esticada.
EXTENSION_MAX_DIFF = 22.0


def align_extension(extended: bytes, canvas: bytes) -> bytes:
    """Recoloca a expansão no enquadramento da tela enviada.

    A IA às vezes devolve a cena um pouco ampliada ou deslocada. Pelos pontos
    em comum entre a arte da tela e a resposta, a resposta é trazida de volta
    para o mesmo lugar (escala, giro e posição). Sem pontos suficientes, volta
    como veio.
    """
    import cv2
    import numpy as np

    result = np.array(Image.open(io.BytesIO(extended)).convert("RGB"))
    seed_rgba = Image.open(io.BytesIO(canvas)).convert("RGBA")
    seed = np.array(seed_rgba.convert("RGB"))
    alpha = np.array(seed_rgba.getchannel("A"))
    if result.shape[:2] != seed.shape[:2]:
        result = cv2.resize(result, (seed.shape[1], seed.shape[0]), interpolation=cv2.INTER_AREA)
    orb = cv2.ORB_create(nfeatures=4000)
    mask = (alpha > 0).astype("uint8") * 255
    kp_seed, des_seed = orb.detectAndCompute(cv2.cvtColor(seed, cv2.COLOR_RGB2GRAY), mask)
    kp_res, des_res = orb.detectAndCompute(cv2.cvtColor(result, cv2.COLOR_RGB2GRAY), None)
    if des_seed is None or des_res is None or len(kp_seed) < 30 or len(kp_res) < 30:
        return extended
    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(des_seed, des_res, k=2)
    good = [m for m, *rest in pairs if rest and m.distance < 0.75 * rest[0].distance]
    if len(good) < 25:
        return extended
    src = np.float32([kp_seed[m.queryIdx].pt for m in good])
    dst = np.float32([kp_res[m.trainIdx].pt for m in good])
    transform, inliers = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC)
    if transform is None or inliers is None or int(inliers.sum()) < 20:
        return extended
    scale = float(np.hypot(transform[0, 0], transform[1, 0]))
    if not 0.75 <= scale <= 1.35:
        return extended
    aligned = cv2.warpAffine(
        result,
        transform,
        (seed.shape[1], seed.shape[0]),
        flags=cv2.INTER_LANCZOS4 | cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_REPLICATE,
    )
    out = io.BytesIO()
    Image.fromarray(aligned).save(out, "PNG")
    return out.getvalue()


def extension_mismatch(extended: bytes, raw: bytes, *, trim_mm: float) -> float:
    """Quanto a expansão se afastou da arte na faixa onde as duas se encontram."""
    from PIL import ImageChops, ImageStat

    span = trim_mm + EXTENSION_MM * 2
    base = Image.open(io.BytesIO(extended)).convert("RGB").resize((512, 512))
    inner = round(512 * (trim_mm + ART_BLEED_MM * 2) / span)
    offset = (512 - inner) // 2
    middle = base.crop((offset, offset, offset + inner, offset + inner))
    art = Image.open(io.BytesIO(raw)).convert("RGB").resize((inner, inner))
    blur = ImageFilter.GaussianBlur(radius=3)
    diff = ImageChops.difference(middle.filter(blur), art.filter(blur)).convert("L")
    ring = Image.new("L", (inner, inner), 255)
    band = max(4, inner // 8)
    ring.paste(0, (band, band, inner - band, inner - band))
    return float(ImageStat.Stat(diff, mask=ring).mean[0])


# Área segura da capa (07/12/2026, livro do Natal): o título desenhado pela IA
# chegou a ficar 3 mm fora do corte. Com a cena continuada pela IA, a capa sai
# a 95% e 3 mm mais baixa: nada do que aparecia some, e o topo ganha ~8 mm.
COVER_SAFE_SCALE = 0.95
COVER_SAFE_DOWN_MM = 3.0


def cover_face(
    raw: bytes,
    *,
    trim_mm: float,
    bleed_mm: float,
    extended: bytes | None = None,
    safe_area: bool = False,
) -> Image.Image:
    """Uma face da capa (capa ou contracapa) com a sangria pedida, em 300 dpi.

    Com `extended` (a mesma cena continuada pela IA até EXTENSION_MM além do
    corte), a sangria é a própria imagem; a arte original fica por cima, com a
    emenda suavizada dentro dos 5 mm da sangria dela.
    """
    art_mm = trim_mm + ART_BLEED_MM * 2
    art = _upscale(raw, px(art_mm))
    target = px(trim_mm + bleed_mm * 2)
    extra = target - art.width
    if extra <= 0:
        return ImageOps.fit(art, (target, target), Image.Resampling.LANCZOS)
    if extended:
        span = px(trim_mm + EXTENSION_MM * 2)
        base = _upscale(extended, span)
        cut = (span - target) // 2
        face = base.crop((cut, cut, cut + target, cut + target))
        feather = max(2, px(2))
        alpha = Image.new("L", art.size, 0)
        alpha.paste(255, (feather, feather, art.width - feather, art.height - feather))
        alpha = alpha.filter(ImageFilter.GaussianBlur(radius=feather / 2))
        if not safe_area:
            face.paste(art, ((target - art.width) // 2, (target - art.height) // 2), alpha)
            return face
        import cv2
        import numpy as np

        # Capa: monta a cena inteira (IA + arte original por cima) e recorta uma
        # janela um pouco maior e mais alta, reduzida ao tamanho final.
        base.paste(art, ((span - art.width) // 2, (span - art.height) // 2), alpha)
        scene = np.array(base.convert("RGB"))
        pad = px(10)
        scene = cv2.copyMakeBorder(scene, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
        center = scene.shape[0] / 2
        half = target / 2 / COVER_SAFE_SCALE
        down = px(COVER_SAFE_DOWN_MM) / COVER_SAFE_SCALE
        window = Image.fromarray(scene).crop(
            (
                round(center - half),
                round(center - half - down),
                round(center + half),
                round(center + half - down),
            )
        )
        return window.resize((target, target), Image.Resampling.LANCZOS)
    full = _extend(art, (extra + 1) // 2)
    cut = (full.width - target) // 2
    return full.crop((cut, cut, cut + target, cut + target))


def _spread(
    back: bytes,
    front: bytes,
    *,
    trim_mm: float,
    bleed_mm: float,
    spine_mm: float,
    back_extended: bytes | None = None,
    front_extended: bytes | None = None,
) -> Image.Image:
    """Contracapa + lombada + capa numa lâmina só (capa dura com lombada informada)."""
    back_face = cover_face(back, trim_mm=trim_mm, bleed_mm=bleed_mm, extended=back_extended)
    front_face = cover_face(
        front, trim_mm=trim_mm, bleed_mm=bleed_mm, extended=front_extended, safe_area=True
    )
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


def _pdf(
    frames: Iterable[Image.Image],
    *,
    title: str,
    size_mm: tuple[float, float],
    quality: int = JPEG_QUALITY,
) -> bytes:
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
            frame.save(path, "JPEG", quality=quality, dpi=(DPI, DPI))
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
    back_extended: bytes | None = None,
    front_extended: bytes | None = None,
) -> bytes:
    trim = size_cm * 10.0
    bleed = cover_bleed_mm(cover_type)
    if cover_type == "hard" and spine_mm and spine_mm > 0:
        sheet = _spread(
            back,
            front,
            trim_mm=trim,
            bleed_mm=bleed,
            spine_mm=spine_mm,
            back_extended=back_extended,
            front_extended=front_extended,
        )
        return _pdf(
            [sheet], title=title, size_mm=(trim * 2 + spine_mm + bleed * 2, trim + bleed * 2)
        )
    faces = (
        cover_face(raw, trim_mm=trim, bleed_mm=bleed, extended=extended, safe_area=safe)
        for raw, extended, safe in ((back, back_extended, False), (front, front_extended, True))
    )
    side = trim + bleed * 2
    return _pdf(faces, title=title, size_mm=(side, side))


# Área segura do texto no miolo (17/12/2026, livros-prova do Chile): a IA escreveu a
# primeira linha perto demais da borda e, numa página do Natal, 1,6 mm fora do corte.
# A arte desce só o necessário para o texto ficar a TEXT_SAFE_MM do corte.
TEXT_SAFE_MM = 5.0
TEXT_MAX_DOWN_MM = 5.8  # a sangria (5 mm) mais uma sobra que o corte não mostra
_TEXT_SCAN = 8  # px por mm na busca do texto


def text_top_mm(art: Image.Image, side_mm: float) -> float | None:
    """Distância (mm) da borda de cima do arquivo até a primeira linha de texto.

    Procura as letras azul-marinho das histórias: pelo menos cinco, alinhadas e
    do tamanho de letra. Sem uma linha assim no terço de cima, devolve None.
    """
    import cv2
    import numpy as np

    unit = _TEXT_SCAN
    side = round(side_mm * unit)
    small = art.convert("RGB").resize((side, side), Image.Resampling.BOX)
    top = np.asarray(small)[: side // 3].astype(np.int16)
    red, green, blue = top[..., 0], top[..., 1], top[..., 2]
    ink = (red < 75) & (green < 75) & (blue < 130) & (blue >= red + 12) & (abs(red - green) < 30)
    count, _, stats, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8))
    marks = [tuple(int(v) for v in stats[k]) for k in range(1, count)]
    letters = [
        (x, y, w, h)
        for x, y, w, h, area in marks
        if 2 * unit <= h <= 9 * unit and unit <= w <= 12 * unit and area > 0.22 * w * h
    ]
    for base in sorted(y + h for _, y, _, h in letters):
        line = [box for box in letters if abs(box[1] + box[3] - base) < 1.6 * unit]
        if len(line) < 5:
            continue
        first = min(y for _, y, _, _ in line)
        left = min(x for x, _, _, _ in line)
        right = max(x + w for x, _, w, _ in line)
        # Acentos soltos, logo acima das letras, também não podem ser cortados.
        accents = [
            y
            for x, y, w, h, area in marks
            if area > 6
            and left <= x <= right
            and w < 4 * unit
            and h < 3 * unit
            and first - 3 * unit < y < first
        ]
        return min([first, *accents]) / unit
    return None


def keep_text_inside(art: Image.Image, side_mm: float) -> Image.Image:
    """Desce a página até o texto ficar dentro da área segura do corte.

    O que falta em cima é completado só com o fundo acima do texto, e fica na
    sangria: nenhuma letra aparece espelhada. Página com o texto no lugar certo
    (ou sem texto em cima) sai igual.
    """
    import numpy as np

    top = text_top_mm(art, side_mm)
    if top is None:
        return art
    missing = ART_BLEED_MM + TEXT_SAFE_MM - top
    if missing <= 0.1:
        return art
    scale = art.height / side_mm
    down = round(min(missing, TEXT_MAX_DOWN_MM) * scale)
    band = max(8, round((top - 1.0) * scale))
    pixels = np.asarray(art.convert("RGB"))
    # Vai e volta dentro da faixa de fundo, a partir da borda de cima.
    steps = [k % (2 * band) for k in range(down)]
    rows = [v if v < band else 2 * band - 1 - v for v in steps][::-1]
    return Image.fromarray(np.vstack([pixels[rows], pixels[: art.height - down]]))


def interior_pdf(
    pages: list[bytes],
    *,
    dedication: str | None,
    size_cm: int,
    title: str = "",
    dedication_included: bool = False,
    language: str | None = None,
    quality: int = JPEG_QUALITY,
) -> bytes:
    side_mm = size_cm * 10.0 + ART_BLEED_MM * 2

    def frames() -> Iterator[Image.Image]:
        if not dedication_included:
            yield _upscale(book_render.dedication_page(dedication or "", language), px(side_mm))
        for raw in pages:
            yield keep_text_inside(_upscale(raw, px(side_mm)), side_mm)

    return _pdf(frames(), title=title, size_mm=(side_mm, side_mm), quality=quality)


# Guardas da capa dura e reverso da capa flexível (17/12/2026, André): o logo como
# marca-d'água, igual em todos os livros; só a segunda linha muda com o idioma.
LINING_LOGO_WIDTH = 0.56  # da largura da página
LINING_LOGO_STRENGTH = 0.20  # mais forte que na dedicatória: aqui não há texto por cima
LINING_SPINE_ROOM_MM = 20.0  # sobra do reverso: lombada de até 10 mm mais a sangria dos lados
LINING_SPINE_MM = 3.0  # lombada estimada (20 páginas), só para centralizar o logo


def lining_sheet(language: str | None, *, trim_mm: float, soft_cover: bool) -> Image.Image:
    """Folha branca de duas páginas abertas com o logo bem claro no meio de cada página.

    Capa dura: uma guarda (dobra no centro), com sangria de 5 mm. Capa flexível: o lado
    de dentro da capa, com sobra para a lombada. O centro fica sem tinta, para a dobra
    e para a cola.
    """
    wide = trim_mm * 2 + (LINING_SPINE_ROOM_MM if soft_cover else ART_BLEED_MM * 2)
    sheet = Image.new("RGB", (px(wide), px(trim_mm + ART_BLEED_MM * 2)), (255, 255, 255))
    code = (language or "pt").split("-")[0].lower()
    marks = book_render.BRAND_MARK
    mark = Image.open(marks.get(code, marks["pt"])).convert("RGBA")
    width = px(trim_mm * LINING_LOGO_WIDTH)
    size = (width, round(mark.height * width / mark.width))
    mark = mark.resize(size, Image.Resampling.LANCZOS)
    mark.putalpha(mark.getchannel("A").point(lambda v: round(v * LINING_LOGO_STRENGTH)))
    middle = trim_mm / 2 + (LINING_SPINE_MM / 2 if soft_cover else 0)
    top = (sheet.height - mark.height) // 2
    for side in (-1, 1):
        center = sheet.width / 2 + side * px(middle)
        sheet.paste(mark, (round(center - mark.width / 2), top), mark)
    return sheet


def lining_files(
    code: str, *, language: str | None, cover_type: str | None, size_cm: int, title: str = ""
) -> list[tuple[str, bytes]]:
    """Arquivos que a gráfica pede além da capa e do miolo."""
    trim = size_cm * 10.0
    soft = cover_type != "hard"
    sheet = lining_sheet(language, trim_mm=trim, soft_cover=soft)
    size = (sheet.width * 25.4 / DPI, sheet.height * 25.4 / DPI)
    blob = _pdf([sheet], title=title, size_mm=size)
    if soft:
        return [(f"{code}_03_Reverso_Capa_Flexivel_Sangria_5mm_300dpi.pdf", blob)]
    return [
        (f"{code}_03_Guarda_Inicio_Sangria_5mm_300dpi.pdf", blob),
        (f"{code}_04_Guarda_Final_Sangria_5mm_300dpi.pdf", blob),
    ]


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
    back_extended: bytes | None = None,
    front_extended: bytes | None = None,
    quality: int = JPEG_QUALITY,
) -> tuple[bytes, bytes]:
    covers = covers_pdf(
        back,
        front,
        size_cm=size_cm,
        cover_type=cover_type,
        spine_mm=spine_mm,
        title=title,
        back_extended=back_extended,
        front_extended=front_extended,
    )
    interior = interior_pdf(
        pages,
        dedication=dedication,
        dedication_included=dedication_included,
        size_cm=size_cm,
        title=title,
        language=language,
        quality=quality,
    )
    return covers, interior
