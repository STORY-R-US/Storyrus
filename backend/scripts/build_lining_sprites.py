"""Desenha as figuras das guardas e do reverso (app/assets/linings/*.png).

Só para quem for criar ou trocar figuras; o servidor usa os PNGs prontos. Precisa de
`pip install cairocffi cairosvg` e do pacote npm `@iconify-json/fluent-emoji-flat`
(Fluent Emoji, Microsoft, licença MIT):

    python scripts/build_lining_sprites.py <pasta do pacote>/icons.json

As figuras do Abuelo e do Natal são as dos livros-prova do Chile (24/12/2026). Cada PNG
tem o centro da figura no centro da tela, em 300 dpi.
"""

from __future__ import annotations

import io
import json
import math
import sys
from pathlib import Path

import cairocffi as C
import cairosvg
from PIL import Image

OUT = Path(__file__).resolve().parents[1] / "app/assets/linings"
K = 300 / 25.4
ICON_MM = 24.0  # figura do pacote: 32 unidades, com respiro em volta


def hx(h):
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))


def fill(c, h):
    c.set_source_rgb(*hx(h))
    c.fill()


def stroke(c, h, w, cap=C.LINE_CAP_ROUND):
    c.set_source_rgb(*hx(h))
    c.set_line_width(w)
    c.set_line_cap(cap)
    c.set_line_join(C.LINE_JOIN_ROUND)
    c.stroke()


def poly(c, p):
    c.new_path()
    c.move_to(*p[0])
    for q in p[1:]:
        c.line_to(*q)
    c.close_path()


def rpoly(c, p, h, r=0.5):
    poly(c, p)
    c.set_source_rgb(*hx(h))
    c.set_line_join(C.LINE_JOIN_ROUND)
    c.set_line_width(r)
    c.stroke_preserve()
    c.fill()


def circ(c, x, y, r):
    c.new_path()
    c.arc(x, y, r, 0, 2 * math.pi)


def lg(c, x0, y0, x1, y1, *st):
    g = C.LinearGradient(x0, y0, x1, y1)
    for o, h in st:
        g.add_color_stop_rgb(o, *hx(h))
    c.set_source(g)


def rg(c, x0, y0, r0, x1, y1, r1, *st):
    g = C.RadialGradient(x0, y0, r0, x1, y1, r1)
    for o, h in st:
        g.add_color_stop_rgb(o, *hx(h))
    c.set_source(g)


# ---------- comuns ----------
def starpts(R, r, n=5):
    return [
        (
            (R if i % 2 == 0 else r) * math.sin(i * math.pi / n),
            -(R if i % 2 == 0 else r) * math.cos(i * math.pi / n),
        )
        for i in range(2 * n)
    ]


def star(c, R, a="#F6C445", b="#E7A52B", facet=True):
    p = starpts(R, R * 0.5)
    rpoly(c, p, a, R * 0.28)
    if facet:
        for i in range(0, 10, 2):
            poly(c, [(0, 0), p[i], p[(i + 1) % 10]])
            fill(c, b)


def heart(c, s, h):
    c.new_path()
    c.move_to(0, 0.9 * s)
    c.curve_to(-1.5 * s, -0.1 * s, -0.95 * s, -1.1 * s, 0, -0.35 * s)
    c.curve_to(0.95 * s, -1.1 * s, 1.5 * s, -0.1 * s, 0, 0.9 * s)
    fill(c, h)


# ---------- Abuelo ----------
WHITE = ("#FFFFFF", "#E9F1F8", "#CFDFEC", "#9DB9D0")
YELLOW = ("#FFD95A", "#F8C93A", "#E9AF25", "#CC9420")
BLUE = ("#4D9BDB", "#3A86C8", "#2A6FAE", "#1F5A92")


