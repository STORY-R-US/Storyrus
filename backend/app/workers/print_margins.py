"""Texto longe do corte, com a sangria sempre sendo a própria cena.

28/12/2026 (André): os livros-prova do Chile (Natal e Abuelo) são o formato final. Neles o
texto do miolo e o título da capa ficam a 12,5 mm do corte (20 e 21/12: "o escrito não ficou
muito perto do corte?") e a sangria é a continuação da imagem, nunca um espelho nem a borda
esticada ("deve ser uma continuação da imagem").

A arte não diminui. Quando o texto nasce perto demais do corte, a página é redistribuída por
faixas: o fundo entre o texto e a borda estica aos poucos (menos junto do texto, mais perto
da sangria), o texto fica do tamanho que é e o resto da cena cede no máximo 6%. A borda do
arquivo continua sendo a borda da arte.
"""

from __future__ import annotations

from PIL import Image

SAFE_MM = 12.5
MAX_SQUEEZE = 1.06
# Esticada junto do texto. Mais que MAX_STRETCH de média, o fundo começa a deformar.
NEAR_STRETCH = 1.15
MAX_STRETCH = 3.4
# Título largo demais para as duas margens: encolhe um pouco, sem deformar a letra.
MIN_TEXT_SCALE = 0.92
# Título de outra cor, que a busca não acha: onde ele costuma começar (mm do corte).
TITLE_TOP_MM = 4.0
_ABOVE, _BELOW = 1.0, 1.5  # folga (mm) que acompanha o texto: acentos e contorno claro
_SCAN = 8  # px por mm na busca do texto


def text_box_mm(
    art: Image.Image, side_mm: float, *, title: bool = False
) -> tuple[float, float, float, float] | None:
    """Caixa do texto (esquerda, topo, direita, base), em mm da imagem.

    Procura as letras azul-marinho, o padrão das histórias e dos títulos. Uma linha é um
    grupo de letras vizinhas na mesma altura; a primeira começa no terço de cima. Sem uma
    linha assim, devolve None.
    """
    import cv2
    import numpy as np

    unit = _SCAN
    side = round(side_mm * unit)
    small = art.convert("RGB").resize((side, side), Image.Resampling.BOX)
    top = np.asarray(small)[: side // 2].astype(np.int16)
    red, green, blue = top[..., 0], top[..., 1], top[..., 2]
    ink = (red < 75) & (green < 75) & (blue < 130) & (blue >= red + 12) & (abs(red - green) < 30)
    count, _, stats, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8))
    marks = [tuple(int(v) for v in stats[k]) for k in range(1, count)]
    tall, wide, least = (34, 40, 3) if title else (11, 12, 5)
    gap, leading = (14, 14) if title else (7, 9)
    letters = sorted(
        (x, y, w, h)
        for x, y, w, h, area in marks
        if 2 * unit <= h <= tall * unit
        and (0.6 if title else 1) * unit <= w <= wide * unit
        and area > 0.22 * w * h
    )
    group = list(range(len(letters)))

    def root(k: int) -> int:
        while group[k] != k:
            group[k] = group[group[k]]
            k = group[k]
        return k

    # Vizinhas: perto na horizontal e com boa parte da altura em comum (a linha pode
    # subir ou descer um pouco, como nos títulos em arco).
    for i, (x, y, w, h) in enumerate(letters):
        for j in range(i + 1, len(letters)):
            nx, ny, _, nh = letters[j]
            if nx - (x + w) > gap * unit:
                if nx - x > (gap + wide) * unit:
                    break
                continue
            shared = min(y + h, ny + nh) - max(y, ny)
            if shared > 0.45 * min(h, nh) and max(h, nh) < 2.6 * min(h, nh):
                group[root(j)] = root(i)
    rows: dict[int, list[tuple[int, int, int, int]]] = {}
    for k, box in enumerate(letters):
        rows.setdefault(root(k), []).append(box)
    found = sorted(
        (
            (
                min(b[0] for b in row),
                min(b[1] for b in row),
                max(b[0] + b[2] for b in row),
                max(b[1] + b[3] for b in row),
            )
            for row in rows.values()
            if len(row) >= least
        ),
        key=lambda box: box[1],
    )
    if not found or found[0][1] > side // 3:
        return None
    lines = [found[0]]
    for box in found[1:]:
        if box[1] - max(line[3] for line in lines) > leading * unit:
            break
        lines.append(box)
    left, first = min(b[0] for b in lines), min(b[1] for b in lines)
    right, last = max(b[2] for b in lines), max(b[3] for b in lines)
    # Letras soltas da mesma linha (uma palavra curta depois de um vão) também contam.
    for x, y, w, h in letters:
        if (
            first <= y
            and y + h <= last + unit
            and left - 12 * unit < x + w
            and x < right + 12 * unit
        ):
            left, right = min(left, x), max(right, x + w)
    # Acentos soltos, logo acima das letras, também não podem ser cortados.
    reach = (8 if title else 3) * unit
    accents = [
        y
        for x, y, w, h, area in marks
        if area > 6
        and left <= x <= right
        and w < (reach if title else 4 * unit)
        and h < reach
        and first - reach < y < first
    ]
    return left / unit, min([first, *accents]) / unit, right / unit, last / unit


