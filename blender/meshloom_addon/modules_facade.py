"""Peças de prédio: fachada por vão e andar, estrutura, cobertura, revestimento, portas e equipamentos.

Mesmo contrato de modules_build: medidas reais, base em z=0, frente para -Y. Em `a`, além de W, D,
H, style, n, main, side e second, estas peças usam floors (andares) e text (letreiro).
"""

import math
import random

from .buildkit import shift, turn

GLASS, DARK_GLASS, METAL, DARK = "vidro", "vidro_escuro", "metal", "metal_escuro"
CONCRETE, WHITE = ("concreto", None), ("reboco", "#F4F2EC")


def _pane(b, x0, x1, z0, z1, y, frame, cols=1, rows=1, glass=GLASS, f=0.05, t=0.03):
    """Caixilho leve: prédio repete isto centenas de vezes."""
    b.box(x0, x1, y - t, y + t, z0, z0 + f, frame)
    b.box(x0, x1, y - t, y + t, z1 - f, z1, frame)
    b.box(x0, x0 + f, y - t, y + t, z0 + f, z1 - f, frame)
    b.box(x1 - f, x1, y - t, y + t, z0 + f, z1 - f, frame)
    for i in range(1, cols):
        x = x0 + (x1 - x0) * i / cols
        b.box(x - f * 0.4, x + f * 0.4, y - t * 0.8, y + t * 0.8, z0 + f, z1 - f, frame)
    for j in range(1, rows):
        z = z0 + (z1 - z0) * j / rows
        b.box(x0 + f, x1 - f, y - t * 0.6, y + t * 0.6, z - f * 0.35, z + f * 0.35, frame)
    b.box(x0 + f, x1 - f, y - 0.006, y + 0.006, z0 + f, z1 - f, glass)


def _grid(a):
    """(vãos, andares, largura do vão, altura do andar)"""
    n = a.n or max(1, round(a.W / 3.0))
    m = a.floors or max(1, round(a.H / 3.0))
    return n, m, a.W / n, a.H / m


def _wall(b, a, n, m, hole, sill, head, mat):
    """Parede com um vão por módulo; devolve os vãos (coluna, andar, x0, x1, z0, z1)."""
    cw, fh, d = a.W / n, a.H / m, a.D / 2
    left = lambda i: -a.W / 2 + cw * i + (cw - hole) / 2
    out, low = [], 0.0
    for j in range(m):
        z0, z1 = fh * j + sill, fh * j + head
        b.box(-a.W / 2, a.W / 2, -d, d, low, z0, mat)
        at = -a.W / 2
        for i in range(n):
            b.box(at, left(i), -d, d, z0, z1, mat)
            at = left(i) + hole
            out.append((i, j, left(i), at, z0, z1))
        b.box(at, a.W / 2, -d, d, z0, z1, mat)
        low = z1
    b.box(-a.W / 2, a.W / 2, -d, d, low, a.H, mat)
    return out


def fachada(b, a):
    n, m, cw, fh = _grid(a)
    d, style = a.D / 2, a.style
    accent = a.second or (a.main if style not in ("loja", "brise") else ("metal_escuro", None))
    if style == "vidro":
        b.box(-a.W / 2, a.W / 2, -d * 0.3, d * 0.3, 0, a.H, a.main)
        for j in range(m + 1):  # faixa opaca na laje
            z = min(a.H, fh * j)
            b.box(-a.W / 2, a.W / 2, -d, d * 0.5, max(0, z - 0.28), min(a.H, z + 0.28), a.second or a.side)
        k = n * 2
        for i in range(k + 1):
            x = -a.W / 2 + a.W * i / k
            b.box(max(-a.W / 2, x - 0.035), min(a.W / 2, x + 0.035), -d - 0.06, d * 0.4, 0, a.H, a.side)
        return
    if style in ("comercial", "brise"):
        sill, head = fh * 0.3, fh * 0.82
        for _, _, x0, x1, z0, z1 in _wall(b, a, 1, m, a.W - 0.5, sill, head, a.main):
            _pane(b, x0, x1, z0, z1, 0, a.side, n * 2, 1, DARK_GLASS)
        if style == "brise":
            k = max(2, round(a.W / 0.7))
            for i in range(k + 1):
                x = -a.W / 2 + 0.05 + (a.W - 0.1) * i / k
                b.box(x - 0.03, x + 0.03, -d - 0.42, -d, 0.05, a.H - 0.05, accent)
        else:
            for j in range(m):
                b.box(-a.W / 2, a.W / 2, -d - 0.05, -d, fh * j + head, fh * j + head + 0.09, accent)
        return
    if style == "cega":
        b.box(-a.W / 2, a.W / 2, -d * 0.6, d, 0, a.H, a.main)
        for i in range(n):
            for j in range(m):
                x = -a.W / 2 + cw * i
                b.box(x + 0.015, x + cw - 0.015, -d, -d * 0.6, fh * j + 0.015, fh * (j + 1) - 0.015, a.main, 0.01)
        return
    if style == "chapa":
        base = min(1.0, a.H * 0.15)
        b.box(-a.W / 2, a.W / 2, -d, d, 0, base, CONCRETE)
        light = a.H * 0.12
        b.box(-a.W / 2, a.W / 2, -d * 0.5, d, base, a.H - light - 0.3, a.main)
        b.box(-a.W / 2, a.W / 2, -d * 0.2, d * 0.2, a.H - light - 0.3, a.H - 0.3, ("vidro", "#E8F0EC"))
        b.box(-a.W / 2, a.W / 2, -d, d, a.H - 0.3, a.H, a.main)
        k = max(2, round(a.W / 0.3))
        for i in range(k):
            x = -a.W / 2 + a.W * (i + 0.5) / k
            b.box(x - 0.07, x + 0.07, -d, -d * 0.5, base, a.H - light - 0.3, a.main)
        return
    if style == "aberta":
        for j in range(m):
            z = fh * j
            b.box(-a.W / 2, a.W / 2, -d, d, z, z + min(1.05, fh * 0.36), a.main)
        b.box(-a.W / 2, a.W / 2, -d, d, a.H - 0.3, a.H, a.main)
        for i in range(n + 1):
            x = max(-a.W / 2 + 0.2, min(a.W / 2 - 0.2, -a.W / 2 + cw * i))
            for j in range(m):
                top = fh * (j + 1) - (0.3 if j == m - 1 else 0)
                b.box(x - 0.2, x + 0.2, -d * 0.8, d * 0.8, fh * j + min(1.05, fh * 0.36), top, a.main)
        return
    middle = n // 2
    if style == "residencial":
        hole, sill, head = min(1.6, cw * 0.55), min(1.0, fh * 0.34), min(2.25, fh * 0.76)
    elif style == "sacada":
        hole, sill, head = min(2.6, cw * 0.7), 0.06, min(2.3, fh * 0.78)
    elif style == "classica":
        hole, sill, head = min(1.25, cw * 0.42), fh * 0.24, fh * 0.8
    elif style == "industrial":
        hole, sill, head = cw * 0.72, fh * 0.27, fh * 0.86
    elif style == "garagem":
        hole, sill, head = cw * 0.82, 0.0, fh * 0.8
    elif style == "portaria":
        hole, sill, head = cw * 0.72, 0.0, min(2.9, fh * 0.76)
    else:  # loja
        hole, sill, head = cw - 0.36, 0.0, min(3.2, fh * 0.74)
    for i, j, x0, x1, z0, z1 in _wall(b, a, n, m, hole, sill, head, a.main):
        door = j == 0 and i == middle
        if style == "residencial":
            _pane(b, x0, x1, z0, z1, 0, a.side, 2)
            b.box(x0 - 0.07, x1 + 0.07, -d - 0.06, -d + 0.02, z0 - 0.06, z0, CONCRETE)
        elif style == "sacada":
            _pane(b, x0, x1, z0, z1, 0, a.side, 2 if hole < 2.2 else 3)
            w, floor = cw * 0.86, fh * j
            with b.at(shift((x0 + x1) / 2, -d, floor)):
                b.box(-w / 2, w / 2, -1.0, 0, -0.0, 0.12, accent, 0.01)
                b.box(-w / 2 + 0.02, w / 2 - 0.02, -0.985, -0.97, 0.12, 1.0, GLASS)
                for s in (-1, 1):
                    b.box(s * (w / 2 - 0.035), s * (w / 2 - 0.02), -0.97, 0, 0.12, 1.0, GLASS)
                    b.box(s * w / 2, s * (w / 2 - 0.05), -1.0, 0, 1.0, 1.05, a.side)
                b.box(-w / 2, w / 2, -1.0, -0.95, 1.0, 1.05, a.side)
        elif style == "classica":
            _pane(b, x0, x1, z0, z1, 0, a.side, 2, 3, f=0.045)
            trim, t = a.second or WHITE, 0.14
            b.box(x0 - t, x0, -d - 0.05, -d + 0.02, z0, z1, trim, 0.008)
            b.box(x1, x1 + t, -d - 0.05, -d + 0.02, z0, z1, trim, 0.008)
            b.box(x0 - t - 0.05, x1 + t + 0.05, -d - 0.12, -d + 0.02, z0 - 0.1, z0, trim, 0.01)
            b.box(x0 - t - 0.04, x1 + t + 0.04, -d - 0.08, -d + 0.02, z1, z1 + 0.14, trim, 0.01)
            if j % 2 == 0 and z1 + 0.5 < fh * (j + 1):
                c, r = (x0 + x1) / 2, hole / 2 + t + 0.06
                b.prism([(c - r, z1 + 0.14), (c + r, z1 + 0.14), (c, z1 + 0.42)], -d - 0.1, -d + 0.02, trim, "y")
        elif style == "industrial":
            _pane(b, x0, x1, z0, z1, 0, a.side, 4, 3, f=0.04)
            b.box(x0 - 0.12, x1 + 0.12, -d - 0.02, -d + 0.04, z1, z1 + 0.22, a.second or DARK)
            b.box(x0 - 0.05, x1 + 0.05, -d - 0.06, -d + 0.02, z0 - 0.1, z0, CONCRETE)
        elif style == "garagem":
            k = max(3, round((z1 - z0) / 0.5))
            for q in range(k):
                b.box(x0, x1, -0.03, 0.03, z0 + (z1 - z0) * q / k + 0.008, z0 + (z1 - z0) * (q + 1) / k - 0.008, a.second or a.side, 0.012)
            b.box(x0, x1, -0.015, 0.015, z0, z1, a.side)
        elif style == "portaria" and not door:
            b.box(x0, x1, -d, d, z0, z0 + 0.9, a.main)
            _pane(b, x0, x1, z0 + 0.9, z1, 0, a.side, 2)
        else:
            _pane(b, x0, x1, z0, z1, 0, a.side, 2 if door else max(1, round(hole / 1.8)), 1)
            if door:
                b.box(x0 + 0.05, x1 - 0.05, -0.03, 0.03, min(2.3, z1 - 0.2), min(2.3, z1 - 0.2) + 0.05, a.side)
                for s in (-1, 1):
                    x = (x0 + x1) / 2 + s * 0.07
                    b.box(x - 0.012, x + 0.012, -0.09, -0.065, 0.8, 1.5, METAL)
                    for z in (0.85, 1.45):
                        b.box(x - 0.01, x + 0.01, -0.07, -0.02, z - 0.01, z + 0.01, METAL)
            elif style == "loja":
                b.box(x0, x1, -0.05, 0.05, 0, 0.14, a.side)
    if style == "loja":
        for j in range(m):
            b.box(-a.W / 2, a.W / 2, -d - 0.08, -d, fh * j + head + 0.12, fh * (j + 1) - 0.12, accent, 0.01)
    if style == "classica":
        trim = a.second or WHITE
        for i in range(n + 1):
            x = max(-a.W / 2 + 0.16, min(a.W / 2 - 0.16, -a.W / 2 + cw * i))
            b.box(x - 0.16, x + 0.16, -d - 0.07, -d, 0, a.H, trim, 0.01)
        for j in range(m):
            z = fh * (j + 1)
            b.box(-a.W / 2, a.W / 2, -d - 0.14, -d, z - 0.16, z, trim, 0.02)
    if style == "residencial" and a.second:
        for j in range(m):
            b.box(-a.W / 2, a.W / 2, -d - 0.03, -d, fh * (j + 1) - 0.18, fh * (j + 1), a.second)


