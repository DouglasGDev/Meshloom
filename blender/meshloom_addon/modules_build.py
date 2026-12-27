"""Peças modulares de construção, rua e castelo. Medidas reais; a, em cada função, traz W, D, H, style, n, main e side."""

import math

from .buildkit import shift, turn

GLASS, METAL, DARK = "vidro", "metal", "metal_escuro"


# ------------------------------------------------------------------ vãos


def window(b, x0, x1, z0, z1, depth, a, style="correr"):
    """Janela dentro do vão, no plano y=0."""
    f, w, h = 0.05, x1 - x0, z1 - z0
    d = min(depth, 0.12) / 2
    frame = a.side
    if style == "arco":
        return arch_window(b, x0, x1, z0, z1, d, frame)
    b.box(x0, x1, -d, d, z0, z0 + f, frame, 0.004)
    b.box(x0, x1, -d, d, z1 - f, z1, frame, 0.004)
    b.box(x0, x0 + f, -d, d, z0 + f, z1 - f, frame, 0.004)
    b.box(x1 - f, x1, -d, d, z0 + f, z1 - f, frame, 0.004)
    cols = {"fixa": 1, "correr": max(2, round(w / 0.9)), "quadriculada": max(2, round(w / 0.4)), "veneziana": 2}.get(style, 2)
    rows = {"quadriculada": max(2, round(h / 0.4))}.get(style, 1)
    iw, ih = w - 2 * f, h - 2 * f
    for i in range(1, cols):
        x = x0 + f + iw * i / cols
        b.box(x - 0.018, x + 0.018, -d * 0.6, d * 0.6, z0 + f, z1 - f, frame, 0.003)
    for j in range(1, rows):
        z = z0 + f + ih * j / rows
        b.box(x0 + f, x1 - f, -d * 0.5, d * 0.5, z - 0.014, z + 0.014, frame, 0.003)
    b.box(x0 + f, x1 - f, -0.004, 0.004, z0 + f, z1 - f, GLASS)
    y = -depth / 2
    b.box(x0 - 0.06, x1 + 0.06, y - 0.06, y + 0.02, z0 - 0.05, z0, ("concreto", "#D8D4CB"), 0.006)
    if style == "veneziana":
        for side in (-1, 1):
            lo = x0 - w / 2 if side < 0 else x1
            shutter(b, lo + 0.02, lo + w / 2 - 0.02, y - 0.045, z0, z1, a.side)


def arch_window(b, x0, x1, z0, z1, d, frame):
    r, c = (x1 - x0) / 2, (x0 + x1) / 2
    spring = max(z0 + 0.1, z1 - r)
    arc = [(c + r * math.cos(t), spring + (z1 - spring) * math.sin(t)) for t in [math.pi * i / 16 for i in range(17)]]
    inner = [(c + (x - c) * 0.86, spring + (z - spring) * 0.86) for x, z in arc]
    for (p, q), (pi_, qi) in zip(zip(arc, arc[1:]), zip(inner, inner[1:])):
        b.prism([p, q, qi, pi_], -d, d, frame, "y")
    for x, s in ((x0, 1), (x1, -1)):
        b.box(x, x + s * r * 0.14, -d, d, z0, spring, frame, 0.003)
    b.box(x0, x1, -d, d, z0, z0 + 0.05, frame, 0.003)
    b.box(c - 0.015, c + 0.015, -d * 0.6, d * 0.6, z0, z1 - 0.02, frame)
    b.prism([(x0 + 0.02, z0 + 0.03), (x1 - 0.02, z0 + 0.03), *inner], -0.004, 0.004, GLASS, "y")


def shutter(b, x0, x1, y, z0, z1, mat):
    b.box(x0, x0 + 0.05, y - 0.02, y + 0.02, z0, z1, mat, 0.003)
    b.box(x1 - 0.05, x1, y - 0.02, y + 0.02, z0, z1, mat, 0.003)
    b.box(x0 + 0.05, x1 - 0.05, y - 0.02, y + 0.02, z0, z0 + 0.06, mat, 0.003)
    b.box(x0 + 0.05, x1 - 0.05, y - 0.02, y + 0.02, z1 - 0.06, z1, mat, 0.003)
    n = max(3, int((z1 - z0 - 0.12) / 0.055))
    for i in range(n):
        z = z0 + 0.06 + (z1 - z0 - 0.12) * (i + 0.5) / n
        with b.at(shift((x0 + x1) / 2, y, z) @ turn(35, "X")):
            b.box(-(x1 - x0) / 2 + 0.05, (x1 - x0) / 2 - 0.05, -0.022, 0.022, -0.004, 0.004, mat)


def door_frame(b, x0, x1, z1, depth, mat):
    f, d = 0.045, depth / 2 + 0.012
    b.box(x0, x0 + f, -d, d, 0, z1, mat, 0.004)
    b.box(x1 - f, x1, -d, d, 0, z1, mat, 0.004)
    b.box(x0 + f, x1 - f, -d, d, z1 - f, z1, mat, 0.004)