def paperboat(cols):
    light, mid, dark, edge = cols

    def draw(c):
        c.translate(0, -0.5)
        poly(c, [(0, -11), (-6.745, -0.883), (0, 2.4)])
        fill(c, light)
        poly(c, [(0, -11), (6.745, -0.883), (0, 2.4)])
        fill(c, dark)
        poly(c, [(-14, -4.2), (-8.6, 8), (0, 8), (0, 2.2)])
        fill(c, mid)
        poly(c, [(14, -4.2), (8.6, 8), (0, 8), (0, 2.2)])
        fill(c, light)
        c.move_to(-14, -4.2)
        c.line_to(0, 2.2)
        c.line_to(14, -4.2)
        stroke(c, edge, 0.22)
        c.move_to(-6.745, -0.883)
        c.line_to(0, -11)
        c.line_to(6.745, -0.883)
        stroke(c, edge, 0.22)
        c.move_to(-14, -4.2)
        c.line_to(-8.6, 8)
        c.line_to(8.6, 8)
        c.line_to(14, -4.2)
        stroke(c, edge, 0.22)
        for dx, w, yy in ((-4, 7, 10.4), (6, 5, 12.1)):
            c.new_path()
            c.move_to(dx - w, yy)
            for k in range(4):
                x = dx - w + k * w / 2
                c.curve_to(x + w / 8, yy - 0.9, x + w * 3 / 8, yy - 0.9, x + w / 2, yy)
            stroke(c, "#FFFFFF", 0.55)

    return draw


def sailboat(c):
    c.move_to(0, -14)
    c.line_to(0, 6)
    stroke(c, "#A8713C", 0.9)
    for p in ([(-0.9, -12.5), (-0.9, 3.6), (-9.5, 3.6)], [(0.9, -10), (0.9, 3.6), (7.6, 3.6)]):
        c.save()
        poly(c, p)
        c.clip()
        c.set_source_rgb(*hx("#FFFBF2"))
        c.paint()
        for k in range(-13, 6, 4):
            c.rectangle(-14, k, 28, 1.9)
            fill(c, "#2F6CA8")
        c.restore()
        poly(c, p)
        stroke(c, "#1F4E80", 0.25)
    c.new_path()
    c.move_to(-11, 5.4)
    c.line_to(11.5, 5.4)
    c.curve_to(10, 9.6, 8, 11, 6, 11)
    c.line_to(-6, 11)
    c.curve_to(-8.5, 10.6, -10.2, 8.6, -11, 5.4)
    c.close_path()
    fill(c, "#2F6CA8")
    c.rectangle(-11.2, 4.9, 22.9, 1.2)
    fill(c, "#FFFBF2")
    c.rectangle(-9.8, 8, 19.4, 0.9)
    fill(c, "#FFFBF2")
    poly(c, [(0, -14.6), (4, -13.4), (0, -12.2)])
    fill(c, "#E0483E")


def lighthouse(c):
    def w(y):
        return 3.3 + (y + 6) * 0.15

    tower = [(-w(-6), -6), (w(-6), -6), (w(12), 12), (-w(12), 12)]
    poly(c, tower)
    fill(c, "#FFFDF8")
    for a, b in ((-6, -2.2), (1.6, 5.4), (9.2, 12)):
        poly(c, [(-w(a), a), (w(a), a), (w(b), b), (-w(b), b)])
        fill(c, "#DD463D")
    c.save()
    poly(c, tower)
    c.clip()
    poly(c, [(1.4, -6), (9, -6), (9, 12), (2.4, 12)])
    c.set_source_rgba(0.1, 0.15, 0.35, 0.10)
    c.fill()
    c.restore()
    c.rectangle(-4.6, -7.2, 9.2, 1.3)
    fill(c, "#22365E")
    c.rectangle(-2.7, -11, 5.4, 3.9)
    fill(c, "#FFE07A")
    for x in (-2.7, 0, 2.7):
        c.move_to(x, -11)
        c.line_to(x, -7.2)
        stroke(c, "#22365E", 0.45)
    poly(c, [(-3.7, -11), (0, -14), (3.7, -11)])
    fill(c, "#22365E")
    circ(c, 0, -14.2, 0.6)
    fill(c, "#22365E")
    c.new_path()
    c.move_to(-1.3, 12)
    c.line_to(-1.3, 9.9)
    c.arc(0, 9.9, 1.3, math.pi, 0)
    c.line_to(1.3, 12)
    c.close_path()
    fill(c, "#22365E")
    c.new_path()
    c.save()
    c.scale(1, 0.28)
    c.arc(0, 12.4 / 0.28, 8.4, 0, 2 * math.pi)
    c.restore()
    fill(c, "#7FB069")


def anchor(c):
    n = "#2B4C7E"
    circ(c, 0, -8.3, 1.7)
    stroke(c, n, 1.1)
    c.move_to(0, -6.4)
    c.line_to(0, 8)
    stroke(c, n, 1.7)
    c.move_to(-4, -3.8)
    c.line_to(4, -3.8)
    stroke(c, n, 1.5)
    c.new_path()
    c.arc(0, 0.6, 7.6, math.radians(18), math.radians(162))
    stroke(c, n, 1.7)
    for s in (-1, 1):
        rpoly(c, [(s * 9.1, 0.4), (s * 5, 3.1), (s * 8.9, 5.1)], n, 0.3)