def estrutura(b, a):
    m = a.floors or max(1, round(a.H / 3.0))
    fh, w, d = a.H / m, a.W / 2, a.D / 2
    t = min(0.22, fh * 0.1)
    for j in range(m + 1):
        z = min(fh * j, a.H - t)
        b.box(-w, w, -d, d, z, z + t, a.main)
    if a.style == "nucleo":
        cx, cy = min(w * 0.35, 4.0), min(d * 0.35, 3.0)
        for j in range(m):
            b.box(-cx, cx, -cy, cy, fh * j + t, min(fh * (j + 1), a.H - t), a.side)
        return
    nx, ny = max(1, round(a.W / 5.5)), max(1, round(a.D / 5.5))
    r = min(0.25, w * 0.1, d * 0.1)
    for i in range(nx + 1):
        for k in range(ny + 1):
            x, y = -w + r + (a.W - 2 * r) * i / nx, -d + r + (a.D - 2 * r) * k / ny
            for j in range(m):
                b.box(x - r, x + r, y - r, y + r, fh * j + t, min(fh * (j + 1), a.H - t), a.main)
            if a.style == "obra":  # espera de aço no topo
                for sx in (-1, 1):
                    for sy in (-1, 1):
                        b.cyl((x + sx * r * 0.6, y + sy * r * 0.6, a.H - 0.02), (x + sx * r * 0.6, y + sy * r * 0.6, a.H + 0.7), 0.012, "ferrugem", seg=6)


def platibanda(b, a):
    w, d, t = a.W / 2, a.D / 2, 0.18
    b.box(-w, w, -d, d, 0, 0.12, CONCRETE)
    if a.style == "vidro":
        for k, half, other in ((0, w, d), (90, d, w)):
            for s in (-1, 1):
                with b.at(turn(k) @ shift(0, s * (other - 0.06), 0.12)):
                    b.box(-half + 0.05, half - 0.05, -0.008, 0.008, 0, a.H - 0.17, GLASS)
                    b.box(-half + 0.05, half - 0.05, -0.03, 0.03, a.H - 0.17, a.H - 0.12, a.side)
        return
    out = 0.0
    if a.style == "cornija":
        out = 0.42
        for z0, z1, o in ((0.12, 0.24, 0.10), (0.24, 0.36, 0.2), (0.36, 0.5, out)):
            for x0, x1, y0, y1 in ((-w - o, w + o, -d - o, -d + t), (-w - o, w + o, d - t, d + o), (-w - o, -w + t, -d + t, d - t), (w - t, w + o, -d + t, d - t)):
                b.box(x0, x1, y0, y1, z0, z1, a.side)
        k = max(2, round(a.W / 0.6))
        for i in range(k):
            x = -w + a.W * (i + 0.5) / k
            for s in (-1, 1):
                b.box(x - 0.08, x + 0.08, s * (d + 0.2), s * (d + 0.36), 0.2, 0.36, a.side)
    low = 0.12 if not out else 0.5
    for x0, x1, y0, y1 in ((-w, w, -d, -d + t), (-w, w, d - t, d), (-w, -w + t, -d + t, d - t), (w - t, w, -d + t, d - t)):
        b.box(x0, x1, y0, y1, low, a.H - 0.07, a.main)
    for x0, x1, y0, y1 in ((-w - 0.04, w + 0.04, -d - 0.04, -d + t + 0.04), (-w - 0.04, w + 0.04, d - t - 0.04, d + 0.04), (-w - 0.04, -w + t + 0.04, -d + t + 0.04, d - t - 0.04), (w - t - 0.04, w + 0.04, -d + t + 0.04, d - t - 0.04)):
        b.box(x0, x1, y0, y1, a.H - 0.07, a.H, a.side)


