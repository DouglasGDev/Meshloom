"""Monstros em peças: corpo, cabeça, mandíbula, olho, chifre, orelha, braço, perna, asa, cauda...

Desenhadas para um monstro do tamanho de uma pessoa e escaladas pela medida pedida. A origem é a
junta: a cabeça gira no pescoço, o braço no ombro. Frente para -Y; braço, perna, asa, chifre e
orelha são do lado +X, e o outro lado é a mesma peça espelhada. ANCHORS diz onde cada uma se prende.
"""

import math

import numpy as np
from mathutils import Vector

from .buildkit import shift, turn
from .organic import Flesh, rope, spike

BONE, SKIN = ("osso", None), ("pele_monstro", None)
MOUTH, DARK, WHITE = ("pele_monstro", "#7A2430"), ("plastico_preto", None), ("osso", "#F2EAD6")


def _size(b, a):
    """Do tamanho do desenho para a medida pedida."""
    kind = next(k for k, row in KINDS.items() if row[0] is a.fn)
    base = (STYLES.get((kind, a.style)) or (None,))[0] or KINDS[kind][1]
    k = [w / s for w, s in zip((a.W, a.D, a.H), base)]
    if any(abs(v - 1) > 1e-6 for v in k):
        b.verts = [Vector((v.x * k[0], v.y * k[1], v.z * k[2])) for v in b.verts]


def _belly(axis, limit, wide=9.0):
    return lambda c, n: (n[:, axis] < limit) & (np.abs(c[:, 0]) < wide)


# ------------------------------------------------------------------ corpo


def corpo(b, a):
    s, f = a.style, Flesh(blend=0.09)
    soft = a.second or a.main
    pick, res, mats = _belly(1, -0.45, 0.24), 60, [a.main, soft]
    if s == "bipede":
        f.ball((0, 0.0, 0.12), (0.2, 0.15, 0.15)).ball((0, -0.01, 0.42), (0.2, 0.14, 0.24)).ball((0, 0.0, 0.72), (0.27, 0.17, 0.2))
        f.ball((0.13, -0.1, 0.76), (0.14, 0.09, 0.11), 0.05).ball((0.17, 0.09, 0.78), (0.15, 0.09, 0.15), 0.06).limb([(0.12, 0.02, 0.9, 0.1), (0.34, 0.0, 0.84, 0.1)])
        f.limb([(0, 0.02, 0.85, 0.13), (0, -0.02, 1.0, 0.105)])
        for z in (0.3, 0.41, 0.52):
            f.ball((0.055, -0.125, z), (0.055, 0.035, 0.05), 0.025)
    elif s == "gordo":
        f.ball((0, -0.06, 0.32), (0.37, 0.35, 0.34)).ball((0, 0.0, 0.7), (0.32, 0.22, 0.22)).ball((0.14, -0.16, 0.7), (0.15, 0.11, 0.11), 0.05)
        f.limb([(0.14, 0.02, 0.86, 0.13), (0.38, 0.0, 0.8, 0.12)]).limb([(0, 0.0, 0.85, 0.17), (0, -0.05, 1.0, 0.14)]).ball((0, 0.05, 0.1), (0.27, 0.22, 0.16))
        f.cut((0, -0.42, 0.27), 0.028, 0.03)
        pick = _belly(1, -0.4, 0.28)
    elif s == "magro":
        f = Flesh(blend=0.05)
        f.ball((0, 0.02, 0.08), (0.14, 0.1, 0.1)).limb([(0, 0.035, 0.1, 0.09), (0, 0.035, 0.42, 0.085), (0, 0.03, 0.6, 0.11)]).ball((0, 0.0, 0.3), (0.115, 0.085, 0.16), 0.08).ball((0, 0.0, 0.7), (0.17, 0.12, 0.2))
        f.limb([(0.05, 0.03, 0.9, 0.05), (0.27, 0.02, 0.86, 0.055)]).limb([(0, 0.04, 0.86, 0.06), (0, -0.04, 1.0, 0.055)])
        for i in range(5):
            z = 0.56 + 0.07 * i
            f.limb([(0.02, -0.11 + 0.012 * abs(i - 2), z - 0.03, 0.012), (0.13, -0.06, z, 0.014), (0.165, 0.04, z + 0.03, 0.012)], 0.012)
        for i in range(8):
            f.ball((0, 0.12 - 0.012 * abs(i - 4), 0.18 + 0.09 * i), (0.02, 0.028, 0.026), 0.015)
        pick = None
    elif s == "esqueleto":
        spine = [(0, 0.05, 0.05), (0, 0.075, 0.25), (0, 0.06, 0.45), (0, 0.08, 0.68), (0, 0.05, 0.88), (0, -0.01, 1.0)]
        for p, q in zip(spine, spine[1:]):
            for k in range(3):
                c = [p[i] + (q[i] - p[i]) * (k + 0.5) / 3 for i in range(3)]
                b.ball(c, 0.034, a.main, 0.75, 14)
                spike(b, (c[0], c[1] + 0.02, c[2]), (0, 1, -0.35), 0.06, 0.013, a.main)
        for s_ in (-1, 1):
            for i in range(8):
                z, w = 0.84 - 0.052 * i, 0.13 + 0.05 * math.sin(math.pi * (i + 1.5) / 9)
                end = (s_ * 0.022, -0.115 + 0.004 * i, z - 0.07) if i < 6 else (s_ * w * 0.75, -0.07, z - 0.09)
                rope(b, [(0, 0.075, z, 0.012), (s_ * w * 0.7, 0.085, z - 0.005, 0.013), (s_ * w, 0.0, z - 0.035, 0.012), (s_ * w * 0.72, -0.085, z - 0.065, 0.012), (*end, 0.011)], a.main, 8)
            rope(b, [(s_ * 0.02, -0.1, 0.86, 0.013), (s_ * 0.13, -0.05, 0.89, 0.014), (s_ * 0.24, 0.02, 0.88, 0.017)], a.main, 8)  # clavícula
            g = Flesh(sym=False, blend=0.03).limb([(s_ * 0.24, 0.05, 0.87, 0.022), (s_ * 0.16, 0.1, 0.8, 0.02), (s_ * 0.12, 0.1, 0.68, 0.014)]).ball((s_ * 0.17, 0.095, 0.77), (0.055, 0.014, 0.08), 0.02)
            g.put(b, [a.main], res=26)
            g = Flesh(sym=False, blend=0.04).ball((s_ * 0.09, 0.045, 0.09), (0.085, 0.03, 0.085)).limb([(s_ * 0.14, 0.0, 0.03, 0.04), (s_ * 0.05, -0.05, -0.02, 0.024), (0, -0.055, -0.01, 0.024)]).cut((s_ * 0.075, -0.03, 0.0), 0.028)
            g.put(b, [a.main], res=30)
        b.box(-0.02, 0.02, -0.13, -0.105, 0.5, 0.85, a.main, 0.008)
        return _size(b, a)
    elif s == "quadrupede":
        f = Flesh(blend=0.1)
        f.limb([(0, -0.42, 0.36, 0.26), (0, 0.05, 0.37, 0.23), (0, 0.5, 0.41, 0.21)]).ball((0, -0.4, 0.3), (0.22, 0.32, 0.26))
        f.limb([(0, -0.55, 0.48, 0.18), (0, -0.85, 0.72, 0.125)]).ball((0.15, -0.46, 0.36), (0.12, 0.17, 0.22), 0.08).ball((0.13, 0.55, 0.38), (0.12, 0.2, 0.21), 0.08).limb([(0, 0.6, 0.45, 0.17), (0, 0.9, 0.48, 0.1)])
        pick = _belly(2, -0.35)
    elif s == "raptor":
        f = Flesh(blend=0.1)
        f.limb([(0, -0.42, 0.44, 0.17), (0, -0.1, 0.38, 0.22), (0, 0.2, 0.4, 0.2), (0, 0.55, 0.45, 0.115)]).limb([(0, -0.42, 0.48, 0.15), (0, -0.6, 0.72, 0.115)]).ball((0, -0.3, 0.33), (0.17, 0.24, 0.2)).ball((0.12, 0.14, 0.36), (0.12, 0.2, 0.2), 0.08)
        pick = _belly(2, -0.3)
    elif s == "serpente":
        coil = []
        for i in range(26):
            t = i / 25
            g = 2 * math.pi * 1.7 * t
            r = 0.5 - 0.16 * t
            coil.append((r * math.sin(g) * 0.95, r * math.cos(g) * 0.95, 0.1 + 0.16 * t * 1.1, 0.02 + 0.115 * min(1, t * 2.4)))
        x, y, z, _ = coil[-1]
        coil += [(x * 0.6, y * 0.75 + 0.02, 0.45, 0.14), (0.0, 0.12, 0.72, 0.135), (0, 0.07, 0.98, 0.125), (0, -0.05, 1.18, 0.11), (0, -0.16, 1.3, 0.095)]
        f = Flesh(sym=False, blend=0.03)
        f.limb(coil)
        pick, res = (lambda c, n: (n[:, 1] < -0.55) & (c[:, 2] > 0.42) & (np.abs(c[:, 0]) < 0.2)), 84
    elif s == "aracnideo":
        f = Flesh(blend=0.04)
        f.ball((0, -0.22, 0.2), (0.22, 0.26, 0.14)).ball((0, 0.36, 0.3), (0.3, 0.4, 0.28)).limb([(0, -0.02, 0.2, 0.07), (0, 0.08, 0.22, 0.06)])
        for g in range(4):
            y = -0.36 + 0.1 * g
            f.ball((0.19, y, 0.16), 0.05, 0.03)
        f.ball((0, 0.75, 0.24), (0.06, 0.07, 0.05), 0.04)
        pick = lambda c, n: (c[:, 1] > 0.02) & (n[:, 2] > 0.35) & (np.abs(np.abs(c[:, 0]) - 0.1) < 0.045 + 0.03 * np.sin(c[:, 1] * 22))
    elif s == "crustaceo":
        f = Flesh(blend=0.05)
        f.ball((0, 0, 0.18), (0.5, 0.36, 0.17)).ball((0, 0.02, 0.24), (0.36, 0.26, 0.15), 0.08).rough(0.16, 0.012, 3)
        for i in range(5):
            f.ball((0.42 - 0.05 * i, -0.17 - 0.03 * i, 0.19), 0.03, 0.02)
        pick = _belly(2, -0.3)
    elif s == "gosma":
        f = Flesh(sym=False, blend=0.16)
        f.ball((0, 0, 0.36), (0.4, 0.38, 0.36)).ball((0, -0.02, 0.62), (0.26, 0.25, 0.22)).ball((0, 0, 0.05), (0.52, 0.5, 0.07), 0.12)
        for k in range(7):
            g = 2 * math.pi * k / 7 + 0.4 * (k % 3)
            f.ball((0.5 * math.cos(g), 0.48 * math.sin(g), 0.05), (0.13, 0.13, 0.055), 0.1)
            f.limb([(0.33 * math.cos(g), 0.31 * math.sin(g), 0.55 - 0.05 * (k % 3), 0.04), (0.43 * math.cos(g), 0.41 * math.sin(g), 0.22, 0.05)], 0.08)
        f.rough(0.3, 0.02, 2)
        pick = None
        rng = np.random.default_rng(4)
        for _ in range(14):  # bolhas presas por dentro
            d = rng.normal(0, 1, 3)
            d /= np.linalg.norm(d)
            b.ball((d[0] * 0.24, d[1] * 0.22, 0.4 + d[2] * 0.22), float(rng.uniform(0.012, 0.035)), a.side, 1.0, 10)
    elif s == "fantasma":
        f = Flesh(sym=False, blend=0.1)
        f.ball((0, 0, 0.92), (0.19, 0.18, 0.2)).limb([(0, 0.0, 0.8, 0.18), (0, 0.02, 0.5, 0.24), (0, 0.05, 0.25, 0.3)]).limb([(0.1, 0, 0.72, 0.1), (0.3, -0.08, 0.62, 0.075)]).limb([(-0.1, 0, 0.72, 0.1), (-0.3, -0.08, 0.62, 0.075)])
        for k in range(11):
            g = 2 * math.pi * k / 11
            f.limb([(0.26 * math.cos(g), 0.05 + 0.25 * math.sin(g), 0.28, 0.075), (0.33 * math.cos(g), 0.07 + 0.31 * math.sin(g), 0.02 + 0.06 * (k % 2), 0.035)], 0.07)
        f.cut((0, 0.05, -0.05), (0.27, 0.25, 0.4), 0.04)
        pick = None
    elif s == "pedra":
        f = Flesh(blend=0.012)
        rocks = [((0, 0, 0.12), (0.24, 0.18, 0.13), 8), ((0, 0.0, 0.4), (0.2, 0.17, 0.17), -10), ((0, -0.02, 0.72), (0.38, 0.24, 0.2), 5), ((0.27, 0.0, 0.88), (0.19, 0.2, 0.13), 18), ((0.12, -0.18, 0.74), (0.15, 0.1, 0.13), -12), ((0, 0.18, 0.68), (0.2, 0.12, 0.2), 9), ((0, -0.02, 0.95), (0.13, 0.13, 0.08), 0)]
        for c, h, t in rocks:
            f.box(c, h, 0.035, turn=("Y", t))
        f.rough(0.1, 0.014, 1)
        pick, res = None, 66
        for x, z in ((0.1, 0.55), (-0.06, 0.5), (0.0, 0.3)):  # brasa nas fendas
            b.ball((x, -0.12, z), (0.05), a.second or ("lava", None), 0.8, 10)
    elif s == "verme":
        f = Flesh(blend=0.02)
        n = 13
        for i in range(n):
            t = i / (n - 1)
            y = 0.62 - 0.95 * t + 0.0
            z = 0.17 + 0.75 * max(0, t - 0.45) ** 1.5 * 2.0
            r = 0.1 + 0.1 * min(1, t * 2.2) + 0.012 * (i % 2)
            f.ball((0, y, z), (r, r * 0.62 if t < 0.6 else r * 0.85, r))
        pick = _belly(2, -0.3)
    elif s == "esfera":
        f.ball((0, 0, 0.45), 0.44).rough(0.14, 0.014, 6).limb([(0.18, -0.36, 0.72, 0.05), (0, -0.4, 0.76, 0.05)], 0.05)
        f.cut((0, -0.42, 0.17), (0.26, 0.16, 0.075), 0.03)
        for k in range(11):
            x = -0.21 + 0.042 * k
            y = -0.4 * math.sqrt(max(0, 1 - (x / 0.46) ** 2)) + 0.0
            spike(b, (x, y + 0.02, 0.235 - 0.1 * abs(x)), (0, -0.05, -1), 0.075, 0.016, a.side)
            spike(b, (x + 0.02, y + 0.04, 0.095 + 0.1 * abs(x)), (0, -0.05, 1), 0.065, 0.015, a.side)
        pick = lambda c, n: (c[:, 1] < -0.24) & (np.abs(c[:, 2] - 0.17) < 0.07) & (np.abs(c[:, 0]) < 0.24)
        mats = [a.main, a.second or MOUTH]
        res = 70
    elif s == "polvo":
        f.ball((0, 0.05, 0.48), (0.3, 0.32, 0.36)).ball((0, 0.0, 0.15), (0.24, 0.24, 0.15)).ball((0.13, -0.2, 0.3), 0.08, 0.05).rough(0.12, 0.01, 8)
        pick = None
    else:  # caule da planta carnívora
        f = Flesh(sym=False, blend=0.05)
        f.limb([(0, 0.08, 0.0, 0.13), (0.03, 0.12, 0.25, 0.085), (-0.03, 0.1, 0.55, 0.07), (0, 0.0, 0.85, 0.065), (0, -0.12, 1.0, 0.06)])
        for k in range(6):
            g = 2 * math.pi * k / 6
            f.limb([(0, 0.08, 0.06, 0.07), (0.3 * math.cos(g), 0.08 + 0.28 * math.sin(g), 0.03, 0.02)])
        for k in range(9):
            t = k / 9
            g = 2.4 * k
            spike(b, (0.06 * math.cos(g), 0.1 + 0.06 * math.sin(g), 0.2 + 0.6 * t), (math.cos(g), math.sin(g), 0.3), 0.08, 0.014, a.side, (0, 0, -0.6))
        from .modules_plants import leaf

        for k in range(4):
            g = 2 * math.pi * k / 4 + 0.5
            leaf(b, (0, 0.09, 0.12 + 0.08 * k), (math.cos(g), math.sin(g), 0.5), 0.5, 0.24, a.main, "oval", 1.0)
        pick = None
    f.put(b, mats, pick, res)
    _size(b, a)


