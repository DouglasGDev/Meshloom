"""Rua em peças: vias, sinal, placa, poste, pintura de chão e tudo o que fica na calçada."""

import math

from . import modules_build as base
from .buildkit import shift, turn
from .modules_build import DARK, GLASS, METAL

CONCRETE, WHITE, YELLOW = ("concreto", None), ("plastico", "#EDEDE6"), ("plastico", "#F2C230")
GREEN = ("grama", None)
ROAD, CURB = 0.12, 0.27  # as mesmas alturas da peça rua, para emendar


def _dashes(b, x, d, mat=YELLOW, step=4.0):
    n = max(1, round(2 * d / step))
    for i in range(n):
        y = -d + 2 * d * (i + 0.5) / n
        b.box(x - 0.06, x + 0.06, y - d / n * 0.54, y + d / n * 0.54, ROAD, ROAD + 0.004, mat)


def _ring(b, r0, r1, z0, z1, mat, seg=48, start=0.0, sweep=2 * math.pi):
    at = lambda r, k: (r * math.cos(start + sweep * k / seg), r * math.sin(start + sweep * k / seg))
    for k in range(seg):
        inner = [at(r0, k + 1), at(r0, k)] if r0 > 0.01 else [(0.0, 0.0)]
        b.prism([at(r1, k), at(r1, k + 1)] + inner, z0, z1, mat)