def plane(c):
    c.save()
    c.set_dash([1.5, 1.5])
    c.move_to(-15, 8.5)
    c.curve_to(-11, 11, -6, 9.5, -6.5, 6)
    c.curve_to(-7, 3, -11.5, 4.5, -9, 7.5)
    c.curve_to(-7.4, 9.2, -4.4, 7, -3.4, 4.6)
    stroke(c, "#FFFFFF", 0.6)
    c.restore()
    for p, h in (
        ([(13, -8), (-8, -3.4), (-2.4, -0.4)], "#FFFFFF"),
        ([(13, -8), (-2.4, -0.4), (-1.6, 5)], "#B5CCDF"),
        ([(13, -8), (0.6, 1.2), (6.4, 4.6)], "#EEF4F9"),
        ([(-1.6, 5), (0.6, 1.2), (2.4, 2.3)], "#98B5CC"),
    ):
        poly(c, p)
        fill(c, h)
    poly(c, [(13, -8), (-8, -3.4), (-2.4, -0.4), (-1.6, 5), (2.4, 2.3), (6.4, 4.6)])
    stroke(c, "#9DB9D0", 0.22)


# ---------- Natal ----------
def bauble(kind):
    shade, band = {
        "vermelha": (((0, "#F0685C"), (0.45, "#C9232C"), (1, "#8E1220")), "#F6D98B"),
        "dourada": (((0, "#FFEDB0"), (0.5, "#EDBE4E"), (1, "#C28A22")), "#B5232C"),
        "verde": (((0, "#79B27C"), (0.5, "#2F7A46"), (1, "#1B5230")), "#F6D98B"),
    }[kind]

    def draw(c):
        c.new_path()
        c.arc(0, -11.6, 1.5, 0, 2 * math.pi)
        stroke(c, "#C6922E", 0.6)
        circ(c, 0, 1.4, 9.6)
        rg(c, -3.4, -2.6, 0.5, 0, 1.4, 9.8, *shade)
        c.fill()
        c.save()
        circ(c, 0, 1.4, 9.6)
        c.clip()
        for y in (-1.9, 5.1):
            c.new_path()
            c.move_to(-11, y - 1.2)
            c.curve_to(-5, y + 1.1, 5, y + 1.1, 11, y - 1.2)
            stroke(c, band, 0.65)
        for k in range(-3, 4):
            c.save()
            c.translate(k * 3.5, 2.1 - abs(k) ** 2 * 0.12)
            star(c, 1.15, band, band, False)
            c.restore()
        c.restore()
        c.save()
        c.translate(-4.4, -3.6)
        c.rotate(-0.7)
        c.scale(1.9, 0.95)
        circ(c, 0, 0, 1)
        c.restore()
        c.set_source_rgba(1, 1, 1, 0.55)
        c.fill()
        c.rectangle(-2.1, -10.2, 4.2, 2.5)
        lg(c, -2.1, 0, 2.1, 0, (0, "#F8DF96"), (1, "#C6922E"))
        c.fill()

    return draw


def bow(c, s=1.0, a="#D3303A", b="#A51B27"):
    for k in (-1, 1):
        c.new_path()
        c.move_to(0, 0)
        c.curve_to(k * 2 * s, -4 * s, k * 7 * s, -4.4 * s, k * 7 * s, -0.6 * s)
        c.curve_to(k * 7 * s, 2.6 * s, k * 2.6 * s, 2.2 * s, 0, 0)
        fill(c, a)
        c.new_path()
        c.move_to(k * 1.2 * s, -0.3 * s)
        c.curve_to(k * 2.6 * s, -2.2 * s, k * 5 * s, -2.4 * s, k * 5.2 * s, -0.7 * s)
        c.curve_to(k * 5 * s, 0.9 * s, k * 2.6 * s, 0.8 * s, k * 1.2 * s, -0.3 * s)
        fill(c, b)
        poly(c, [(0, 0), (k * 4.6 * s, 5.6 * s), (k * 2.6 * s, 5.2 * s), (k * 1.9 * s, 6.6 * s)])
        fill(c, a)
    circ(c, 0, 0, 1.35 * s)
    fill(c, b)