# ------------------------------------------------------------------ cabeça


def _teeth(b, spots, way, size, mat, r=0.2, bend=(0, 0, 0)):
    for i, p in enumerate(spots):
        for s in (-1, 1) if abs(p[0]) > 1e-6 else (1,):
            k = size * (p[3] if len(p) > 3 else 1)
            spike(b, (s * p[0], p[1], p[2]), (s * way[0], way[1], way[2]), k, k * r, mat, bend, 7, 4)


def _row(p, q, n, sizes=(1,)):
    return [tuple(p[i] + (q[i] - p[i]) * k / max(1, n - 1) for i in range(3)) + (sizes[k % len(sizes)],) for k in range(n)]


def cabeca(b, a):
    s, f = a.style, Flesh(blend=0.05)
    soft, tooth = a.second or a.main, a.side
    pick, res = None, 58
    if s == "dragao":
        f.limb([(0, 0.06, -0.01, 0.12), (0, -0.06, 0.08, 0.14)]).ball((0, -0.1, 0.13), (0.16, 0.2, 0.13)).limb([(0, -0.2, 0.11, 0.115), (0, -0.4, 0.075, 0.08), (0, -0.58, 0.07, 0.068)])
        f.limb([(0.07, -0.3, 0.185, 0.022), (0.12, -0.18, 0.225, 0.034), (0.15, 0.02, 0.235, 0.028), (0.16, 0.12, 0.26, 0.012)], 0.03).ball((0.12, -0.08, 0.07), (0.06, 0.1, 0.07)).ball((0.045, -0.6, 0.105), 0.035, 0.03)
        f.cut((0, -0.42, -0.09), (0.16, 0.3, 0.11), 0.02).cut((0.05, -0.645, 0.115), 0.014, 0.015).cut((0.125, -0.235, 0.165), 0.03, 0.02)
        _teeth(b, _row((0.075, -0.3, 0.03), (0.055, -0.58, 0.022), 8, (1, 0.7)) + [(0.022, -0.635, 0.03, 1.2)], (0.1, -0.1, -1), 0.06, tooth)
        for i in range(3):
            spike(b, (0.0, -0.3 + 0.13 * i, 0.19 + 0.03 * i), (0, 0.6, 1), 0.05 + 0.015 * i, 0.016, tooth, (0, 0.6, 0))
    elif s in ("ogro", "ciclope"):
        f.limb([(0, 0.05, 0.0, 0.14), (0, 0.0, 0.12, 0.15)]).ball((0, -0.03, 0.2), (0.17, 0.18, 0.19)).ball((0.1, -0.12, 0.12), (0.07, 0.08, 0.07)).ball((0, -0.225, 0.135), (0.045, 0.055, 0.05), 0.03).ball((0.035, -0.215, 0.12), 0.03, 0.02)
        if s == "ogro":
            f.limb([(0, -0.185, 0.235, 0.032), (0.09, -0.17, 0.245, 0.036), (0.15, -0.08, 0.235, 0.03)], 0.03).cut((0.075, -0.195, 0.195), 0.034, 0.025)
        else:
            f.limb([(0, -0.17, 0.33, 0.03), (0.09, -0.15, 0.3, 0.035), (0.13, -0.1, 0.25, 0.03)], 0.04).cut((0, -0.2, 0.235), 0.07, 0.03)
        f.cut((0, -0.17, 0.035), (0.13, 0.13, 0.03), 0.02).rough(0.09, 0.006, 4)
        _teeth(b, [(0.02, -0.205, 0.055), (0.055, -0.195, 0.055, 0.9), (0.085, -0.17, 0.055, 0.8)], (0, 0, -1), 0.035, tooth, 0.35)
    elif s == "lobo":
        f.limb([(0, 0.08, 0.0, 0.13), (0, -0.02, 0.1, 0.14)]).ball((0, -0.05, 0.16), (0.14, 0.16, 0.12)).ball((0.1, -0.02, 0.09), (0.07, 0.1, 0.1)).limb([(0, -0.15, 0.14, 0.085), (0, -0.33, 0.095, 0.06), (0, -0.4, 0.09, 0.05)])
        f.limb([(0.03, -0.17, 0.205, 0.022), (0.1, -0.12, 0.215, 0.022)], 0.03).cut((0, -0.3, 0.005), (0.09, 0.2, 0.05), 0.015).cut((0.068, -0.185, 0.175), 0.022, 0.015)
        b.ball((0, -0.445, 0.115), 0.028, "preto_brilhante", 0.75, 14)
        _teeth(b, _row((0.055, -0.2, 0.05), (0.036, -0.37, 0.05), 6, (0.6,)) + [(0.034, -0.41, 0.055, 1.35), (0.012, -0.43, 0.055, 0.5)], (0, -0.05, -1), 0.04, tooth)
        for k in range(9):  # tufos na bochecha
            g = math.radians(-60 + 15 * k)
            for q in (-1, 1):
                spike(b, (q * 0.13, 0.03 + 0.01 * (k % 2), 0.1 + 0.09 * math.sin(g)), (q * 0.6, 0.7, math.sin(g) - 0.3), 0.11, 0.028, a.main, (0, 0.3, -0.4))
    elif s in ("caveira", "zumbi"):
        gaunt = s == "zumbi"
        f = Flesh(blend=0.035)
        f.ball((0, -0.01, 0.2), (0.105, 0.13, 0.115)).ball((0, -0.085, 0.13), (0.075, 0.055, 0.075)).limb([(0.05, -0.125, 0.12, 0.018), (0.095, -0.07, 0.125, 0.017), (0.098, 0.0, 0.14, 0.012)], 0.02).limb([(0.015, -0.13, 0.19, 0.018), (0.08, -0.1, 0.195, 0.018)], 0.02)
        f.limb([(0, 0.03, 0.0, 0.05 if gaunt else 0.03), (0, 0.02, 0.1, 0.06)]).ball((0, -0.115, 0.075), (0.045, 0.03, 0.025), 0.02)
        f.cut((0.045, -0.13, 0.155), (0.029, 0.045, 0.026), 0.012)
        if gaunt:
            f.ball((0, -0.145, 0.125), (0.016, 0.022, 0.025), 0.02).ball((0.06, -0.06, 0.09), (0.03, 0.05, 0.05)).cut((0.075, -0.1, 0.095), 0.02, 0.03)
        else:
            f.cut((0.009, -0.155, 0.112), (0.012, 0.035, 0.02), 0.008).cut((0.075, -0.06, 0.09), (0.02, 0.04, 0.02), 0.02)
        for i in range(7):
            g = math.radians(-66 + 22 * i)
            b.box(*(0.04 * math.sin(g) - 0.0062, 0.04 * math.sin(g) + 0.0062), *(-0.098 - 0.042 * math.cos(g), -0.092 - 0.04 * math.cos(g)), 0.034, 0.062, tooth, 0.003)
        for q in (-1, 1):
            b.ball((q * 0.045, -0.095, 0.155), 0.025, DARK, 1.0, 12) if not gaunt else None
    elif s in ("inseto", "aranha"):
        f.ball((0, -0.08, 0.05), (0.12, 0.13, 0.1)).limb([(0, 0.04, 0.02, 0.06), (0, -0.02, 0.04, 0.08)])
        if s == "inseto":
            f.ball((0, -0.17, 0.0), (0.06, 0.06, 0.05))
            for q in (-1, 1):
                rope(b, [(q * 0.04, -0.17, 0.11, 0.01), (q * 0.1, -0.28, 0.24, 0.008), (q * 0.2, -0.36, 0.26, 0.007), (q * 0.3, -0.42, 0.18, 0.004)], a.main, 8)
                spike(b, (q * 0.06, -0.18, -0.01), (q * 0.7, -1, -0.1), 0.2, 0.028, tooth, (-q * 2.0, -0.2, 0))
                for k in range(3):
                    spike(b, (q * (0.105 + 0.012 * k), -0.24 - 0.04 * k, -0.018), (-q, -0.3, 0), 0.03, 0.009, tooth)
        else:
            for q in (-1, 1):
                rope(b, [(q * 0.045, -0.17, 0.0, 0.035), (q * 0.05, -0.23, -0.02, 0.034), (q * 0.045, -0.24, -0.09, 0.024)], a.main, 12)
                spike(b, (q * 0.045, -0.24, -0.09), (0, -0.2, -1), 0.1, 0.018, tooth, (-q * 0.6, 0.6, 0))
                rope(b, [(q * 0.09, -0.12, -0.02, 0.022), (q * 0.15, -0.26, 0.02, 0.018), (q * 0.14, -0.34, -0.09, 0.012)], a.main, 10)
        res = 40
    elif s == "touro":
        f.limb([(0, 0.1, 0.0, 0.17), (0, 0.0, 0.12, 0.16)]).ball((0, -0.03, 0.2), (0.15, 0.15, 0.13)).limb([(0, -0.12, 0.17, 0.11), (0, -0.3, 0.06, 0.09)]).ball((0, -0.35, 0.05), (0.095, 0.065, 0.07), 0.04)
        f.limb([(0.04, -0.14, 0.255, 0.025), (0.13, -0.08, 0.255, 0.026)], 0.03).cut((0.05, -0.415, 0.065), 0.022, 0.015).cut((0, -0.3, -0.045), (0.09, 0.16, 0.035), 0.015).cut((0.105, -0.16, 0.2), 0.026, 0.02)
        ring = [(0.045 * math.cos(math.pi + math.pi * k / 10), -0.42 - 0.02 * math.sin(math.pi * k / 10), 0.035 + 0.055 * math.sin(math.pi + math.pi * k / 10), 0.007) for k in range(11)]
        rope(b, ring, "latao", 8)
    elif s == "polvo":
        f.limb([(0, 0.06, 0.0, 0.12), (0, 0.0, 0.12, 0.13)]).ball((0, -0.02, 0.2), (0.15, 0.15, 0.14)).ball((0, 0.09, 0.32), (0.16, 0.19, 0.17), 0.08).ball((0.1, -0.12, 0.17), 0.05, 0.03).limb([(0.03, -0.15, 0.24, 0.02), (0.12, -0.12, 0.225, 0.022)], 0.03).rough(0.08, 0.006, 9)
        f.cut((0.095, -0.165, 0.18), 0.026, 0.02)
        for k in range(8):
            x = -0.105 + 0.03 * k
            q = 1 if x > 0 else -1
            c = 0.6 + 0.4 * ((k * 5) % 3) / 2
            rope(b, [(x, -0.12, 0.09, 0.028), (x * 1.3, -0.2, 0.0, 0.025), (x * 1.7, -0.2, -0.14 * c, 0.019), (x * 1.6 + q * 0.03, -0.25, -0.26 * c, 0.012), (x * 1.5 + q * 0.07, -0.31, -0.3 * c, 0.005)], a.main, 10)
    elif s in ("demonio", "goblin"):
        f = Flesh(blend=0.035)
        imp = s == "goblin"
        f.limb([(0, 0.04, 0.0, 0.065), (0, 0.02, 0.1, 0.075)]).ball((0, -0.01, 0.2), (0.115, 0.135, 0.12)).ball((0, -0.07, 0.12), (0.085, 0.075, 0.08)).limb([(0.045, -0.12, 0.12, 0.022), (0.1, -0.05, 0.14, 0.024)], 0.025)
        f.limb([(0.01, -0.14, 0.19, 0.02), (0.05, -0.135, 0.2, 0.022), (0.105, -0.08, 0.235, 0.018)], 0.025)
        if imp:
            f.limb([(0, -0.13, 0.175, 0.022), (0, -0.2, 0.14, 0.024), (0, -0.25, 0.1, 0.018)], 0.02).ball((0.022, -0.17, 0.13), 0.018, 0.015)
        else:
            f.limb([(0, -0.135, 0.18, 0.014), (0, -0.165, 0.125, 0.02)], 0.02)
        f.cut((0.047, -0.14, 0.162), (0.026, 0.03, 0.018), 0.014).cut((0, -0.13, 0.062), (0.06, 0.06, 0.016), 0.01)
        _teeth(b, [(0.012, -0.135, 0.07, 0.6), (0.032, -0.13, 0.07, 1.3), (0.05, -0.115, 0.07, 0.6)], (0, 0, -1), 0.024, tooth, 0.24)
    elif s == "reptil":
        f.limb([(0, 0.1, 0.0, 0.14), (0, -0.02, 0.1, 0.15)]).ball((0, -0.1, 0.15), (0.14, 0.2, 0.13)).limb([(0, -0.22, 0.14, 0.12), (0, -0.42, 0.11, 0.105), (0, -0.52, 0.1, 0.085)]).limb([(0.075, -0.32, 0.225, 0.02), (0.1, -0.14, 0.255, 0.03)], 0.03).ball((0.11, -0.05, 0.08), (0.06, 0.11, 0.09))
        f.cut((0, -0.4, -0.055), (0.17, 0.32, 0.085), 0.02).cut((0.055, -0.57, 0.14), 0.014, 0.012).cut((0.122, -0.21, 0.195), 0.026, 0.02).rough(0.07, 0.005, 5)
        _teeth(b, _row((0.09, -0.24, 0.035), (0.075, -0.52, 0.03), 9, (1.0, 0.65, 0.85)) + [(0.045, -0.585, 0.035, 0.9), (0.015, -0.6, 0.035, 0.7)], (0.05, 0.0, -1), 0.07, tooth, 0.17, (0, 0.25, 0))
    elif s == "alien":
        f = Flesh(blend=0.05)
        f.limb([(0, 0.03, 0.0, 0.045), (0, 0.01, 0.09, 0.05)]).ball((0, 0.02, 0.27), (0.15, 0.18, 0.14)).ball((0, -0.06, 0.15), (0.08, 0.08, 0.09)).ball((0, -0.09, 0.08), (0.04, 0.045, 0.035)).cut((0.065, -0.14, 0.19), (0.045, 0.04, 0.034), 0.015, ("Y", -32)).cut((0, -0.14, 0.085), (0.026, 0.02, 0.004), 0.006)
    elif s == "ave":
        f.limb([(0, 0.06, 0.0, 0.085), (0, 0.0, 0.1, 0.095)]).ball((0, -0.03, 0.16), (0.105, 0.13, 0.105)).limb([(0.03, -0.12, 0.2, 0.018), (0.085, -0.07, 0.215, 0.02)], 0.025).cut((0.078, -0.115, 0.172), 0.024, 0.015)
        spike(b, (0, -0.12, 0.14), (0, -1, 0.05), 0.24, 0.06, tooth, (0, 0.2, -1.3), 14, 9)
        for k in range(7):
            for q in (-1, 1):
                spike(b, (q * 0.03 * (k % 3), 0.02 + 0.012 * k, 0.26 - 0.018 * k), (q * 0.2, 1, 0.5 - 0.1 * k), 0.13, 0.022, a.main, (0, 0, -0.4))
    elif s == "cobra":
        f.ball((0, -0.06, 0.06), (0.115, 0.17, 0.07)).ball((0, -0.2, 0.05), (0.08, 0.09, 0.05)).limb([(0, 0.05, -0.02, 0.09), (0, -0.02, 0.04, 0.09)]).limb([(0.055, -0.2, 0.095, 0.016), (0.09, -0.06, 0.115, 0.02)], 0.025)
        f.cut((0, -0.2, -0.01), (0.1, 0.16, 0.025), 0.012).cut((0.082, -0.165, 0.078), 0.02, 0.014)
        _teeth(b, [(0.035, -0.255, 0.015, 1.0)], (0, 0.05, -1), 0.085, tooth, 0.13, (0, 0.5, 0))
        rope(b, [(0, -0.2, 0.0, 0.01), (0, -0.33, -0.005, 0.008), (0, -0.4, -0.02, 0.006)], ("pele_monstro", "#8E1F2E"), 8)
        for q in (-1, 1):
            spike(b, (0, -0.4, -0.02), (q * 0.5, -1, -0.1), 0.07, 0.005, ("pele_monstro", "#8E1F2E"))
        hood = Flesh(blend=0.05).ball((0.12, 0.07, -0.13), (0.14, 0.035, 0.2)).ball((0, 0.06, -0.1), (0.1, 0.06, 0.2))
        hood.put(b, [a.main, soft], _belly(1, -0.3), 40)
    elif s == "abobora":
        r, m, seg = 0.2, 12, 48
        v, sm = [], 0.82
        for j in range(m + 1):
            t = math.pi * j / m
            for i in range(seg):
                g = 2 * math.pi * i / seg
                q = max(1e-4, math.sin(t)) * r * (1 - 0.1 * abs(math.cos(g * 5)) ** 6)
                v.append((q * math.cos(g), -0.05 + q * math.sin(g), 0.02 + r * sm * (1 - math.cos(t))))
        b.add(v, [(j * seg + i, j * seg + (i + 1) % seg, (j + 1) * seg + (i + 1) % seg, (j + 1) * seg + i) for j in range(m) for i in range(seg)], a.main, smooth=True, uvs=None)
        spike(b, (0, -0.05, 0.33), (0.1, 0.1, 1), 0.12, 0.03, ("folha", "#5E7A3A"), (0.8, 0.4, 0), 10, 6)
        glow = a.second or ("luz", "#FFB02E")
        on = lambda x, z: -0.05 - math.sqrt(max(0.0, 1 - (x / r) ** 2 - ((z - 0.184) / (r * sm)) ** 2)) * r - 0.003

        def carve(poly):
            c = (sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))
            pts = [(x, on(x, z), z) for x, z in [c, *poly]]
            n = len(poly)
            area = sum(poly[i][0] * poly[(i + 1) % n][1] - poly[(i + 1) % n][0] * poly[i][1] for i in range(n))
            faces = [(0, 1 + i, 1 + (i + 1) % n) for i in range(n)]
            b.add(pts, faces if area > 0 else [t[::-1] for t in faces], glow)

        for q in (-1, 1):
            carve([(q * 0.03, 0.2), (q * 0.1, 0.215), (q * 0.075, 0.275)])
        carve([(-0.018, 0.165), (0.018, 0.165), (0, 0.195)])
        for k in range(8):  # sorriso em dentes
            x0, x1 = -0.12 + 0.03 * k, -0.12 + 0.03 * (k + 1)
            z = lambda x: 0.095 + 2.6 * x * x
            up = 0.028 if k % 2 else 0.012
            carve([(x0, z(x0) - 0.01), (x1, z(x1) - 0.01), (x1, z(x1) + 0.028 - up * 0.3), ((x0 + x1) / 2, z((x0 + x1) / 2) + up), (x0, z(x0) + 0.028 - up * 0.3)])
        return _size(b, a)
    elif s == "planta":
        f = Flesh(blend=0.03)
        f.ball((0, -0.17, 0.05), (0.22, 0.26, 0.15)).cut((0, -0.2, -0.03), (0.21, 0.27, 0.1), 0.015).limb([(0, 0.08, 0.0, 0.055), (0, 0.0, 0.03, 0.07)])
        pick = lambda c, n: (n[:, 2] < -0.1) & (c[:, 1] < 0.02)
        for k in range(15):
            g = math.radians(-15 + 210 * k / 14)
            spike(b, (0.205 * math.cos(g), -0.17 - 0.245 * math.sin(g), 0.03), (0.25 * math.cos(g), -0.25 * math.sin(g), -1), 0.09, 0.014, tooth, (0, 0.2, 0))
        soft = a.second or ("pele_monstro", "#B8304A")
    elif s == "verme":
        f = Flesh(blend=0.02)
        f.limb([(0, 0.02, 0, 0.17), (0, -0.1, 0.0, 0.185)]).cut((0, -0.3, 0), (0.15, 0.24, 0.15), 0.02)
        for k in range(6):
            g = 2 * math.pi * k / 6 + math.pi / 6
            f.ball((0.17 * math.cos(g), -0.24, 0.17 * math.sin(g)), (0.075, 0.07, 0.075), 0.04)
        pick = lambda c, n: np.hypot(c[:, 0], c[:, 2]) < 0.148
        soft = a.second or MOUTH
        for ring, (y, r, n) in enumerate(((-0.24, 0.15, 14), (-0.17, 0.135, 12), (-0.11, 0.11, 9))):
            for k in range(n):
                g = 2 * math.pi * (k + ring * 0.5) / n
                spike(b, (r * math.cos(g), y, r * math.sin(g)), (-math.cos(g), -0.7, -math.sin(g)), 0.085, 0.017, tooth, (0, 0.6, 0), 7, 4)
    else:  # pedra
        f = Flesh(blend=0.01)
        f.box((0, -0.03, 0.14), (0.13, 0.13, 0.12), 0.03).box((0, -0.13, 0.2), (0.14, 0.06, 0.035), 0.015, turn=("X", 10)).box((0, -0.12, 0.06), (0.1, 0.07, 0.045), 0.02).box((0, 0.02, 0.0), (0.07, 0.07, 0.05), 0.02)
        f.cut((0.06, -0.17, 0.145), (0.035, 0.04, 0.022), 0.01).rough(0.06, 0.008, 2)
    f.put(b, [a.main, soft], pick, res)
    _size(b, a)