def telhado_industrial(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    if a.style == "arco":
        k = 20
        arc = [(-w * math.cos(math.pi * i / k), h * math.sin(math.pi * i / k)) for i in range(k + 1)]
        inner = [(x * (1 - 0.08 / w), z * (1 - 0.08 / h)) for x, z in arc]
        for (p, q), (r, s) in zip(zip(arc, arc[1:]), zip(inner, inner[1:])):
            b.prism([p, q, s, r], -d, d, a.main, "y")
        for y in (-d + 0.1, d - 0.2):
            b.prism([(x * 0.995, z * 0.99) for x, z in inner[1:-1]] + [(inner[-1][0], 0), (inner[0][0], 0)], y, y + 0.1, a.second or a.side, "y")
        return
    n = a.n or max(2, round(a.W / 5.0))
    s = a.W / n
    for i in range(n):  # dente de serra: vidro em pé de um lado, telha do outro
        x = -w + s * i
        b.prism([(x, h - 0.1), (x + 0.12, h), (x + s, 0.1), (x + s, 0)] , -d, d, a.main, "y")
        b.box(x, x + 0.06, -d, d, 0, h - 0.1, ("vidro", "#DCE9EA"))
        for k in range(max(2, round(a.D / 2.0)) + 1):
            y = -d + 0.03 + (a.D - 0.06) * k / max(2, round(a.D / 2.0))
            b.box(x - 0.02, x, y - 0.03, y + 0.03, 0, h - 0.1, a.side)
        for y in (-d + 0.02, d - 0.12):
            b.prism([(x + 0.06, 0), (x + 0.06, h - 0.14), (x + s - 0.02, 0.0)][::-1], y, y + 0.1, a.second or a.side, "y")


def letreiro(b, a):
    text = a.text or "LOJA"
    if a.style == "totem":
        b.box(-a.W / 2, a.W / 2, -a.D / 2, a.D / 2, 0, a.H, a.side, 0.02)
        b.box(-a.W / 2 + 0.06, a.W / 2 - 0.06, -a.D / 2 - 0.02, -a.D / 2, a.H * 0.55, a.H - 0.08, a.second or ("plastico", "#F4F4F2"), 0.004)
        with b.at(shift(0, -a.D / 2 - 0.02, a.H * 0.775 - 0.04)):
            b.text(text, a.W * 0.8, a.H * 0.2, 0.025, a.main)
        return
    if a.style == "painel":
        b.box(-a.W / 2, a.W / 2, -a.D / 2, a.D / 2, 0, a.H, a.side, 0.015)
        with b.at(shift(0, -a.D / 2, a.H / 2)):
            b.text(text, a.W * 0.9, a.H * 0.62, 0.05, a.main)
        return
    if a.style == "neon":
        with b.at(shift(0, 0, a.H / 2)):
            b.text(text, a.W, a.H, a.D, a.main, outline=0.035)
        return
    with b.at(shift(0, a.D / 2, a.H / 2)):
        b.text(text, a.W, a.H, a.D, a.main)


# ------------------------------------------------------------------ paredes de dentro


def revestimento(b, a):
    w, d, h, back = a.W / 2, a.D / 2, a.H, a.second or a.side
    if a.style == "ripado":
        b.box(-w, w, 0, d, 0, h, back)
        n = a.n or max(3, round(a.W / 0.06))
        for i in range(n):
            x = -w + a.W * (i + 0.5) / n
            b.box(x - a.W / n * 0.3, x + a.W / n * 0.3, -d, 0, 0, h, a.main, 0.003)
    elif a.style == "boiserie":
        b.box(-w, w, -d * 0.2, d, 0, h, a.main)
        n = a.n or max(1, round(a.W / 0.9))
        cw = a.W / n
        b.box(-w, w, -d, -d * 0.2, 0, 0.14, a.main, 0.01)
        b.box(-w, w, -d, -d * 0.2, h * 0.36, h * 0.36 + 0.06, a.main, 0.015)
        b.box(-w, w, -d, -d * 0.2, h - 0.1, h, a.main, 0.02)
        for i in range(n):
            x0, x1 = -w + cw * i + 0.1, -w + cw * (i + 1) - 0.1
            for z0, z1 in ((0.24, h * 0.36 - 0.1), (h * 0.36 + 0.16, h - 0.2)):
                for p in ((x0, x1, z0, z0 + 0.035), (x0, x1, z1 - 0.035, z1), (x0, x0 + 0.035, z0 + 0.035, z1 - 0.035), (x1 - 0.035, x1, z0 + 0.035, z1 - 0.035)):
                    b.box(p[0], p[1], -d * 0.8, -d * 0.2, p[2], p[3], a.main, 0.008)
    elif a.style == "cobogo":
        n = a.n or max(2, round(a.W / 0.25))
        c = a.W / n
        m = max(1, round(h / c))
        r = h / m
        for i in range(n):
            for j in range(m):
                with b.at(shift(-w + c * (i + 0.5), 0, r * (j + 0.5))):
                    ring = [(math.cos(math.pi * (k + 0.5) / 4), math.sin(math.pi * (k + 0.5) / 4)) for k in range(8)]
                    square = [(x / max(abs(x), abs(y)), y / max(abs(x), abs(y))) for x, y in ring]
                    out = [(x * c / 2, y * r / 2) for x, y in square]
                    inn = [(x * c * 0.36, y * r * 0.36) for x, y in ring]
                    for k in range(8):
                        q = (k + 1) % 8
                        b.prism([out[k], out[q], inn[q], inn[k]], -d, d, a.main, "y")
    elif a.style == "canjiquinha":
        b.box(-w, w, 0, d, 0, h, back)
        rng, m = random.Random(a.n or 7), max(3, round(h / 0.07))
        for j in range(m):
            x = -w
            while x < w - 1e-6:
                end = min(w, x + rng.uniform(0.18, 0.5))
                end = w if w - end < 0.12 else end
                b.box(x + 0.002, end - 0.002, -d * rng.uniform(0.35, 1.0), 0, h * j / m + 0.002, h * (j + 1) / m - 0.002, a.main)
                x = end
    elif a.style == "acolchoado":
        b.box(-w, w, d * 0.4, d, 0, h, back)
        n = a.n or max(1, round(a.W / 0.5))
        m = max(1, round(h / (a.W / n)))
        for i in range(n):
            for j in range(m):
                b.box(-w + a.W * i / n + 0.004, -w + a.W * (i + 1) / n - 0.004, -d, d * 0.4, h * j / m + 0.004, h * (j + 1) / m - 0.004, a.main, min(0.05, a.D * 0.35))
    else:  # placa 3D
        b.box(-w, w, d * 0.3, d, 0, h, back)
        n = a.n or max(1, round(a.W / 0.5))
        m = max(1, round(h / (a.W / n)))
        for i in range(n):
            for j in range(m):
                x0, x1, z0, z1 = -w + a.W * i / n, -w + a.W * (i + 1) / n, h * j / m, h * (j + 1) / m
                k = 0.3 if (i + j) % 2 else 0.7
                peak = (x0 + (x1 - x0) * k, -d, z0 + (z1 - z0) * (1 - k))
                p = [(x0, d * 0.3, z0), (x1, d * 0.3, z0), (x1, d * 0.3, z1), (x0, d * 0.3, z1), peak]
                b.add(p, [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (3, 2, 1, 0)], a.main)


def divisoria(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    if a.style == "vidro":
        n = a.n or max(1, round(a.W / 1.1))
        _pane(b, -w, w, 0, h, 0, a.side, n, 1, f=0.045, t=d)
        for z in (h * 0.42, h * 0.5):  # faixa jateada, para ninguém bater no vidro
            b.box(-w + 0.05, w - 0.05, -0.009, 0.009, z - 0.02, z + 0.02, ("plastico", "#F0F4F4"))
    elif a.style == "biombo":
        n = a.n or 4
        s = a.W / n
        for i in range(n):
            tilt = math.degrees(math.asin(min(0.8, a.D * 0.8 / s))) * (1 if i % 2 else -1)
            with b.at(shift(-w + s * (i + 0.5), 0, 0) @ turn(tilt)):
                k = s / 2 / math.cos(math.radians(tilt)) - 0.012
                for x0, x1, z0, z1 in ((-k, -k + 0.035, 0, h), (k - 0.035, k, 0, h), (-k + 0.035, k - 0.035, 0.08, 0.12), (-k + 0.035, k - 0.035, h - 0.04, h)):
                    b.box(x0, x1, -0.014, 0.014, z0, z1, a.side, 0.003)
                b.box(-k + 0.035, k - 0.035, -0.004, 0.004, 0.12, h - 0.04, a.main)
    elif a.style == "banheiro":
        n = a.n or max(1, round(a.W / 0.95))
        s = a.W / n
        for i in range(n + 1):
            x = max(-w + 0.012, min(w - 0.012, -w + s * i))
            b.box(x - 0.012, x + 0.012, -d + 0.03, d, 0.15, h, a.main, 0.003)
            b.cyl((x, -d + 0.05, 0), (x, -d + 0.05, 0.15), 0.018, a.side, seg=10)
            b.cyl((x, d - 0.06, 0), (x, d - 0.06, 0.15), 0.018, a.side, seg=10)
        for i in range(n):
            x0, x1 = -w + s * i + 0.13, -w + s * (i + 1) - 0.13
            b.box(-w + s * i, x0 - 0.003, -d, -d + 0.025, 0.15, h, a.main, 0.003)
            b.box(x1 + 0.003, -w + s * (i + 1), -d, -d + 0.025, 0.15, h, a.main, 0.003)
            with b.at(shift(x0, -d + 0.0125, 0) @ turn(-a.open_deg)):
                b.box(0, x1 - x0, -0.0125, 0.0125, 0.15, h, a.second or a.main, 0.003)
                b.cyl((x1 - x0 - 0.06, -0.0125, 1.0), (x1 - x0 - 0.06, -0.04, 1.0), 0.025, a.side, seg=14)
    else:  # baia de escritório
        b.box(-w, w, -0.025, 0.025, 0.05, h - 0.03, a.main, 0.005)
        b.box(-w, w, -0.035, 0.035, h - 0.03, h, a.side, 0.005)
        for x in (-w + 0.02, w - 0.02):
            b.box(x - 0.02, x + 0.02, -0.035, 0.035, 0, h - 0.03, a.side, 0.004)
            b.box(x - 0.02, x + 0.02, -d, d, 0, 0.03, a.side, 0.005)


def forro(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    if a.style == "modular":
        nx, ny = max(1, round(a.W / 0.62)), max(1, round(a.D / 0.62))
        for i in range(nx + 1):
            x = -w + a.W * i / nx
            b.box(max(-w, x - 0.012), min(w, x + 0.012), -d, d, 0, h * 0.5, a.side)
        for j in range(ny + 1):
            y = -d + a.D * j / ny
            b.box(-w, w, max(-d, y - 0.012), min(d, y + 0.012), 0, h * 0.45, a.side)
        for i in range(nx):
            for j in range(ny):
                lit = i % 3 == 1 and j % 3 == 1
                b.box(-w + a.W * i / nx + 0.012, -w + a.W * (i + 1) / nx - 0.012, -d + a.D * j / ny + 0.012, -d + a.D * (j + 1) / ny - 0.012, h * 0.2, h * 0.6, ("luz", "#FFF6E6") if lit else a.main)
        b.box(-w, w, -d, d, h * 0.7, h, a.main)
    elif a.style == "sanca":
        k = min(0.55, w * 0.4, d * 0.4)
        b.box(-w, w, -d, d, h * 0.8, h, a.main)
        for x0, x1, y0, y1 in ((-w, w, -d, -d + k), (-w, w, d - k, d), (-w, -w + k, -d + k, d - k), (w - k, w, -d + k, d - k)):
            b.box(x0, x1, y0, y1, 0, h * 0.45, a.main, 0.004)
        for x0, x1, y0, y1 in ((-w, w, -d, -d + k * 0.7), (-w, w, d - k * 0.7, d), (-w, -w + k * 0.7, -d + k * 0.7, d - k * 0.7), (w - k * 0.7, w, -d + k * 0.7, d - k * 0.7)):
            b.box(x0, x1, y0, y1, h * 0.45, h * 0.8, ("luz", "#FFE3B0"))
    else:
        b.box(-w, w, -d, d, h * 0.7, h, a.second or DARK)
        n = a.n or max(2, round(a.D / 0.12))
        for i in range(n):
            y = -d + a.D * (i + 0.5) / n
            b.box(-w, w, y - a.D / n * 0.28, y + a.D / n * 0.28, 0, h * 0.7, a.main, 0.003)


def rodape(b, a):
    d, h = a.D, a.H
    if a.style == "roda_teto":
        profile = [(0, h), (-d, h), (-d, h * 0.86), (-d * 0.8, h * 0.72), (-d * 0.42, h * 0.45), (-d * 0.25, h * 0.2), (-d * 0.25, 0), (0, 0)]
    elif a.style == "moldura":
        profile = [(0, 0), (0, h), (-d * 0.4, h), (-d, h * 0.7), (-d, h * 0.3), (-d * 0.4, 0)]
    else:
        profile = [(0, 0), (0, h), (-d * 0.35, h), (-d * 0.55, h * 0.88), (-d * 0.9, h * 0.76), (-d, h * 0.7), (-d, 0)]
    b.prism([(y + d / 2, z) for y, z in profile][::-1], -a.W / 2, a.W / 2, a.main, "x")


# ------------------------------------------------------------------ portas, vidro e circulação


def porta_automatica(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    if a.style == "giratoria":
        r = w
        b.cyl((0, 0, h - 0.22), (0, 0, h), r, a.side, seg=40)
        b.cyl((0, 0, 0), (0, 0, 0.02), r, a.side, seg=40)
        for s in (0, 180):  # duas cascas de vidro curvo, abertas na frente e atrás
            arc = [math.radians(s - 45 + 90 * k / 10) for k in range(11)]
            for p, q in zip(arc, arc[1:]):
                e = [(k * math.cos(t), k * math.sin(t)) for k, t in ((r, p), (r, q), (r - 0.03, q), (r - 0.03, p))]
                b.prism(e, 0.02, h - 0.22, GLASS)
            for t in (arc[0], arc[-1]):
                b.cyl(((r - 0.03) * math.cos(t), (r - 0.03) * math.sin(t), 0.02), ((r - 0.03) * math.cos(t), (r - 0.03) * math.sin(t), h - 0.22), 0.03, a.side, seg=10)
        b.cyl((0, 0, 0.02), (0, 0, h - 0.22), 0.04, a.side, seg=14)
        for k in range(a.n or 4):
            with b.at(turn(45 + a.open_deg + 360 * k / (a.n or 4))):
                with b.at(shift(0.04, 0, 0.03)):
                    _pane(b, 0, r - 0.1, 0, h - 0.26, 0, a.side, 1, 1, t=0.018)
                    b.box(0.1, r - 0.2, -0.05, -0.035, 1.0, 1.04, METAL)
        return
    b.box(-w, w, -d, d, h - 0.2, h, a.side, 0.008)
    b.box(-0.1, 0.1, -d - 0.02, -d, h - 0.15, h - 0.09, "plastico_preto", 0.004)
    for s in (-1, 1):
        b.box(s * w, s * (w - 0.05), -d, d, 0, h - 0.2, a.side, 0.004)
    leaf, slide = (a.W - 0.1) / 4, min(1.0, a.open_deg / 90) * 0.92
    for s in (-1, 1):
        x = s * (w - 0.05)
        _pane(b, min(x, x - s * leaf), max(x, x - s * leaf), 0.01, h - 0.2, d * 0.35, a.side, t=0.02)
        x = s * leaf * (1 + slide)
        _pane(b, min(x, x - s * leaf), max(x, x - s * leaf), 0.01, h - 0.2, -d * 0.35, a.side, t=0.02)


def portao_garagem(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    part = min(1.0, a.open_deg / 90)
    for s in (-1, 1):
        b.box(s * w, s * (w - 0.08), -d, d, 0, h, a.side, 0.004)
    b.box(-w + 0.08, w - 0.08, -d, d, h - 0.08, h, a.side, 0.004)
    iw, ih = w - 0.085, h - 0.09
    if a.style == "basculante":
        with b.at(shift(0, 0, ih) @ turn(-88 * part, "X") @ shift(0, 0, -ih)):
            b.box(-iw, iw, -0.02, 0.02, 0.01, ih, a.main, 0.004)
            n = max(2, round(a.W / 0.14))
            for i in range(n):
                x = -iw + 2 * iw * (i + 0.5) / n
                b.box(x - iw / n * 0.7, x + iw / n * 0.7, -0.032, -0.02, 0.05, ih - 0.04, a.main, 0.003)
            b.box(-0.09, 0.09, -0.07, -0.03, ih * 0.35, ih * 0.35 + 0.03, METAL, 0.005)
        return
    n = a.n or (max(6, round(h / 0.09)) if a.style == "enrolar" else 5)
    s = ih / n
    for i in range(n):
        z = s * i + ih * part
        if a.style == "enrolar":
            if z + s * 0.5 < ih:
                b.box(-iw, iw, -0.014, 0.014, z + 0.003, z + s - 0.003, a.main, 0.004)
            continue
        over = z + s / 2 - ih
        place = shift(0, 0, z) if over < 0 else shift(0, 0.05 + over, ih - 0.03) @ turn(-90, "X")
        with b.at(place):
            b.box(-iw, iw, -0.02, 0.02, 0.003, s - 0.003, a.main, 0.004)
            k = max(2, round(a.W / 0.8))
            for q in range(k):
                x0, x1 = -iw + 2 * iw * q / k + 0.06, -iw + 2 * iw * (q + 1) / k - 0.06
                if i == n - 1:
                    b.box(x0, x1, -0.026, -0.02, s * 0.2, s * 0.8, DARK_GLASS)
                else:
                    b.box(x0, x1, -0.03, -0.02, s * 0.18, s * 0.82, a.main, 0.006)
    if a.style == "enrolar":
        b.cyl((-iw, d + 0.02, h - 0.2), (iw, d + 0.02, h - 0.2), 0.16, a.side, seg=20)


def elevador(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    part = min(1.0, a.open_deg / 90)
    if a.style == "panoramico":
        b.box(-w, w, -d, d, 0, 0.14, a.side, 0.01)
        b.box(-w, w, -d, d, h - 0.2, h, a.side, 0.01)
        for x in (-w + 0.04, w - 0.04):
            for y in (-d + 0.04, d - 0.04):
                b.box(x - 0.04, x + 0.04, y - 0.04, y + 0.04, 0.14, h - 0.2, a.main)
        for k, half, other in ((90, d, w), (-90, d, w), (180, w, d)):
            with b.at(turn(k)):
                b.box(-half + 0.08, half - 0.08, -other + 0.02, -other + 0.035, 0.14, h - 0.2, GLASS)
        b.box(-w + 0.1, w - 0.1, d - 0.12, d - 0.08, 1.0, 1.05, METAL)
        front = -d + 0.03
        iw, z0, z1 = w - 0.08, 0.14, h - 0.2
        leaf = GLASS
    else:
        iw, z1 = w - 0.18, h - 0.22
        for s in (-1, 1):
            b.box(s * w, s * iw, -d, d, 0, h, a.side, 0.006)
        b.box(-iw, iw, -d, d, z1, h, a.side, 0.006)
        b.box(-0.16, 0.16, -d - 0.012, -d, z1 + 0.06, h - 0.06, "preto_brilhante", 0.003)
        b.box(-0.03, 0.03, -d - 0.016, -d - 0.012, z1 + 0.08, h - 0.08, "luz_vermelha")
        b.box(w - 0.13, w - 0.05, -d - 0.012, -d, 1.0, 1.24, METAL, 0.003)
        for z in (1.07, 1.17):
            b.cyl((w - 0.09, -d - 0.012, z), (w - 0.09, -d - 0.02, z), 0.018, "luz", seg=14)
        b.box(-iw, iw, d * 0.6, d, 0, z1, "metal_escuro")
        front, z0, leaf = -d * 0.2, 0.0, a.main
    for s in (-1, 1):
        x = s * iw * 0.5 * (1 + part * 0.94)
        b.box(x - iw / 2 + 0.002, min(x + iw / 2 - 0.002, 9e9), front - 0.015, front + 0.015, z0, z1, leaf, 0.003)


def claraboia(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    k = min(0.18, h * 0.5)
    for x0, x1, y0, y1 in ((-w, w, -d, -d + 0.08), (-w, w, d - 0.08, d), (-w, -w + 0.08, -d + 0.08, d - 0.08), (w - 0.08, w, -d + 0.08, d - 0.08)):
        b.box(x0, x1, y0, y1, 0, k, a.side, 0.006)
    if a.style == "domo":
        r = min(w, d) - 0.06
        for i in range(8):
            t0 = math.pi / 2 * i / 8
            t1 = math.pi / 2 * (i + 1) / 8
            ring = lambda t: [(r * math.cos(t) * math.cos(2 * math.pi * q / 32) * (w - 0.06) / r, r * math.cos(t) * math.sin(2 * math.pi * q / 32) * (d - 0.06) / r, k + (h - k) * math.sin(t)) for q in range(32)]
            low, top = ring(t0), ring(t1)
            if i == 7:
                b.add(low + [(0, 0, h)], [(q, (q + 1) % 32, 32) for q in range(32)], GLASS, smooth=True)
            else:
                b.add(low + top, [(q, (q + 1) % 32, 32 + (q + 1) % 32, 32 + q) for q in range(32)], GLASS, smooth=True)
        b.add(ring(0), [tuple(range(31, -1, -1))], GLASS)
        return
    if a.style == "piramide":
        p = [(-w + 0.04, -d + 0.04, k), (w - 0.04, -d + 0.04, k), (w - 0.04, d - 0.04, k), (-w + 0.04, d - 0.04, k), (0, 0, h)]
        b.add(p, [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (3, 2, 1, 0)], GLASS)
        for q in p[:4]:
            b.cyl(q, p[4], 0.025, a.side, seg=8)
        return
    n, m = a.n or max(1, round(a.W / 0.8)), max(1, round(a.D / 1.2))
    b.box(-w + 0.08, w - 0.08, -d + 0.08, d - 0.08, k - 0.05, k - 0.03, GLASS)
    for i in range(1, n):
        x = -w + a.W * i / n
        b.box(x - 0.025, x + 0.025, -d + 0.08, d - 0.08, k - 0.07, h, a.side)
    for j in range(1, m):
        y = -d + a.D * j / m
        b.box(-w + 0.08, w - 0.08, y - 0.02, y + 0.02, k - 0.07, h - 0.01, a.side)


def marquise(b, a):
    w, d, h = a.W / 2, a.D, a.H
    if a.style == "vidro":
        n = max(2, round(a.W / 1.2))
        for i in range(n):
            x0, x1 = -w + a.W * i / n, -w + a.W * (i + 1) / n
            b.box(x0 + 0.01, x1 - 0.01, -d, 0, 0.07, 0.085, GLASS)
        for i in range(n + 1):
            x = max(-w + 0.03, min(w - 0.03, -w + a.W * i / n))
            b.box(x - 0.03, x + 0.03, -d + 0.08, 0, 0, 0.07, a.side)
            b.cyl((x, -d * 0.85, 0.06), (x, -0.02, h), 0.012, a.side, seg=8)
            b.box(x - 0.05, x + 0.05, -0.02, 0, h - 0.12, h, a.side)
        return
    b.prism([(0, 0), (0, h), (-d, h), (-d, h * 0.45)][::-1], -w, w, a.main, "x")
    b.box(-w - 0.02, w + 0.02, -d - 0.03, -d, h * 0.35, h + 0.04, a.side, 0.006)
    n = max(1, round(a.W / 1.6))
    for i in range(n):
        x = -w + a.W * (i + 0.5) / n
        b.cyl((x, -d * 0.6, h * 0.26 - 0.03), (x, -d * 0.6, h * 0.45), 0.07, "luz", seg=16)


def cobertura(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    if a.style == "posto":
        t = min(0.75, h * 0.16)
        b.box(-w, w, -d, d, h - t, h, a.main, 0.03)
        for x0, x1, y0, y1 in ((-w - 0.02, w + 0.02, -d - 0.02, -d), (-w - 0.02, w + 0.02, d, d + 0.02), (-w - 0.02, -w, -d, d), (w, w + 0.02, -d, d)):
            b.box(x0, x1, y0, y1, h - t * 0.65, h - t * 0.25, a.second or ("plastico", "#D6271C"))
        n = a.n or max(1, round(a.W / 7.0))
        for i in range(n):
            x = -w + a.W * (i + 0.5) / n
            for y in (-d * 0.45, d * 0.45):
                b.box(x - 0.18, x + 0.18, y - 0.18, y + 0.18, 0, h - t, a.side, 0.02)
            for y in (-d * 0.75, 0, d * 0.75):
                b.box(x - 0.35, x + 0.35, y - 0.35, y + 0.35, h - t - 0.02, h - t, ("luz", "#F6FAFF"))
    elif a.style == "onibus":
        b.box(-w, w, -d, d, h - 0.1, h, a.side, 0.02)
        for x in (-w + 0.1, w - 0.1):
            b.box(x - 0.04, x + 0.04, d - 0.14, d - 0.06, 0, h - 0.1, a.side, 0.005)
        _pane(b, -w + 0.14, w - 0.14, 0.25, h - 0.3, d - 0.1, a.side, max(2, round(a.W / 1.3)), 1, t=0.02)
        b.box(-w * 0.6, w * 0.6, d - 0.55, d - 0.17, 0.43, 0.48, a.main, 0.008)
        for x in (-w * 0.5, w * 0.5):
            b.box(x - 0.03, x + 0.03, d - 0.5, d - 0.22, 0, 0.43, a.side)
        b.box(w - 0.14, w - 0.06, -d + 0.15, d - 0.2, 0.3, h - 0.25, a.second or ("plastico", "#F2F2EE"), 0.01)
    elif a.style == "garagem":
        b.prism([(-d, h - 0.35), (d, h - 0.12), (d, h), (-d, h - 0.23)], -w, w, a.main, "x")
        for x in (-w + 0.15, w - 0.15):
            for y, z in ((-d + 0.2, h - 0.34), (d - 0.2, h - 0.15)):
                b.box(x - 0.06, x + 0.06, y - 0.06, y + 0.06, 0, z, a.side, 0.006)
    else:  # pergolado
        for x in (-w + 0.09, w - 0.09):
            for y in (-d + 0.09, d - 0.09):
                b.box(x - 0.07, x + 0.07, y - 0.07, y + 0.07, 0, h - 0.32, a.main, 0.008)
        for y in (-d + 0.09, d - 0.09):
            b.box(-w, w, y - 0.045, y + 0.045, h - 0.32, h - 0.14, a.main, 0.008)
        n = a.n or max(3, round(a.W / 0.45))
        for i in range(n):
            x = -w + 0.1 + (a.W - 0.2) * i / (n - 1)
            b.box(x - 0.025, x + 0.025, -d, d, h - 0.14, h, a.main, 0.006)


def escada_incendio(b, a):
    m = a.floors or max(1, round(a.H / 3.0))
    fh, w, d = a.H / m, a.W / 2, a.D / 2
    for j in range(1, m + 1):
        z = fh * j - 0.05
        b.box(-w, w, 0, d, z, z + 0.05, a.main)
        b.box(-w, -w + 0.8, -d, 0, z, z + 0.05, a.main)
        b.box(w - 0.8, w, -d, 0, z, z + 0.05, a.main)
        for x0, y0, x1, y1 in ((-w, -d, w, -d), (-w, -d, -w, d), (w, -d, w, d)):
            top = min(z + 1.0, a.H + 0.95)
            for q in (0.5, 1.0):
                b.cyl((x0, y0, z + q * 1.0), (x1, y1, z + q * 1.0), 0.018, a.side, seg=6)
            k = max(1, round(math.hypot(x1 - x0, y1 - y0) / 1.1))
            for i in range(k + 1):
                x, y = x0 + (x1 - x0) * i / k, y0 + (y1 - y0) * i / k
                b.cyl((x, y, z), (x, y, top), 0.015, a.side, seg=6)
        # Lance até este piso: alterna o lado a cada andar.
        s = 1 if j % 2 else -1
        x0, x1, low = -s * (w - 0.8), s * (w - 0.8), fh * (j - 1)
        n = max(6, round(fh / 0.2))
        for i in range(n):
            x, zz = x0 + (x1 - x0) * (i + 0.5) / n, low + (fh - 0.05) * (i + 1) / n
            b.box(x - 0.13, x + 0.13, -d + 0.05, -0.05, zz - 0.03, zz, a.main)
        for y in (-d + 0.05, -0.05):
            b.cyl((x0, y, low + 0.05), (x1, y, z), 0.03, a.side, seg=6)
    for x in (-w + 0.04, w - 0.04):
        for y in (-d + 0.04, d - 0.04):
            b.box(x - 0.04, x + 0.04, y - 0.04, y + 0.04, 0, a.H, a.side)


def escada_rolante(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    rail = min(0.95, h * 0.4)
    flat = min(1.2, a.D * 0.14)
    rise = h - 0.25 - rail + 0.0
    n = max(8, round((a.D - 2 * flat) / 0.38))
    run = (a.D - 2 * flat) / n
    b.prism([(-d, 0), (-d + flat, 0), (d, rise - 0.25 if rise > 0.4 else 0), (d, rise + 0.2), (d - flat, rise + 0.2), (-d + flat, 0.2), (-d, 0.2)][::1], -w, w, a.side, "x")
    for i in range(n):
        y, z = -d + flat + run * i, 0.2 + rise * (i + 1) / n
        b.box(-w + 0.18, w - 0.18, y, y + run, z - rise / n - 0.02, z, a.main, 0.004)
        b.box(-w + 0.18, w - 0.18, y, y + 0.02, z, z + 0.006, ("plastico", "#E8B21C"))
    for s in (-1, 1):
        x = s * (w - 0.09)
        path = [(-d + 0.1, 0.2), (-d + flat, 0.2), (d - flat, 0.2 + rise), (d - 0.1, 0.2 + rise)]
        for (y0, z0), (y1, z1) in zip(path, path[1:]):
            b.prism([(y0, z0), (y1, z1), (y1, z1 + rail - 0.1), (y0, z0 + rail - 0.1)], x - 0.01, x + 0.01, GLASS, "x")
        b.tube([(x, y, z + rail - 0.06) for y, z in path], 0.04, "borracha", 8)


def rampa(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    b.prism([(-d, 0), (d, 0), (d, h), (-d, 0.02)], -w, w, a.main, "x")
    if a.style == "acessivel":
        for s in (-1, 1):
            x = s * (w - 0.05)
            for q in (0.7, 0.92):
                b.tube([(x, -d, 0.02 + q), (x, d, h + q)], 0.02, a.side, 10)
            n = max(1, round(a.D / 1.4))
            for i in range(n + 1):
                y = -d + 0.05 + (a.D - 0.1) * i / n
                z = 0.02 + (h - 0.02) * (y + d) / a.D
                b.cyl((x, y, z - 0.01), (x, y, z + 0.92), 0.018, a.side, seg=10)
    else:
        n = max(3, round(a.D / 0.4))
        for i in range(n):  # frisos contra escorregão
            y = -d + a.D * (i + 0.5) / n
            z = 0.02 + (h - 0.02) * (y + d) / a.D
            with b.at(shift(0, y, z) @ turn(math.degrees(math.atan2(h - 0.02, a.D)), "X")):
                b.box(-w + 0.1, w - 0.1, -0.03, 0.03, -0.005, 0.012, a.side)


def calha(b, a):
    w, h, r = a.W / 2, a.H, 0.065
    half = [(-r * math.cos(math.pi * k / 10), -r * math.sin(math.pi * k / 10)) for k in range(11)]
    inner = [(x * 0.9, z * 0.9) for x, z in half]
    for (p, q), (s, t) in zip(zip(half, half[1:]), zip(inner, inner[1:])):
        b.prism([(p[0], p[1] + h), (q[0], q[1] + h), (t[0], t[1] + h), (s[0], s[1] + h)], -w, w, a.main, "x")
    for i in range(a.n or 2):
        x = -w + 0.12 if i == 0 else w - 0.12 if i == 1 else 0.0
        b.tube([(x, 0, h - r), (x, 0, h - 0.2), (x, r + 0.03, h - 0.38), (x, r + 0.03, 0.15), (x, r - 0.06, 0.04)], 0.04, a.main, 12)
        for z in (h * 0.3, h * 0.7):
            b.box(x - 0.055, x + 0.055, r - 0.02, r + 0.08, z - 0.015, z + 0.015, a.side)


# ------------------------------------------------------------------ equipamentos


def _fan(b, y, z, r, mat, x=0.0, axis="Y"):
    place = shift(x, y, z) @ (turn(90, "X") if axis == "Y" else turn(0))
    with b.at(place):
        b.cyl((0, 0, -0.01), (0, 0, 0.0), r, "plastico_preto", seg=28)
        for q in (0.35, 0.6, 0.82, 1.0):
            b.tube([(r * q * math.cos(2 * math.pi * k / 20), r * q * math.sin(2 * math.pi * k / 20), 0.012) for k in range(21)], 0.005, mat, 5)
        for k in range(5):
            with b.at(turn(72 * k)):
                b.box(r * 0.12, r * 0.86, -0.06 * r, 0.16 * r, 0.001, 0.006, mat)
        b.cyl((0, 0, 0), (0, 0, 0.02), r * 0.16, mat, seg=14)


def ar_condicionado(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    if a.style == "evaporadora":
        b.prism([(d, 0.02), (d, h), (-d * 0.7, h), (-d, h * 0.7), (-d, h * 0.25), (-d * 0.5, 0)][::-1], -w, w, a.main, "x")
        b.box(-w + 0.04, w - 0.04, -d * 0.9, -d * 0.45, 0.0, h * 0.16, a.side)
        b.box(w - 0.13, w - 0.05, -d - 0.004, -d, h * 0.5, h * 0.56, ("luz", "#7CE38B"))
        return
    if a.style == "chiller":
        b.box(-w, w, -d, d, 0, 0.15, a.side)
        b.box(-w + 0.05, w - 0.05, -d + 0.05, d - 0.05, 0.15, h - 0.12, a.main, 0.02)
        n = max(1, round(a.W / 1.1))
        for i in range(n):
            x, r = -w + a.W * (i + 0.5) / n, min(a.W / n, a.D) * 0.4
            b.cyl((x, 0, h - 0.13), (x, 0, h - 0.02), r, a.side, seg=28)
            _fan(b, 0, h - 0.02, r * 0.92, METAL, x, "Z")
        for i in range(max(4, round(a.W / 0.12))):
            x = -w + 0.1 + (a.W - 0.2) * i / (max(4, round(a.W / 0.12)) - 1)
            for s in (-1, 1):
                b.box(x - 0.015, x + 0.015, s * (d - 0.05), s * (d - 0.02), 0.3, h - 0.3, a.side)
        return
    if a.style == "janela":
        b.box(-w, w, -d, d, 0, h, a.main, 0.012)
        for i in range(8):
            z = h * (0.12 + 0.62 * i / 7)
            b.box(-w * 0.9, w * 0.45, -d - 0.008, -d, z, z + h * 0.035, a.side)
        for z in (h * 0.65, h * 0.35):
            b.cyl((w * 0.72, -d, z), (w * 0.72, -d - 0.02, z), h * 0.08, "plastico_preto", seg=16)
        return
    for x in (-w * 0.65, w * 0.65):
        b.box(x - 0.03, x + 0.03, -d, d, 0, 0.05, a.side)
    b.box(-w, w, -d, d, 0.05, h, a.main, 0.015)
    _fan(b, -d, 0.05 + (h - 0.05) * 0.5, (h - 0.05) * 0.42, a.side, -w * 0.25)
    b.box(w * 0.55, w * 0.92, -d - 0.004, -d, h * 0.65, h * 0.8, a.side)


def caixa_dagua(b, a):
    r, h = a.W / 2, a.H
    if a.style == "torre":
        top = h * 0.62
        for sx in (-1, 1):
            for sy in (-1, 1):
                b.cyl((sx * r * 0.72, sy * r * 0.72, 0), (sx * r * 0.55, sy * r * 0.55, top), 0.09, a.side, seg=10)
        for k in range(1, 4):
            q = 0.72 - 0.17 * k / 4
            z = top * k / 4
            for sx, sy, ex, ey in ((-1, -1, 1, -1), (1, -1, 1, 1), (1, 1, -1, 1), (-1, 1, -1, -1)):
                b.cyl((sx * r * q, sy * r * q, z), (ex * r * q, ey * r * q, z), 0.04, a.side, seg=8)
        b.lathe([(0, top - 0.02), (r * 0.72, top), (r, top + h * 0.05), (r, h * 0.92), (r * 1.03, h * 0.92), (0, h)], a.main, 32)
        for z in (top + h * 0.09, h * 0.88):
            b.tube([(r * math.cos(2 * math.pi * k / 32), r * math.sin(2 * math.pi * k / 32), z) for k in range(33)], 0.03, a.side, 6)
        return
    if a.style == "concreto":
        b.box(-r, r, -a.D / 2, a.D / 2, h * 0.25, h - 0.08, a.main)
        b.box(-r - 0.08, r + 0.08, -a.D / 2 - 0.08, a.D / 2 + 0.08, h - 0.08, h, a.main)
        for sx in (-1, 1):
            for sy in (-1, 1):
                b.box(sx * r, sx * (r - 0.2), sy * a.D / 2, sy * (a.D / 2 - 0.2), 0, h * 0.25, a.main)
        return
    b.box(-r * 0.95, r * 0.95, -r * 0.95, r * 0.95, 0, h * 0.08, CONCRETE)
    z = h * 0.08
    b.lathe([(0, z), (r * 0.78, z), (r * 0.8, z + 0.02), (r * 0.94, h * 0.72), (r * 0.98, h * 0.73), (r, h * 0.75), (r, h * 0.79), (r * 0.9, h * 0.83), (r * 0.35, h * 0.95), (r * 0.3, h), (0, h)], a.main, 36)
    for k in range(12):
        with b.at(turn(30 * k)):
            b.cyl((r * 0.79, 0, z + 0.03), (r * 0.93, 0, h * 0.7), 0.022, a.main, seg=8)


def heliponto(b, a):
    r, h = a.W / 2, a.H
    b.cyl((0, 0, h * 0.4), (0, 0, h), r, a.main, seg=48)
    for k in range(4):
        with b.at(turn(45 + 90 * k)):
            b.box(r * 0.6 - 0.15, r * 0.6 + 0.15, -0.15, 0.15, 0, h * 0.4, a.side)
    paint = a.second or ("plastico", "#F6F6F2")
    ring = [(math.cos(2 * math.pi * k / 48), math.sin(2 * math.pi * k / 48)) for k in range(48)]
    for k in range(48):
        p, q = ring[k], ring[(k + 1) % 48]
        b.prism([(p[0] * r * 0.8, p[1] * r * 0.8), (q[0] * r * 0.8, q[1] * r * 0.8), (q[0] * r * 0.72, q[1] * r * 0.72), (p[0] * r * 0.72, p[1] * r * 0.72)][::-1], h, h + 0.008, paint)
    s = r * 0.3
    for x in (-s, s):
        b.box(x - s * 0.18, x + s * 0.18, -s * 1.3, s * 1.3, h, h + 0.008, paint)
    b.box(-s * 0.82, s * 0.82, -s * 0.18, s * 0.18, h, h + 0.008, paint)
    for k in range(12):
        with b.at(turn(30 * k)):
            b.cyl((r * 0.94, 0, h), (r * 0.94, 0, h + 0.06), 0.06, ("luz", "#7CE38B"), seg=10)


def bomba_combustivel(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    b.box(-w, w, -d, d, 0, 0.12, CONCRETE, 0.01)
    b.box(-w * 0.85, w * 0.85, -d * 0.7, d * 0.7, 0.12, h, a.main, 0.03)
    for s in (-1, 1):
        with b.at(turn(0 if s < 0 else 180)):
            y = -d * 0.7
            b.box(-w * 0.6, w * 0.6, y - 0.012, y, h * 0.62, h * 0.82, "preto_brilhante", 0.004)
            for q in (0.68, 0.76):
                b.box(-w * 0.4, w * 0.4, y - 0.016, y - 0.012, h * q - 0.025, h * q + 0.025, ("luz", "#BFE9FF"))
            b.box(-w * 0.85, w * 0.85, y - 0.01, y, h * 0.86, h * 0.95, a.second or ("plastico", "#F2F2EE"))
            for q, c in ((-0.45, "#2E8B3D"), (0.0, "#D6271C"), (0.45, "#1C1D1F")):
                x = w * q
                b.box(x - 0.05, x + 0.05, y - 0.05, y, h * 0.4, h * 0.52, ("plastico", c), 0.01)
                b.cyl((x, y - 0.05, h * 0.5), (x, y - 0.1, h * 0.4), 0.012, METAL, seg=8)
                b.tube([(x, y - 0.03, h * 0.4), (x, y - 0.09, h * 0.2), (x + 0.05, y - 0.06, h * 0.12), (x + 0.07, y, h * 0.3)], 0.013, "borracha", 8)


def urbano(b, a):
    w, d, h = a.W / 2, a.D / 2, a.H
    if a.style == "banco":
        for x in (-w + 0.15, w - 0.15):
            b.box(x - 0.03, x + 0.03, -d, d - 0.1, 0, 0.05, a.side, 0.008)
            b.box(x - 0.03, x + 0.03, -d + 0.05, -d + 0.11, 0.05, h * 0.5, a.side, 0.008)
            b.prism([(d - 0.2, 0.05), (d - 0.12, 0.05), (d, h), (d - 0.06, h)], x - 0.03, x + 0.03, a.side, "x")
            b.box(x - 0.03, x + 0.03, -d + 0.02, d - 0.1, h * 0.5, h * 0.5 + 0.04, a.side, 0.008)
        for i in range(4):
            y = -d + 0.03 + (a.D - 0.2) * i / 4
            b.box(-w, w, y, y + (a.D - 0.2) / 4 - 0.015, h * 0.5 + 0.04, h * 0.5 + 0.075, a.main, 0.008)
        for i in range(3):
            z = h * (0.66 + 0.125 * i)
            b.box(-w, w, d - 0.13 + 0.04 * i, d - 0.1 + 0.04 * i, z, z + 0.085, a.main, 0.008)
    elif a.style == "lixeira":
        b.lathe([(0, 0), (w * 0.82, 0), (w * 0.82, 0.03), (w * 0.95, h * 0.72), (w, h * 0.74), (w, h * 0.78), (w * 0.9, h * 0.78)], a.main, 28)
        b.lathe([(w * 0.9, h * 0.78), (w * 0.86, h * 0.76), (0, h * 0.76)], "plastico_preto", 28)
        for k in range(3):
            with b.at(turn(120 * k)):
                b.cyl((w * 0.88, 0, h * 0.76), (w * 0.88, 0, h * 0.92), 0.012, a.side, seg=8)
        b.lathe([(0, h * 0.91), (w, h * 0.91), (w, h * 0.94), (w * 0.4, h), (0, h)], a.side, 28)
    elif a.style == "hidrante":
        b.lathe([(0, 0), (w, 0), (w, 0.05), (w * 0.62, 0.07), (w * 0.55, h * 0.62), (w * 0.72, h * 0.64), (w * 0.72, h * 0.7), (w * 0.6, h * 0.72), (w * 0.45, h * 0.9), (w * 0.14, h * 0.94), (w * 0.14, h), (0, h)], a.main, 24)
        for k, r in ((90, 0.42), (-90, 0.42), (180, 0.52)):
            with b.at(turn(k) @ shift(0, 0, h * 0.5)):
                b.cyl((0, w * 0.4, 0), (0, w * 0.95, 0), w * r, a.main, seg=18)
                b.cyl((0, w * 0.95, 0), (0, w * 1.05, 0), w * r * 0.5, a.side, seg=6)
    else:  # jardineira
        t = 0.06
        for x0, x1, y0, y1 in ((-w, w, -d, -d + t), (-w, w, d - t, d), (-w, -w + t, -d + t, d - t), (w - t, w, -d + t, d - t)):
            b.box(x0, x1, y0, y1, 0, h * 0.6, a.main, 0.006)
        b.box(-w + t, w - t, -d + t, d - t, 0, h * 0.55, "terra")
        rng = random.Random(a.n or 3)
        for i in range(max(3, round(a.W / 0.16))):
            x = -w + t + (a.W - 2 * t) * (i + 0.5) / max(3, round(a.W / 0.16))
            r = min(d * 0.8, h * 0.22) * rng.uniform(0.8, 1.0)
            b.ball((x, rng.uniform(-0.2, 0.2) * d, h - r * 1.05 - rng.uniform(0, 0.06) * h), r, ("folha", rng.choice(("#4E7F33", "#5C8F3B", "#3F6E2C"))), seg=10)


def andaime(b, a):
    m, n = a.floors or max(1, round(a.H / 2.0)), a.n or max(1, round(a.W / 2.4))
    w, d, fh = a.W / 2, a.D / 2, a.H / m
    pole = lambda p, q: b.cyl(p, q, 0.024, a.main, seg=8)
    for i in range(n + 1):
        x = -w + a.W * i / n
        for y in (-d, d):
            pole((x, y, 0), (x, y, a.H))
            b.box(x - 0.07, x + 0.07, y - 0.07, y + 0.07, 0, 0.015, a.main)
        for j in range(m + 1):
            z = min(a.H - 0.03, max(0.2, fh * j))
            pole((x, -d, z), (x, d, z))
    for j in range(m + 1):
        z = min(a.H - 0.03, max(0.2, fh * j))
        for y in (-d, d):
            pole((-w, y, z), (w, y, z))
        if j:
            for k in range(3):
                b.box(-w, w, -d + 0.03 + (a.D - 0.06) * k / 3, -d + 0.02 + (a.D - 0.06) * (k + 1) / 3, z + 0.024, z + 0.06, a.side)
    for j in range(m):
        for i in range(n):
            if (i + j) % 2 == 0:
                pole((-w + a.W * i / n, d, fh * j + 0.1), (-w + a.W * (i + 1) / n, d, fh * (j + 1) - 0.05))


def grua(b, a):
    h, back = a.H, a.W * 0.27
    front, s = a.W - back, 0.8

    def lattice(length, side, place, seg):
        with b.at(place):
            q = side / 2
            for sx in (-q, q):
                for sy in (-q, q):
                    b.box(sx - 0.05, sx + 0.05, sy - 0.05, sy + 0.05, 0, length, a.main)
            for k in range(seg):
                z0, z1 = length * k / seg, length * (k + 1) / seg
                for t in range(4):
                    with b.at(turn(90 * t)):
                        lo, hi = (-q, q) if k % 2 else (q, -q)
                        b.cyl((lo, q, z0), (hi, q, z1), 0.03, a.main, seg=6)

    top = h * 0.86
    b.box(-1.6, 1.6, -1.6, 1.6, 0, 0.4, CONCRETE, 0.03)
    lattice(top - 0.4, 1.5, shift(0, 0, 0.4), max(4, round(top / 1.8)))
    b.cyl((0, 0, top), (0, 0, top + 0.5), 1.0, a.side, seg=24)
    b.box(0.5, 1.9, -1.7, -0.6, top + 0.5, top + 2.0, a.main, 0.05)
    b.box(0.6, 1.8, -1.72, -1.7, top + 1.0, top + 1.8, DARK_GLASS)
    lattice(front, s, shift(0, 0, top + 1.1) @ turn(90, "Y"), max(6, round(front / 1.4)))
    lattice(back, s, shift(0, 0, top + 1.1) @ turn(-90, "Y"), max(3, round(back / 1.4)))
    b.box(-back, -back + 1.6, -0.6, 0.6, top - 0.3, top + 0.7, CONCRETE, 0.03)
    b.cyl((0, 0, top + 1.0), (0, 0, h), 0.12, a.main, seg=10)
    b.cyl((0, 0, h - 0.1), (front * 0.72, 0, top + 1.5), 0.03, DARK, seg=6)
    b.cyl((0, 0, h - 0.1), (-back * 0.85, 0, top + 1.5), 0.03, DARK, seg=6)
    x, low = front * 0.62, top * 0.55
    b.box(x - 0.5, x + 0.5, -0.4, 0.4, top + 0.5, top + 0.68, a.side)
    for y in (-0.15, 0.15):
        b.cyl((x, y, low + 0.4), (x, y, top + 0.55), 0.015, DARK, seg=6)
    b.box(x - 0.15, x + 0.15, -0.2, 0.2, low, low + 0.45, ("metal_pintado", "#D6271C"), 0.03)


WALL = ("reboco", None)
FRAME = ("metal_pintado", "#2E3236")
STEEL = ("metal_escuro", None)
WOOD = ("madeira", None)
KINDS = {
    "fachada": (fachada, (12.0, 0.3, 6.0), ("residencial", "sacada", "comercial", "vidro", "classica", "industrial", "brise", "loja", "portaria", "garagem", "cega", "chapa", "aberta"), WALL, FRAME, "trecho de fachada de prédio com janelas; count = vãos, floors = andares"),
    "estrutura": (estrutura, (12.0, 10.0, 9.0), ("nucleo", "colunas", "obra"), CONCRETE, ("reboco", "#CFCBC2"), "lajes e pilares do prédio; floors = andares"),
    "platibanda": (platibanda, (12.0, 10.0, 1.1), ("simples", "cornija", "vidro"), WALL, CONCRETE, "laje de cobertura com mureta em volta"),
    "telhado_industrial": (telhado_industrial, (15.0, 12.0, 2.4), ("shed", "arco"), ("metal_pintado", "#A9B0B4"), STEEL, "telhado de fábrica: dente de serra ou arco"),
    "letreiro": (letreiro, (3.0, 0.15, 0.6), ("caixa", "painel", "neon", "totem"), ("luz", "#FFF3D6"), ("metal_pintado", "#1F2A36"), "letreiro; text é o que está escrito"),
    "revestimento": (revestimento, (3.0, 0.08, 2.7), ("ripado", "boiserie", "cobogo", "canjiquinha", "acolchoado", "placa_3d"), WOOD, STEEL, "painel de parede decorado"),
    "divisoria": (divisoria, (3.0, 0.4, 2.4), ("vidro", "biombo", "banheiro", "baia"), ("tecido", "#8E9AA3"), STEEL, "divisória de escritório, biombo ou cabines"),
    "forro": (forro, (4.0, 4.0, 0.2), ("modular", "sanca", "ripado"), WHITE, ("metal_pintado", "#E9EAEA"), "forro com luz; Z é a face de baixo"),
    "rodape": (rodape, (3.0, 0.018, 0.12), ("rodape", "roda_teto", "moldura"), ("madeira_pintada", None), ("madeira_pintada", None), "acabamento reto em X"),
    "porta_automatica": (porta_automatica, (2.8, 0.16, 2.5), ("correr", "giratoria"), STEEL, STEEL, "entrada de vidro; open_deg 90 = aberta"),
    "portao_garagem": (portao_garagem, (3.0, 0.14, 2.4), ("seccional", "enrolar", "basculante"), ("metal_pintado", "#E6E7E5"), STEEL, "portão de garagem; open_deg 90 = aberto"),
    "elevador": (elevador, (1.5, 0.24, 2.5), ("portas", "panoramico"), ("metal", None), STEEL, "porta de elevador ou cabine de vidro; open_deg 90 = aberta"),
    "claraboia": (claraboia, (2.4, 1.8, 0.35), ("plana", "piramide", "domo"), GLASS, STEEL, "claraboia de vidro"),
    "marquise": (marquise, (4.0, 1.6, 0.35), ("concreto", "vidro"), CONCRETE, STEEL, "marquise de entrada, sai para -Y"),
    "cobertura": (cobertura, (4.0, 3.0, 2.6), ("pergolado", "garagem", "onibus", "posto"), WOOD, STEEL, "pergolado, vaga coberta, ponto de ônibus ou cobertura de posto"),
    "escada_incendio": (escada_incendio, (4.2, 1.5, 9.0), (), ("metal_escuro", None), STEEL, "escada de incêndio; floors = andares"),
    "escada_rolante": (escada_rolante, (1.3, 9.0, 5.0), (), ("metal", None), STEEL, "escada rolante; sobe para +Y"),
    "rampa": (rampa, (1.6, 5.0, 0.42), ("acessivel", "garagem"), CONCRETE, METAL, "rampa; sobe para +Y"),
    "calha": (calha, (5.0, 0.2, 3.0), (), ("metal_pintado", "#DADCDD"), METAL, "calha no alto com condutores; count = descidas"),
    "ar_condicionado": (ar_condicionado, (0.8, 0.3, 0.6), ("condensadora", "evaporadora", "janela", "chiller"), ("plastico", "#EDEEEC"), ("plastico", "#8A9094"), "ar-condicionado de fora, de dentro ou de telhado"),
    "caixa_dagua": (caixa_dagua, (1.5, 1.5, 1.25), ("caixa", "torre", "concreto"), ("plastico", "#2F6FB3"), STEEL, "caixa-d'água"),
    "heliponto": (heliponto, (14.0, 14.0, 0.8), (), ("asfalto", None), STEEL, "heliponto com luzes"),
    "bomba_combustivel": (bomba_combustivel, (0.95, 0.8, 1.9), (), ("metal_pintado", "#D6271C"), METAL, "bomba de posto"),
    "urbano": (urbano, (1.6, 0.65, 0.85), ("banco", "lixeira", "hidrante", "jardineira"), WOOD, STEEL, "banco de praça, lixeira, hidrante ou jardineira"),
    "andaime": (andaime, (7.2, 1.1, 6.0), (), METAL, WOOD, "andaime de obra; floors = andares"),
    "grua": (grua, (30.0, 3.2, 28.0), (), ("metal_pintado", "#E8A71C"), STEEL, "grua de obra"),
}
for _name, _row in list(KINDS.items()):
    KINDS[_name] = (_row[0], _row[1], _row[2], _row[3] if isinstance(_row[3], tuple) else (_row[3], None), _row[4] if isinstance(_row[4], tuple) else (_row[4], None), _row[5])

STYLES = {
    ("fachada", "vidro"): (None, (DARK_GLASS, "#16303C"), ("metal_escuro", None)),
    ("fachada", "comercial"): (None, ("reboco", "#D9D6CF"), None),
    ("fachada", "classica"): (None, ("reboco", "#D8B98C"), ("madeira_pintada", None)),
    ("fachada", "industrial"): (None, ("tijolo", None), ("metal_escuro", None)),
    ("fachada", "brise"): (None, ("concreto", None), None),
    ("fachada", "loja"): ((12.0, 0.3, 4.0), None, None),
    ("fachada", "portaria"): ((12.0, 0.3, 3.6), None, None),
    ("fachada", "garagem"): ((12.0, 0.3, 4.0), ("concreto", None), None),
    ("fachada", "cega"): (None, ("concreto", None), None),
    ("fachada", "chapa"): ((12.0, 0.3, 7.0), ("metal_pintado", "#C6CCD0"), None),
    ("fachada", "aberta"): (None, ("concreto", None), None),
    ("letreiro", "neon"): (None, ("luz_vermelha", "#FF3B6B"), None),
    ("letreiro", "painel"): (None, ("plastico", "#FFFFFF"), None),
    ("letreiro", "totem"): ((1.6, 0.35, 5.0), ("plastico", "#D6271C"), None),
    ("revestimento", "boiserie"): (None, ("madeira_pintada", None), ("madeira_pintada", None)),
    ("revestimento", "cobogo"): ((2.0, 0.1, 2.5), ("reboco", "#C8683F"), None),
    ("revestimento", "canjiquinha"): (None, ("pedra", "#B8A78C"), ("concreto", None)),
    ("revestimento", "acolchoado"): (None, ("couro", "#A98363"), None),
    ("revestimento", "placa_3d"): (None, WHITE, WHITE),
    ("divisoria", "vidro"): ((3.0, 0.08, 2.6), None, None),
    ("divisoria", "biombo"): ((2.0, 0.35, 1.8), ("tecido", "#EFE6D2"), ("madeira_escura", None)),
    ("divisoria", "banheiro"): ((2.85, 1.5, 2.0), ("plastico", "#5C7683"), METAL),
    ("divisoria", "baia"): ((1.6, 0.4, 1.4), None, ("metal", None)),
    ("forro", "ripado"): (None, WOOD, None),
    ("rodape", "roda_teto"): ((3.0, 0.1, 0.1), None, None),
    ("rodape", "moldura"): ((3.0, 0.025, 0.06), None, None),
    ("porta_automatica", "giratoria"): ((2.6, 2.6, 2.6), None, None),
    ("portao_garagem", "enrolar"): (None, ("metal", None), None),
    ("portao_garagem", "basculante"): (None, WOOD, None),
    ("elevador", "panoramico"): ((1.8, 1.8, 2.7), None, None),
    ("claraboia", "piramide"): ((2.4, 2.4, 1.1), None, None),
    ("claraboia", "domo"): ((2.0, 2.0, 0.9), None, None),
    ("marquise", "vidro"): ((4.0, 1.6, 1.0), None, None),
    ("cobertura", "garagem"): ((5.4, 5.0, 2.5), ("metal_pintado", "#D5D9DB"), None),
    ("cobertura", "onibus"): ((3.6, 1.5, 2.5), None, None),
    ("cobertura", "posto"): ((14.0, 9.0, 5.4), ("metal_pintado", "#F4F5F5"), ("metal_pintado", "#D9DBDC")),
    ("rampa", "garagem"): ((3.0, 6.0, 1.2), None, CONCRETE),
    ("ar_condicionado", "evaporadora"): ((0.9, 0.22, 0.3), ("plastico", "#F7F7F5"), None),
    ("ar_condicionado", "janela"): ((0.62, 0.5, 0.42), ("plastico", "#E9E5D8"), None),
    ("ar_condicionado", "chiller"): ((3.4, 1.6, 1.7), ("metal_pintado", "#D3D6D6"), STEEL),
    ("caixa_dagua", "torre"): ((3.2, 3.2, 9.0), ("metal_pintado", "#C9CFD2"), None),
    ("caixa_dagua", "concreto"): ((3.0, 2.4, 2.6), CONCRETE, None),
    ("urbano", "lixeira"): ((0.5, 0.5, 1.0), ("metal_pintado", "#2F5D46"), None),
    ("urbano", "hidrante"): ((0.3, 0.3, 0.75), ("metal_pintado", "#C4271C"), METAL),
    ("urbano", "jardineira"): ((1.4, 0.5, 0.75), CONCRETE, None),
}
for _key, (_size, _main, _side) in list(STYLES.items()):
    STYLES[_key] = (_size, _main if _main is None or isinstance(_main, tuple) else (_main, None), _side if _side is None or isinstance(_side, tuple) else (_side, None))
SECOND = {
    "fachada": "reboco", "telhado_industrial": "metal_pintado", "letreiro": "plastico", "revestimento": "metal_escuro", "forro": "metal_escuro",
    "heliponto": "plastico", "cobertura": "plastico", "bomba_combustivel": "plastico", "divisoria": "plastico",
}
JOINED = {"fachada", "revestimento", "forro", "rodape", "divisoria", "andaime"}
SCALED = {"bomba_combustivel"}
