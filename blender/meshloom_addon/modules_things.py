"""Peças modulares de móvel, mecânica, tecnologia e carga. Mesma convenção de modules_build."""

import math

from .buildkit import shift, turn

METAL, DARK, RUBBER = ("metal", None), ("metal_escuro", None), ("borracha", None)


def _legs(b, w, d, h, mat, thick=0.05, inset=0.0, taper=1.0, seg=0):
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (w / 2 - inset - thick / 2), sy * (d / 2 - inset - thick / 2)
            if seg:
                b.cyl((x * 1.0, y, 0), (x * 0.97, y * 0.97, h), thick / 2 * taper, mat, thick / 2, seg=seg)
            else:
                b.box(x - thick / 2, x + thick / 2, y - thick / 2, y + thick / 2, 0, h, mat, 0.004)


def _pull(b, x, y, z, w=0.12, mat=METAL):
    """Puxador horizontal na frente (-Y)."""
    for s in (-1, 1):
        b.cyl((x + s * w * 0.4, y, z), (x + s * w * 0.4, y - 0.028, z), 0.004, mat, seg=8)
    b.cyl((x - w / 2, y - 0.028, z), (x + w / 2, y - 0.028, z), 0.006, mat, seg=10)


# ------------------------------------------------------------------ móveis