def mandibula(b, a):
    s, f, tooth = a.style, Flesh(blend=0.035), a.side
    inside = a.second or MOUTH
    pick = lambda c, n: (n[:, 2] > 0.55) & (np.abs(c[:, 0]) < 0.1)
    if s in ("dragao", "reptil", "lobo", "touro"):
        L, w, h = {"dragao": (0.5, 0.085, 0.04), "reptil": (0.46, 0.105, 0.05), "lobo": (0.33, 0.06, 0.028), "touro": (0.28, 0.075, 0.035)}[s]
        f.limb([(w * 1.15, 0.03, 0.02, h * 1.1), (w, -L * 0.45, -h * 0.5, h), (w * 0.55, -L * 0.88, -h * 0.35, h * 0.85), (0, -L, -h * 0.2, h * 0.85)]).ball((0, -L * 0.55, -h * 0.75), (w, L * 0.45, h * 0.55), 0.03)
        spots = _row((w * 1.0, -L * 0.35, h * 0.3), (w * 0.62, -L * 0.85, h * 0.35), {"dragao": 7, "reptil": 7, "lobo": 5, "touro": 0}[s] or 1, (1, 0.7)) + [(w * 0.3, -L * 0.98, h * 0.4, 1.2)]
        _teeth(b, spots, (0.1, -0.05, 1), {"dragao": 0.055, "reptil": 0.06, "lobo": 0.032, "touro": 0.018}[s], tooth, 0.2 if s != "touro" else 0.45, (0, 0.2, 0))
        if s in ("dragao", "lobo", "reptil"):
            rope(b, [(0, -L * 0.1, 0.0, w * 0.4), (0, -L * 0.45, h * 0.25, w * 0.42), (0, -L * 0.75, h * 0.45, w * 0.36), (0, -L * 0.95, h * 0.5, w * 0.16)], ("pele_monstro", "#A83A4A"), 12)
        if s == "dragao":
            for i in range(3):
                spike(b, (0, -L * (0.55 + 0.17 * i), -h * 1.2), (0, 0.5, -1), 0.045, 0.012, tooth, (0, 0.8, 0))
    elif s == "ogro":
        f.limb([(0.135, 0.02, 0.0, 0.05), (0.115, -0.1, -0.035, 0.05), (0.05, -0.185, -0.045, 0.048), (0, -0.2, -0.045, 0.048)]).ball((0, -0.12, -0.06), (0.1, 0.1, 0.035))
        _teeth(b, [(0.068, -0.19, -0.01, 2.4), (0.035, -0.21, -0.005, 0.8), (0.01, -0.215, -0.005, 0.8), (0.1, -0.13, -0.005, 0.8)], (0.12, -0.1, 1), 0.036, tooth, 0.28, (0, 0.3, 0))
    elif s in ("caveira", "demonio"):
        f = Flesh(blend=0.02)
        k = 1.0 if s == "caveira" else 1.12
        f.limb([(0.082, 0.0, 0.03, 0.015), (0.078, -0.01, -0.025, 0.017), (0.045, -0.085, -0.045, 0.016), (0, -0.11 * k, -0.045 * k, 0.018 * k)])
        if s == "demonio":
            f.ball((0, -0.06, -0.03), (0.06, 0.055, 0.025), 0.02).limb([(0, -0.115, -0.05, 0.02), (0, -0.13, -0.085, 0.01)])
            _teeth(b, [(0.012, -0.12, -0.02, 0.6), (0.036, -0.108, -0.02, 1.0)], (0, 0, 1), 0.025, tooth, 0.25)
        else:
            for i in range(7):
                g = math.radians(-66 + 22 * i)
                b.box(0.036 * math.sin(g) - 0.0055, 0.036 * math.sin(g) + 0.0055, -0.07 - 0.042 * math.cos(g), -0.064 - 0.04 * math.cos(g), -0.035, -0.008, tooth, 0.003)
    elif s == "ave":
        for q in (0,):
            spike(b, (0, 0.0, 0.0), (0, -1, -0.12), 0.18, 0.04, tooth, (0, 0, 0.5), 12, 8)
        return _size(b, a)
    else:  # planta
        f = Flesh(blend=0.03)
        f.ball((0, -0.19, -0.03), (0.2, 0.24, 0.11)).cut((0, -0.21, 0.045), (0.185, 0.235, 0.085), 0.015).limb([(0, 0.04, 0.0, 0.05), (0, -0.05, -0.02, 0.06)])
        pick = lambda c, n: (n[:, 2] > 0.1) & (c[:, 1] < 0.0)
        for k in range(14):
            g = math.radians(-12 + 204 * (k + 0.5) / 14)
            spike(b, (0.187 * math.cos(g), -0.19 - 0.226 * math.sin(g), -0.02), (0.2 * math.cos(g), -0.2 * math.sin(g), 1), 0.085, 0.013, tooth, (0, 0.2, 0))
        inside = a.second or ("pele_monstro", "#B8304A")
    f.put(b, [a.main, inside], pick if s != "caveira" else None, 46)
    _size(b, a)