def via(b, a):
    w, d, side = a.W / 2, a.D / 2, 1.5
    style = a.style
    if style == "avenida":
        b.box(-w + side, w - side, -d, d, 0, ROAD, a.main)
        for s in (-1, 1):
            b.box(s * (w - side), s * w, -d, d, 0, CURB, a.side, 0.02)
            b.box(s * (w - side - 0.12), s * (w - side - 0.02), -d, d, ROAD, ROAD + 0.004, WHITE)
            _dashes(b, s * (w - side + 1.0) / 2, d, WHITE)
        b.box(-1.0, 1.0, -d, d, 0, CURB, a.side, 0.02)
        b.box(-0.85, 0.85, -d, d, CURB, CURB + 0.02, GREEN)
    elif style == "rotatoria":
        r = min(w, d)
        n = 24
        # Asfalto redondo até a calçada, com quatro bocas do tamanho da rua comum.
        _ring(b, 0, r - side, 0, ROAD, a.main)
        road = 3.5
        for k in range(4):
            with b.at(turn(90 * k)):
                b.box(-road, road, -r, -r + side + 1.4, 0, ROAD - 0.001, a.main)
                half = math.asin(min(0.95, (road + 0.0) / (r - side)))
                start = -math.pi / 2 + half
                sweep = math.pi / 2 - 2 * half
                at = lambda q, i: (q * math.cos(start + sweep * i / n), q * math.sin(start + sweep * i / n))
                corner = [at(r - side, i) for i in range(n + 1)]
                b.prism(corner[::-1] + [(road, -r), (r, -r), (r, -road)], 0, CURB, a.side)
                b.box(-road + 0.2, road - 0.2, -r + side + 0.25, -r + side + 0.55, ROAD, ROAD + 0.004, WHITE)
        island = max(1.2, (r - side) * 0.42)
        _ring(b, 0, island, 0, CURB, a.side)
        _ring(b, 0, island - 0.2, CURB, CURB + 0.02, GREEN)
    elif style == "ciclovia":
        b.box(-w, w, -d, d, 0, ROAD, a.main)
        for s in (-1, 1):
            b.box(s * (w - 0.1), s * w, -d, d, ROAD, ROAD + 0.004, WHITE)
        _dashes(b, 0, d, YELLOW, 2.0)
    elif style == "terra":
        b.box(-w, w, -d, d, 0, ROAD * 0.6, a.main)
        for s in (-1, 1):
            b.box(s * w * 0.42 - 0.22, s * w * 0.42 + 0.22, -d, d, ROAD * 0.6, ROAD * 0.6 + 0.004, ("terra", "#5E4630"))
        b.box(-0.35, 0.35, -d, d, ROAD * 0.6, ROAD * 0.6 + 0.05, GREEN)
    elif style == "sem_saida":
        r = w - side
        b.box(-3.5, 3.5, -d, 0, 0, ROAD, a.main)
        _ring(b, 0, r, 0, ROAD - 0.001, a.main)
        _ring(b, r, w, 0, CURB, a.side, 40, -math.pi / 2 + math.asin(3.5 / r), 2 * math.pi - 2 * math.asin(3.5 / r))
        for s in (-1, 1):
            b.box(s * 3.5, s * (3.5 + side), -d, -math.sqrt(max(0.0, r * r - 3.5**2)) + 0.15, 0, CURB, a.side)
    elif style == "estacionamento":
        b.box(-w, w, -d, d, 0, ROAD, a.main)
        n = a.n or max(1, round(a.W / 2.5))
        for i in range(n + 1):
            x = max(-w + 0.05, min(w - 0.05, -w + a.W * i / n))
            b.box(x - 0.05, x + 0.05, -d + 0.2, d - 0.4, ROAD, ROAD + 0.004, WHITE)
        for i in range(n):
            x = -w + a.W * (i + 0.5) / n
            b.box(x - 0.8, x + 0.8, d - 0.55, d - 0.4, ROAD, ROAD + 0.1, CONCRETE, 0.02)
    elif style == "lombada":
        b.box(-w, w, -d, d, 0, ROAD, a.main)
        r = min(1.0, d * 0.45)
        arc = [(-r + 2 * r * k / 12, ROAD - 0.005 + 0.1 * math.sin(math.pi * k / 12)) for k in range(13)]
        n = max(4, round(a.W / 0.8))
        for i in range(n):
            b.prism([(y, z) for y, z in arc], -w + a.W * i / n, -w + a.W * (i + 1) / n, YELLOW if i % 2 else ("plastico", "#232426"), "x")
    elif style == "ponte":
        h = a.H
        deck = h - 0.75
        b.box(-w, w, -d, d, deck, deck + 0.35, CONCRETE, 0.02)
        b.box(-w + 1.0, w - 1.0, -d, d, deck + 0.35, deck + 0.4, a.main)
        for s in (-1, 1):
            b.box(s * (w - 0.35), s * w, -d, d, deck + 0.35, h - 0.12, a.side, 0.03)
            b.box(s * (w - 0.38), s * (w + 0.0), -d, d, h - 0.12, h, CONCRETE, 0.03)
            b.box(s * w * 0.55 - 0.3, s * w * 0.55 + 0.3, -d, d, deck - 0.7, deck, CONCRETE)
        n = max(1, round(a.D / 12))
        for i in range(n):
            y = -d + a.D * (i + 0.5) / n
            b.box(-w * 0.85, w * 0.85, y - 0.5, y + 0.5, deck - 1.4, deck - 0.7, CONCRETE, 0.04)
            for x in (-w * 0.5, w * 0.5):
                b.cyl((x, y, 0), (x, y, deck - 1.4), 0.5, CONCRETE, seg=24)
        for k in range(max(1, round(a.D / 4))):
            y = -d + a.D * (k + 0.5) / max(1, round(a.D / 4))
            b.box(-0.06, 0.06, y - 1, y + 1, deck + 0.4, deck + 0.404, YELLOW)
    elif style == "tunel":
        h, t = a.H, 0.6
        n = 18
        arc = [(-(w - t) * math.cos(math.pi * k / n), h * 0.35 + (h * 0.65 - t) * math.sin(math.pi * k / n)) for k in range(n + 1)]
        hole = [(-(w - t), 0)] + arc + [((w - t), 0)]
        outer = [(-w, 0), (-w, h)] + [(-w + a.W * k / (len(hole) - 4), h) for k in range(1, len(hole) - 4)] + [(w, h), (w, 0)]
        for (p, q), (r, s) in zip(zip(outer, outer[1:]), zip(hole, hole[1:])):
            b.prism([p, q, s, r] if p != q else [p, s, r], -d, d, a.side, "y")
        b.box(-w + t, w - t, -d, d, 0, ROAD, a.main)
        for k in range(max(1, round(a.D / 3))):
            y = -d + a.D * (k + 0.5) / max(1, round(a.D / 3))
            b.box(-0.7, 0.7, y - 0.12, y + 0.12, h - t - 0.1, h - t - 0.03, "luz")
        _dashes(b, 0, d)