def bell(c):
    circ(c, 0, 10.2, 1.9)
    fill(c, "#B57C1C")
    c.new_path()
    c.move_to(0, -9.5)
    c.curve_to(6.4, -9.5, 6, 0, 7.2, 4.6)
    c.curve_to(7.6, 6.6, 9.4, 7.2, 9.6, 9)
    c.line_to(-9.6, 9)
    c.curve_to(-9.4, 7.2, -7.6, 6.6, -7.2, 4.6)
    c.curve_to(-6, 0, -6.4, -9.5, 0, -9.5)
    c.close_path()
    lg(c, -9, 0, 9, 0, (0, "#D99F31"), (0.32, "#FFE9A6"), (0.6, "#EDBB48"), (1, "#BC8120"))
    c.fill()
    c.move_to(-7.5, 5.2)
    c.curve_to(-3, 6.4, 3, 6.4, 7.5, 5.2)
    stroke(c, "#B57C1C", 0.45)
    c.save()
    c.translate(0, -9.4)
    bow(c, 0.95)
    c.restore()


def leaf(c, size, a, b):
    n, wide = 4, size * 0.27

    def w(x):
        return wide * math.sin(math.pi * min(max(x / size, 0), 1)) ** 0.6

    c.new_path()
    c.move_to(0, 0)
    for s in (-1, 1):
        for i in range(n) if s < 0 else range(n - 1, -1, -1):
            ends = (size * i / n, size * (i + 1) / n)
            x0, x1 = ends if s < 0 else ends[::-1]
            t = w(x1) + (1.0 if 0 < x1 < size else 0)
            c.curve_to(
                x0 + (x1 - x0) * 0.35,
                s * w(x0) * 0.55,
                x0 + (x1 - x0) * 0.7,
                s * w((x0 + x1) / 2) * 0.62,
                x1,
                s * t,
            )
    c.close_path()
    lg(c, 0, -wide, 0, wide, (0, a), (1, b))
    c.fill()
    c.move_to(1, 0)
    c.line_to(size * 0.92, 0)
    stroke(c, "#A9CFA0", 0.35)


def holly(c):
    for a, size in ((-160, 13.5), (-20, 13.5), (-90, 11.5)):
        c.save()
        c.translate(0, 2)
        c.rotate(math.radians(a))
        leaf(c, size, "#3F8F52", "#1F5E36")
        c.restore()
    for x, y in ((-2.3, 3.1), (2.5, 3.3), (0, -0.4)):
        circ(c, x, y, 2.5)
        rg(c, x - 0.8, y - 0.8, 0.2, x, y, 2.6, (0, "#F58078"), (0.5, "#D12B35"), (1, "#99151F"))
        c.fill()


def gift(c):
    c.rectangle(-9.4, -3.4, 18.8, 14.4)
    lg(c, -9.4, 0, 9.4, 0, (0, "#F1DCB0"), (1, "#DDBE85"))
    c.fill()
    for x, y in ((-6, 1.5), (-6, 7.4), (6, 1.5), (6, 7.4)):
        c.save()
        c.translate(x, y)
        for k in (0, 1):
            poly(c, [(0, -2.3 + k * 1.3), (1.5, 0.3 + k * 1.2), (-1.5, 0.3 + k * 1.2)])
            fill(c, "#3B8550")
        c.restore()
    c.rectangle(-10.2, -6.4, 20.4, 4)
    lg(c, -10.2, 0, 10.2, 0, (0, "#F8E7C2"), (1, "#E5C890"))
    c.fill()
    c.rectangle(-10.2, -2.6, 20.4, 0.5)
    fill(c, "#C9A768")
    c.rectangle(-1.7, -6.4, 3.4, 17.4)
    fill(c, "#CC2933")
    c.save()
    c.translate(0, -6.6)
    bow(c, 1.0)
    c.restore()


def flake(h, s=1.0):
    def draw(c):
        for k in range(6):
            c.save()
            c.rotate(k * math.pi / 3)
            c.move_to(0, 0)
            c.line_to(0, -8 * s)
            for y, size in ((-3.2, 2.2), (-5.6, 1.9)):
                for d in (-1, 1):
                    c.move_to(0, y * s)
                    c.line_to(d * size * s * 0.86, (y - size * 0.62) * s)
            stroke(c, h, 0.85 * s)
            c.restore()

    return draw