def door_leaf(b, w, h, mat, style, handle=True, metal=METAL):
    """Folha com a dobradiça na origem, abrindo para +X."""
    t = 0.02
    if style == "vidro":
        for x0, x1, z0, z1 in ((0, 0.07, 0, h), (w - 0.07, w, 0, h), (0.07, w - 0.07, 0, 0.12), (0.07, w - 0.07, h - 0.08, h)):
            b.box(x0, x1, -t, t, z0, z1, mat, 0.003)
        b.box(0.07, w - 0.07, -0.005, 0.005, 0.12, h - 0.08, GLASS)
    elif style == "rustica":
        n = max(3, round(w / 0.16))
        for i in range(n):
            b.box(w * i / n + 0.002, w * (i + 1) / n - 0.002, -t, t, 0, h, mat, 0.004)
        for z in (h * 0.15, h * 0.82):
            b.box(0.02, w - 0.05, -t - 0.012, -t, z - 0.04, z + 0.04, DARK, 0.004)
            for i in range(4):
                b.ball((0.08 + (w - 0.2) * i / 3, -t - 0.014, z), 0.012, DARK, seg=8)
    else:
        b.box(0, w, -t, t, 0, h, mat, 0.004)
        if style != "lisa":
            rows = ((0.10, 0.42), (0.50, 0.93)) if style == "almofadada" else ((0.08, 0.24), (0.29, 0.45), (0.50, 0.66), (0.71, 0.93))
            for z0, z1 in rows:
                for y in (-t, t):
                    s = 1 if y > 0 else -1
                    for k0, k1 in ((0.14, 0.47), (0.53, 0.86)) if style == "almofadada" else ((0.14, 0.86),):
                        b.box(w * k0, w * k1, y, y + s * 0.009, h * z0, h * z1, mat, 0.006)
    if handle:
        for s in (-1, 1):
            b.cyl((w - 0.07, s * t, 1.0 * min(1, h / 2)), (w - 0.07, s * (t + 0.05), 1.0 * min(1, h / 2)), 0.011, metal, seg=12)
            b.box(w - 0.18, w - 0.06, s * (t + 0.042), s * (t + 0.06), h * 0.476 - 0.01, h * 0.476 + 0.01, metal, 0.004)


def pierced(b, length, height, depth, openings, front, back, a, z=0.0, x=0.0, caps=None):
    """Parede de x a x+length com vãos; front olha para -Y e back para +Y; caps, as duas pontas."""
    d = depth / 2
    caps = caps or (front, front)
    cuts = sorted(openings, key=lambda o: o["x"])

    def slab(x0, x1, z0, z1, left=False, right=False):
        if x1 - x0 < 1e-4 or z1 - z0 < 1e-4:
            return
        b.add([(x0, -d, z0), (x1, -d, z0), (x1, -d, z1), (x0, -d, z1)], [(0, 1, 2, 3)], front)
        b.add([(x1, d, z0), (x0, d, z0), (x0, d, z1), (x1, d, z1)], [(0, 1, 2, 3)], back)
        b.add([(x0, -d, z1), (x1, -d, z1), (x1, d, z1), (x0, d, z1)], [(0, 1, 2, 3)], back)
        b.add([(x0, d, z0), (x1, d, z0), (x1, -d, z0), (x0, -d, z0)], [(0, 1, 2, 3)], back)
        if left:
            b.add([(x0, d, z0), (x0, -d, z0), (x0, -d, z1), (x0, d, z1)], [(0, 1, 2, 3)], back if left == 2 else caps[0])
        if right:
            b.add([(x1, -d, z0), (x1, d, z0), (x1, d, z1), (x1, -d, z1)], [(0, 1, 2, 3)], back if right == 2 else caps[1])

    at, edge = x, 1
    for o in cuts:
        x0, x1, z0, z1 = x + o["x"] - o["w"] / 2, x + o["x"] + o["w"] / 2, z + o["z"], z + o["z"] + o["h"]
        slab(at, x0, z, z + height, edge, 2)
        slab(x0, x1, z, z0)
        slab(x0, x1, z1, z + height)
        at, edge = x1, 2
    slab(at, x + length, z, z + height, edge, 1)
    for o in cuts:
        with b.at(shift(x + o["x"], 0, z)):
            if o["kind"] == "janela":
                window(b, -o["w"] / 2, o["w"] / 2, o["z"], o["z"] + o["h"], depth, a, o.get("style", "correr"))
            elif o["kind"] == "porta":
                door_frame(b, -o["w"] / 2, o["w"] / 2, o["h"], depth, a.side)


# ------------------------------------------------------------------ construção


def parede(b, a):
    pierced(b, a.W, a.H, a.D, a.openings, a.main, a.second or a.main, a, x=-a.W / 2)
    for o in a.openings:
        if o["kind"] == "porta" and o.get("leaf", True):
            with b.at(shift(-a.W / 2 + o["x"] - o["w"] / 2 + 0.045, 0, 0.005) @ turn(-float(o.get("open_deg", 0)))):
                door_leaf(b, o["w"] - 0.09, o["h"] - 0.055, o.get("mat") or ("madeira", None), o.get("style", "almofadada"))


def piso(b, a):
    b.box(-a.W / 2, a.W / 2, -a.D / 2, a.D / 2, 0, a.H, a.main, 0.004)


def porta(b, a):
    door_frame(b, -a.W / 2, a.W / 2, a.H, a.D, a.side)
    leaves = 2 if a.style == "dupla" or a.W > 1.3 else 1
    style = "almofadada" if a.style == "dupla" else a.style
    w = (a.W - 0.09) / leaves
    for i in range(leaves):
        sign = 1 if i == 0 else -1
        with b.at(shift(sign * (-a.W / 2 + 0.045), 0, 0.005) @ turn(-sign * a.open_deg) @ turn(0 if sign > 0 else 180)):
            door_leaf(b, w - 0.003, a.H - 0.055, a.main, style)