def pintura(b, a):
    """Tinta sobre o asfalto: 6 mm para não piscar com o chão."""
    w, d, t, mat = a.W / 2, a.D / 2, a.H, a.main
    if a.style == "pedestre":
        n = a.n or max(2, round(a.W / 0.8))
        for i in range(n):
            x = -w + a.W * (i + 0.5) / n
            b.box(x - a.W / n * 0.28, x + a.W / n * 0.28, -d, d, 0, t, mat)
    elif a.style in ("seta", "seta_esquerda", "seta_direita"):
        s = {"seta": 0, "seta_esquerda": -1, "seta_direita": 1}[a.style]
        k = w * 0.22
        if not s:
            b.box(-k, k, -d, d * 0.35, 0, t, mat)
            b.prism([(-w, d * 0.35), (w, d * 0.35), (0, d)], 0, t, mat)
        else:
            b.box(-k - s * w * 0.4, k - s * w * 0.4, -d, d * 0.5, 0, t, mat)
            b.box(-s * w * 0.4 - s * k, s * w * 0.35, d * 0.5, d * 0.5 + 2 * k, 0, t, mat)
            y = d * 0.5 + k
            b.prism([(s * w * 0.35, y - k * 2.6), (s * w, y), (s * w * 0.35, y + k * 2.6)], 0, t, mat)
    elif a.style == "vaga":
        for x0, x1, y0, y1 in ((-w, -w + 0.1, -d, d), (w - 0.1, w, -d, d), (-w + 0.1, w - 0.1, d - 0.1, d)):
            b.box(x0, x1, y0, y1, 0, t, mat)
    elif a.style == "cadeirante":
        b.box(-w, w, -d, d, 0, t * 0.5, ("plastico", "#2457A8"))
        with b.at(shift(0, 0, t * 0.5)):
            s = min(w, d)
            _ring(b, s * 0.36, s * 0.46, 0, t * 0.5, mat, 30, math.radians(150), math.radians(230))
            b.box(-s * 0.16, -s * 0.04, -s * 0.05, s * 0.5, 0, t * 0.5, mat)
            b.box(-s * 0.16, s * 0.3, -s * 0.05, s * 0.06, 0, t * 0.5, mat)
            b.box(s * 0.2, s * 0.32, -s * 0.5, -s * 0.05, 0, t * 0.5, mat)
            b.box(-s * 0.04, s * 0.24, s * 0.2, s * 0.3, 0, t * 0.5, mat)
            with b.at(shift(-s * 0.1, s * 0.66, 0)):
                _ring(b, 0, s * 0.12, 0, t * 0.5, mat, 16)
    else:  # texto no chão
        with b.at(turn(-90, "X")):
            b.text(a.text or "PARE", a.W, a.D, t, mat)


def _lamp(b, z, lit, y=-0.215, r=0.115, visor=True, body=DARK, x=0.0, vertical=True):
    colours = (("#FF3524", "#4A1512"), ("#FFC021", "#4A3A10"), ("#35D06A", "#123D22"))
    for i, (on, off) in enumerate(colours):
        cz, cx = (z - 0.32 * i, x) if vertical else (z, x + 0.32 * (i - 1))
        b.cyl((cx, y, cz), (cx, y - 0.02, cz), r, ("luz", on) if lit == i + 1 else ("plastico", off), seg=20)
        if visor:
            with b.at(shift(cx, y - 0.005, cz)):
                arc = [(0.135 * math.cos(math.pi * k / 8), 0.135 * math.sin(math.pi * k / 8)) for k in range(9)]
                b.prism(arc + [(p * 0.9, q * 0.9) for p, q in arc[::-1]], -0.14, 0, body, "y")


def semaforo(b, a):
    lit = 3 if a.n not in (1, 2) else a.n
    if a.style == "coluna":
        return base.semaforo(b, a)
    h = a.H
    if a.style == "pedestre":
        b.cyl((0, 0, 0), (0, 0, h), 0.05, a.main, seg=14)
        b.box(-0.15, 0.15, -0.2, -0.04, h - 0.62, h, a.main, 0.02)
        for i, (on, off) in enumerate((("#FF3524", "#4A1512"), ("#35D06A", "#123D22"))):
            z = h - 0.16 - 0.3 * i
            mat = ("luz", on) if (lit == 3) == (i == 1) else ("plastico", off)
            b.box(-0.11, 0.11, -0.204, -0.2, z - 0.11, z + 0.11, "plastico_preto")
            with b.at(shift(0, -0.205, z)):  # bonequinho parado ou andando
                b.cyl((0, 0, 0.065), (0, -0.004, 0.065), 0.02, mat, seg=12)
                b.box(-0.018, 0.018, -0.004, 0, -0.02, 0.04, mat)
                step = 0.03 if i else 0.0
                for s in (-1, 1):
                    b.prism([(s * 0.004 - 0.009, -0.02), (s * 0.004 + 0.009, -0.02), (s * (0.01 + step) + 0.009, -0.09), (s * (0.01 + step) - 0.009, -0.09)], -0.004, 0, mat, "y")
        b.box(-0.05, 0.05, -0.09, -0.04, 1.0, 1.16, YELLOW, 0.01)
        b.cyl((0, -0.09, 1.08), (0, -0.1, 1.08), 0.025, METAL, seg=14)
        return
    if a.style == "obra":
        for s in (-1, 1):
            b.box(s * 0.28 - 0.02, s * 0.28 + 0.02, -a.D / 2, a.D / 2, 0, 0.05, a.main)
            b.cyl((s * 0.28, 0, 0.04), (0, 0, h * 0.55), 0.02, a.main, seg=8)
        b.cyl((0, 0, h * 0.5), (0, 0, h - 0.9), 0.03, a.main, seg=10)
        b.box(-0.17, 0.17, -0.1, 0.08, h - 1.0, h, YELLOW, 0.03)
        _lamp(b, h - 0.18, lit, -0.095, body=YELLOW)
        return
    # braço sobre a rua: a coluna fica na origem e o braço vai para -X
    arm = a.W - 0.3
    b.lathe([(0.16, 0), (0.16, 0.05), (0.11, 0.08), (0.07, h)], a.main, 18)
    b.tube([(0, 0, h - 0.9), (-arm * 0.12, 0, h - 0.4), (-arm, 0, h - 0.25)], 0.05, a.main, 12)
    spots = (-arm + 0.2,) if a.style == "braco" else (-arm + 0.2, -arm * 0.5)
    for x in spots:
        with b.at(shift(x, 0.08, 0)):
            b.box(-0.17, 0.17, -0.2, -0.02, h - 1.15, h - 0.15, a.main, 0.03)
            b.box(-0.26, 0.26, -0.03, -0.02, h - 1.24, h - 0.06, "plastico_preto")
            _lamp(b, h - 0.33, lit, -0.2, body=a.main)
    with b.at(shift(0, 0, 0)):
        b.box(-0.15, 0.15, -0.26, -0.08, 2.2, 3.15, a.main, 0.03)
        with b.at(shift(0, -0.055, 0)):
            _lamp(b, 3.0, lit, -0.205, body=a.main)