# ---------- Páscoa ----------
def egg(a, b, dots):
    def draw(c):
        c.new_path()
        c.move_to(0, -11)
        c.curve_to(6.2, -11, 9, -1, 9, 3)
        c.curve_to(9, 8.4, 5, 11, 0, 11)
        c.curve_to(-5, 11, -9, 8.4, -9, 3)
        c.curve_to(-9, -1, -6.2, -11, 0, -11)
        c.close_path()
        c.save()
        c.clip()
        c.set_source_rgb(*hx(a))
        c.paint()
        for y in (-4.6, 5.0):
            c.new_path()
            c.move_to(-10, y)
            for k in range(8):
                x = -10 + k * 2.5
                c.line_to(x + 1.25, y + (1.7 if k % 2 else -1.7))
            c.line_to(10, y)
            stroke(c, b, 1.0)
        for k in range(-3, 4):
            circ(c, k * 2.9, 0.3, 0.95)
            fill(c, dots)
        c.restore()

    return draw


def star_of(R, a, b):
    return lambda c: star(c, R, a, b)


def heart_of(s, h):
    return lambda c: heart(c, s, h)


DRAWN = {
    "barco-branco": paperboat(WHITE),
    "barco-amarelo": paperboat(YELLOW),
    "barco-azul": paperboat(BLUE),
    "farol": lighthouse,
    "aviao-de-papel": plane,
    "veleiro": sailboat,
    "ancora": anchor,
    "bola-vermelha": bauble("vermelha"),
    "bola-dourada": bauble("dourada"),
    "bola-verde": bauble("verde"),
    "azevinho": holly,
    "estrela-grande": star_of(10.2, "#F7CB52", "#E3A12A"),
    "presente-natal": gift,
    "sino": bell,
    "floco-grande": flake("#C9737A", 1.15),
    "ovo-rosa": egg("#F4A6BE", "#FFFFFF", "#F6D155"),
    "ovo-azul": egg("#8CC3EA", "#FFFFFF", "#F4A6BE"),
    "ovo-amarelo": egg("#F9D56B", "#FFFFFF", "#7CC08A"),
}
SMALL = {
    "p-estrela-mar": star_of(3.6, "#F8CE5E", "#EBB23A"),
    "p-estrela-branca": star_of(2.9, "#FFFFFF", "#E3EEF7"),
    "p-estrela": star_of(3.4, "#F3C556", "#DFA02E"),
    "p-coracao-coral": heart_of(2.7, "#E8736A"),
    "p-coracao-azul": heart_of(2.4, "#3F82BE"),
    "p-coracao": heart_of(2.6, "#CC3A40"),
    "p-coracao-rosa": heart_of(2.6, "#EE8FB0"),
    "p-coracao-lilas": heart_of(2.5, "#A98BD6"),
    "p-coracao-verde": heart_of(2.5, "#6DB37C"),
    "p-floco-dourado": flake("#D9AE66", 0.46),
    "p-floco": flake("#C9737A", 0.46),
}


def surface(side_mm):
    side = round(side_mm * K)
    side += side % 2
    target = C.ImageSurface(C.FORMAT_ARGB32, side, side)
    context = C.Context(target)
    context.set_antialias(C.ANTIALIAS_BEST)
    context.translate(side / 2, side / 2)
    context.scale(K, K)
    return target, context


def save(image, name):
    # 128 cores com transparência: um terço do tamanho, sem diferença no papel.
    image.quantize(128, method=Image.Quantize.FASTOCTREE).save(OUT / f"{name}.png", optimize=True)


def main(icons_path):
    OUT.mkdir(parents=True, exist_ok=True)
    for names, side in ((DRAWN, 34.0), (SMALL, 10.0)):
        for name, draw in names.items():
            target, context = surface(side)
            draw(context)
            data = io.BytesIO()
            target.write_to_png(data)
            save(Image.open(data).convert("RGBA"), name)
    icons = json.loads(Path(icons_path).read_text())["icons"]
    themes = json.loads((OUT / "themes.json").read_text())["themes"]
    used = sorted({name for theme in themes.values() for name in theme["big"]} - set(DRAWN))
    side = round(ICON_MM * K)
    side += side % 2
    for name in used:
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
            f"{icons[name]['body']}</svg>"
        )
        data = cairosvg.svg2png(svg.encode(), output_width=side, output_height=side)
        save(Image.open(io.BytesIO(data)).convert("RGBA"), name)
    keep = {*DRAWN, *SMALL, *used}
    for old in OUT.glob("*.png"):
        if old.stem not in keep:
            old.unlink()


if __name__ == "__main__":
    main(sys.argv[1])