def janela(b, a):
    window(b, -a.W / 2, a.W / 2, 0.0 if a.style == "arco" else 0.05, a.H, a.D, a, a.style)


def roof_solid(b, w, d, rise, over, main, wall, style, slab=0.10):
    """Telhado sobre a caixa w × d, base em z=0. A cumeeira segue o lado maior."""
    if style == "plano":
        b.box(-w / 2, w / 2, -d / 2, d / 2, 0, 0.12, ("concreto", None), 0.004)
        for x0, x1, y0, y1 in ((-w / 2, w / 2, -d / 2, -d / 2 + 0.12), (-w / 2, w / 2, d / 2 - 0.12, d / 2), (-w / 2, -w / 2 + 0.12, -d / 2 + 0.12, d / 2 - 0.12), (w / 2 - 0.12, w / 2, -d / 2 + 0.12, d / 2 - 0.12)):
            b.box(x0, x1, y0, y1, 0.12, 0.12 + max(0.25, rise), wall)
        return
    if d > w and style != "uma_agua":
        with b.at(turn(90)):
            return roof_solid(b, d, w, rise, over, main, wall, style, slab)
    if style == "uma_agua":
        k = rise / d
        y0, y1 = -d / 2 - over, d / 2 + over
        z = lambda y: (y + d / 2) * k
        b.prism([(y0, z(y0)), (y1, z(y1)), (y1, z(y1) + slab), (y0, z(y0) + slab)], -w / 2 - over, w / 2 + over, main, "x")
        b.prism([(-d / 2, 0), (d / 2, 0), (d / 2, rise)], -w / 2, w / 2, wall, "x")
        return
    k = rise / (d / 2)
    drop = over * k
    if style == "quatro_aguas":
        W, D = w / 2 + over, d / 2 + over
        r = max(0.0, W - D)
        e, t = -drop, rise
        p = [(-W, -D, e), (W, -D, e), (W, D, e), (-W, D, e), (-r, 0, t), (r, 0, t)]
        p += [(x, y, z + slab) for x, y, z in p]
        # laterais, por cima e por baixo, e o beiral
        top = [(6, 7, 11, 10), (7, 8, 11), (8, 9, 10, 11), (9, 6, 10)]
        if r < 1e-6:
            top = [(6, 7, 10), (7, 8, 10), (8, 9, 10), (9, 6, 10)]
        b.add(p, top, main)
        b.add(p, [(0, 3, 2, 1)] + [(i, (i + 1) % 4, 6 + (i + 1) % 4, 6 + i) for i in range(4)], ("madeira_pintada", None))
        ridge = [((-r, 0, t), (r, 0, t))] + [((sx * W, sy * D, e), (sx * r, 0, t)) for sx in (-1, 1) for sy in (-1, 1)]
    else:  # duas_aguas
        y = d / 2 + over
        b.prism([(-y, -drop), (0, rise), (y, -drop), (y, -drop + slab), (0, rise + slab * 1.15), (-y, -drop + slab)], -w / 2 - over, w / 2 + over, main, "x")
        b.prism([(-d / 2, 0), (d / 2, 0), (0, rise)], -w / 2, w / 2, wall, "x")
        for s in (-1, 1):
            x = s * (w / 2 + over)
            for q in (-1, 1):
                b.prism([(q * y, -drop - 0.02), (q * y, -drop + slab + 0.01), (0, rise + slab * 1.15 + 0.01), (0, rise - 0.02)], x - 0.02, x + 0.02, ("madeira_pintada", None), "x")
        ridge = [((-w / 2 - over, 0, rise), (w / 2 + over, 0, rise))]
    for p, q in ridge:
        b.cyl((p[0], p[1], p[2] + slab * 1.05), (q[0], q[1], q[2] + slab * 1.05), 0.07, main, seg=10)


def telhado(b, a):
    roof_solid(b, a.W, a.D, a.H, a.overhang, a.main, a.second or ("reboco", None), a.style)


def escada(b, a):
    n = a.n or max(2, round(a.H / 0.175))
    rise = a.H / n
    if a.style == "caracol":
        r, pole = a.W / 2, 0.05
        b.cyl((0, 0, 0), (0, 0, a.H + 0.95), pole, a.side, seg=16)
        step = min(30.0, 360.0 / 13)
        rail = []
        for i in range(n):
            t0, t1 = math.radians(i * step), math.radians((i + 1) * step + 4)
            z = (i + 1) * rise
            arc = [(r * math.cos(t0 + (t1 - t0) * k / 4), r * math.sin(t0 + (t1 - t0) * k / 4)) for k in range(5)]
            b.prism([(pole * math.cos(t0), pole * math.sin(t0)), *arc, (pole * math.cos(t1), pole * math.sin(t1))], z - 0.045, z, a.main)
            m = (t0 + t1) / 2
            foot = ((r - 0.04) * math.cos(m), (r - 0.04) * math.sin(m))
            b.cyl((*foot, z), (*foot, z + 0.9), 0.010, a.side, seg=8)
            rail.append((*foot, z + 0.9))
        b.tube(rail, 0.02, a.side, seg=10)
        return
    run = a.D / n
    y0 = -a.D / 2
    if a.style == "vazada":
        for s in (-1, 1):
            x = s * (a.W / 2 - 0.03)
            b.prism([(y0, 0), (y0 + run * 1.4, 0), (y0 + a.D, a.H - rise * 1.0), (y0 + a.D, a.H), (y0 + a.D - run * 0.3, a.H), (y0, rise * 0.9)], x - 0.025, x + 0.025, a.side, "x")
        for i in range(n):
            b.box(-a.W / 2 + 0.055, a.W / 2 - 0.055, y0 + i * run - 0.02, y0 + (i + 1) * run, (i + 1) * rise - 0.04, (i + 1) * rise, a.main, 0.004)
    else:
        for i in range(n):
            b.box(-a.W / 2, a.W / 2, y0 + i * run, y0 + a.D, i * rise, (i + 1) * rise, a.main)
            if a.second:
                b.box(-a.W / 2, a.W / 2, y0 + i * run - 0.02, y0 + (i + 1) * run, (i + 1) * rise, (i + 1) * rise + 0.02, a.second, 0.004)
    if a.rail:
        for s in (-1, 1):
            x = s * (a.W / 2 - 0.04)
            for i in range(0, n, 2):
                y = y0 + (i + 0.5) * run
                b.cyl((x, y, (i + 1) * rise), (x, y, (i + 1) * rise + 0.88), 0.010, a.side, seg=8)
            b.cyl((x, y0 + 0.5 * run, rise + 0.9), (x, y0 + (n - 0.5) * run, a.H + 0.9), 0.022, a.side, seg=12)