def poste(b, a):
    if a.style in ("moderno", "classico"):
        return base.poste(b, a)
    h = a.H
    if a.style == "duplo":
        b.lathe([(0.16, 0), (0.16, 0.05), (0.1, 0.08), (0.06, h * 0.95)], a.main, 16)
        for s in (-1, 1):
            y = s * (a.D / 2 - 0.02)
            b.tube([(0, 0, h * 0.93), (0, y * 0.35, h * 0.985), (0, y * 0.75, h)], 0.035, a.main, 10)
            b.box(-0.11, 0.11, y * 0.62, y, h - 0.05, h + 0.04, a.main, 0.02)
            b.box(-0.09, 0.09, y * 0.68, y * 0.97, h - 0.062, h - 0.048, "luz")
    elif a.style == "praca":
        b.lathe([(0.17, 0), (0.17, 0.1), (0.08, 0.2), (0.05, h * 0.86), (0.09, h * 0.88), (0.0, h * 0.885)], a.main, 20)
        r = min(0.22, h * 0.07)
        b.ball((0, 0, h - r), r, ("luz", "#FFF1D0"), seg=24)
    elif a.style == "solar":
        b.lathe([(0.12, 0), (0.12, 0.05), (0.06, 0.08), (0.05, h * 0.93)], a.main, 16)
        b.box(-0.12, 0.12, -a.D * 0.6, 0, h * 0.86, h * 0.89, a.main, 0.01)
        b.box(-0.1, 0.1, -a.D * 0.58, -a.D * 0.2, h * 0.855, h * 0.86, "luz")
        with b.at(shift(0, 0, h * 0.95) @ turn(25, "X")):
            b.box(-0.45, 0.45, -0.3, 0.3, -0.02, 0.02, a.main)
            b.box(-0.43, 0.43, -0.28, 0.28, 0.02, 0.026, ("vidro_escuro", "#14264A"))
    else:  # poste de energia
        b.lathe([(0.17, 0), (0.11, h), (0, h)], CONCRETE, 16)
        for z, w in ((h - 0.35, a.W / 2), (h - 1.4, a.W * 0.38)):
            b.box(-w, w, -0.2, -0.1, z - 0.06, z + 0.06, ("madeira_escura", None), 0.01)
            for k in (-0.9, -0.45, 0.45, 0.9):
                b.lathe_at((w * k, -0.15, z + 0.06), [(0, 0), (0.05, 0), (0.03, 0.05), (0.055, 0.08), (0.03, 0.13), (0, 0.15)], ("plastico", "#D8D2C4"), 12)
        b.cyl((0.36, -0.1, h - 3.2), (0.36, -0.1, h - 2.3), 0.24, ("metal_pintado", "#8D9599"), seg=22)
        for z in (h - 3.0, h - 2.5):
            b.box(0, 0.2, -0.13, -0.07, z - 0.03, z + 0.03, METAL)
        for k in (-0.1, 0.1):
            b.lathe_at((0.36 + k, -0.1, h - 2.3), [(0, 0), (0.035, 0), (0.05, 0.05), (0.03, 0.12), (0, 0.16)], ("plastico", "#D8D2C4"), 10)