# ------------------------------------------------------------------ olho, chifre, orelha


def olho(b, a):
    """Bola com íris virada para -Y; origem no centro."""
    r = 0.05
    iris, s = a.side, a.style
    if s == "pedunculo":
        rope(b, [(0, 0.0, 0.0, 0.02), (0.02, 0.0, 0.1, 0.016), (0.0, -0.02, 0.2, 0.015), (0.0, -0.03, 0.26, 0.018)], a.second or SKIN, 10)
        with b.at(shift(0, -0.045, 0.3)):
            _eyeball(b, r, a.main, iris, "redondo")
        return _size(b, a)
    if s == "composto":
        b.ball((0, 0, 0), r, a.main, 1.0, 22)
        rng = np.random.default_rng(2)
        n = 40 if b.low else 130
        for k in range(n):
            z = 1 - 2 * (k + 0.5) / n
            g = k * 2.39996
            q = math.sqrt(1 - z * z)
            d = Vector((q * math.cos(g), q * math.sin(g), z))
            if d.y < 0.4:
                b.ball(d * r * 0.985, r * 0.105, a.main, 1.0, 6)
        return _size(b, a)
    if s == "brilhante":
        b.ball((0, 0, 0), r, a.side, 1.0, 20)
        return _size(b, a)
    _eyeball(b, r, a.main, iris, s)
    _size(b, a)


def _eyeball(b, r, white, iris, style):
    seg = 12 if b.low else 28
    with b.at(turn(90, "X")):
        cap = 0.66 if style == "redondo" else 0.86
        t0 = math.asin(cap)
        ring = lambda t: (r * math.sin(t), r * math.cos(t))
        steps = 10
        b.lathe([(0, -r)] + [ring(math.pi - (math.pi - t0) * i / steps) for i in range(1, steps + 1)], white, seg)
        b.lathe([ring(t0 * (1 - i / 5)) for i in range(5)] + [(0, r)], iris, seg)
        pupil = [ring(t0 * 0.5 * (1 - i / 3)) for i in range(3)] + [(0, r)]
        pupil = [(x * 1.015, z * 1.015) for x, z in pupil]
        if style == "redondo":
            b.lathe([(0, pupil[0][1] * 0.98), *pupil], "preto_brilhante", seg)
        else:  # fenda em pé
            n = 9
            pts = []
            for side in (-1, 1):
                for i in range(n + 1):
                    v = -1 + 2 * i / n
                    y, x = v * r * 0.74, side * 0.13 * r * (1 - v * v)
                    pts.append((x, y, math.sqrt(max(0, r * r - x * x - y * y)) * 1.012))
            faces = [(i, n + 1 + i, n + 2 + i, i + 1) for i in range(n)]
            b.add(pts, faces, "preto_brilhante")


def chifre(b, a):
    """Lado +X, nasce na origem."""
    s, m = a.style, a.main
    if s == "carneiro":
        pts = []
        for i in range(15):
            t = i / 14
            g = math.radians(-60 + 400 * t)
            r = 0.135 * (1 - 0.55 * t)
            pts.append((0.02 + 0.13 * t, 0.12 - r * math.cos(g) * 0.95 + 0.0, 0.01 + r * math.sin(g) + 0.1, 0.05 * (1 - t) ** 0.7 + 0.003))
        x0, y0, z0, _ = pts[0]
        pts = [(x - x0, y - y0, z - z0, r) for x, y, z, r in pts]
        way, radii = rope(b, pts, m, 14)
        _rings(b, way, radii, m)
    elif s == "touro":
        way, radii = rope(b, [(0, 0, 0, 0.04), (0.1, 0, 0.01, 0.038), (0.2, -0.02, 0.07, 0.028), (0.23, -0.05, 0.17, 0.015), (0.21, -0.07, 0.25, 0.002)], m, 14)
    elif s == "reto":
        spike(b, (0, 0, 0), (0.25, 0.1, 1), 0.3, 0.032, m, (0, 0.1, 0), 12, 8)
    elif s == "galhada":
        rope(b, [(0, 0, 0, 0.022), (0.08, 0.05, 0.12, 0.019), (0.2, 0.06, 0.24, 0.016), (0.26, 0.0, 0.4, 0.012), (0.23, -0.06, 0.52, 0.003)], m, 10)
        for p, d, L in (((0.05, 0.03, 0.08), (0.1, -1, 0.7), 0.17), ((0.14, 0.06, 0.18), (0.2, -0.8, 0.9), 0.18), ((0.23, 0.045, 0.3), (0.9, 0.2, 0.7), 0.17), ((0.25, 0.0, 0.41), (0.7, -0.4, 0.8), 0.13)):
            spike(b, p, d, L, 0.014, m, (0, 0, 0.8), 8, 6)
    elif s == "cristal":
        rng = np.random.default_rng(3)
        for k in range(5):
            d = Vector((0.35 + 0.25 * float(rng.normal()), 0.3 * float(rng.normal()), 1)).normalized()
            L, r = 0.3 * (1 - 0.14 * k), 0.032 * (1 - 0.1 * k)
            with b.at(shift(0.02 * k * (-1) ** k, 0.018 * (k % 3 - 1), -0.01) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4()):
                b.lathe([(0, 0), (r * 0.8, 0), (r, L * 0.25), (r * 0.9, L * 0.78), (0, L)], m, 6, smooth=False)
    else:  # curvo, para trás
        way, radii = rope(b, [(0, 0, 0, 0.038), (0.03, 0.06, 0.08, 0.034), (0.055, 0.16, 0.15, 0.027), (0.07, 0.28, 0.19, 0.017), (0.07, 0.39, 0.25, 0.002)], m, 14)
        _rings(b, way, radii, m)
    _size(b, a)


def _rings(b, way, radii, mat):
    if b.low:
        return
    for i in range(1, int(len(way) * 0.75), 2):
        d = (way[i + 1] - way[i - 1]).normalized()
        with b.at(shift(*way[i]) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4()):
            r = radii[i]
            b.lathe([(r * 0.9, -r * 0.28), (r * 1.13, 0), (r * 0.9, r * 0.28)], mat, 14)


def orelha(b, a):
    """Lado +X, nasce na origem."""
    s = a.style
    shape = {
        "pontuda": ([(0, 0, -0.03), (0.05, 0.01, 0.01), (0.12, 0.04, 0.05), (0.24, 0.09, 0.1)], 0.045),
        "lobo": ([(0, 0, 0), (0.01, 0.0, 0.05), (0.02, 0.005, 0.1), (0.03, 0.01, 0.17)], 0.045),
        "morcego": ([(0, 0, 0), (0.03, 0.0, 0.08), (0.08, 0.01, 0.17), (0.15, 0.02, 0.26)], 0.07),
        "touro": ([(0, 0, 0), (0.07, 0.01, 0.0), (0.14, 0.02, -0.02), (0.2, 0.02, -0.06)], 0.04),
        "barbatana": ([(0, 0, 0), (0.05, 0.05, 0.01), (0.1, 0.12, 0.02), (0.15, 0.2, 0.04)], 0.09),
    }[s]
    pts, w = [Vector(p) for p in shape[0]], shape[1]
    wide = Vector((0, 0, 1)) if s in ("pontuda", "touro", "barbatana") else Vector((0.75, 0.2, -0.3)).normalized()
    n, prof = 8, [0.7, 1.0, 0.9, 0.0]
    front, back = [], []
    for i in range(n + 1):
        t = i / n * 3
        k = min(2, int(t))
        c = pts[k].lerp(pts[k + 1], t - k)
        q = (prof[k] + (prof[k + 1] - prof[k]) * (t - k)) * w + 0.002
        d = (pts[k + 1] - pts[k]).normalized()
        u = (wide - d * wide.dot(d)).normalized()
        cup = d.cross(u)
        if cup.y < 0:
            cup = -cup
        for j in range(7):
            v = -1 + 2 * j / 6
            p = c + u * v * q + cup * (0.5 * q * (1 - v * v))
            front.append(p)
            back.append(p + cup * 0.012 * (1 - 0.8 * abs(v)))
    m = len(front)
    f_front = [(i * 7 + j, i * 7 + j + 1, (i + 1) * 7 + j + 1, (i + 1) * 7 + j) for i in range(n) for j in range(6)]
    e = (front[1] - front[0]).cross(front[7] - front[0])
    if e.y > 0:
        f_front = [t[::-1] for t in f_front]
    b.add(front, f_front, a.second or MOUTH, smooth=True)
    b.add(back, [t[::-1] for t in f_front], a.main, smooth=True)
    if s == "barbatana":
        for k in range(4):
            spike(b, (0, 0, 0), (0.55, 0.75, -0.35 + 0.3 * k), 0.26, 0.009, a.side)
    _size(b, a)