def estante(b, a):
    w, d, h, t = a.W / 2, a.D / 2, a.H, 0.02
    rows = a.n or max(1, round(h / 0.36))
    cols = max(1, round(a.W / 0.9))
    for s in (-1, 1):
        b.box(s * w, s * (w - t), -d, d, 0, h, a.main, 0.002)
    b.box(-w + t, w - t, -d, d, h - t, h, a.main, 0.002)
    b.box(-w + t, w - t, d - 0.006, d, 0.06, h - t, a.main)
    b.box(-w + t, w - t, -d + 0.02, -d + 0.035, 0, 0.06, a.main)
    for i in range(rows):
        z = 0.06 + (h - t - 0.06) * i / rows
        b.box(-w + t, w - t, -d + 0.004, d - 0.006, z, z + t, a.main, 0.002)
    for i in range(1, cols):
        x = -w + a.W * i / cols
        b.box(x - t / 2, x + t / 2, -d + 0.004, d - 0.006, 0.06, h - t, a.main, 0.002)
    if a.style == "livros":
        seed = 7
        for i in range(rows):
            z0 = 0.06 + (h - t - 0.06) * i / rows + t
            room = (h - t - 0.06) / rows - t
            for c in range(cols):
                x, end = -w + a.W * c / cols + t, -w + a.W * (c + 1) / cols - t
                while True:
                    seed = (seed * 1103515245 + 12345) % 2147483648
                    q = seed / 2147483648
                    tk = 0.018 + 0.028 * q
                    if x + tk > end - 0.10 * ((i + c) % 3):
                        break
                    color = ("#7A2E2A", "#2C4A66", "#3E5B3A", "#B08A3E", "#4B3A55", "#D8CFBB", "#2B2B2E")[seed // 7 % 7]
                    b.box(x, x + tk - 0.001, -d + 0.05, -d + 0.05 + min(0.17, a.D * 0.6), z0, z0 + room * (0.62 + 0.28 * ((q * 13) % 1)), ("couro", color), 0.002)
                    x += tk


def armario(b, a):
    w, d, h, t = a.W / 2, a.D / 2, a.H, 0.02
    foot = 0.08
    if a.style == "vidro":
        # Corpo aberto com prateleiras, para o vidro mostrar o que há dentro.
        for x0, x1, y0, y1, z0, z1 in ((-w, -w + t, -d + 0.02, d, foot, h), (w - t, w, -d + 0.02, d, foot, h), (-w + t, w - t, d - 0.01, d, foot, h), (-w + t, w - t, -d + 0.02, d - 0.01, foot, foot + t), (-w + t, w - t, -d + 0.02, d - 0.01, h - t, h)):
            b.box(x0, x1, y0, y1, z0, z1, a.main, 0.002)
        shelves = max(1, round((h - foot) / 0.4))
        for i in range(1, shelves):
            z = foot + (h - foot) * i / shelves
            b.box(-w + t, w - t, -d + 0.04, d - 0.01, z - 0.009, z + 0.009, a.main, 0.002)
    else:
        b.box(-w, w, -d + 0.02, d, foot, h, a.main, 0.003)
    b.box(-w + 0.03, w - 0.03, -d + 0.06, d - 0.02, 0, foot, a.side)
    if a.style == "gaveteiro":
        rows, cols = a.n or max(2, round(h / 0.22)), max(1, round(a.W / 0.9))
        for i in range(rows):
            for c in range(cols):
                x0, x1 = -w + a.W * c / cols + 0.003, -w + a.W * (c + 1) / cols - 0.003
                z0, z1 = foot + (h - foot) * i / rows + 0.003, foot + (h - foot) * (i + 1) / rows - 0.003
                b.box(x0, x1, -d, -d + t, z0, z1, a.main, 0.003)
                _pull(b, (x0 + x1) / 2, -d, (z0 + z1) / 2, min(0.2, (x1 - x0) * 0.4))
        return
    n = a.n or max(1, round(a.W / 0.48))
    for i in range(n):
        x0, x1 = -w + a.W * i / n + 0.002, -w + a.W * (i + 1) / n - 0.002
        if a.style == "vidro":
            e, z0, z1 = 0.055, foot + 0.003, h - 0.003
            for p0, p1, q0, q1 in ((x0, x0 + e, z0, z1), (x1 - e, x1, z0, z1), (x0 + e, x1 - e, z0, z0 + e), (x0 + e, x1 - e, z1 - e, z1)):
                b.box(p0, p1, -d, -d + t, q0, q1, a.main, 0.003)
            b.box(x0 + e, x1 - e, -d + t * 0.4, -d + t * 0.6, z0 + e, z1 - e, "vidro")
        else:
            b.box(x0, x1, -d, -d + t, foot + 0.003, h - 0.003, a.main, 0.003)
        if a.style == "classico":
            for z0, z1 in ((foot + 0.1, foot + (h - foot) * 0.42), (foot + (h - foot) * 0.50, h - 0.1)):
                b.box(x0 + 0.07, x1 - 0.07, -d - 0.008, -d, z0, z1, a.main, 0.006)
        x = x1 - 0.05 if i % 2 == 0 else x0 + 0.05
        z = h * 0.5 if h > 1.2 else h - 0.12
        b.cyl((x, -d - 0.028, z - 0.09), (x, -d - 0.028, z + 0.09), 0.006, METAL, seg=10)
        for s in (-1, 1):
            b.cyl((x, -d, z + s * 0.07), (x, -d - 0.028, z + s * 0.07), 0.004, METAL, seg=8)
    if a.style == "classico":
        b.box(-w - 0.03, w + 0.03, -d - 0.03, d, h, h + 0.04, a.main, 0.012)


def bancada(b, a):
    top, over = 0.035, 0.02
    armario(b, _with(a, H=a.H - top, style="gaveteiro" if a.style == "gavetas" else "liso", n=a.n))
    w, d = a.W / 2, a.D / 2
    stone = a.second or ("marmore", None)
    if a.style in ("pia", "fogao"):
        cx, r = 0.0, min(0.24, w * 0.6)
        y0, y1 = -d * 0.62, d * 0.55
        for x0, x1, q0, q1 in ((-w - 0.01, cx - r, -d - over, d), (cx + r, w + 0.01, -d - over, d), (cx - r, cx + r, -d - over, y0), (cx - r, cx + r, y1, d)):
            b.box(x0, x1, q0, q1, a.H - top, a.H, stone)
        if a.style == "pia":
            z = a.H - 0.19
            b.box(cx - r, cx + r, y0, y1, z - 0.004, z, METAL)
            for x0, x1, q0, q1 in ((cx - r, cx - r + 0.004, y0, y1), (cx + r - 0.004, cx + r, y0, y1), (cx - r, cx + r, y0, y0 + 0.004), (cx - r, cx + r, y1 - 0.004, y1)):
                b.box(x0, x1, q0, q1, z, a.H + 0.002, METAL)
            y = (y1 + d) / 2
            b.cyl((cx, y, a.H), (cx, y, a.H + 0.03), 0.026, METAL)
            arc = [(cx, y, a.H + 0.02), (cx, y, a.H + 0.24)] + [(cx, y - 0.075 + 0.075 * math.cos(t), a.H + 0.24 + 0.075 * math.sin(t)) for t in [math.pi * k / 8 for k in range(1, 9)]] + [(cx, y - 0.15, a.H + 0.19)]
            b.tube(arc, 0.011, METAL)
        else:
            b.box(cx - r, cx + r, y0, y1, a.H - top, a.H + 0.004, ("vidro", "#0B0C0E"))
            b.box(cx - r, cx + r, y0, y1, a.H - top, a.H + 0.002, ("plastico", "#131416"))
            for sx in (-1, 1):
                for sy in (-1, 1):
                    c = (cx + sx * r * 0.5, (y0 + y1) / 2 + sy * (y1 - y0) * 0.24)
                    b.cyl((*c, a.H + 0.004), (*c, a.H + 0.014), 0.05, DARK)
                    for k in range(4):
                        with b.at(shift(*c, a.H + 0.018) @ turn(90 * k)):
                            b.box(0.015, 0.085, -0.004, 0.004, 0, 0.012, DARK)
    else:
        b.box(-w - 0.01, w + 0.01, -d - over, d, a.H - top, a.H, stone, 0.004)


def mesa(b, a):
    w, d, h, t = a.W, a.D, a.H, 0.03
    if a.style == "redonda":
        r = min(w, d) / 2
        b.lathe([(0, h - t), (r - 0.01, h - t), (r, h - t / 2), (r - 0.006, h), (0, h)], a.main, 48)
        b.lathe([(r * 0.5, 0), (r * 0.5, 0.02), (0.05, 0.05), (0.035, h * 0.5), (0.06, h - t)], a.side if a.side != ("madeira_pintada", None) else a.main, 28)
        return
    b.box(-w / 2, w / 2, -d / 2, d / 2, h - t, h, a.main, 0.006)
    if a.style == "industrial":
        for s in (-1, 1):
            x = s * (w / 2 - 0.12)
            for y in (-d / 2 + 0.05, d / 2 - 0.05):
                b.box(x - 0.02, x + 0.02, y - 0.02, y + 0.02, 0, h - t, DARK, 0.003)
            b.box(x - 0.02, x + 0.02, -d / 2 + 0.07, d / 2 - 0.07, 0.02, 0.06, DARK, 0.003)
        b.box(-w / 2 + 0.14, w / 2 - 0.14, -0.015, 0.015, h * 0.4, h * 0.4 + 0.03, DARK, 0.003)
        return
    _legs(b, w, d, h - t, a.main, 0.055, 0.03, 0.7, 16 if a.style == "palito" else 0)
    for s in (-1, 1):
        b.box(-w / 2 + 0.085, w / 2 - 0.085, s * (d / 2 - 0.05), s * (d / 2 - 0.07), h - t - 0.08, h - t, a.main, 0.002)
        b.box(s * (w / 2 - 0.05), s * (w / 2 - 0.07), -d / 2 + 0.085, d / 2 - 0.085, h - t - 0.08, h - t, a.main, 0.002)
    if a.style == "escrivaninha":
        for i in range(3):
            z = h - t - 0.12 - 0.15 * i
            b.box(w / 2 - 0.44, w / 2 - 0.09, -d / 2 + 0.05, d / 2 - 0.08, z - 0.03, z + 0.115, a.main, 0.004)
            _pull(b, w / 2 - 0.265, -d / 2 + 0.05, z + 0.045)


def cadeira(b, a):
    w, d, h, s = a.W, a.D, a.H, 0.45 * a.H / 0.88
    soft = a.second or ("tecido", None)
    if a.style == "banqueta":
        b.lathe([(0, h - 0.05), (w / 2 - 0.01, h - 0.05), (w / 2, h - 0.025), (w / 2 - 0.012, h), (0, h)], a.main, 32)
        for k in range(4):
            t = math.pi / 4 + math.pi / 2 * k
            b.cyl((w * 0.46 * math.cos(t), w * 0.46 * math.sin(t), 0), (w * 0.30 * math.cos(t), w * 0.30 * math.sin(t), h - 0.05), 0.014, a.main, 0.017, seg=14)
            u = t + math.pi / 2
            b.cyl((w * 0.40 * math.cos(t), w * 0.40 * math.sin(t), h * 0.32), (w * 0.40 * math.cos(u), w * 0.40 * math.sin(u), h * 0.32), 0.009, a.main, seg=10)
        return
    if a.style == "escritorio":
        for k in range(5):
            t = 2 * math.pi * k / 5
            e = (0.28 * math.cos(t), 0.28 * math.sin(t))
            b.cyl((0, 0, 0.11), (*e, 0.075), 0.025, DARK, 0.016)
            b.cyl((e[0] - 0.018 * math.sin(t), e[1] + 0.018 * math.cos(t), 0.028), (e[0] + 0.018 * math.sin(t), e[1] - 0.018 * math.cos(t), 0.028), 0.028, RUBBER)
        b.cyl((0, 0, 0.09), (0, 0, s - 0.06), 0.026, METAL)
        b.box(-w / 2 + 0.02, w / 2 - 0.02, -d / 2, d / 2 - 0.05, s - 0.06, s + 0.02, soft, 0.03)
        b.box(-0.03, 0.03, d / 2 - 0.05, d / 2 - 0.02, s - 0.05, s + 0.25, DARK, 0.005)
        with b.at(shift(0, d / 2 - 0.05, s + 0.12) @ turn(-8, "X")):
            b.box(-w / 2 + 0.03, w / 2 - 0.03, -0.03, 0.03, 0, h - s - 0.12, soft, 0.025)
        for q in (-1, 1):
            b.box(q * (w / 2), q * (w / 2 - 0.05), -d / 2 + 0.1, d / 2 - 0.12, s + 0.18, s + 0.21, DARK, 0.01)
            b.box(q * (w / 2), q * (w / 2 - 0.03), -0.04, 0.02, s - 0.03, s + 0.18, DARK, 0.005)
        return
    _legs(b, w, d, s - 0.03, a.main, 0.036, 0.01)
    b.box(-w / 2, w / 2, -d / 2, d / 2 - 0.0, s - 0.03, s, a.main, 0.008)
    if a.style == "estofada":
        b.box(-w / 2 + 0.01, w / 2 - 0.01, -d / 2 + 0.005, d / 2 - 0.045, s, s + 0.05, soft, 0.018)
    with b.at(shift(0, d / 2 - 0.028, s) @ turn(-7, "X")):
        for q in (-1, 1):
            b.box(q * (w / 2 - 0.01), q * (w / 2 - 0.046), -0.016, 0.016, -0.02, h - s, a.main, 0.005)
        if a.style == "estofada":
            b.box(-w / 2 + 0.046, w / 2 - 0.046, -0.03, 0.018, 0.12, h - s - 0.02, soft, 0.016)
        else:
            for k in range(3):
                z = (h - s) * (0.32 + 0.27 * k)
                b.box(-w / 2 + 0.044, w / 2 - 0.044, -0.008, 0.008, z, z + 0.05, a.main, 0.004)


def sofa(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    arm, seat = 0.16, 0.42
    n = a.n or max(1, round((a.W - 0.32) / 0.65))
    b.box(-w, w, -d + 0.02, d, 0.10, 0.26, a.main, 0.02)
    b.box(-w + arm, w - arm, d - 0.20, d, 0.26, h - 0.04, a.main, 0.04)
    for s in (-1, 1):
        b.box(s * w, s * (w - arm), -d, d, 0.10, h * 0.74, a.main, 0.045)
        for y in (-d + 0.08, d - 0.08):
            b.cyl((s * (w - 0.08), y, 0), (s * (w - 0.08), y, 0.10), 0.016, a.side, 0.024)
    span = 2 * (w - arm)
    for i in range(n):
        x0, x1 = -w + arm + span * i / n + 0.004, -w + arm + span * (i + 1) / n - 0.004
        b.box(x0, x1, -d - 0.01, d - 0.20, 0.26, seat, a.main, 0.04)
        with b.at(shift(0, d - 0.21, seat - 0.01) @ turn(-10, "X")):
            b.box(x0, x1, -0.15, 0.0, 0, h - seat + 0.02, a.second or a.main, 0.05)


def cama(b, a):
    w, d = a.W / 2, a.D / 2
    sheet, cover = ("tecido", "#F4F2EE"), a.second or ("tecido", "#5F7A8C")
    b.box(-w, w, -d, d, 0.12, 0.30, a.main, 0.01)
    b.box(-w - 0.03, w + 0.03, d, d + 0.06, 0, a.H, a.main, 0.015)
    _legs(b, a.W, a.D, 0.12, a.main, 0.07, 0.02)
    b.box(-w + 0.02, w - 0.02, -d + 0.02, d - 0.01, 0.30, 0.52, sheet, 0.045)
    b.box(-w - 0.01, w + 0.01, -d - 0.01, d * 0.42, 0.33, 0.56, cover, 0.05)
    b.box(-w - 0.005, w + 0.005, d * 0.42 - 0.16, d * 0.42 + 0.02, 0.36, 0.575, sheet, 0.03)
    n = 2 if a.W > 1.2 else 1
    for i in range(n):
        c = 0 if n == 1 else (-1 if i == 0 else 1) * w * 0.5
        r = min(0.33, w * (0.45 if n == 2 else 0.8))
        with b.at(shift(c, d - 0.24, 0.52) @ turn(12, "X")):
            b.box(-r, r, -0.2, 0.2, 0, 0.13, sheet, 0.055)


def luminaria(b, a):
    h, r = a.H, a.W / 2
    shade = a.second or ("tecido", "#EFE3CB")
    if a.style == "pendente":
        b.cyl((0, 0, h * 0.5), (0, 0, h), 0.004, DARK, seg=8)
        b.lathe([(r, 0.0), (r * 0.92, h * 0.14), (r * 0.35, h * 0.32), (0.03, h * 0.38), (0.025, h * 0.5)], a.main, 36)
        b.lathe([(0.02, h * 0.36), (r * 0.33, h * 0.31), (r * 0.90, h * 0.14), (r * 0.985, 0.0)], ("plastico", "#F7F3EA"), 36)
        b.ball((0, 0, h * 0.12), 0.05, "luz")
        return
    k = 0.24 if h < 1 else 0.17
    b.lathe([(0, 0), (r * 0.62, 0), (r * 0.62, 0.012), (r * 0.2, 0.03), (0.012, 0.045), (0.010, h * (1 - k))], a.main, 32)
    b.lathe([(r, h * (1 - k * 1.25)), (r * 0.68, h)], shade, 40)
    b.lathe([(r * 0.67, h - 0.002), (r * 0.985, h * (1 - k * 1.25))], shade, 40)
    b.ball((0, 0, h * (1 - k * 0.7)), min(0.045, r * 0.3), "luz")


# ------------------------------------------------------------------ mecânica


def engrenagem(b, a):
    """Deitada, eixo Z. W é o diâmetro externo; módulo = W / (dentes + 2), igual para engrenar."""
    n = a.n or 20
    m = a.W / (n + 2)
    pitch, ra, rf = m * n / 2, a.W / 2, m * (n - 2.5) / 2
    base = pitch * math.cos(math.radians(20))
    inv = lambda t: math.tan(t) - t
    half0 = math.pi / (2 * n) * 0.97 + inv(math.radians(20))
    ring = []
    for k in range(n):
        c = 2 * math.pi * k / n
        side = []
        for i in range(5):
            r = max(rf, base) + (ra - max(rf, base)) * i / 4
            t = math.acos(min(1, base / r))
            side.append((r, max(0.02 / n, half0 - inv(t))))
        foot = rf < base * 0.999  # com muitos dentes o pé já está na evolvente
        if foot:
            ring.append((rf, c - side[0][1]))
        ring += [(r, c - q) for r, q in side] + [(r, c + q) for r, q in reversed(side)]
        if foot:
            ring.append((rf, c + side[0][1]))
    outer = [(r * math.cos(t), r * math.sin(t)) for r, t in ring]
    hole = max(a.W * 0.06, 0.0015)
    hub, count, h = max(hole * 1.9, a.W * 0.12), len(outer), a.H
    # O furo anda por igual: pé e flanco do dente têm o mesmo ângulo e dariam face sem área.
    turn0 = ring[0][1]
    inner = [(hole * math.cos(turn0 + 2 * math.pi * i / count), hole * math.sin(turn0 + 2 * math.pi * i / count)) for i in range(count)]
    p = [(x, y, z) for z in (0, h) for x, y in outer] + [(x, y, z) for z in (0, h) for x, y in inner]
    f = []
    for i in range(count):
        j = (i + 1) % count
        f += [(i, j, count + j, count + i), (count + i, count + j, 3 * count + j, 3 * count + i), (j, i, 2 * count + i, 2 * count + j), (2 * count + j, 2 * count + i, 3 * count + i, 3 * count + j)]
    # O cubo sobra dos dois lados; a engrenagem sobe para a base dele ficar no chão.
    with b.at(shift(0, 0, h * 0.35)):
        b.add(p, f, a.main)
        for lo, hi in ((h, h * 1.35), (-h * 0.35, 0)):
            b.lathe([(hole, lo), (hub, lo), (hub, hi), (hole, hi)], a.main, 28, smooth=False, close=True)


def _hex(r):
    return [(r * math.cos(math.pi / 3 * k), r * math.sin(math.pi / 3 * k)) for k in range(6)]


def _thread(b, r, z0, z1, mat, pitch=None):
    """Rosca visual: crista triangular em hélice."""
    pitch = pitch or r * 0.3
    seg = 20
    steps = max(1, int((z1 - z0 - pitch) / pitch * seg))
    p, f = [], []
    for i in range(steps + 1):
        t, z = 2 * math.pi * i / seg, z0 + pitch * i / seg
        for q, dz in ((r * 0.86, 0), (r, pitch * 0.5), (r * 0.86, pitch * 0.98)):
            p.append((q * math.cos(t), q * math.sin(t), z + dz))
    for i in range(steps):
        k = 3 * i
        f += [(k, k + 3, k + 4, k + 1), (k + 1, k + 4, k + 5, k + 2)]
    b.add(p, f, mat)


def parafuso(b, a):
    """Em pé, cabeça em cima; W é o diâmetro da rosca."""
    r, h = a.W / 2, a.H
    head = a.W * 0.68
    b.cyl((0, 0, 0), (0, 0, h - head), r * 0.87, a.main, seg=20)
    _thread(b, r, 0, (h - head) * (0.95 if h < a.W * 5 else 0.65), a.main)
    if a.style == "allen":
        b.cyl((0, 0, h - head), (0, 0, h), r * 1.5, a.main, seg=32)
        b.prism(_hex(r * 0.8), h - 0.0005, h + 0.0002, ("plastico", "#0E0E10"))
    elif a.style == "fenda":
        b.lathe([(r * 1.7, h - head * 0.7), (r * 1.65, h - head * 0.35), (r * 1.1, h - head * 0.05), (0, h)], a.main, 32)
        b.box(-r * 1.5, r * 1.5, -r * 0.13, r * 0.13, h - head * 0.25, h + r * 0.01, ("plastico", "#0E0E10"))
    else:
        b.prism(_hex(r * 1.8), h - head, h, a.main)
        b.lathe([(r * 1.62, h), (r * 1.5, h + head * 0.08), (0, h + head * 0.08)], a.main, 32)


def porca(b, a):
    r, hole = a.W / 2, a.W * 0.27
    outer = []
    for k in range(6):
        p, q = _hex(r)[k], _hex(r)[(k + 1) % 6]
        outer += [(p[0] + (q[0] - p[0]) * i / 4, p[1] + (q[1] - p[1]) * i / 4) for i in range(4)]
    n = len(outer)
    inner = [(hole * x / math.hypot(x, y), hole * y / math.hypot(x, y)) for x, y in outer]
    p = [(x, y, z) for z in (0, a.H) for x, y in outer] + [(x, y, z) for z in (0, a.H) for x, y in inner]
    f = []
    for i in range(n):
        j = (i + 1) % n
        f += [(i, j, n + j, n + i), (n + i, n + j, 3 * n + j, 3 * n + i), (j, i, 2 * n + i, 2 * n + j), (2 * n + j, 2 * n + i, 3 * n + i, 3 * n + j)]
    b.add(p, f, a.main)


def tubo(b, a):
    """Reto em X, ou por pontos em path_m; flange nas pontas e luva nas curvas."""
    r = a.H / 2
    path = a.path or [(-a.W / 2, 0, r), (a.W / 2, 0, r)]
    b.tube(path, r, a.main, 20)
    from mathutils import Vector

    q = [Vector(p) for p in path]
    for end, near in ((q[0], q[1]), (q[-1], q[-2])):
        d = (near - end).normalized()
        b.cyl(end, end + d * r * 0.5, r * 1.6, a.side, seg=24)
        side = d.orthogonal().normalized()
        for k in range(6):
            from mathutils import Matrix

            o = Matrix.Rotation(math.pi / 3 * k, 3, d) @ side * r * 1.32
            b.cyl(end + o - d * r * 0.08, end + o + d * r * 0.62, r * 0.13, DARK, seg=6)
    if a.style != "liso":
        for i in range(1, len(q) - 1):
            for other in (q[i - 1], q[i + 1]):
                d = (other - q[i]).normalized()
                if (other - q[i]).length > r * 3.4:
                    b.cyl(q[i] + d * r * 1.1, q[i] + d * r * 1.7, r * 1.18, a.side, seg=24)


def trelica(b, a):
    """Treliça de seção quadrada ao longo de X; style em_pe sobe em Z."""
    if a.style == "em_pe":
        with b.at(shift(0, 0, a.H / 2) @ turn(-90, "Y")):
            return trelica(b, _with(a, W=a.H, H=a.W, style="deitada", base=-a.W / 2))
    z0 = getattr(a, "base", 0.0)
    w, d, h = a.W / 2, a.D / 2, a.H
    r = max(0.004, min(a.D, h) * 0.06)
    n = max(1, round(a.W / max(a.D, h)))
    ys, zs = (-d + r, d - r), (z0 + r, z0 + h - r)
    for y in ys:
        for z in zs:
            b.cyl((-w, y, z), (w, y, z), r, a.main, seg=12)
    for i in range(n + 1):
        x = -w + r + (a.W - 2 * r) * i / n
        for p, q in (((x, ys[0], zs[0]), (x, ys[1], zs[0])), ((x, ys[0], zs[1]), (x, ys[1], zs[1])), ((x, ys[0], zs[0]), (x, ys[0], zs[1])), ((x, ys[1], zs[0]), (x, ys[1], zs[1]))):
            b.cyl(p, q, r * 0.6, a.main, seg=8)
    for i in range(n):
        x0, x1 = -w + r + (a.W - 2 * r) * i / n, -w + r + (a.W - 2 * r) * (i + 1) / n
        if i % 2:
            x0, x1 = x1, x0
        for y in ys:
            b.cyl((x0, y, zs[0]), (x1, y, zs[1]), r * 0.6, a.main, seg=8)
        for z in zs:
            b.cyl((x0, ys[0], z), (x1, ys[1], z), r * 0.6, a.main, seg=8)


def roda(b, a):
    """Em pé, girando no eixo X; W largura, H diâmetro. Base no chão."""
    r, w = a.H / 2, a.W / 2
    with b.at(shift(0, 0, r) @ turn(90, "Y")):
        if a.style == "madeira":
            b.lathe([(r * 0.86, -w), (r * 0.97, -w), (r * 0.97, w), (r * 0.86, w)], a.main, 48, smooth=False, close=True)
            b.lathe([(r * 0.97, -w), (r, -w), (r, w), (r * 0.97, w)], DARK, 48, smooth=False, close=True)
            b.cyl((0, 0, -w * 1.7), (0, 0, w * 1.7), r * 0.15, a.main, seg=24)
            for k in range(a.n or 10):
                t = 2 * math.pi * k / (a.n or 10)
                b.cyl((r * 0.12 * math.cos(t), r * 0.12 * math.sin(t), 0), (r * 0.88 * math.cos(t), r * 0.88 * math.sin(t), 0), r * 0.045, a.main, seg=10)
            return
        if a.style == "bicicleta":
            b.lathe([(r - w * 1.7 + w * 0.85 * (1 - math.cos(t)), -w * math.sin(t)) for t in [2 * math.pi * k / 14 for k in range(14)]], RUBBER, 64, close=True)
            b.lathe([(r - w * 3.0, -w * 0.8), (r - w * 1.5, -w * 0.8), (r - w * 1.5, w * 0.8), (r - w * 3.0, w * 0.8)], a.main, 64, smooth=False, close=True)
            b.cyl((0, 0, -w * 2.4), (0, 0, w * 2.4), w * 0.8, a.main)
            n = a.n or 28
            for k in range(n):
                t = 2 * math.pi * k / n
                s = 1 if k % 2 else -1
                b.cyl((w * 0.7 * math.cos(t + s * 0.9), w * 0.7 * math.sin(t + s * 0.9), s * w * 2), ((r - w * 2.8) * math.cos(t), (r - w * 2.8) * math.sin(t), 0), 0.0012, a.main, seg=4)
            return
        rim = r * 0.64
        b.lathe([(rim, -w * 0.92), (r * 0.80, -w), (r * 0.95, -w * 0.90), (r, -w * 0.68), (r, w * 0.68), (r * 0.95, w * 0.90), (r * 0.80, w), (rim, w * 0.92)], RUBBER, 56, close=True)
        grooves = 44
        for k in range(grooves):
            with b.at(turn(360 * k / grooves)):
                for s in (-1, 1):
                    b.box(r * 0.985, r * 1.008, -r * 0.028, r * 0.028, s * w * 0.12, s * w * 0.78, RUBBER)
        b.lathe([(rim * 0.90, -w * 0.9), (rim * 1.02, -w * 0.94), (rim * 1.02, w * 0.94), (rim * 0.90, w * 0.9)], a.main, 48, close=True)
        n = a.n or 5
        for k in range(n):
            with b.at(turn(360 * k / n)):
                b.prism([(rim * 0.16, -rim * 0.15), (rim * 0.93, -rim * 0.09), (rim * 0.93, rim * 0.09), (rim * 0.16, rim * 0.15)], w * 0.42, w * 0.72, a.main)
        b.cyl((0, 0, -w * 0.4), (0, 0, w * 0.78), rim * 0.24, a.main, seg=28)
        for k in range(5):
            t = 2 * math.pi * k / 5 + 0.3
            b.cyl((rim * 0.14 * math.cos(t), rim * 0.14 * math.sin(t), w * 0.78), (rim * 0.14 * math.cos(t), rim * 0.14 * math.sin(t), w * 0.84), rim * 0.03, DARK, seg=6)
        b.cyl((0, 0, -w * 0.5), (0, 0, -w * 0.3), rim * 0.78, DARK, seg=32)


def mola(b, a):
    turns, wire = a.n or 8, max(0.0008, a.W * 0.07)
    r, h, seg = a.W / 2 - wire, a.H - 2 * wire, 20
    path = [(r * math.cos(2 * math.pi * i / seg), r * math.sin(2 * math.pi * i / seg), wire + h * min(1, max(0, (i / seg - 0.75) / max(0.5, turns - 1.5)))) for i in range(turns * seg + 1)]
    ring, p, f = 10, [], []
    from mathutils import Vector

    q = [Vector(x) for x in path]
    for i, c in enumerate(q):
        t = (q[min(i + 1, len(q) - 1)] - q[max(i - 1, 0)]).normalized()
        out = Vector((c.x, c.y, 0)).normalized()
        up = t.cross(out)
        p += [c + (out * math.cos(2 * math.pi * k / ring) + up * math.sin(2 * math.pi * k / ring)) * wire for k in range(ring)]
    for i in range(len(q) - 1):
        for k in range(ring):
            m = (k + 1) % ring
            f.append((i * ring + k, i * ring + m, (i + 1) * ring + m, (i + 1) * ring + k))
    f += [tuple(range(ring)), tuple(reversed(range((len(q) - 1) * ring, len(q) * ring)))]
    b.add(p, f, a.main, smooth=True)


def corrente(b, a):
    """Elos ao longo de X."""
    t = a.H * 0.17
    link = a.H * 1.45
    n = max(2, round(a.W / (link - 2 * t)))
    for i in range(n):
        x = -a.W / 2 + link / 2 + (a.W - link) * i / (n - 1)
        with b.at(shift(x, 0, a.H / 2) @ turn(90 * (i % 2), "X")):
            half, r = link / 2 - a.H / 2, a.H / 2 - t
            pts = [(half + r * math.cos(q), r * math.sin(q), 0) for q in [-math.pi / 2 + math.pi * k / 8 for k in range(9)]]
            pts += [(-half + r * math.cos(q), r * math.sin(q), 0) for q in [math.pi / 2 + math.pi * k / 8 for k in range(9)]]
            b.tube(pts + [pts[0], pts[1]], t, a.main, 10)


def esteira(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    r = min(0.09, h * 0.2)
    z = h - r
    arc = [(w - r + r * math.sin(t), z + r * math.cos(t)) for t in [math.pi * k / 10 for k in range(11)]]
    b.prism(arc + [(-x, 2 * z - q) for x, q in arc], -d + 0.04, d - 0.04, RUBBER, "y", smooth=False)
    for s in (-1, 1):
        b.box(-w + r * 0.4, w - r * 0.4, s * d, s * (d - 0.035), z - r * 0.7, h + 0.02, a.main, 0.005)
    n = max(2, round(a.W / 1.4) + 1)
    for i in range(n):
        x = -w + 0.15 + (a.W - 0.3) * i / (n - 1)
        for s in (-1, 1):
            b.box(x - 0.03, x + 0.03, s * (d - 0.002), s * (d - 0.062), 0, z - r * 0.5, a.main, 0.004)
        b.box(x - 0.02, x + 0.02, -d + 0.06, d - 0.06, h * 0.25, h * 0.25 + 0.04, a.main, 0.004)


def pistao(b, a):
    """Em pé; count de 0 a 100 é quanto a haste está para fora."""
    r, h = a.W / 2, a.H
    body = h * 0.55
    out = (0.75 if a.n is None else min(100, a.n) / 100) * (h - body - r * 1.4)
    b.cyl((0, 0, r * 0.7), (0, 0, body), r, a.main, seg=28)
    for z in (r * 0.7, body - r * 0.35):
        b.cyl((0, 0, z), (0, 0, z + r * 0.35), r * 1.12, a.side, seg=28)
    b.cyl((0, 0, body), (0, 0, body + out + r * 0.8), r * 0.42, METAL, seg=24)
    for z in (r * 0.45, body + out + r * 0.95):
        b.cyl((-r * 0.5, 0, z), (r * 0.5, 0, z), r * 0.5, a.side, seg=24)
        b.cyl((-r * 0.55, 0, z), (r * 0.55, 0, z), r * 0.22, DARK, seg=16)


def tanque(b, a):
    r = min(a.W, a.D) / 2
    if a.style == "deitado":
        L, z = a.W / 2 - r * 0.35, a.H - r
        with b.at(shift(0, 0, z) @ turn(90, "Y")):
            b.lathe([(0, -L - r * 0.35), (r * 0.55, -L - r * 0.28), (r * 0.9, -L - r * 0.1), (r, -L), (r, L), (r * 0.9, L + r * 0.1), (r * 0.55, L + r * 0.28), (0, L + r * 0.35)], a.main, 48)
            for k in (-0.6, 0.6):
                b.cyl((0, 0, k * L - 0.03), (0, 0, k * L + 0.03), r * 1.015, a.side, seg=48)
        for s in (-1, 1):
            b.box(s * L * 0.6 - 0.06, s * L * 0.6 + 0.06, -r * 0.7, r * 0.7, 0, z - r * 0.55, a.side, 0.008)
        b.cyl((0, 0, a.H - 0.02), (0, 0, a.H + r * 0.18), r * 0.25, a.side)
        return
    z0 = a.H * 0.10
    b.lathe([(0, z0 * 0.7), (r * 0.7, z0 * 0.8), (r, z0 * 1.4), (r, a.H * 0.86), (r * 0.85, a.H * 0.94), (r * 0.5, a.H * 0.985), (0, a.H)], a.main, 48)
    for k in range(4):
        t = math.pi / 4 + math.pi / 2 * k
        b.cyl((r * 0.85 * math.cos(t), r * 0.85 * math.sin(t), 0), (r * 0.85 * math.cos(t), r * 0.85 * math.sin(t), z0 * 1.8), r * 0.07, a.side)
    for q in (0.3, 0.6):
        b.cyl((0, 0, a.H * q - 0.02), (0, 0, a.H * q + 0.02), r * 1.012, a.side, seg=48)
    if a.H > 1.5:
        for s in (-1, 1):
            b.cyl((s * 0.2, -r - 0.09, 0.2), (s * 0.2, -r - 0.09, a.H * 0.95), 0.014, a.side, seg=10)
        for i in range(int((a.H * 0.95 - 0.3) / 0.3)):
            b.cyl((-0.2, -r - 0.09, 0.4 + 0.3 * i), (0.2, -r - 0.09, 0.4 + 0.3 * i), 0.011, a.side, seg=8)


def motor(b, a):
    """Motor elétrico, eixo saindo para +X."""
    r = a.H * 0.46
    L, z = a.W * 0.80, a.H - r
    x0 = -a.W / 2
    b.cyl((x0 + L * 0.12, 0, z), (x0 + L * 0.88, 0, z), r * 0.88, a.main, seg=40)
    n = 28
    for k in range(n):
        with b.at(shift(0, 0, z) @ turn(360 * k / n, "X")):
            b.box(x0 + L * 0.13, x0 + L * 0.87, -r * 0.02, r * 0.02, r * 0.86, r, a.main)
    for p, q in ((0, 0.13), (0.87, 1.0)):
        b.cyl((x0 + L * p, 0, z), (x0 + L * q, 0, z), r * 0.98, a.main, seg=40)
    b.cyl((x0 + L, 0, z), (a.W / 2, 0, z), r * 0.16, METAL, seg=20)
    b.box(x0 + L * 0.32, x0 + L * 0.66, -r * 0.4, r * 0.4, z + r * 0.85, z + r * 1.28, a.side, 0.01)
    b.box(x0 + L * 0.15, x0 + L * 0.85, -r, r, 0, a.H * 0.05, a.main, 0.004)
    for s in (-1, 1):
        b.box(x0 + L * 0.2, x0 + L * 0.8, s * r * 0.45, s * r * 0.65, 0, z - r * 0.4, a.main)


def helice(b, a):
    """Pás no plano XY, eixo Z; W é o diâmetro."""
    n, r, h = a.n or 3, a.W / 2, a.H
    hub = r * 0.13
    b.lathe([(0, 0), (hub, 0), (hub, h * 0.6), (hub * 0.75, h * 0.9), (0, h)], a.side, 28)
    for k in range(n):
        with b.at(shift(0, 0, h * 0.35) @ turn(360 * k / n)):
            p, f, m = [], [], 9
            for i in range(m):
                q = i / (m - 1)
                x = hub * 0.8 + (r - hub * 0.8) * q
                c = r * (0.10 + 0.14 * math.sin(math.pi * min(1, q * 1.05) ** 0.8)) * (1 - 0.45 * q**4)
                t = math.radians(38 - 24 * q)
                for u, v in ((-0.5, 0), (-0.2, 0.09), (0.15, 0.08), (0.5, 0), (0.15, -0.02), (-0.2, -0.03)):
                    p.append((x, (u * math.cos(t) - v * math.sin(t)) * c, (u * math.sin(t) + v * math.cos(t)) * c))
            for i in range(m - 1):
                f += [(6 * i + j, 6 * i + (j + 1) % 6, 6 * i + 6 + (j + 1) % 6, 6 * i + 6 + j) for j in range(6)]
            f += [tuple(reversed(range(6))), tuple(range(6 * (m - 1), 6 * m))]
            b.add(p, [g[::-1] for g in f], a.main, smooth=True)


def asa(b, a):
    """Asa ou aleta: raiz em x=0, ponta em +X; D é a corda, H a espessura."""
    p, f, m, k = [], [], 7, 14
    prof = []
    for i in range(k):
        t = 2 * math.pi * i / k
        x = 0.5 * (1 + math.cos(t))
        y = 0.6 * (0.2969 * math.sqrt(x) - 0.126 * x - 0.3516 * x**2 + 0.2843 * x**3 - 0.1036 * x**4) / 0.06
        prof.append((x, y if math.sin(t) >= 0 else -y * 0.6))
    top = max(q for _, q in prof) - min(q for _, q in prof)
    for i in range(m):
        q = i / (m - 1)
        chord, sweep = a.D * (1 - 0.55 * q), a.D * 0.42 * q
        for x, y in prof:
            p.append((a.W * q, -a.D / 2 + sweep + x * chord, a.H * 0.5 + y * a.H / top * (1 - 0.5 * q) + a.W * 0.03 * q))
    for i in range(m - 1):
        f += [(k * i + j, k * i + (j + 1) % k, k * i + k + (j + 1) % k, k * i + k + j) for j in range(k)]
    f += [tuple(reversed(range(k))), tuple(range(k * (m - 1), k * m))]
    b.add(p, f, a.main, smooth=False)


# ------------------------------------------------------------------ tecnologia, carga e trilho


def painel(b, a):
    w, d, h = a.W / 2, a.D, a.H
    if a.style == "solar":
        with b.at(shift(0, 0, h * 0.35) @ turn(25, "X")):
            b.box(-w, w, -d / 2, d / 2, 0, 0.035, METAL, 0.004)
            nx, ny = max(2, round(a.W / 0.17)), max(2, round(d / 0.17))
            for i in range(nx):
                for j in range(ny):
                    b.box(-w + 0.02 + (a.W - 0.04) * i / nx + 0.002, -w + 0.02 + (a.W - 0.04) * (i + 1) / nx - 0.002, -d / 2 + 0.02 + (d - 0.04) * j / ny + 0.002, -d / 2 + 0.02 + (d - 0.04) * (j + 1) / ny - 0.002, 0.034, 0.038, ("plastico", "#10224A"))
            b.box(-w + 0.02, w - 0.02, -d / 2 + 0.02, d / 2 - 0.02, 0.034, 0.036, ("plastico", "#8E9BB3"))
        for s in (-1, 1):
            b.cyl((s * w * 0.7, 0, 0), (s * w * 0.7, 0, h * 0.36), 0.02, METAL)
        return
    if a.style == "scifi":
        t = d
        b.box(-w, w, -t / 2, t / 2, 0, h, a.main, 0.01)
        nx, nz = max(1, round(a.W / 0.8)), max(1, round(h / 0.7))
        for i in range(nx):
            for j in range(nz):
                x0, x1 = -w + a.W * i / nx + 0.03, -w + a.W * (i + 1) / nx - 0.03
                z0, z1 = h * j / nz + 0.03, h * (j + 1) / nz - 0.03
                c = min(0.1, (x1 - x0) * 0.2)
                b.prism([(x0 + c, z0), (x1, z0), (x1, z1 - c), (x1 - c, z1), (x0, z1), (x0, z0 + c)], -t / 2 - 0.025, -t / 2, a.second or a.main, "y")
                if (i + j) % 2 == 0:
                    b.box(x0 + c, x1 - c, -t / 2 - 0.031, -t / 2 - 0.025, z0 + 0.06, z0 + 0.085, "luz_azul")
                else:
                    for k in range(5):
                        b.box(x0 + 0.08, x1 - 0.08, -t / 2 - 0.034, -t / 2 - 0.025, z0 + 0.10 + 0.04 * k, z0 + 0.12 + 0.04 * k, DARK)
        return
    # console de botões, com tampo inclinado
    b.prism([(-d / 2, 0), (d / 2, 0), (d / 2, h), (d * 0.1, h), (-d / 2, h * 0.66)], -w, w, a.main, "x")
    slope = math.degrees(math.atan2(h * 0.34, d * 0.6))
    with b.at(shift(0, -d / 2, h * 0.66) @ turn(slope, "X")):
        L = math.hypot(d * 0.6, h * 0.34)
        b.box(-w * 0.92, w * 0.10, L * 0.12, L * 0.88, 0, 0.012, DARK, 0.004)
        b.box(-w * 0.88, w * 0.06, L * 0.17, L * 0.83, 0.012, 0.014, ("luz_azul", "#2E86B8"))
        colors = ("#D23B2E", "#E8B428", "#39A85A", "#3C78C8", "#E9E9E6")
        for i in range(4):
            for j in range(3):
                x, y = w * (0.24 + 0.2 * i), L * (0.24 + 0.26 * j)
                b.cyl((x, y, 0), (x, y, 0.018), min(0.018, w * 0.07), ("plastico", colors[(i * 2 + j) % 5]), seg=16)


def antena(b, a):
    r, h = a.W / 2, a.H
    b.cyl((0, 0, 0), (0, 0, h - r), 0.03 + r * 0.05, a.side, 0.02 + r * 0.03)
    if a.style == "torre":
        for i in range(4):
            z = h * (0.55 + 0.12 * i)
            b.cyl((-r * (1 - 0.2 * i), 0, z), (r * (1 - 0.2 * i), 0, z), 0.012, a.main, seg=8)
        b.cyl((0, 0, h - r), (0, 0, h), 0.012, a.main)
        b.ball((0, 0, h), 0.035, "luz_vermelha")
        return
    with b.at(shift(0, 0, h - r) @ turn(50, "X")):
        dish = [(r * q, r * 0.32 * q * q) for q in [i / 8 for i in range(9)]]
        b.lathe(dish + [(x * 0.99, z + r * 0.02) for x, z in dish[::-1]], a.main, 48)
        for k in range(3):
            t = 2 * math.pi * k / 3
            b.cyl((r * 0.7 * math.cos(t), r * 0.7 * math.sin(t), r * 0.17), (0, 0, r * 0.8), r * 0.015, a.side, seg=8)
        b.cyl((0, 0, r * 0.74), (0, 0, r * 0.9), r * 0.07, a.side)


def container(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    t, n = 0.036, max(4, round(a.W / 0.28))
    b.box(-w, w, -d, d, 0, 0.15, a.main)
    b.box(-w, w, -d, d, h - 0.06, h, a.main)
    for s in (-1, 1):
        pts = []
        for i in range(n):
            x = -w + 0.06 + (a.W - 0.12) * i / n
            q = (a.W - 0.12) / n
            pts += [(x, 0), (x + q * 0.32, 0), (x + q * 0.5, t), (x + q * 0.82, t)]
        pts.append((w - 0.06, 0))
        for (x0, e0), (x1, e1) in zip(pts, pts[1:]):
            y0, y1 = s * (d - 0.015 - e0), s * (d - 0.015 - e1)
            quad = [(x0, y0, 0.15), (x1, y1, 0.15), (x1, y1, h - 0.06), (x0, y0, h - 0.06)]
            b.add(quad, [(0, 1, 2, 3) if s < 0 else (3, 2, 1, 0)], a.main)
            b.add([(p[0], p[1] - s * 0.004, p[2]) for p in quad], [(3, 2, 1, 0) if s < 0 else (0, 1, 2, 3)], a.main)
        for y in (-1, 1):
            b.box(s * w, s * (w - 0.09), y * d, y * (d - 0.09), 0, h, a.main, 0.006)
    b.box(-w + 0.02, -w + 0.05, -d + 0.09, d - 0.09, 0.15, h - 0.06, a.main)
    b.box(w - 0.05, w - 0.02, -d + 0.09, -0.005, 0.15, h - 0.06, a.main, 0.004)
    b.box(w - 0.05, w - 0.02, 0.005, d - 0.09, 0.15, h - 0.06, a.main, 0.004)
    for y in (-0.62, -0.28, 0.28, 0.62):
        b.cyl((w, y * d, 0.10), (w, y * d, h - 0.03), 0.017, METAL, seg=10)
        b.box(w, w + 0.03, y * d - 0.02, y * d + 0.16, h * 0.42, h * 0.42 + 0.03, METAL, 0.003)


def caixa(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    if a.style == "barril":
        r = w
        prof = [(r * (0.84 + 0.16 * math.sin(math.pi * k / 10)), h * k / 10) for k in range(11)]
        b.lathe([(0, 0.02)] + [(prof[0][0], 0.0)] + prof[1:-1] + [(prof[-1][0], h), (prof[-1][0] * 0.93, h), (prof[-1][0] * 0.93, h - 0.03), (0, h - 0.03)], a.main, 28, smooth=False)
        for q in (0.06, 0.28, 0.72, 0.94):
            rr = r * (0.84 + 0.16 * math.sin(math.pi * q)) + 0.004
            b.lathe([(rr * 0.985, h * q - h * 0.025), (rr, h * q - h * 0.025), (rr, h * q + h * 0.025), (rr * 0.985, h * q + h * 0.025)], DARK, 28, smooth=False, close=True)
        return
    if a.style == "tambor":
        r = w
        b.lathe([(0, 0.01), (r * 0.96, 0.01), (r, 0), (r, h * 0.33), (r * 1.03, h * 0.345), (r, h * 0.36), (r, h * 0.65), (r * 1.03, h * 0.665), (r, h * 0.68), (r, h), (r * 0.96, h), (r * 0.96, h - 0.015), (0, h - 0.015)], a.main, 44, smooth=False)
        b.cyl((r * 0.6, 0, h - 0.015), (r * 0.6, 0, h - 0.003), 0.03, METAL)
        return
    if a.style == "papelao":
        b.box(-w, w, -d, d, 0, h, ("couro", "#B08A5B"))
        b.box(-0.03, 0.03, -d - 0.0008, d + 0.0008, -0.0, h + 0.0008, ("plastico", "#C9B184"))
        return
    if a.style == "palete":
        n = 7
        for i in range(n):
            y0 = -d + a.D * i / n + 0.012
            b.box(-w, w, y0, y0 + a.D / n - 0.024, h - 0.022, h, a.main, 0.003)
        for y in (-d, -0.05, d - 0.1):
            b.box(-w, w, y, y + 0.1, 0, 0.022, a.main, 0.003)
            for x in (-w, -0.07, w - 0.14):
                b.box(x, x + 0.14, y, y + 0.1, 0.022, h - 0.022, a.main, 0.003)
        return
    t = 0.018
    b.box(-w + t, w - t, -d + t, d - t, t, h - t, a.main)
    e = min(0.09, a.W * 0.14)
    for sx in (-1, 1):
        for sy in (-1, 1):
            b.box(sx * w, sx * (w - e), sy * d, sy * (d - t), 0, h, a.main, 0.003)
            b.box(sx * w, sx * (w - t), sy * (d - t), sy * (d - e), 0, h, a.main, 0.003)
    for z0, z1 in ((0, e), (h - e, h)):
        for s in (-1, 1):
            b.box(-w + e, w - e, s * d, s * (d - t), z0, z1, a.main, 0.003)
            b.box(s * w, s * (w - t), -d + e, d - e, z0, z1, a.main, 0.003)
    for s in (-1, 1):
        L = math.hypot(a.W - 2 * e, h - 2 * e)
        with b.at(shift(0, s * (d - t / 2), h / 2) @ turn(math.degrees(math.atan2(h - 2 * e, a.W - 2 * e)), "Y")):
            b.box(-L / 2, L / 2, -t * 0.4, t * 0.4, -e * 0.4, e * 0.4, a.main, 0.002)


def trilho(b, a):
    """Trecho de ferrovia ao longo de Y; bitola em W × 0,6."""
    n = max(1, round(a.D / 0.6))
    d = a.D / 2
    b.prism([(-a.W / 2 - 0.25, 0), (a.W / 2 + 0.25, 0), (a.W / 2, 0.14), (-a.W / 2, 0.14)], -d, d, a.second or ("asfalto", "#8A857C"), "y")
    for i in range(n):
        y = -d + a.D * (i + 0.5) / n
        b.box(-a.W / 2, a.W / 2, y - 0.12, y + 0.12, 0.10, 0.22, a.main, 0.01)
    for s in (-1, 1):
        x = s * a.W * 0.3
        b.prism([(x - 0.065, 0.22), (x + 0.065, 0.22), (x + 0.065, 0.235), (x + 0.012, 0.25), (x + 0.012, 0.33), (x + 0.035, 0.34), (x + 0.035, 0.37), (x - 0.035, 0.37), (x - 0.035, 0.34), (x - 0.012, 0.33), (x - 0.012, 0.25), (x - 0.065, 0.235)], -d, d, METAL, "y")


def _with(a, **changes):
    from .modules_build import Styled

    return Styled(a, **changes)


W, U = ("madeira", None), ("madeira_pintada", None)
PAINT = ("metal_pintado", None)
KINDS = {
    "estante": (estante, (0.9, 0.3, 1.9), ("vazia", "livros"), W, U, "estante; count = prateleiras"),
    "armario": (armario, (1.2, 0.55, 2.1), ("liso", "classico", "vidro", "gaveteiro"), U, DARK, "armário, guarda-roupa, cômoda ou balcão; count = portas ou gavetas"),
    "bancada": (bancada, (1.8, 0.6, 0.9), ("lisa", "gavetas", "pia", "fogao"), U, DARK, "bancada de cozinha com tampo"),
    "mesa": (mesa, (1.4, 0.8, 0.75), ("reta", "palito", "redonda", "industrial", "escrivaninha"), W, U, "mesa"),
    "cadeira": (cadeira, (0.45, 0.48, 0.88), ("ripas", "estofada", "banqueta", "escritorio"), W, U, "cadeira; frente para -Y"),
    "sofa": (sofa, (2.1, 0.9, 0.82), (), ("tecido", None), ("madeira_escura", None), "sofá ou poltrona; count = lugares"),
    "cama": (cama, (1.6, 2.0, 1.0), (), W, U, "cama com roupa de cama; cabeceira em +Y"),
    "luminaria": (luminaria, (0.34, 0.34, 0.55), ("mesa", "piso", "pendente"), ("latao", None), DARK, "abajur, luminária de piso ou pendente"),
    "engrenagem": (engrenagem, (0.1, 0.1, 0.02), (), METAL, METAL, "engrenagem de dentes evolventes, eixo Z; count = dentes"),
    "parafuso": (parafuso, (0.008, 0.008, 0.04), ("sextavado", "allen", "fenda"), METAL, METAL, "parafuso em pé, com rosca"),
    "porca": (porca, (0.015, 0.015, 0.0065), (), METAL, METAL, "porca sextavada"),
    "tubo": (tubo, (2.0, 0.1, 0.1), ("industrial", "liso"), METAL, DARK, "tubulação com flanges; path_m faz as curvas; H = diâmetro"),
    "trelica": (trelica, (3.0, 0.3, 0.3), ("deitada", "em_pe"), METAL, METAL, "treliça metálica"),
    "roda": (roda, (0.21, 0.64, 0.64), ("carro", "bicicleta", "madeira"), METAL, DARK, "roda em pé, eixo X; count = raios"),
    "mola": (mola, (0.04, 0.04, 0.1), (), METAL, METAL, "mola; count = voltas"),
    "corrente": (corrente, (1.0, 0.03, 0.03), (), METAL, METAL, "corrente em X"),
    "esteira": (esteira, (3.0, 0.7, 0.85), (), METAL, DARK, "esteira transportadora em X"),
    "pistao": (pistao, (0.08, 0.08, 0.6), (), PAINT, DARK, "cilindro hidráulico em pé; count = % estendido"),
    "tanque": (tanque, (1.4, 1.4, 2.6), ("em_pe", "deitado"), METAL, DARK, "tanque ou silo"),
    "motor": (motor, (0.42, 0.26, 0.28), (), ("metal_pintado", "#3F6E8C"), DARK, "motor elétrico, eixo em +X"),
    "helice": (helice, (1.0, 1.0, 0.16), (), METAL, DARK, "hélice ou rotor, eixo Z; count = pás"),
    "asa": (asa, (3.0, 1.2, 0.16), (), ("metal_pintado", "#E8EAEC"), DARK, "asa ou aleta, ponta em +X"),
    "painel": (painel, (1.2, 0.6, 1.0), ("console", "scifi", "solar"), ("metal_pintado", "#C9CDD2"), DARK, "console de botões, parede sci-fi ou painel solar"),
    "antena": (antena, (1.2, 1.2, 2.4), ("parabolica", "torre"), ("plastico", "#EEEFF0"), METAL, "antena"),
    "container": (container, (6.06, 2.44, 2.59), (), ("metal_pintado", "#B5452F"), METAL, "contêiner de carga"),
    "caixa": (caixa, (0.6, 0.6, 0.6), ("caixote", "barril", "tambor", "papelao", "palete"), W, DARK, "caixote, barril, tambor, caixa de papelão ou palete"),
    "trilho": (trilho, (2.4, 5.0, 0.37), (), ("madeira_escura", None), METAL, "trilho de trem, corre em Y"),
}

# (peça, estilo): (medida ou None, material ou None, material de apoio ou None)
STYLES = {
    ("caixa", "barril"): ((0.6, 0.6, 0.85), None, None),
    ("caixa", "tambor"): ((0.58, 0.58, 0.88), ("metal_pintado", None), None),
    ("caixa", "palete"): ((1.2, 1.0, 0.144), None, None),
    ("caixa", "papelao"): ((0.4, 0.3, 0.3), None, None),
    ("cadeira", "banqueta"): ((0.36, 0.36, 0.7), None, None),
    ("cadeira", "escritorio"): ((0.52, 0.52, 1.0), DARK, None),
    ("mesa", "redonda"): ((1.1, 1.1, 0.75), None, None),
    ("armario", "gaveteiro"): ((1.0, 0.48, 0.9), W, None),
    ("roda", "bicicleta"): ((0.045, 0.68, 0.68), None, None),
    ("roda", "madeira"): ((0.09, 0.95, 0.95), W, None),
    ("trelica", "em_pe"): ((0.3, 0.3, 3.0), None, None),
    ("tanque", "deitado"): ((2.8, 1.3, 1.7), None, None),
    ("painel", "scifi"): ((2.4, 0.15, 2.4), None, None),
    ("painel", "solar"): ((1.7, 1.0, 0.9), None, None),
    ("luminaria", "piso"): ((0.42, 0.42, 1.6), None, None),
    ("luminaria", "pendente"): ((0.38, 0.38, 0.9), None, None),
}