def guarda_corpo(b, a):
    w, h = a.W, a.H
    if a.style == "vidro":
        n = max(1, round(w / 1.2))
        for i in range(n):
            b.box(-w / 2 + w * i / n + 0.01, -w / 2 + w * (i + 1) / n - 0.01, -0.006, 0.006, 0.06, h - 0.05, GLASS)
        posts = n + 1
    elif a.style == "balaustre":
        n = max(2, round(w / 0.17))
        k = h - 0.2
        prof = [(0.045, 0), (0.045, 0.05 * k), (0.028, 0.10 * k), (0.052, 0.34 * k), (0.022, 0.62 * k), (0.03, 0.9 * k), (0.045, 0.95 * k), (0.045, k)]
        for i in range(n):
            with b.at(shift(-w / 2 + w * (i + 0.5) / n, 0, 0.1)):
                b.lathe(prof, a.main, 14)
        b.box(-w / 2, w / 2, -0.08, 0.08, 0, 0.1, a.main, 0.01)
        b.box(-w / 2, w / 2, -0.09, 0.09, h - 0.1, h, a.main, 0.015)
        return
    else:
        n = max(2, round(w / 0.11))
        for i in range(n):
            x = -w / 2 + w * (i + 0.5) / n
            b.cyl((x, 0, 0.08), (x, 0, h - 0.03), 0.007, a.main, seg=8)
        b.box(-w / 2, w / 2, -0.012, 0.012, 0.07, 0.09, a.main)
        posts = max(2, round(w / 1.2) + 1)
    for i in range(posts):
        x = -w / 2 + 0.02 + (w - 0.04) * i / (posts - 1)
        b.box(x - 0.02, x + 0.02, -0.02, 0.02, 0, h - 0.02, a.main, 0.003)
    b.box(-w / 2, w / 2, -0.03, 0.03, h - 0.04, h, a.main, 0.008)


def coluna(b, a):
    r, h = a.W / 2, a.H
    if a.style == "quadrada":
        b.box(-r * 1.25, r * 1.25, -r * 1.25, r * 1.25, 0, h * 0.05, a.main, 0.01)
        b.box(-r, r, -r, r, h * 0.05, h * 0.95, a.main, 0.012)
        b.box(-r * 1.25, r * 1.25, -r * 1.25, r * 1.25, h * 0.95, h, a.main, 0.01)
        return
    if a.style == "lisa":
        return b.cyl((0, 0, 0), (0, 0, h), r, a.main, seg=32)
    p, t = r * 1.35, h * 0.035
    b.box(-p, p, -p, p, 0, t, a.main, 0.008)
    b.lathe([(r * 1.3, t), (r * 1.32, t * 1.5), (r * 1.12, t * 2), (r * 1.2, t * 2.5), (r * 1.02, t * 3)], a.main, 40)
    n, z0, z1 = 20, t * 3, h - t * 3
    ring = [((r - (0.09 * r if k % 4 in (1, 2, 3) else 0) * (1.0 if k % 4 == 2 else 0.7)), 2 * math.pi * k / (n * 4)) for k in range(n * 4)]
    for z0_, z1_, s0, s1 in ((z0, z0 + (z1 - z0) / 2, 1.0, 0.95), (z0 + (z1 - z0) / 2, z1, 0.95, 0.86)):
        pts = [(q * s0 * math.cos(t_), q * s0 * math.sin(t_), z0_) for q, t_ in ring] + [(q * s1 * math.cos(t_), q * s1 * math.sin(t_), z1_) for q, t_ in ring]
        m = len(ring)
        b.add(pts, [(i, (i + 1) % m, m + (i + 1) % m, m + i) for i in range(m)], a.main)
    b.lathe([(r * 0.86, z1), (r * 0.95, z1 + t * 0.4), (r * 0.9, z1 + t * 0.8), (r * 1.28, h - t)], a.main, 40)
    b.box(-p, p, -p, p, h - t, h, a.main, 0.008)