def placa(b, a):
    if a.style not in ("rua", "velocidade", "seta", "painel_rodovia"):
        return base.placa(b, a)
    white = a.second or ("plastico", "#F4F4F2")
    if a.style == "painel_rodovia":
        w, h = a.W / 2, a.H
        board = min(2.2, h * 0.34)
        for s in (-1, 1):
            b.box(s * (w - 0.25), s * (w - 0.05), -0.1, 0.1, 0, h, a.side, 0.01)
        b.box(-w, w, -0.18, -0.12, h - board, h, a.main, 0.02)
        with b.at(shift(0, -0.18, h - board / 2)):
            b.text(a.text or "CENTRO", a.W * 0.8, board * 0.5, 0.015, white)
        return
    b.cyl((0, 0.025, 0), (0, 0.025, a.H - 0.02), 0.025, a.side, seg=10)
    if a.style == "velocidade":
        r = a.W / 2
        z = a.H - r
        ring = lambda q: [(q * math.cos(2 * math.pi * k / 36), z + q * math.sin(2 * math.pi * k / 36)) for k in range(36)]
        b.prism(ring(r), -0.012, 0, a.main, "y")
        b.prism(ring(r * 0.8), -0.014, -0.012, white, "y")
        with b.at(shift(0, -0.014, z)):
            b.text(a.text or "60", a.W * 0.58, a.W * 0.36, 0.004, ("plastico", "#17181A"))
        return
    w, h = a.W / 2, 0.22
    z = a.H - h
    if a.style == "seta":
        b.prism([(-w, z), (w - 0.14, z), (w, z + h / 2), (w - 0.14, z + h), (-w, z + h)], -0.015, 0.0, a.main, "y")
    else:
        b.box(-w, w, -0.015, 0.0, z, z + h, a.main, 0.004)
    with b.at(shift(-0.04 if a.style == "seta" else 0, -0.015, z + h / 2)):
        b.text(a.text or ("CENTRO" if a.style == "seta" else "RUA DAS FLORES"), a.W * 0.8, h * 0.5, 0.004, white)