# ------------------------------------------------------------------ braço, perna, asa


def _hand(b, at, way, mat, claw, size=1.0, fingers=4, long=1.0, down=0.4):
    """Dedos com garra a partir da palma; way é para onde a mão aponta."""
    at, way = Vector(at), Vector(way).normalized()
    side = way.cross(Vector((0, 1, 0)))
    side = side.normalized() if side.length > 1e-3 else Vector((1, 0, 0))
    grip = side.cross(way)
    for k in range(fingers):
        u = -1 + 2 * k / max(1, fingers - 1)
        p = at + side * 0.04 * size * u
        d = (way + side * 0.35 * u).normalized()
        q1 = p + d * 0.06 * size * long
        q2 = q1 + (d + grip * -down).normalized() * 0.05 * size * long
        q3 = q2 + (d + grip * -down * 2.2).normalized() * 0.035 * size * long
        rope(b, [(*p, 0.02 * size), (*q1, 0.018 * size), (*q2, 0.015 * size), (*q3, 0.011 * size)], mat, 8)
        spike(b, q3 - d * 0.01 * size, (d + grip * -down * 2).normalized(), 0.06 * size, 0.012 * size, claw, grip * -0.8)
    p = at - side * 0.045 * size - way * 0.04 * size
    d = (way * 0.5 - side * 0.9 - grip * 0.4).normalized()
    q = p + d * 0.06 * size * long
    rope(b, [(*p, 0.021 * size), (*q, 0.017 * size), (*(q + (d + way).normalized() * 0.03 * size), 0.012 * size)], mat, 8)
    spike(b, q + (d + way).normalized() * 0.022 * size, (d + way).normalized(), 0.05 * size, 0.012 * size, claw)


def braco(b, a):
    """Lado +X, pendurado no ombro (a origem)."""
    s, f = a.style, Flesh(sym=False, blend=0.05)
    if s == "musculoso":
        f.ball((0.03, 0, -0.03), (0.11, 0.11, 0.12)).limb([(0.05, 0.0, -0.08, 0.085), (0.09, 0.02, -0.38, 0.06), (0.1, -0.05, -0.62, 0.05), (0.09, -0.1, -0.76, 0.045)]).ball((0.075, -0.03, -0.22), (0.075, 0.08, 0.12), 0.05).ball((0.1, 0.0, -0.47), (0.07, 0.075, 0.12), 0.05).ball((0.09, -0.115, -0.82), (0.055, 0.035, 0.06), 0.03)
        f.put(b, [a.main], None, 46)
        _hand(b, (0.09, -0.125, -0.87), (0, -0.25, -1), a.main, a.side, 1.15)
    elif s == "magro":
        f = Flesh(sym=False, blend=0.03)
        f.ball((0.01, 0, -0.01), 0.055).limb([(0.02, 0, -0.04, 0.04), (0.06, 0.03, -0.4, 0.03), (0.07, -0.05, -0.75, 0.024)]).ball((0.06, 0.03, -0.4), 0.036, 0.02).ball((0.05, 0.01, -0.2), (0.042, 0.045, 0.1)).ball((0.07, -0.06, -0.8), (0.034, 0.022, 0.05), 0.02)
        f.put(b, [a.main], None, 50)
        _hand(b, (0.07, -0.065, -0.84), (0, -0.2, -1), a.main, a.side, 0.85, 4, 1.7, 0.25)
    elif s == "osso":
        for p, q, r in (((0.0, 0, 0), (0.05, 0.02, -0.36), 0.02), ((0.045, 0.02, -0.38), (0.055, -0.05, -0.7), 0.014), ((0.075, 0.02, -0.38), (0.08, -0.05, -0.7), 0.012)):
            g = Flesh(sym=False, blend=0.02).limb([(*p, r * 1.5), (*[p[i] * 0.9 + q[i] * 0.1 for i in range(3)], r * 0.85), (*[p[i] * 0.1 + q[i] * 0.9 for i in range(3)], r * 0.8), (*q, r * 1.45)])
            g.put(b, [a.main], None, 34)
        b.ball((0, 0, 0.0), 0.034, a.main, 1.0, 14)
        for k in range(4):
            x = 0.035 + 0.02 * k
            b.ball((x + 0.005, -0.055, -0.72), 0.013, a.main, 1.0, 8)
            z, y = -0.73, -0.058
            for i, L in enumerate((0.075, 0.045, 0.032, 0.025)):
                x2, y2, z2 = x + 0.006 * (k - 1.5), y - 0.012 * i, z - L
                rope(b, [(x, y, z, 0.0085), ((x + x2) / 2, (y + y2) / 2, (z + z2) / 2, 0.0055), (x2, y2, z2, 0.0085)], a.main, 7)
                x, y, z = x2, y2, z2 - 0.004
        rope(b, [(0.03, -0.06, -0.73, 0.009), (0.0, -0.08, -0.78, 0.007), (-0.01, -0.09, -0.83, 0.006)], a.main, 7)
    elif s == "pedra":
        f = Flesh(sym=False, blend=0.025)
        f.box((0.06, 0, -0.04), (0.13, 0.13, 0.11), 0.03, turn=("Y", 14)).box((0.09, 0, -0.28), (0.075, 0.08, 0.13), 0.03, turn=("Y", -6)).box((0.1, -0.02, -0.58), (0.12, 0.125, 0.17), 0.035, turn=("X", 8)).box((0.1, -0.05, -0.84), (0.11, 0.1, 0.09), 0.03)
        for k in range(3):
            f.box((0.035 + 0.066 * k, -0.08, -0.95), (0.028, 0.05, 0.05), 0.012)
        f.rough(0.08, 0.012, 7).put(b, [a.main], None, 56)
        b.ball((0.1, 0, -0.42), 0.055, a.second or ("lava", None), 0.8, 10)
    elif s == "pinca":
        rope(b, [(0, 0, 0, 0.045), (0.16, -0.06, 0.05, 0.05), (0.26, -0.2, -0.02, 0.045), (0.24, -0.34, -0.05, 0.05)], a.main, 14)
        f = Flesh(sym=False, blend=0.03)
        f.ball((0.2, -0.46, -0.05), (0.09, 0.14, 0.075)).limb([(0.24, -0.55, -0.05, 0.055), (0.25, -0.7, -0.05, 0.035), (0.17, -0.8, -0.05, 0.008)]).rough(0.07, 0.006, 3)
        f.put(b, [a.main], None, 40)
        way, _ = rope(b, [(0.13, -0.54, -0.05, 0.035), (0.07, -0.63, -0.05, 0.034), (0.08, -0.73, -0.05, 0.022), (0.13, -0.8, -0.05, 0.004)], a.main, 12)
        for k in range(5):
            spike(b, (0.215 + 0.008 * k, -0.58 - 0.04 * k, -0.05), (-1, 0, 0), 0.025, 0.01, a.side)
            spike(b, (0.105 + 0.004 * k, -0.58 - 0.035 * k, -0.05), (1, 0, 0), 0.02, 0.009, a.side)
    elif s == "lamina":
        rope(b, [(0, 0, 0, 0.045), (0.08, -0.05, 0.14, 0.04), (0.1, -0.16, 0.26, 0.032), (0.09, -0.22, 0.28, 0.035)], a.main, 12)
        prof = [(-0.2, 0.3), (-0.34, 0.2), (-0.46, 0.0), (-0.52, -0.26), (-0.54, -0.5), (-0.46, -0.24), (-0.38, -0.02), (-0.26, 0.14), (-0.17, 0.22)]
        b.prism(prof, 0.083, 0.099, a.side, "x")
        for k in range(6):
            y, z = -0.24 - 0.045 * k, 0.15 - 0.055 * k
            spike(b, (0.091, y, z), (0, 0.6, -0.8), 0.045, 0.009, a.side)
    else:  # tentáculo no lugar do braço
        way, radii = rope(b, [(0, 0, 0, 0.065), (0.12, -0.02, -0.14, 0.06), (0.18, -0.08, -0.36, 0.05), (0.12, -0.14, -0.58, 0.038), (0.14, -0.24, -0.76, 0.026), (0.24, -0.32, -0.82, 0.015), (0.3, -0.28, -0.76, 0.005)], a.main, 14)
        _suckers(b, way, radii, a.second or ("pele_monstro", "#D8A6A0"), (0, -1, 0))
    _size(b, a)


def _suckers(b, way, radii, mat, face):
    face = Vector(face)
    for i in range(2, len(way) - 2, 1 if len(way) < 40 else 2):
        d = (way[i + 1] - way[i - 1]).normalized()
        n = face - d * face.dot(d)
        if n.length < 0.05:
            continue
        n.normalize()
        u = d.cross(n)
        r = radii[i]
        for s in (-1, 1):
            q = (n + u * 0.45 * s).normalized()
            with b.at(shift(*(way[i] + q * r * 0.93)) @ q.to_track_quat("Z", "Y").to_matrix().to_4x4()):
                b.lathe([(r * 0.3, -r * 0.05), (r * 0.34, r * 0.1), (r * 0.2, r * 0.12), (0, r * 0.03)], mat, 10)