def _place(trim: float, start: float, end: float, scale: float, *, both: bool):
    """Onde o texto fica no eixo (mm a partir do corte). `both`: respeita também o fim."""
    size = (end - start) * scale
    if not both:
        placed = max(start, SAFE_MM)
        return placed, placed + size
    if start >= SAFE_MM and trim - end >= SAFE_MM:
        return start, end
    placed = min(max((start + end - size) / 2, SAFE_MM), trim - SAFE_MM - size)
    if placed < SAFE_MM:  # largo demais: fica no centro
        placed = (trim - size) / 2
    return placed, placed + size


def _strip(reach, out: float, room: float, cut_out: float, cut_in: float):
    """Distância na arte para cada distância `reach` (mm) do texto, na faixa até a borda.

    `out`: faixa disponível na página; `room`: faixa que existe na arte. `cut_*`: do texto
    até o corte, na página e na arte.
    """
    import numpy as np

    if room >= out:
        # Sobra cena: aperta no máximo 6% para o que estava no corte continuar nele.
        squeeze = min(max(1.0, cut_in / max(cut_out, 0.1)), MAX_SQUEEZE, room / out)
        return reach * squeeze
    mean = room / out
    if mean >= 1 / NEAR_STRETCH:
        return reach * mean
    # Estica pouco junto do texto e mais perto da borda (dentro da sangria).
    near = 1 / NEAR_STRETCH
    far = 2 * mean - near
    floor = 0.35 * mean
    if far < floor:
        near, far = 2 * mean - floor, floor
    return np.minimum(near * reach + (far - near) * reach**2 / (2 * out), room)


def _axis(size: int, trim: float, bleed: float, spare: float, start, end, placed, stop, *, top):
    """Coordenada na arte (px) de cada pixel da página, num eixo, e a faixa sem cena (px)."""
    import numpy as np

    span = trim + bleed * 2
    spot = (np.arange(size) + 0.5) * span / size - bleed  # mm a partir do corte
    pad_a, pad_b = min(_ABOVE, max(0.2, start + spare - 0.6)), _BELOW
    a_in, b_in = start - pad_a, end + pad_b
    a_out, b_out = placed - pad_a, stop + pad_b
    source = np.interp(spot, [a_out, b_out], [a_in, b_in])
    before, after = spot < a_out, spot > b_out
    room, out = a_in + spare, a_out + bleed
    missing = 0.0
    if top and room * MAX_STRETCH < out:
        missing = out - room * MAX_STRETCH
        out -= missing
    source[before] = a_in - _strip(a_out - spot[before], out, room, a_out, a_in)
    room, out = trim + spare - b_in, trim + bleed - b_out
    source[after] = b_in + _strip(spot[after] - b_out, out, room, trim - b_out, trim - b_in)
    return source, round(missing * size / span)