def calcada_item(b, a):
    w, d, h, s = a.W / 2, a.D / 2, a.H, a.style
    if s == "cone":
        b.box(-w, w, -w, w, 0, h * 0.06, a.side, 0.008)
        r = w * 0.72
        at = lambda z: r * (1 - z / h) + 0.022
        z0 = h * 0.06
        for z1, m in ((h * 0.38, a.main), (h * 0.55, WHITE), (h * 0.7, a.main), (h * 0.84, WHITE), (h, a.main)):
            b.cyl((0, 0, z0), (0, 0, z1), at(z0), m, r1=at(z1), seg=24, caps=z1 == h)
            z0 = z1
    elif s == "cavalete":
        for x in (-w + 0.1, w - 0.1):
            for y in (-1, 1):
                b.prism([(y * d, 0), (y * (d - 0.05), 0), (y * 0.0, h), (y * 0.05, h)], x - 0.02, x + 0.02, a.side, "x")
        for z in (h * 0.55, h * 0.82):
            y = -d * (1 - z / h) - 0.01
            n = max(4, round(a.W / 0.18))
            for i in range(n):
                b.box(-w + a.W * i / n, -w + a.W * (i + 1) / n, y - 0.03, y, z - 0.08, z + 0.08, a.main if i % 2 else WHITE)
    elif s == "barreira":  # new jersey
        b.prism([(-d, 0), (d, 0), (d, 0.08), (d * 0.55, h * 0.4), (d * 0.3, h), (-d * 0.3, h), (-d * 0.55, h * 0.4), (-d, 0.08)], -w, w, a.main, "x")
    elif s == "defensa":
        n = max(1, round(a.W / 2.0))
        for i in range(n + 1):
            x = max(-w + 0.05, min(w - 0.05, -w + a.W * i / n))
            b.box(x - 0.05, x + 0.05, 0.02, d, 0, h - 0.03, METAL)
        p = [(0.0, 0.0), (-0.07, 0.06), (-0.07, 0.11), (-0.01, 0.16), (-0.07, 0.21), (-0.07, 0.26), (0.0, 0.32)]
        k = d / 0.09
        rail = [(y * k * 1.0 + 0.01, z + h - 0.32) for y, z in p]
        b.prism(rail + [(y + 0.012, z) for y, z in rail[::-1]], -w, w, METAL, "x")
    elif s == "bueiro":
        b.cyl((0, 0, 0), (0, 0, h), w, a.main, seg=40)
        for k in range(-3, 4):
            q = w * 0.85 * math.sqrt(max(0.05, 1 - (k / 4) ** 2))
            for i in range(-3, 4):
                x, y = i * w * 0.22, k * w * 0.22
                if x * x + y * y < (w * 0.8) ** 2:
                    b.box(x - w * 0.07, x + w * 0.07, y - w * 0.03, y + w * 0.03, h, h + 0.006, a.main)
    elif s == "boca_lobo":
        b.box(-w, w, -d, d, 0, h * 0.35, CONCRETE)
        b.box(-w, w, d * 0.2, d, h * 0.35, h, CONCRETE, 0.02)
        n = max(4, round(a.W / 0.09))
        for i in range(n):
            x = -w + a.W * (i + 0.5) / n
            b.box(x - 0.018, x + 0.018, -d + 0.03, d * 0.2, h * 0.35, h * 0.5, a.main)
    elif s == "balizador":
        b.lathe([(0, 0), (w, 0), (w, 0.03), (w * 0.75, 0.05), (w * 0.72, h * 0.86), (w * 0.8, h * 0.88), (w * 0.6, h * 0.97), (0, h)], a.main, 24)
        b.cyl((0, 0, h * 0.68), (0, 0, h * 0.78), w * 0.76, WHITE, seg=24)
    elif s == "parquimetro":
        b.cyl((0, 0, 0), (0, 0, h * 0.7), 0.035, a.side, seg=14)
        b.box(-w, w, -d, d, h * 0.68, h * 0.93, a.main, 0.03)
        with b.at(shift(0, 0, h * 0.93)):
            arc = [(w * math.cos(math.pi * k / 12), 0.07 / 0.12 * w * math.sin(math.pi * k / 12)) for k in range(13)]
            b.prism(arc, -d, d, a.main, "y")
        b.box(-w * 0.7, w * 0.7, -d - 0.004, -d, h * 0.82, h * 0.91, "preto_brilhante")
        b.box(-w * 0.15, w * 0.15, -d - 0.006, -d, h * 0.72, h * 0.76, METAL)
    elif s == "bicicletario":
        n = a.n or max(1, round(a.W / 0.75))
        for i in range(n):
            x = -w + a.W * (i + 0.5) / n
            b.tube([(x, -d + 0.03, 0), (x, -d + 0.03, h - 0.12), (x, -d + 0.15, h - 0.024), (x, d - 0.15, h - 0.024), (x, d - 0.03, h - 0.12), (x, d - 0.03, 0)], 0.024, a.main, 12)
    elif s == "correio":
        b.cyl((0, 0, 0), (0, 0, h * 0.45), 0.04, a.side, seg=12)
        b.box(-w, w, -d, d, h * 0.42, h * 0.86, a.main, 0.02)
        with b.at(shift(0, 0, h * 0.86)):
            arc = [(w * math.cos(math.pi * k / 14), h * 0.14 * math.sin(math.pi * k / 14)) for k in range(15)]
            b.prism(arc, -d, d, a.main, "y")
        b.box(-w * 0.6, w * 0.6, -d - 0.012, -d, h * 0.78, h * 0.815, "plastico_preto")
        b.box(-w * 0.5, w * 0.5, -d - 0.004, -d, h * 0.55, h * 0.7, WHITE)
    elif s == "relogio":
        b.lathe([(w * 0.5, 0), (w * 0.5, 0.12), (0.07, 0.25), (0.05, h * 0.78), (0.1, h * 0.8), (0, h * 0.805)], a.main, 20)
        z = h - w
        b.cyl((0, d, z), (0, -d, z), w, a.main, seg=36)
        for q in (-1, 1):
            b.cyl((0, q * d, z), (0, q * (d + 0.008), z), w * 0.86, ("luz", "#FFF6E0"), seg=36)
            with b.at(shift(0, q * (d + 0.008), z) @ turn(0 if q < 0 else 180)):
                for k in range(12):
                    with b.at(turn(30 * k, "Y")):
                        b.box(-0.01, 0.01, -0.004, 0, w * 0.66, w * 0.8, "plastico_preto")
                for ang, size, t in ((-50, 0.42, 0.016), (60, 0.62, 0.011)):
                    with b.at(turn(ang, "Y")):
                        b.box(-t, t, -0.008, 0, -0.04, w * size, "plastico_preto")
    elif s == "banca":
        b.box(-w, w, -d, d, 0, 0.1, CONCRETE)
        b.box(-w, w, d - 0.08, d, 0.1, h - 0.2, a.main)
        for q in (-1, 1):
            b.box(q * w, q * (w - 0.08), -d, d - 0.08, 0.1, h - 0.2, a.main)
        b.box(-w - 0.1, w + 0.1, -d - 0.5, d + 0.05, h - 0.2, h, a.main, 0.03)
        b.box(-w + 0.08, w - 0.08, -d, -d + 0.35, 0.1, 0.9, a.side, 0.01)
        for j in range(3):
            z = 1.1 + 0.4 * j
            b.box(-w + 0.08, w - 0.08, d - 0.3, d - 0.08, z, z + 0.03, a.side)
            n = max(3, round((a.W - 0.2) / 0.28))
            for i in range(n):
                x = -w + 0.1 + (a.W - 0.2) * (i + 0.5) / n
                b.box(x - 0.1, x + 0.1, d - 0.2, d - 0.18, z + 0.03, z + 0.3, ("plastico", ("#C4271C", "#2457A8", "#E8B21C", "#2E8B3D", "#8E3FA0")[(i + j) % 5]))
        with b.at(shift(0, -d - 0.5, h - 0.1)):
            b.text(a.text or "JORNAIS", a.W * 0.6, 0.13, 0.02, WHITE)
    else:  # catraca
        b.box(-w, -w * 0.2, -d, d, 0, h, a.main, 0.03)
        b.cyl((-w * 0.2, 0, h * 0.82), (-w * 0.05, 0, h * 0.82), 0.07, a.side, seg=18)
        for k in range(3):
            t = math.radians(120 * k + 90)
            b.cyl((-w * 0.1, 0, h * 0.82), (w * 0.95 if k == 0 else w * 0.2, 0.42 * math.cos(t) if k else 0, h * 0.82 + (0.0 if k == 0 else 0.42 * math.sin(t))), 0.02, METAL, seg=10)
        b.box(-w * 0.8, -w * 0.4, -d * 0.7, -d * 0.2, h, h + 0.015, ("luz", "#7CE38B"))