def perna(b, a):
    """Lado +X, do quadril (origem) ao chão, em z = -altura."""
    s, f = a.style, Flesh(sym=False, blend=0.05)
    toe = lambda y, r=0.03, n=3, spread=0.055, long=0.14: [spike(b, (0.02 + spread * (k - (n - 1) / 2), y - long * 0.55, -H + 0.028), (0.25 * (k - (n - 1) / 2), -1, -0.12), 0.075, 0.018, a.side, (0, 0, -0.5)) for k in range(n)]
    H = 0.85
    if s == "bipede":
        f.ball((0.02, 0, -0.06), (0.12, 0.13, 0.15)).limb([(0.02, 0, -0.1, 0.11), (0.03, -0.03, -0.42, 0.07), (0.03, 0.03, -0.74, 0.048)]).ball((0.03, 0.04, -0.54), (0.065, 0.07, 0.12)).ball((0.03, -0.045, -0.43), 0.055, 0.03)
        f.limb([(0.03, 0.05, -0.79, 0.05), (0.03, -0.1, -0.81, 0.045)])
        for k in range(3):
            f.limb([(0.03 + 0.03 * (k - 1), -0.08, -0.81, 0.035), (0.03 + 0.055 * (k - 1), -0.18, -0.82, 0.028)], 0.02)
        f.cut((0.03, 0, -1.05), (0.4, 0.4, 0.2), 0.01).put(b, [a.main], None, 50)
        for k in range(3):
            spike(b, (0.03 + 0.055 * (k - 1), -0.195, -0.822), (0.25 * (k - 1), -1, -0.1), 0.06, 0.018, a.side, (0, 0, -0.6))
    elif s == "magra":
        f = Flesh(sym=False, blend=0.03)
        f.ball((0.0, 0, -0.02), (0.06, 0.065, 0.07)).limb([(0.0, 0, -0.06, 0.055), (0.015, -0.02, -0.42, 0.036), (0.02, 0.03, -0.76, 0.028)]).ball((0.015, -0.03, -0.42), 0.042, 0.02).ball((0.02, 0.03, -0.54), (0.036, 0.042, 0.09)).limb([(0.02, 0.05, -0.81, 0.032), (0.02, -0.1, -0.825, 0.026)])
        for k in range(4):
            f.limb([(0.02 + 0.018 * (k - 1.5), -0.09, -0.825, 0.018), (0.02 + 0.028 * (k - 1.5), -0.165, -0.832, 0.014)], 0.012)
        f.cut((0.03, 0, -1.05), (0.4, 0.4, 0.2), 0.01).put(b, [a.main], None, 58)
        for k in range(4):
            spike(b, (0.02 + 0.028 * (k - 1.5), -0.17, -0.834), (0.1 * (k - 1.5), -1, -0.1), 0.035, 0.009, a.side)
    elif s == "digitigrada":
        f.ball((0.02, 0.0, -0.06), (0.12, 0.17, 0.17)).limb([(0.03, -0.04, -0.14, 0.12), (0.04, -0.12, -0.34, 0.075), (0.04, 0.1, -0.56, 0.045), (0.04, 0.02, -0.76, 0.038), (0.04, -0.04, -0.8, 0.04)]).ball((0.04, 0.02, -0.44), (0.06, 0.08, 0.1))
        for k in range(3):
            f.limb([(0.04 + 0.025 * (k - 1), -0.03, -0.805, 0.035), (0.04 + 0.055 * (k - 1), -0.15, -0.82, 0.027)], 0.02)
        f.cut((0.03, 0, -1.05), (0.5, 0.5, 0.2), 0.01).put(b, [a.main], None, 52)
        for k in range(3):
            spike(b, (0.04 + 0.055 * (k - 1), -0.165, -0.815), (0.2 * (k - 1), -1, 0.05), 0.08, 0.02, a.side, (0, 0, -1.0))
        spike(b, (0.04, 0.12, -0.57), (0, 1, 0.1), 0.05, 0.014, a.side, (0, 0, -0.8))
    elif s == "casco":
        f.ball((0.02, 0.0, -0.06), (0.12, 0.16, 0.17)).limb([(0.03, -0.03, -0.14, 0.115), (0.04, -0.09, -0.36, 0.07), (0.04, 0.09, -0.56, 0.042), (0.04, 0.0, -0.75, 0.04)]).put(b, [a.main], None, 48)
        with b.at(shift(0.04, -0.02, -H)):
            for q in (-1, 1):
                b.prism([(q * 0.004, -0.075), (q * 0.05, -0.05), (q * 0.055, 0.02), (q * 0.035, 0.055), (q * 0.004, 0.05)], 0, 0.09, a.side)
        for k in range(12):
            g = 2 * math.pi * k / 12
            spike(b, (0.04 + 0.035 * math.cos(g), 0.0 + 0.035 * math.sin(g), -0.71), (0.45 * math.cos(g), 0.45 * math.sin(g), -1), 0.1, 0.018, a.main)
    elif s == "osso":
        for p, q, r in (((0.0, 0, 0), (0.02, -0.02, -0.42), 0.025), ((0.02, -0.01, -0.45), (0.03, 0.03, -0.79), 0.02), ((0.05, 0.0, -0.46), (0.055, 0.035, -0.79), 0.01)):
            Flesh(sym=False, blend=0.02).limb([(*p, r * 1.6), (*[p[i] * 0.9 + q[i] * 0.1 for i in range(3)], r * 0.85), (*[p[i] * 0.12 + q[i] * 0.88 for i in range(3)], r * 0.85), (*q, r * 1.5)]).put(b, [a.main], None, 34)
        b.ball((0.02, -0.055, -0.43), 0.026, a.main, 1.0, 12)
        Flesh(sym=False, blend=0.03).limb([(0.03, 0.07, -0.82, 0.026), (0.035, 0.0, -0.81, 0.028)]).put(b, [a.main], None, 24)
        for k in range(5):
            x = 0.005 + 0.016 * k
            rope(b, [(x + 0.004, -0.0, -0.815, 0.01), (x + 0.002 * (k - 2), -0.07, -0.83, 0.007), (x + 0.005 * (k - 2), -0.12, -0.838, 0.0095)], a.main, 7)
            rope(b, [(x + 0.005 * (k - 2), -0.126, -0.838, 0.0085), (x + 0.007 * (k - 2), -0.165 + 0.006 * k, -0.842, 0.0065)], a.main, 7)
    elif s == "pedra":
        f = Flesh(sym=False, blend=0.01)
        f.box((0.02, 0, -0.14), (0.11, 0.12, 0.16), 0.03, turn=("Y", 6)).box((0.03, 0.0, -0.46), (0.085, 0.09, 0.14), 0.03).box((0.03, -0.03, -0.74), (0.13, 0.17, 0.11), 0.035).rough(0.08, 0.012, 11)
        f.cut((0, 0, -1.05), (0.7, 0.7, 0.2), 0.005).put(b, [a.main], None, 52)
    elif s == "inseto":  # sai de lado, sobe e desce; altura = até o chão
        rope(b, [(0, 0, 0, 0.035), (0.08, 0, 0.03, 0.032)], a.main, 10)
        Flesh(sym=False, blend=0.02).limb([(0.08, 0, 0.03, 0.03), (0.2, 0, 0.17, 0.042), (0.36, 0, 0.32, 0.026)]).put(b, [a.main], None, 40)
        Flesh(sym=False, blend=0.02).limb([(0.36, 0, 0.32, 0.028), (0.5, 0, 0.14, 0.028), (0.62, 0, -0.08, 0.016)]).put(b, [a.main], None, 40)
        spike(b, (0.62, 0, -0.07), (0.35, 0, -1), 0.17, 0.016, a.side)
        if not b.low:
            for k in range(26):
                t = k / 26
                p = Vector((0.1, 0, 0.05)).lerp(Vector((0.36, 0, 0.32)), t * 2) if t < 0.5 else Vector((0.36, 0, 0.32)).lerp(Vector((0.62, 0, -0.08)), t * 2 - 1)
                g = k * 2.4
                spike(b, p, (0.3 * math.cos(g), math.sin(g), 0.6 + 0.5 * math.cos(g)), 0.06, 0.004, a.main, (0, 0, 0), 4, 2)
    elif s == "ave":
        f.ball((0.02, 0.0, -0.08), (0.1, 0.14, 0.17)).limb([(0.02, -0.04, -0.2, 0.08), (0.03, -0.08, -0.36, 0.04)]).put(b, [a.main], None, 40)
        rope(b, [(0.03, -0.08, -0.34, 0.034), (0.03, 0.07, -0.52, 0.022), (0.03, 0.0, -0.8, 0.02)], a.side, 10)
        for g, L in ((-90, 0.16), (-125, 0.14), (-55, 0.14), (90, 0.09)):
            d = (math.cos(math.radians(g)), math.sin(math.radians(g)))
            rope(b, [(0.03, 0, -0.81, 0.02), (0.03 + d[0] * L * 0.6, d[1] * L * 0.6, -0.815, 0.016), (0.03 + d[0] * L, d[1] * L, -0.835, 0.012)], a.side, 8)
            spike(b, (0.03 + d[0] * L * 0.95, d[1] * L * 0.95, -0.83), (d[0], d[1], 0.1), 0.05, 0.012, DARK, (0, 0, -1.2))
    else:  # pata grossa, de quadrúpede pesado
        f.ball((0.02, 0, -0.08), (0.13, 0.15, 0.18)).limb([(0.02, 0, -0.1, 0.12), (0.03, -0.01, -0.45, 0.085), (0.03, -0.01, -0.78, 0.09)]).ball((0.03, -0.03, -0.8), (0.11, 0.12, 0.06))
        f.cut((0, 0, -1.05), (0.7, 0.7, 0.2), 0.01).put(b, [a.main], None, 46)
        for k in range(4):
            g = math.radians(-150 + 40 * k)
            spike(b, (0.03 + 0.1 * math.cos(g), -0.03 + 0.11 * math.sin(g), -0.81), (math.cos(g), math.sin(g), -0.2), 0.05, 0.022, a.side)
    _size(b, a)


def asa(b, a):
    """Lado +X, aberta, raiz na origem; o plano é quase vertical, virado para trás."""
    s = a.style
    if s in ("morcego", "rasgada"):
        shoulder, elbow, wrist = Vector((0, 0, 0)), Vector((0.42, 0.1, 0.42)), Vector((0.78, 0.06, 0.6))
        rope(b, [(*shoulder, 0.05), (0.2, 0.06, 0.24, 0.042), (*elbow, 0.032), (*wrist, 0.026)], a.main, 12)
        tips = [Vector((1.75, 0.14, 0.42)), Vector((1.6, 0.2, -0.12)), Vector((1.2, 0.22, -0.46)), Vector((0.72, 0.18, -0.55))]
        bones = []
        for t in tips:
            m = wrist.lerp(t, 0.5) + Vector((0, 0.05, 0.1))
            way, _ = rope(b, [(*wrist, 0.02), (*m, 0.014), (*t, 0.004)], a.main, 8)
            bones.append(way)
        spike(b, wrist, (0.1, -0.2, 1), 0.13, 0.022, a.side, (0.6, 0, 0))
        root = [Vector((0.02, 0.05, -0.3)) * (i / 10) for i in range(11)]
        bones.append([wrist.lerp(elbow, i / 4) for i in range(4)] + [elbow.lerp(shoulder, i / 4) for i in range(5)] + root[2::3])
        n = len(bones[0])
        sample = lambda way, t: way[min(len(way) - 1, int(t * (len(way) - 1)))].lerp(way[min(len(way) - 1, int(t * (len(way) - 1)) + 1)], t * (len(way) - 1) % 1)
        skin = a.second or a.main
        rows, cols = (4, 3) if b.low else (14, 8)
        rng = np.random.default_rng(6)
        for one, two in zip(bones, bones[1:]):
            pts, faces = [], []
            for i in range(rows + 1):
                t = i / rows
                p, q = sample(one, t), sample(two, t)
                for j in range(cols + 1):
                    u = j / cols
                    c = p.lerp(q, u)
                    bow = math.sin(math.pi * u)
                    c = c + (wrist - c) * 0.24 * bow * t**3 + Vector((0, 0.07 * bow * t * (1 - 0.4 * t), 0))
                    pts.append(c)
            for i in range(rows):
                for j in range(cols):
                    if s == "rasgada" and i > rows * 0.35 and rng.uniform() < 0.16 + 0.3 * (i == rows - 1):
                        continue
                    k = i * (cols + 1) + j
                    faces.append((k, k + 1, k + cols + 2, k + cols + 1))
            if faces:
                b.add(pts, faces, skin, smooth=True)
    elif s == "penas":
        rope(b, [(0, 0, 0, 0.055), (0.3, 0.08, 0.3, 0.05), (0.75, 0.05, 0.42, 0.036), (1.2, 0.05, 0.34, 0.016)], a.main, 12)
        path = [Vector(p) for p in ((0, 0, 0), (0.3, 0.08, 0.3), (0.75, 0.05, 0.42), (1.2, 0.05, 0.34))]
        at = lambda t: path[min(2, int(t * 3))].lerp(path[min(2, int(t * 3)) + 1], t * 3 - min(2, int(t * 3)))
        for layer, (n, L, w, mat, y) in enumerate(((20, 0.78, 0.085, a.main, 0.03), (22, 0.45, 0.085, a.second or a.main, 0.012), (24, 0.24, 0.08, a.main, -0.006), (24, 0.13, 0.07, a.main, -0.024))):
            n = n // 2 if b.low else n
            for k in range(n):
                t = (k + 0.5) / n
                p = at(t) + Vector((0, y - 0.01, 0.0))
                g = math.radians(-100 + 95 * t ** 1.4)
                d = Vector((math.cos(g), 0.06, math.sin(g)))
                size = L * (0.62 + 0.55 * math.sin(math.pi * (0.15 + 0.7 * t)))
                _feather(b, p, d, size, w * (1.2 if layer else 1), mat)
    else:  # inseto: duas lâminas de vidro com nervuras
        vein = a.side
        for L, w, tilt, y in ((1.15, 0.3, 28, 0.0), (0.8, 0.26, -12, 0.03)):
            c, si = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
            place = lambda u, v: Vector((u * c - v * si, y + 0.04 * u, u * si + v * c))
            rim = [(L * t, w * math.sin(math.pi * t**0.75) * 0.42) for t in [i / 14 for i in range(15)]] + [(L * t, -w * math.sin(math.pi * t**0.65) * 0.62) for t in [i / 14 for i in range(13, 0, -1)]]
            pts = [place(u, v) for u, v in rim]
            b.add([place(L * 0.55, -0.02), *pts], [(0, 1 + i, 1 + (i + 1) % len(pts)) for i in range(len(pts))], a.second or ("vidro", "#CFE6D8"))
            rope(b, [(*p, 0.007) for p in pts[:14:3]] + [(*pts[14], 0.003)], vein, 6)
            for v in (-0.35, -0.1, 0.15):
                rope(b, [(0, y, 0, 0.007), (*place(L * 0.45, w * v * 0.7), 0.005), (*place(L * 0.86, w * v), 0.002)], vein, 5)
    _size(b, a)