def _fill_top(page, art, rows: int, left: int, right: int) -> None:
    """Completa o alto da página quando quase não havia cena acima do texto.

    Raro (texto escrito na borda). Dos lados do texto, a cena segue a partir da borda; no
    meio, só a cor do fundo, para nenhuma letra se repetir.
    """
    import cv2
    import numpy as np

    size = page.shape[1]
    scene = art[: rows + 1][::-1][-rows:].astype(np.float32)
    if scene.shape[0] < rows or scene.shape[1] != size:
        scene = cv2.resize(scene, (size, rows), interpolation=cv2.INTER_LINEAR)
    tone = page[rows : rows + max(4, size // 200)].astype(np.float32).mean(axis=0, keepdims=True)
    tone = cv2.blur(tone, (size // 12 | 1, 1), borderType=cv2.BORDER_REPLICATE)
    spot = np.arange(size)
    fade = size * 0.05
    middle = np.clip((np.minimum(spot - left, right - spot) + fade * 1.6) / fade, 0, 1)
    middle = middle[None, :, None].astype(np.float32)
    page[:rows] = np.clip(scene * (1 - middle) + tone * middle, 0, 255).astype(page.dtype)


def keep_text_inside(
    art: Image.Image,
    *,
    trim_mm: float,
    bleed_mm: float,
    spare_mm: float | None = None,
    title: bool = False,
) -> Image.Image:
    """Página ou capa com o texto a pelo menos SAFE_MM do corte.

    `spare_mm` é quanto a arte passa do corte de cada lado (na capa dura, a cena continuada
    pela IA passa mais que a sangria pedida). Texto já no lugar, ou página sem texto em cima:
    a arte sai igual, só recortada na sangria. `title`: é a capa, sempre com título em cima.
    """
    import cv2
    import numpy as np

    spare = bleed_mm if spare_mm is None else spare_mm
    side = trim_mm + spare * 2
    scale_px = art.width / side
    size = round((trim_mm + bleed_mm * 2) * scale_px)
    box = text_box_mm(art, side, title=title)

    def plain() -> Image.Image:
        cut = (art.width - size) // 2
        return art if cut <= 0 else art.crop((cut, cut, cut + size, cut + size))

    if box is not None:
        left, top, right, bottom = (value - spare for value in box)
    elif title:
        left, top, right, bottom = SAFE_MM, TITLE_TOP_MM, trim_mm - SAFE_MM, trim_mm * 0.27
    else:
        return plain()
    if min(left, top, trim_mm - right) >= SAFE_MM - 0.1:
        return plain()
    scale = min(1.0, max(MIN_TEXT_SCALE, (trim_mm - SAFE_MM * 2) / (right - left)))
    new_left, new_right = _place(trim_mm, left, right, scale, both=True)
    new_top, new_bottom = _place(trim_mm, top, bottom, scale, both=False)
    columns, _ = _axis(size, trim_mm, bleed_mm, spare, left, right, new_left, new_right, top=False)
    rows, missing = _axis(
        size, trim_mm, bleed_mm, spare, top, bottom, new_top, new_bottom, top=True
    )
    pixels = np.asarray(art.convert("RGB"))
    across = ((columns + spare) * scale_px - 0.5).astype(np.float32)
    down = ((rows + spare) * scale_px - 0.5).astype(np.float32)
    page = np.empty((size, size, 3), pixels.dtype)
    for start in range(0, size, 256):  # em faixas, para não pesar no servidor
        band = down[start : start + 256]
        page[start : start + 256] = cv2.remap(
            pixels,
            np.broadcast_to(across, (len(band), size)).copy(),
            np.repeat(band[:, None], size, axis=1),
            cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE,
        )
    if missing > 0:
        ends = ((value + bleed_mm) * scale_px for value in (new_left, new_right))
        cut = max(0, (art.width - size) // 2)
        _fill_top(page, pixels[:, cut : cut + size], missing, *(round(value) for value in ends))
    return Image.fromarray(page)