def passarela(b, a):
    with b.at(shift(0, a.D / 2 - 1.1, 0)):
        _footbridge(b, a, a.W / 2, 1.1, a.H)


def _footbridge(b, a, w, d, h):
    deck = h - 1.2
    b.box(-w, w, -d, d, deck - 0.3, deck, CONCRETE, 0.02)
    for y in (-d + 0.04, d - 0.04):
        for z in (deck + 0.4, deck + 0.8, h):
            b.cyl((-w, y, z - 0.03), (w, y, z - 0.03), 0.025, a.main, seg=8)
        n = max(2, round(a.W / 1.5))
        for i in range(n + 1):
            x = max(-w + 0.03, min(w - 0.03, -w + a.W * i / n))
            b.box(x - 0.025, x + 0.025, y - 0.025, y + 0.025, deck, h - 0.03, a.main)
    for s in (-1, 1):
        b.box(s * (w - 0.7) - 0.35, s * (w - 0.7) + 0.35, -d * 0.7, d * 0.7, 0, deck - 0.3, CONCRETE, 0.03)
        steps = max(8, round(deck / 0.18))
        run = (a.D - 2.2) / steps
        for i in range(steps):  # escada na lateral, descendo para -Y
            z = deck * (steps - i) / steps
            y = -d - run * (i + 1)
            b.box(s * (w - 1.4), s * w, y, y + run, z - deck / steps, z, CONCRETE)
            b.box(s * (w - 1.4), s * w, y, y + run, max(0, z - deck / steps - 0.22), z - deck / steps, CONCRETE)
        for x in (w - 1.36, w - 0.04):
            b.cyl((s * x, -d, deck + 1.0), (s * x, -d - run * steps, 1.0), 0.025, a.main, seg=8)
            for k in range(0, steps + 1, 5):
                y, z = -d - run * k, deck * (steps - k) / steps
                b.cyl((s * x, y, max(0.0, z - 0.1)), (s * x, y, z + 1.0), 0.018, a.main, seg=6)


ORANGE = ("plastico", "#E8641C")
PAINT = ("metal_pintado", "#2E3236")
KINDS = {
    "via": (via, (14.0, 10.0, 0.27), ("avenida", "rotatoria", "ciclovia", "terra", "sem_saida", "estacionamento", "lombada", "ponte", "tunel"), ("asfalto", None), CONCRETE, "via especial, corre em Y e emenda com rua"),
    "pintura": (pintura, (4.0, 3.0, 0.006), ("pedestre", "seta", "seta_esquerda", "seta_direita", "vaga", "cadeirante", "texto"), WHITE, WHITE, "tinta no asfalto; Z 0.12 sobre rua; text no estilo texto"),
    "semaforo": (semaforo, (0.35, 0.3, 3.4), ("coluna", "braco", "braco_duplo", "pedestre", "obra"), DARK, DARK, "semáforo; count 1 vermelho, 2 amarelo, 3 verde"),
    "poste": (poste, (0.3, 1.6, 6.0), ("moderno", "classico", "duplo", "praca", "solar", "eletrico"), DARK, DARK, "poste de luz ou de energia"),
    "placa": (placa, (0.6, 0.05, 2.4), ("retangular", "redonda", "pare", "triangular", "losango", "rua", "velocidade", "seta", "painel_rodovia"), ("plastico", "#C4271C"), METAL, "placa; text escreve em rua, velocidade, seta e painel_rodovia"),
    "calcada_item": (calcada_item, (0.4, 0.4, 0.7), ("cone", "cavalete", "barreira", "defensa", "bueiro", "boca_lobo", "balizador", "parquimetro", "bicicletario", "correio", "relogio", "banca", "catraca"), ORANGE, PAINT, "equipamento de rua e de obra"),
    "passarela": (passarela, (16.0, 10.0, 6.2), (), ("metal_pintado", "#2F6DB5"), METAL, "passarela de pedestre com escadas, atravessa em X"),
}
for _name, _row in list(KINDS.items()):
    KINDS[_name] = (_row[0], _row[1], _row[2], _row[3] if isinstance(_row[3], tuple) else (_row[3], None), _row[4] if isinstance(_row[4], tuple) else (_row[4], None), _row[5])