def _feather(b, p, d, length, width, mat):
    side = d.cross(Vector((0, 1, 0))).normalized()
    prof = ((0, 0.25), (0.2, 0.85), (0.6, 1.0), (0.88, 0.7), (1.0, 0.0))
    pts = []
    for t, k in prof:
        c = p + d * length * t + Vector((0, 0.05 * length * t * t, 0))
        pts += [c - side * width / 2 * k, c + Vector((0, -0.006, 0)), c + side * width / 2 * k]
    faces = []
    for i in range(len(prof) - 1):
        for j in (0, 1):
            k = i * 3 + j
            faces.append((k, k + 1, k + 4, k + 3))
    b.add(pts, faces, mat, smooth=True)


# ------------------------------------------------------------------ cauda, tentáculo, costas


def cauda(b, a):
    """Nasce na origem e vai para +Y."""
    s = a.style
    if s in ("reptil", "espinhos", "seta"):
        way, radii = rope(b, [(0, 0, 0, 0.11), (0, 0.25, -0.08, 0.09), (0.04, 0.55, -0.24, 0.065), (0.1, 0.85, -0.32, 0.042), (0.06, 1.15, -0.3, 0.024), (-0.06, 1.4, -0.22, 0.008)], a.main, 16)
        if s == "espinhos":
            for i in range(2, len(way) - 2, 2):
                spike(b, way[i] + Vector((0, 0, radii[i] * 0.8)), (0, 0.6, 1), radii[i] * 1.5 + 0.02, radii[i] * 0.35, a.side, (0, 0.5, 0))
            for g in (-50, 0, 50, 180):
                spike(b, way[-3], (math.sin(math.radians(g)), 0.5, math.cos(math.radians(g))), 0.15, 0.02, a.side)
        elif s == "seta":
            e, d = way[-1], (way[-1] - way[-3]).normalized()
            q = Vector((0, 0, 1))
            u = d.cross(q).normalized()
            pts = [e - d * 0.02, e - d * 0.05 + u * 0.08, e + d * 0.17, e - d * 0.05 - u * 0.08]
            b.add([p + q * 0.012 for p in pts] + [p - q * 0.012 for p in pts], [(0, 1, 2, 3), (7, 6, 5, 4), (4, 5, 1, 0), (5, 6, 2, 1), (6, 7, 3, 2), (7, 4, 0, 3)], a.main)
    elif s == "escorpiao":
        path = [(0, 0, 0, 0.09), (0, 0.22, 0.04, 0.085), (0, 0.42, 0.2, 0.08), (0, 0.5, 0.42, 0.075), (0, 0.44, 0.64, 0.068), (0, 0.27, 0.78, 0.06), (0, 0.08, 0.8, 0.055)]
        for i, (x, y, z, r) in enumerate(path[:-1]):
            n = path[i + 1]
            Flesh(sym=False, blend=0.02).limb([(x, y, z, r), (n[0], n[1], n[2], n[3] * 0.82)]).ball((x, y, z), r * 1.12, 0.02).put(b, [a.main], None, 22)
        Flesh(sym=False, blend=0.03).ball((0, 0.0, 0.76), (0.07, 0.09, 0.08)).put(b, [a.main], None, 24)
        spike(b, (0, -0.06, 0.74), (0, -1, -0.2), 0.22, 0.035, a.side, (0, 0.3, -2.2), 10, 8)
    elif s == "lobo":
        f = Flesh(sym=False, blend=0.05)
        f.limb([(0, 0, 0, 0.045), (0, 0.18, -0.1, 0.085), (0, 0.42, -0.2, 0.1), (0, 0.66, -0.2, 0.05), (0, 0.76, -0.17, 0.012)]).put(b, [a.main], None, 44)
        rng = np.random.default_rng(1)
        for k in range(10 if b.low else 46):
            t, g = float(rng.uniform(0.1, 0.95)), float(rng.uniform(0, 6.28))
            y, z = 0.72 * t, -0.2 * math.sin(min(1.0, t * 1.5) * math.pi / 2)
            r = 0.09 * math.sin(math.pi * min(1, 0.2 + 0.8 * t))
            spike(b, (r * math.cos(g), y, z + r * math.sin(g)), (0.5 * math.cos(g), 1, 0.5 * math.sin(g)), 0.13, 0.022, a.main)
    elif s == "osso":
        path = [(0, 0.09 * i, -0.04 * i + 0.0035 * i * i) for i in range(12)]
        for i, p in enumerate(path):
            r = 0.036 * (1 - i / 13)
            b.ball(p, r, a.main, 0.85, 12)
            spike(b, (p[0], p[1], p[2] + r * 0.6), (0, 0.4, 1), r * 1.6, r * 0.35, a.main)
    else:  # peixe
        rope(b, [(0, 0, 0, 0.15), (0, 0.3, -0.02, 0.12), (0, 0.6, 0.0, 0.07), (0, 0.8, 0.03, 0.04)], a.main, 16)
        for q in (-1, 1):
            pts = [(0, 0.76, 0.03), (0, 0.95, 0.03 + q * 0.1), (0, 1.18, 0.03 + q * 0.32), (0, 1.02, 0.03 + q * 0.06)]
            o = [Vector(p) + Vector((0.008, 0, 0)) for p in pts] + [Vector(p) - Vector((0.008, 0, 0)) for p in pts]
            fc = [(0, 1, 2, 3), (7, 6, 5, 4), (1, 0, 4, 5), (2, 1, 5, 6), (3, 2, 6, 7), (0, 3, 7, 4)]
            b.add(o, fc if q > 0 else [t[::-1] for t in fc], a.second or a.main)
    _size(b, a)


def pescoco(b, a):
    """Da base (origem) até a cabeça, para cima e para a frente; NECK_END diz onde ela encaixa."""
    path = {"longo": [(0, 0.05, -0.12, 0.17), (0, 0, 0.02, 0.15), (0, -0.1, 0.25, 0.115), (0, -0.14, 0.48, 0.1), (0, -0.26, 0.68, 0.095), (0, -0.42, 0.74, 0.105)], "curto": [(0, 0.05, -0.12, 0.15), (0, -0.02, 0.0, 0.14), (0, -0.14, 0.16, 0.12), (0, -0.24, 0.26, 0.12)]}[a.style]
    f = Flesh(sym=False, blend=0.03)
    f.limb(path).put(b, [a.main, a.second or a.main], lambda c, n: (n[:, 1] < -0.3) & (np.abs(n[:, 0]) < 0.6) & (n[:, 2] < 0.2), 46)
    _size(b, a)


NECK_END = {"longo": (0, -0.36, 0.72), "curto": (0, -0.2, 0.24)}


def tentaculo(b, a):
    """Nasce na origem e se estende para +X, pelo chão ou erguido."""
    if a.style == "erguido":
        path = [(0, 0, 0, 0.1), (0.05, 0, 0.3, 0.09), (-0.04, 0, 0.62, 0.072), (0.1, 0, 0.92, 0.05), (0.3, 0, 1.05, 0.034), (0.42, 0, 0.94, 0.02), (0.34, 0, 0.84, 0.006)]
        face = (1, 0, 0)
    else:
        path = [(0, 0, 0, 0.085), (0.25, 0.03, -0.1, 0.075), (0.52, -0.05, -0.2, 0.058), (0.8, 0.06, -0.23, 0.042), (1.05, 0.0, -0.2, 0.028), (1.2, -0.1, -0.12, 0.016), (1.14, -0.16, -0.04, 0.005)]
        face = (0, 0, -1)
    way, radii = rope(b, path, a.main, 16)
    _suckers(b, way, radii, a.second or ("pele_monstro", "#D8A6A0"), face)
    _size(b, a)


def dorso(b, a):
    """Fileira nas costas, ao longo de +Y; a base é z=0."""
    s, L = a.style, 1.0
    n = a.n or {"placas": 9, "espinhos": 11, "cristais": 7, "juba": 60, "barbatana": 9}[s]
    tall = lambda t: 0.35 + 0.65 * math.sin(math.pi * (0.08 + 0.84 * t))
    if s == "placas":
        for i in range(n):
            t = (i + 0.5) / n
            y, h, x = -L / 2 + L * t, 0.26 * tall(t), 0.028 * (1 if i % 2 else -1)
            w = L / n * 0.85
            prof = [(y - w * 0.35, -0.02), (y - w * 0.62, h * 0.4), (y - w * 0.2, h * 0.82), (y + w * 0.12, h), (y + w * 0.45, h * 0.7), (y + w * 0.6, h * 0.35), (y + w * 0.35, -0.02)]
            c = (y, h * 0.42)
            for sx in (-1, 1):
                pts = [(x + sx * 0.022, *c)] + [(x + sx * 0.003, *p) for p in prof]
                f = [(0, 1 + k, 1 + (k + 1) % 7) for k in range(7)]
                b.add(pts, [q[::-1] for q in f] if sx > 0 else f, a.main)
            pts = [(x + sx * 0.003, *p) for sx in (-1, 1) for p in prof]
            b.add(pts, [(k, 7 + k, 7 + (k + 1) % 7, (k + 1) % 7) for k in range(7)], a.main)
    elif s == "espinhos":
        for i in range(n):
            t = (i + 0.5) / n
            spike(b, (0, -L / 2 + L * t, -0.02), (0, 0.45, 1), 0.24 * tall(t), 0.03, a.main, (0, 0.7, 0), 10, 6)
    elif s == "cristais":
        rng = np.random.default_rng(8)
        for i in range(n * 2):
            t = (i + 0.5) / (n * 2)
            d = Vector((0.45 * float(rng.normal()), 0.3 * float(rng.normal()), 1)).normalized()
            H, r = 0.26 * tall(t) * float(rng.uniform(0.55, 1.1)), 0.032 * float(rng.uniform(0.7, 1.2))
            with b.at(shift(0.03 * float(rng.normal()), -L / 2 + L * t, -0.03) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4()):
                b.lathe([(0, 0), (r * 0.8, 0), (r, H * 0.25), (r * 0.9, H * 0.78), (0, H)], a.main, 6, smooth=False)
    elif s == "juba":
        rng = np.random.default_rng(9)
        for i in range(n * (1 if b.low else 4)):
            t = float(rng.uniform(0, 1))
            x = 0.06 * float(rng.normal())
            spike(b, (x, -L / 2 + L * t, -0.03 - abs(x) * 0.4), (x * 7, 0.8, 1.0), 0.2 * tall(t) * float(rng.uniform(0.7, 1.2)), 0.017, a.main, (x * 3, 1.1, -0.5), 5, 4)
    else:  # barbatana dorsal, com raios
        top = [(-L / 2 + L * i / 24, 0.27 * tall(i / 24) * (1 - 0.13 * (i % 3 == 1))) for i in range(25)]
        for sx in (-1, 1):
            pts = [(sx * 0.004, y, -0.02) for y, _ in top] + [(sx * 0.002, y, z) for y, z in top]
            f = [(i, i + 1, 26 + i, 25 + i) for i in range(24)]
            b.add(pts, f if sx > 0 else [q[::-1] for q in f], a.second or a.main)
        for i in range(n):
            y, z = top[round(24 * i / (n - 1))]
            spike(b, (0, y * 0.94, -0.02), (0, y * 0.06, z), z * 1.12, 0.013, a.side)
    _size(b, a)


def casco(b, a):
    """Carapaça que cobre o corpo; base em z=0."""
    if a.style == "caracol":
        f = Flesh(sym=False, blend=0.02)
        for i in range(34):
            t = i / 33
            g = 2 * math.pi * 2.4 * t
            r = 0.34 * (1 - t) ** 1.1
            f.ball((0.05 + 0.16 * t, r * math.sin(g) * 0.9, 0.42 + r * math.cos(g) * 0.95), 0.035 + 0.17 * (1 - t) ** 1.2)
        f.put(b, [a.main], None, 62)
        return _size(b, a)
    f = Flesh(blend=0.02)
    f.ball((0, 0, 0.0), (0.46, 0.58, 0.4)).cut((0, 0, -0.42), (0.9, 0.9, 0.42), 0.01).ball((0, 0, 0.03), (0.52, 0.64, 0.05), 0.04)
    f.put(b, [a.main], None, 54)
    for ring, (n, t) in enumerate(((1, 0.0), (6, 0.62), (11, 1.12))):
        for k in range(n):
            g = 2 * math.pi * (k + 0.5 * (ring % 2)) / n
            d = Vector((math.sin(t) * math.cos(g), math.sin(t) * math.sin(g), math.cos(t)))
            p = Vector((d.x * 0.455, d.y * 0.575, d.z * 0.395))
            nrm = Vector((d.x / 0.46, d.y / 0.58, d.z / 0.4)).normalized()
            with b.at(shift(*p) @ nrm.to_track_quat("Z", "Y").to_matrix().to_4x4()):
                r = 0.15 if ring < 2 else 0.115
                top = 0.05 if a.style == "tartaruga" else 0.03
                b.lathe([(r, -0.03), (r * 0.88, 0.012), (r * 0.5, top * 0.7), (0, top)], a.second or a.side, 6, smooth=False)
                if a.style == "espinhosa":
                    spike(b, (0, 0, top * 0.6), (0, 0, 1), 0.17, 0.034, a.side)
    _size(b, a)