def viga(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    if a.style == "madeira":
        b.box(-w, w, -d, d, 0, h, a.main, 0.008)
    else:
        t = max(0.006, h * 0.06)
        prof = [(-d, 0), (d, 0), (d, t), (t / 2, t), (t / 2, h - t), (d, h - t), (d, h), (-d, h), (-d, h - t), (-t / 2, h - t), (-t / 2, t), (-d, t)]
        if a.style == "u":
            prof = [(-d, 0), (d, 0), (d, t), (-d + t, t), (-d + t, h - t), (d, h - t), (d, h), (-d, h)]
        b.prism(prof, -w, w, a.main, "x")


def arco(b, a):
    """Parede com passagem em arco; o vão ocupa a largura menos os dois pilares."""
    w, h, d = a.W / 2, a.H, a.D / 2
    pier = max(0.1, a.W * 0.16)
    r = w - pier
    rise = r if a.style != "ogival" else r * 1.5
    spring = max(0.2, h - pier * 1.1 - rise)
    if a.style == "ogival":
        half = [(r * (1 - (k / 10)), spring + rise * math.sin(math.acos(max(-1, min(1, (1 + (1 - k / 10)) / 2))) ) / math.sin(math.acos(0.5))) for k in range(11)]
    else:
        half = [(r * math.cos(math.pi / 2 * k / 12), spring + rise * math.sin(math.pi / 2 * k / 12)) for k in range(13)]
    for s in (-1, 1):
        b.box(s * r, s * w, -d, d, 0, spring, a.main)
        side = [(s * x, z) for x, z in half]
        for p, q in zip(side, side[1:]):
            b.prism([p, q, (q[0], h), (p[0], h)], -d, d, a.main, "y")
        b.prism([(s * r, spring), (s * r, h), (s * w, h), (s * w, spring)], -d, d, a.main, "y")
        b.box(s * r - s * 0.03, s * w, -d - 0.03, d + 0.03, spring - 0.12, spring, a.side, 0.01)


def cerca(b, a):
    w, h = a.W / 2, a.H
    if a.style == "tela":
        n = max(1, round(a.W / 2.0))
        for i in range(n + 1):
            x = -w + a.W * i / n
            b.cyl((x, 0, 0), (x, 0, h), 0.025, a.side, seg=10)
        for z in (0.05, h - 0.03):
            b.cyl((-w, 0, z), (w, 0, z), 0.015, a.side, seg=8)
        step = 0.12
        k = -h
        while k < a.W:
            for s in (0, 1):
                x0, x1 = max(0.0, k), min(a.W, k + h)
                if x1 > x0:
                    z0, z1 = x0 - k, x1 - k
                    if s:
                        z0, z1 = h - z0, h - z1
                    b.cyl((x0 - w, 0.004 * (1 if s else -1), z0), (x1 - w, 0.004 * (1 if s else -1), z1), 0.0022, a.main, seg=4, caps=False)
            k += step
    elif a.style == "ferro":
        n = max(2, round(a.W / 0.13))
        for i in range(n):
            x = -w + a.W * (i + 0.5) / n
            b.box(x - 0.009, x + 0.009, -0.009, 0.009, 0, h - 0.09, a.main)
            with b.at(shift(x, 0, h - 0.09)):
                b.lathe([(0.004, 0), (0.024, 0.03), (0, 0.09)], a.main, 4, smooth=False)
        for z in (h * 0.14, h * 0.82):
            b.box(-w, w, -0.018, 0.018, z - 0.02, z + 0.02, a.main, 0.003)
    elif a.style == "muro":
        b.box(-w, w, -a.D / 2, a.D / 2, 0, h - 0.08, a.main)
        b.box(-w, w, -a.D / 2 - 0.04, a.D / 2 + 0.04, h - 0.08, h, a.side, 0.015)
    else:  # madeira: ripas ou estacas
        n = max(2, round(a.W / 0.13))
        for i in range(n):
            x0, x1 = -w + a.W * i / n + 0.012, -w + a.W * (i + 1) / n - 0.012
            top = h if a.style == "ripas" else h - 0.06
            b.box(x0, x1, -0.03, -0.01, 0.04, top, a.main, 0.003)
            if a.style != "ripas":
                b.prism([(x0, top), (x1, top), ((x0 + x1) / 2, h)], -0.03, -0.01, a.main, "y")
        for z in (h * 0.25, h * 0.75):
            b.box(-w, w, -0.01, 0.025, z - 0.035, z + 0.035, a.main, 0.004)
        n = max(1, round(a.W / 1.8))
        for i in range(n + 1):
            x = -w + 0.04 + (a.W - 0.08) * i / n
            b.box(x - 0.04, x + 0.04, 0.02, 0.09, 0, h * 0.95, a.main, 0.005)


def portao(b, a):
    w, h = a.W / 2, a.H
    for s in (-1, 1):
        b.box(s * w, s * (w - 0.30), -0.15, 0.15, 0, h + 0.15, a.second or ("tijolo", None))
        b.box(s * (w + 0.04), s * (w - 0.34), -0.19, 0.19, h + 0.15, h + 0.23, ("concreto", None), 0.02)
        with b.at(shift(s * (w - 0.30), 0, 0.06) @ turn(-s * -a.open_deg)):
            L = -s * (w - 0.32)
            for z in (0.05, h * 0.5, h - 0.12):
                b.box(0, L, -0.02, 0.02, z - 0.02, z + 0.02, a.main, 0.004)
            for x in (0.02 * -s, L - 0.02 * -s):
                b.box(x - 0.022, x + 0.022, -0.022, 0.022, 0, h - 0.06, a.main, 0.004)
            n = max(2, round(abs(L) / 0.12))
            for i in range(1, n):
                b.cyl((L * i / n, 0, 0.05), (L * i / n, 0, h - 0.04), 0.009, a.main, seg=8)


def sacada(b, a):
    b.box(-a.W / 2, a.W / 2, -a.D, 0, 0, 0.14, a.main, 0.006)
    side = Styled(a, W=a.W, H=a.H, style=a.style, main=a.side)
    with b.at(shift(0, -a.D + 0.04, 0.14)):
        guarda_corpo(b, side)
    side.W = a.D - 0.06
    for s in (-1, 1):
        with b.at(shift(s * (a.W / 2 - 0.04), -a.D / 2 + 0.01, 0.14) @ turn(90)):
            guarda_corpo(b, side)
        b.prism([(0, 0), (0, -0.45), (-0.45 * min(1, a.D), 0)], s * a.W * 0.36 - 0.05, s * a.W * 0.36 + 0.05, a.main, "x")


def toldo(b, a):
    n = max(3, round(a.W / 0.22))
    second = a.second or ("tecido", "#F3EFE6")
    for i in range(n):
        x0, x1 = -a.W / 2 + a.W * i / n, -a.W / 2 + a.W * (i + 1) / n
        m = a.main if i % 2 == 0 else second
        b.prism([(0, a.H), (-a.D, 0.18), (-a.D, 0.165), (0, a.H - 0.015)], x0, x1, m, "x")
        c = (x0 + x1) / 2
        flap = [(x0, 0.18), (x0, 0.05)] + [(c - (x1 - x0) / 2 * math.cos(t), 0.05 - 0.05 * math.sin(t)) for t in (0.6, 1.2, 1.57, 1.94, 2.54)] + [(x1, 0.05), (x1, 0.18)]
        b.prism(flap, -a.D - 0.008, -a.D, m, "y")
    for s in (-1, 1):
        b.cyl((s * a.W * 0.47, 0, a.H * 0.35), (s * a.W * 0.47, -a.D, 0.16), 0.012, a.side, seg=8)


def chamine(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    b.box(-w, w, -d, d, 0, h - 0.12, a.main)
    b.box(-w - 0.05, w + 0.05, -d - 0.05, d + 0.05, h - 0.12, h, ("concreto", None), 0.012)
    b.cyl((0, 0, h), (0, 0, h + 0.28), min(w, d) * 0.55, ("telha", None), min(w, d) * 0.48, seg=20)


def muralha(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    b.box(-w, w, -d, d, 0, h - 0.9, a.main)
    b.box(-w, w, -d - 0.12, -d + 0.28, h - 1.0, h - 0.45, a.main)
    b.box(-w, w, d - 0.25, d, h - 0.9, h - 0.45, a.main)
    n = max(1, round(a.W / 1.2))
    for i in range(n):
        x = -w + a.W * (i + 0.25) / n
        b.box(x, x + a.W / n * 0.5, -d - 0.12, -d + 0.28, h - 0.45, h, a.main)


def torre(b, a):
    r, h = a.W / 2, a.H
    top = h * (0.72 if a.style == "telhado" else 0.90)
    b.lathe([(r * 1.08, 0), (r * 1.0, h * 0.08), (r * 0.96, top - r * 0.5), (r * 1.15, top - r * 0.15), (r * 1.15, top), (0, top)], a.main, 40)
    n = 12
    if a.style != "telhado":
        for i in range(n):
            with b.at(turn(360 * i / n)):
                b.box(r * 0.93, r * 1.15, -r * 0.15, r * 0.15, top, h, a.main)
    else:
        b.lathe([(r * 1.34, top - 0.02), (r * 1.30, top + 0.06), (r * 0.62, top + (h - top) * 0.52), (0, h)], a.second or ("telha_plana", "#3C5A78"), 40)
        b.lathe([(0, top - 0.02), (r * 1.34, top - 0.02)], ("madeira_escura", None), 40)
    for i, z in enumerate((h * 0.25, h * 0.42, h * 0.58)):
        with b.at(turn(-90 + 100 * i)):
            b.box(r * 0.9, r * 1.02, -0.07, 0.07, z, z + 0.8, ("plastico", "#141414"))


# ------------------------------------------------------------------ rua


def rua(b, a):
    w, d = a.W / 2, a.D / 2
    lane, t = ("plastico", "#EDEDE6"), 0.004
    side = 1.5 if a.W >= 6 else 0.0
    road = w - side
    cross = a.style in ("cruzamento", "t")
    if a.style == "curva":
        return bend(b, a, side)
    b.box(-w if cross else -road, w if cross else road, -d, d, 0, 0.12, a.main)
    if cross:
        arms = [(-1, 0), (1, 0), (0, -1)] + ([(0, 1)] if a.style == "cruzamento" else [])
        for sx in (-1, 1):
            for sy in (-1, 1):
                b.box(sx * w, sx * (w - side), sy * d, sy * (d - side), 0.12, 0.27, a.side, 0.02)
        if a.style == "t":
            b.box(-w + side, w - side, d - side, d, 0.12, 0.27, a.side, 0.02)
        for ax, ay in arms:
            for k in range(int(2 * road / 0.8)):
                p = -road + 0.4 + 0.8 * k
                e = road - 0.1
                if ax:
                    b.box(ax * (w - side + 0.15), ax * (w - 0.15), p - 0.2, p + 0.2, 0.12, 0.12 + t, lane)
                else:
                    b.box(p - 0.2, p + 0.2, ay * (d - side + 0.15), ay * (d - 0.15), 0.12, 0.12 + t, lane)
        return
    if side:
        for s in (-1, 1):
            b.box(s * road, s * w, -d, d, 0, 0.27, a.side, 0.02)
            b.box(s * (road - 0.12), s * (road - 0.02), -d, d, 0.12, 0.12 + t, lane)
    n = max(1, round(a.D / 4))
    for i in range(n):
        y = -d + a.D * (i + 0.5) / n
        b.box(-0.06, 0.06, y - a.D / n * 0.27, y + a.D / n * 0.27, 0.12, 0.12 + t, ("plastico", "#F2C230") if a.style != "faixa" else lane)
    if a.style == "faixa":
        for k in range(int(2 * road / 0.8)):
            p = -road + 0.4 + 0.8 * k
            b.box(p - 0.2, p + 0.2, -1.5, 1.5, 0.12, 0.12 + t * 1.5, lane)


def bend(b, a, side):
    """Curva que liga -Y a +X, num módulo quadrado."""
    w = min(a.W, a.D) / 2
    c, full, n = (w, -w), 2 * w, 14
    angles = [math.pi / 2 + math.pi / 2 * k / n for k in range(n + 1)]
    on = lambda r, t: (c[0] + r * math.cos(t), c[1] + r * math.sin(t))

    def band(r0, r1, z0, z1, mat, ts=angles):
        inner = [on(r0, t) for t in ts] if r0 > 0.01 else [c]
        b.prism(inner + [on(r1, t) for t in ts[::-1]], z0, z1, mat)

    band(side, full - side, 0, 0.12, a.main)
    if side:
        band(0, side, 0, 0.27, a.side)
        band(full - side, full, 0, 0.27, a.side)
        for r in (side + 0.02, full - side - 0.12):
            band(r, r + 0.1, 0.12, 0.124, ("plastico", "#EDEDE6"))
    b.prism([on(full, t) for t in angles] + [(-w, w)], 0, 0.27 if side else 0.12, a.side)
    for k in range(0, n, 4):
        band(w - 0.06, w + 0.06, 0.12, 0.124, ("plastico", "#F2C230"), angles[k + 1 : k + 4])


def poste(b, a):
    h, arm = a.H, a.D
    if a.style == "classico":
        b.lathe([(0.16, 0), (0.17, 0.10), (0.10, 0.22), (0.075, 0.6), (0.05, h * 0.72), (0.06, h * 0.74), (0.04, h * 0.78), (0.09, h * 0.80)], a.main, 20)
        b.lathe([(0.09, h * 0.80), (0.17, h * 0.92), (0.15, h * 0.93)], GLASS, 6, smooth=False)
        b.ball((0, 0, h * 0.86), 0.06, "luz", seg=14)
        b.lathe([(0.20, h * 0.925), (0.03, h * 0.985), (0, h)], a.main, 6, smooth=False)
        return
    b.lathe([(0.14, 0), (0.14, 0.05), (0.09, 0.07), (0.05, h * 0.92)], a.main, 16)
    b.tube([(0, 0, h * 0.91), (0, -arm * 0.35, h * 0.985), (0, -arm * 0.7, h)], 0.035, a.main, 12)
    b.box(-0.11, 0.11, -arm, -arm * 0.62, h - 0.05, h + 0.05, a.main, 0.02)
    b.box(-0.09, 0.09, -arm + 0.03, -arm * 0.66, h - 0.062, h - 0.048, "luz")


def semaforo(b, a):
    h = a.H
    b.cyl((0, 0, 0), (0, 0, h), 0.06, a.main, seg=14)
    b.box(-0.17, 0.17, -0.22, -0.04, h - 1.0, h, a.main, 0.03)
    for i, (c, on) in enumerate((("#FF3524", a.n == 1), ("#FFC021", a.n == 2), ("#35D06A", a.n not in (1, 2)))):
        z = h - 0.18 - 0.32 * i
        b.cyl((0, -0.215, z), (0, -0.235, z), 0.115, ("luz", c) if on else ("plastico", {"#FF3524": "#4A1512", "#FFC021": "#4A3A10", "#35D06A": "#123D22"}[c]), seg=20)
        with b.at(shift(0, -0.22, z)):
            arc = [(0.135 * math.cos(math.pi * k / 10), 0.135 * math.sin(math.pi * k / 10)) for k in range(11)]
            b.prism(arc + [(x * 0.9, z_ * 0.9) for x, z_ in arc[::-1]], -0.14, 0, a.main, "y")


def placa(b, a):
    b.cyl((0, 0.025, 0), (0, 0.025, a.H), 0.025, a.side, seg=10)
    r, z = a.W / 2, a.H - a.W / 2
    sides = {"redonda": 32, "pare": 8, "triangular": 3, "losango": 4}.get(a.style)
    if sides is None:
        b.box(-r, r, -0.012, 0, z - r * 0.62, z + r * 0.62, a.main, 0.004)
        b.box(-r * 0.94, r * 0.94, -0.014, -0.012, z - r * 0.56, z + r * 0.56, a.second or ("plastico", "#F4F4F2"))
        return
    t0 = {8: math.pi / 8, 3: -math.pi / 2, 4: 0}.get(sides, 0)
    ring = lambda q: [(q * math.cos(t0 + 2 * math.pi * k / sides), z + q * math.sin(t0 + 2 * math.pi * k / sides)) for k in range(sides)]
    b.prism(ring(r), -0.012, 0, a.main, "y")
    if a.style != "pare":
        b.prism(ring(r * 0.84), -0.014, -0.012, a.second or ("plastico", "#F4F4F2"), "y")


class Styled:
    """Cópia dos parâmetros com alguns trocados."""

    def __init__(self, a, **changes):
        self.__dict__.update(a.__dict__)
        self.__dict__.update(changes)


U = ("madeira_pintada", None)
# nome: (função, (L, P, A) padrão, estilos, material, material de apoio, descrição)
KINDS = {
    "parede": (parede, (3.0, 0.15, 2.7), (), ("reboco", None), U, "parede com vãos em openings"),
    "piso": (piso, (3.0, 3.0, 0.1), (), ("assoalho", None), U, "piso, laje ou calçada"),
    "porta": (porta, (0.9, 0.12, 2.1), ("almofadada", "lisa", "vidro", "rustica", "dupla"), ("madeira", None), U, "porta com batente; open_deg abre"),
    "janela": (janela, (1.4, 0.12, 1.2), ("correr", "fixa", "quadriculada", "veneziana", "arco"), U, U, "janela com vidro e peitoril"),
    "telhado": (telhado, (6.0, 5.0, 1.6), ("duas_aguas", "quatro_aguas", "uma_agua", "plano"), ("telha", None), U, "telhado sobre a caixa L × P; Z é o topo da parede e o beiral desce dali"),
    "escada": (escada, (1.0, 4.0, 2.8), ("macica", "vazada", "caracol"), ("madeira", None), DARK, "escada; sobe para +Y; count = degraus"),
    "guarda_corpo": (guarda_corpo, (2.0, 0.1, 1.05), ("barras", "vidro", "balaustre"), DARK, DARK, "corrimão, grade ou balaustrada"),
    "coluna": (coluna, (0.4, 0.4, 3.0), ("classica", "lisa", "quadrada"), ("marmore", None), U, "coluna ou pilar"),
    "viga": (viga, (3.0, 0.12, 0.2), ("i", "u", "madeira"), ("metal_escuro", None), DARK, "viga deitada em X"),
    "arco": (arco, (2.4, 0.4, 3.0), ("redondo", "ogival"), ("pedra", None), ("concreto", None), "passagem em arco"),
    "cerca": (cerca, (3.0, 0.2, 1.2), ("estacas", "ripas", "ferro", "tela", "muro"), ("madeira", None), METAL, "cerca, grade, alambrado ou muro"),
    "portao": (portao, (3.4, 0.3, 2.0), (), DARK, DARK, "portão de duas folhas com pilares; open_deg abre"),
    "sacada": (sacada, (2.6, 1.2, 1.05), ("barras", "vidro", "balaustre"), ("concreto", None), DARK, "sacada que sai para -Y"),
    "toldo": (toldo, (2.4, 1.1, 0.8), (), ("tecido", "#B8322A"), METAL, "toldo listrado de loja, sai para -Y"),
    "chamine": (chamine, (0.7, 0.5, 1.6), (), ("tijolo", None), U, "chaminé"),
    "muralha": (muralha, (6.0, 1.2, 5.0), (), ("pedra", None), U, "muro de castelo com ameias"),
    "torre": (torre, (4.0, 4.0, 10.0), ("ameias", "telhado"), ("pedra", None), U, "torre redonda de castelo"),
    "rua": (rua, (10.0, 10.0, 0.27), ("reta", "faixa", "cruzamento", "t", "curva"), ("asfalto", None), ("concreto", None), "trecho de rua com calçada, corre em Y"),
    "poste": (poste, (0.3, 1.6, 6.0), ("moderno", "classico"), DARK, DARK, "poste de luz"),
    "semaforo": (semaforo, (0.35, 0.3, 3.4), (), ("metal_escuro", None), DARK, "semáforo; count 1 vermelho, 2 amarelo, 3 verde"),
    "placa": (placa, (0.6, 0.05, 2.4), ("retangular", "redonda", "pare", "triangular", "losango"), ("plastico", "#C4271C"), METAL, "placa de rua"),
}
for _name, _row in list(KINDS.items()):
    KINDS[_name] = (_row[0], _row[1], _row[2], _row[3] if isinstance(_row[3], tuple) else (_row[3], None), _row[4] if isinstance(_row[4], tuple) else (_row[4], None), _row[5])

# (peça, estilo): (medida ou None, material ou None, material de apoio ou None)
STYLES = {
    ("cerca", "ferro"): (None, ("metal_escuro", None), None),
    ("cerca", "tela"): ((3.0, 0.05, 1.8), ("metal", None), None),
    ("cerca", "muro"): ((3.0, 0.2, 2.0), ("reboco", None), ("concreto", None)),
    ("viga", "madeira"): (None, ("madeira", None), None),
    ("escada", "caracol"): ((1.7, 1.7, 2.8), None, ("metal_escuro", None)),
    ("guarda_corpo", "balaustre"): (None, ("concreto", "#DAD5C9"), None),
    ("sacada", "balaustre"): (None, ("concreto", "#DAD5C9"), ("concreto", "#DAD5C9")),
    ("porta", "dupla"): ((1.6, 0.12, 2.1), None, None),
    ("coluna", "quadrada"): (None, ("concreto", None), None),
    ("torre", "telhado"): ((4.0, 4.0, 12.0), None, None),
}