STEEL = ("metal_escuro", None)
STYLES = {
    ("via", "rotatoria"): ((30.0, 30.0, 0.29), None, None), ("via", "ciclovia"): ((2.5, 10.0, 0.13), ("asfalto", "#8E3A30"), None), ("via", "terra"): ((5.0, 10.0, 0.12), ("terra", None), None),
    ("via", "sem_saida"): ((20.0, 20.0, 0.27), None, None), ("via", "estacionamento"): ((12.5, 5.5, 0.22), None, None), ("via", "lombada"): ((7.0, 4.0, 0.22), None, None),
    ("via", "ponte"): ((10.0, 24.0, 7.0), None, ("concreto", "#C9C6BD")), ("via", "tunel"): ((11.0, 12.0, 7.0), None, CONCRETE),
    ("pintura", "seta"): ((0.9, 4.0, 0.006), None, None), ("pintura", "seta_esquerda"): ((1.8, 4.0, 0.006), None, None), ("pintura", "seta_direita"): ((1.8, 4.0, 0.006), None, None),
    ("pintura", "vaga"): ((2.5, 5.0, 0.006), None, None), ("pintura", "cadeirante"): ((1.4, 1.4, 0.008), None, None), ("pintura", "texto"): ((2.4, 1.6, 0.006), None, None),
    ("semaforo", "braco"): ((5.2, 0.45, 6.2), None, None), ("semaforo", "braco_duplo"): ((7.5, 0.45, 6.4), None, None), ("semaforo", "pedestre"): ((0.3, 0.25, 2.8), None, None), ("semaforo", "obra"): ((0.6, 0.7, 2.3), None, None),
    ("poste", "duplo"): ((0.3, 3.2, 8.0), None, None), ("poste", "praca"): ((0.44, 0.44, 3.2), None, None), ("poste", "solar"): ((0.9, 1.1, 4.5), ("metal", None), None), ("poste", "eletrico"): ((2.2, 0.6, 9.5), None, None),
    ("placa", "rua"): ((1.1, 0.05, 2.8), ("plastico", "#1F4E9C"), None), ("placa", "seta"): ((1.2, 0.05, 2.4), ("plastico", "#1F7A45"), None), ("placa", "painel_rodovia"): ((6.0, 0.4, 7.0), ("plastico", "#1F7A45"), None),
    ("calcada_item", "cavalete"): ((1.6, 0.6, 1.0), None, STEEL), ("calcada_item", "barreira"): ((2.0, 0.6, 0.81), CONCRETE, None), ("calcada_item", "defensa"): ((4.0, 0.2, 0.75), ("metal", None), None),
    ("calcada_item", "bueiro"): ((0.62, 0.62, 0.03), STEEL, None), ("calcada_item", "boca_lobo"): ((1.1, 0.7, 0.25), STEEL, None), ("calcada_item", "balizador"): ((0.18, 0.18, 0.95), STEEL, None),
    ("calcada_item", "parquimetro"): ((0.26, 0.2, 1.45), ("metal_pintado", "#7D8A91"), STEEL), ("calcada_item", "bicicletario"): ((2.4, 0.8, 0.85), ("metal", None), None),
    ("calcada_item", "correio"): ((0.5, 0.42, 1.35), ("metal_pintado", "#E8B21C"), STEEL), ("calcada_item", "relogio"): ((0.8, 0.2, 3.6), STEEL, None), ("calcada_item", "banca"): ((3.0, 1.8, 2.6), ("metal_pintado", "#2F6D52"), STEEL),
    ("calcada_item", "catraca"): ((0.95, 0.5, 1.0), ("metal", None), STEEL),
}
SECOND = {"placa": "plastico"}
JOINED = {"via"}