SCALE, FUR = ("escama", None), ("pelo", None)
KINDS = {
    "monstro_corpo": (corpo, (0.9, 0.45, 1.05), ("bipede", "gordo", "magro", "esqueleto", "quadrupede", "raptor", "serpente", "aracnideo", "crustaceo", "gosma", "fantasma", "pedra", "verme", "esfera", "polvo", "caule"), SKIN, WHITE, "tronco de monstro"),
    "monstro_cabeca": (cabeca, (0.36, 0.8, 0.4), ("dragao", "ogro", "ciclope", "lobo", "caveira", "zumbi", "inseto", "aranha", "touro", "polvo", "demonio", "goblin", "reptil", "alien", "ave", "cobra", "abobora", "planta", "verme", "pedra"), SKIN, WHITE, "cabeça; origem no pescoço"),
    "monstro_pescoco": (pescoco, (0.34, 0.75, 1.15), ("longo", "curto"), SKIN, BONE, "pescoço; origem na base"),
    "monstro_mandibula": (mandibula, (0.25, 0.55, 0.14), ("dragao", "ogro", "lobo", "caveira", "demonio", "reptil", "touro", "ave", "planta"), SKIN, WHITE, "queixo com dentes e língua; gira em X na origem"),
    "monstro_olho": (olho, (0.1, 0.1, 0.1), ("redondo", "fenda", "composto", "brilhante", "pedunculo"), ("olho", None), ("plastico", "#D8A01C"), "olho; detail_color é a íris"),
    "monstro_chifre": (chifre, (0.12, 0.43, 0.29), ("curvo", "carneiro", "touro", "reto", "galhada", "cristal"), ("osso", "#8E7B62"), BONE, "chifre do lado +X"),
    "monstro_orelha": (orelha, (0.26, 0.12, 0.2), ("pontuda", "lobo", "morcego", "touro", "barbatana"), SKIN, BONE, "orelha do lado +X"),
    "monstro_braco": (braco, (0.3, 0.35, 1.1), ("musculoso", "magro", "osso", "pedra", "pinca", "lamina", "tentaculo"), SKIN, BONE, "braço com garra, do ombro (origem) para baixo, lado +X"),
    "monstro_perna": (perna, (0.26, 0.42, 1.0), ("bipede", "magra", "digitigrada", "casco", "osso", "pedra", "inseto", "ave", "pata"), SKIN, BONE, "perna do quadril (origem) ao chão, lado +X"),
    "monstro_asa": (asa, (1.8, 0.3, 1.25), ("morcego", "rasgada", "penas", "inseto"), SKIN, BONE, "asa aberta do lado +X"),
    "monstro_cauda": (cauda, (0.3, 1.42, 0.5), ("reptil", "espinhos", "seta", "escorpiao", "lobo", "osso", "peixe"), SKIN, BONE, "cauda para +Y"),
    "monstro_tentaculo": (tentaculo, (1.3, 0.3, 0.4), ("chao", "erguido"), SKIN, BONE, "tentáculo com ventosas"),
    "monstro_dorso": (dorso, (0.16, 1.1, 0.3), ("espinhos", "placas", "cristais", "juba", "barbatana"), BONE, BONE, "fileira nas costas em Y; count = quantos"),
    "monstro_casco": (casco, (1.05, 1.3, 0.5), ("tartaruga", "espinhosa", "caracol"), ("escama", "#5E5A36"), BONE, "carapaça"),
}
STYLES = {
    ("monstro_corpo", "gordo"): ((1.0, 0.75, 1.15), None, None), ("monstro_corpo", "magro"): ((0.66, 0.3, 1.05), None, None), ("monstro_corpo", "esqueleto"): ((0.5, 0.32, 1.05), BONE, BONE),
    ("monstro_corpo", "quadrupede"): ((0.6, 1.8, 0.85), None, None), ("monstro_corpo", "raptor"): ((0.52, 1.4, 0.8), None, None), ("monstro_corpo", "serpente"): ((1.1, 1.1, 1.4), SCALE, None), ("monstro_corpo", "aracnideo"): ((0.6, 1.3, 0.6), FUR, None),
    ("monstro_corpo", "crustaceo"): ((1.0, 0.75, 0.4), ("escama", "#B5482F"), None), ("monstro_corpo", "gosma"): ((1.25, 1.2, 0.85), ("gosma", None), ("plastico", "#D9F7C8")), ("monstro_corpo", "fantasma"): ((0.8, 0.75, 1.12), ("gosma", "#DCEBF2"), None),
    ("monstro_corpo", "pedra"): ((0.95, 0.55, 1.05), ("rocha", None), None), ("monstro_corpo", "verme"): ((0.45, 1.3, 0.9), None, None), ("monstro_corpo", "esfera"): ((0.92, 0.92, 0.92), None, None),
    ("monstro_corpo", "polvo"): ((0.65, 0.7, 0.9), None, None), ("monstro_corpo", "caule"): ((0.75, 0.8, 1.05), ("folha", "#4E7F33"), None),
    ("monstro_cabeca", "ogro"): ((0.36, 0.5, 0.42), None, None), ("monstro_cabeca", "ciclope"): ((0.36, 0.5, 0.42), None, None), ("monstro_cabeca", "lobo"): ((0.42, 0.7, 0.42), FUR, None),
    ("monstro_cabeca", "caveira"): ((0.23, 0.3, 0.34), BONE, WHITE), ("monstro_cabeca", "zumbi"): ((0.23, 0.32, 0.34), ("podre", None), WHITE), ("monstro_cabeca", "inseto"): ((0.6, 0.55, 0.35), ("escama", "#3A3226"), ("plastico_preto", None)),
    ("monstro_cabeca", "aranha"): ((0.32, 0.5, 0.35), FUR, ("plastico_preto", None)), ("monstro_cabeca", "touro"): ((0.34, 0.65, 0.42), FUR, None), ("monstro_cabeca", "polvo"): ((0.36, 0.6, 0.85), None, None),
    ("monstro_cabeca", "demonio"): ((0.25, 0.32, 0.36), None, None), ("monstro_cabeca", "goblin"): ((0.25, 0.42, 0.36), None, None), ("monstro_cabeca", "reptil"): ((0.34, 0.85, 0.42), SCALE, None),
    ("monstro_cabeca", "alien"): ((0.32, 0.38, 0.45), ("pele_monstro", "#8FA39A"), None), ("monstro_cabeca", "ave"): ((0.24, 0.6, 0.36), ("pelo", "#3A3430"), ("plastico", "#D89A2B")), ("monstro_cabeca", "cobra"): ((0.56, 0.62, 0.5), SCALE, None),
    ("monstro_cabeca", "abobora"): ((0.42, 0.42, 0.44), ("plastico", "#DE7A1C"), None), ("monstro_cabeca", "planta"): ((0.46, 0.6, 0.35), ("folha", "#4E7F33"), None), ("monstro_cabeca", "verme"): ((0.5, 0.45, 0.5), None, None), ("monstro_cabeca", "pedra"): ((0.3, 0.32, 0.32), ("rocha", None), None),
    ("monstro_pescoco", "curto"): ((0.34, 0.56, 0.65), None, None),
    ("monstro_mandibula", "ogro"): ((0.38, 0.3, 0.2), None, None), ("monstro_mandibula", "lobo"): ((0.2, 0.42, 0.11), FUR, None), ("monstro_mandibula", "caveira"): ((0.2, 0.15, 0.12), BONE, WHITE), ("monstro_mandibula", "demonio"): ((0.2, 0.18, 0.16), None, None),
    ("monstro_mandibula", "reptil"): ((0.33, 0.6, 0.2), SCALE, None), ("monstro_mandibula", "touro"): ((0.26, 0.38, 0.12), FUR, None), ("monstro_mandibula", "ave"): ((0.09, 0.2, 0.09), None, ("plastico", "#D89A2B")), ("monstro_mandibula", "planta"): ((0.42, 0.56, 0.25), ("folha", "#4E7F33"), None),
    ("monstro_olho", "composto"): (None, ("preto_brilhante", "#7A1414"), None), ("monstro_olho", "brilhante"): (None, None, ("luz_vermelha", None)), ("monstro_olho", "pedunculo"): ((0.1, 0.12, 0.38), None, None),
    ("monstro_chifre", "carneiro"): ((0.26, 0.3, 0.3), None, None), ("monstro_chifre", "touro"): ((0.28, 0.14, 0.3), None, None), ("monstro_chifre", "reto"): ((0.13, 0.12, 0.32), None, None), ("monstro_chifre", "galhada"): ((0.4, 0.3, 0.55), None, None), ("monstro_chifre", "cristal"): ((0.3, 0.2, 0.34), ("luz_azul", "#58C8F0"), None),
    ("monstro_orelha", "lobo"): ((0.12, 0.08, 0.2), FUR, None), ("monstro_orelha", "morcego"): ((0.24, 0.1, 0.3), None, None), ("monstro_orelha", "touro"): ((0.24, 0.08, 0.12), FUR, None), ("monstro_orelha", "barbatana"): ((0.22, 0.26, 0.26), None, None),
    ("monstro_braco", "magro"): ((0.2, 0.25, 1.15), None, None), ("monstro_braco", "osso"): ((0.16, 0.16, 0.98), BONE, BONE), ("monstro_braco", "pedra"): ((0.3, 0.3, 1.15), ("rocha", None), None), ("monstro_braco", "pinca"): ((0.32, 0.88, 0.25), ("escama", "#B5482F"), WHITE),
    ("monstro_braco", "lamina"): ((0.17, 0.6, 0.85), ("escama", "#5E8A3A"), None), ("monstro_braco", "tentaculo"): ((0.38, 0.45, 0.95), None, None),
    ("monstro_perna", "magra"): ((0.16, 0.32, 0.92), None, None), ("monstro_perna", "digitigrada"): ((0.26, 0.5, 1.08), None, None), ("monstro_perna", "casco"): ((0.26, 0.4, 1.08), FUR, ("plastico", "#2E2620")), ("monstro_perna", "osso"): ((0.12, 0.28, 0.9), BONE, BONE), ("monstro_perna", "pedra"): ((0.28, 0.36, 0.87), ("rocha", None), None),
    ("monstro_perna", "inseto"): ((0.74, 0.12, 0.62), FUR, ("plastico_preto", None)), ("monstro_perna", "ave"): ((0.24, 0.36, 0.95), ("pelo", "#3A3430"), ("escama", "#D89A2B")), ("monstro_perna", "pata"): ((0.28, 0.34, 1.12), None, None),
    ("monstro_asa", "penas"): ((1.9, 0.25, 1.35), ("plastico", "#EDE8DC"), BONE), ("monstro_asa", "inseto"): ((1.15, 0.12, 0.85), None, ("plastico_preto", None)),
    ("monstro_cauda", "seta"): ((0.3, 1.6, 0.5), None, None), ("monstro_cauda", "escorpiao"): ((0.22, 0.8, 1.0), ("escama", "#5A3A22"), ("plastico_preto", None)), ("monstro_cauda", "lobo"): ((0.26, 0.9, 0.4), FUR, None), ("monstro_cauda", "osso"): ((0.08, 1.05, 0.2), BONE, BONE), ("monstro_cauda", "peixe"): ((0.3, 1.2, 0.68), SCALE, None),
    ("monstro_tentaculo", "erguido"): ((0.6, 0.22, 1.1), None, None), ("monstro_dorso", "juba"): (None, ("pelo", "#2E2620"), None), ("monstro_dorso", "placas"): (None, ("escama", "#B5743A"), None), ("monstro_dorso", "cristais"): ((0.3, 1.1, 0.34), ("luz_azul", "#58C8F0"), None),
    ("monstro_dorso", "barbatana"): (None, SCALE, None), ("monstro_casco", "espinhosa"): ((1.1, 1.35, 0.6), None, None), ("monstro_casco", "caracol"): ((0.45, 1.05, 1.0), ("rocha", "#B08A5A"), None),
}
SECOND = {"monstro_pescoco": "pele_monstro", "monstro_corpo": "pele_monstro", "monstro_cabeca": "pele_monstro", "monstro_mandibula": "pele_monstro", "monstro_asa": "pele_monstro", "monstro_orelha": "pele_monstro", "monstro_tentaculo": "pele_monstro", "monstro_dorso": "osso", "monstro_casco": "osso"}
SCALED = set(KINDS)
