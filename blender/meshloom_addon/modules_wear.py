"""Roupa e equipamento em peças: servem soltos (loja, cabide, inventário) ou vestidos com wear_item.

WEAR diz em que parte do corpo cada peça vai e de que tamanho de corpo ela foi desenhada.
"""

import math

from mathutils import Vector

from .buildkit import shift, turn
from .organic import Flesh, rope, spike

CLOTH, LEATHER, STEEL, GOLD = ("tecido", None), ("couro", None), ("metal", None), ("latao", None)
DARK, BLACK, WOOD = ("metal_escuro", None), ("plastico_preto", None), ("madeira", None)


def _size(b, a):
    kind = next(k for k, row in KINDS.items() if row[0] is a.fn)
    base = (STYLES.get((kind, a.style)) or (None,))[0] or KINDS[kind][1]
    k = [w / s for w, s in zip((a.W, a.D, a.H), base)]
    if any(abs(v - 1) > 1e-6 for v in k):
        b.verts = [Vector((v.x * k[0], v.y * k[1], v.z * k[2])) for v in b.verts]


def _oval(b, profile, mat, ky=1.24, seg=40, smooth=True):
    """Torno achatado: cabeça é mais funda do que larga."""
    old = len(b.verts)
    b.lathe(profile, mat, seg, smooth)
    inv = b.matrix.inverted()
    for i in range(old, len(b.verts)):
        v = inv @ b.verts[i]
        b.verts[i] = b.matrix @ Vector((v.x, v.y * ky, v.z))


# ------------------------------------------------------------------ roupa solta


def roupa(b, a):
    s, m, t = a.style, a.main, 0.018
    trim = a.second or a.main
    if s in ("camiseta", "regata", "moletom", "jaqueta", "camisa"):
        long = s in ("moletom", "jaqueta", "camisa")
        f = Flesh(blend=0.05)
        f.limb([(0, 0, 0.0, 0.14), (0, 0, 0.35, 0.14), (0, 0, 0.58, 0.12)]).ball((0.08, 0, 0.12), (0.16, 0.13, 0.2)).ball((0.09, 0, 0.45), (0.17, 0.13, 0.18)).limb([(0.06, 0.0, 0.62, 0.08), (0.2, 0, 0.58, 0.085)])
        if s != "regata":
            f.limb([(0.2, 0, 0.57, 0.085), (0.34, 0, 0.42, 0.075)] + ([(0.42, 0, 0.18, 0.062), (0.47, -0.02, 0.0, 0.055)] if long else []), 0.03)
        f.limb([(0, 0, 0.6, 0.075), (0, 0, 0.72, 0.07)], 0.03).rough(0.13, 0.006, 3).hollow(t).open((0, 0, -0.12), (0.4, 0.4, 0.12)).open((0, -0.02, 0.78), (0.2, 0.3, 0.1))
        if s == "regata":
            f.open((0.25, 0, 0.55), (0.055, 0.2, 0.13))
        elif long:
            f.open((0.491, -0.02, -0.077), (0.08, 0.14, 0.14), ("Y", 74))
        else:
            f.open((0.41, 0, 0.345), (0.1, 0.2, 0.16), ("Y", 47))
        if s == "jaqueta":
            f.open((0, -0.16, 0.3), (0.022, 0.12, 0.6))
        f.put(b, [m], None, 78)
        if s == "jaqueta":
            for q in (-1, 1):
                b.box(q * 0.024, q * 0.034, -0.168, -0.15, 0.02, 0.6, STEEL)
        if s == "camisa":
            for k in range(6):
                b.cyl((0, -0.146, 0.08 + 0.09 * k), (0, -0.154, 0.08 + 0.09 * k), 0.008, a.side, seg=12)
            for q in (-1, 1):
                b.add([(q * 0.01, -0.09, 0.69), (q * 0.09, -0.02, 0.71), (q * 0.1, -0.08, 0.63), (q * 0.05, -0.125, 0.6)], [(0, 1, 2, 3) if q < 0 else (3, 2, 1, 0)], trim)
        if s == "moletom":
            Flesh(blend=0.04).ball((0, 0.06, 0.72), (0.14, 0.13, 0.12)).hollow(0.02).open((0, -0.08, 0.76), (0.1, 0.12, 0.12)).put(b, [trim], None, 44)
            b.box(-0.12, 0.12, -0.158, -0.14, 0.1, 0.26, trim, 0.01)
            for q in (-1, 1):
                b.tube([(q * 0.04, -0.13, 0.62), (q * 0.045, -0.155, 0.5), (q * 0.04, -0.157, 0.42)], 0.004, a.side, 6)
    elif s in ("vestido", "saia"):
        f = Flesh(sym=False, blend=0.05)
        top = 0.92 if s == "vestido" else 0.44
        f.limb([(0, 0, 0.0, 0.32), (0, 0, 0.3, 0.2), (0, 0, 0.5 if s == "vestido" else 0.46, 0.115)], 0.06)
        if s == "vestido":
            f.ball((0, 0, 0.78), (0.17, 0.115, 0.16)).limb([(-0.12, 0, 0.94, 0.05), (0.12, 0, 0.94, 0.05)], 0.05)
        points = 14
        for k in range(points):  # pregas
            g = 2 * math.pi * k / points
            f.limb([(0.33 * math.cos(g), 0.33 * math.sin(g), 0.0, 0.05), (0.14 * math.cos(g), 0.12 * math.sin(g), 0.4, 0.012)], 0.04)
        f.hollow(0.016).open((0, 0, -0.2), (0.6, 0.6, 0.2)).open((0, 0, top + 0.17), (0.5, 0.5, 0.17))
        if s == "vestido":
            f.open((0, -0.06, 0.98), (0.075, 0.2, 0.12)).open((0.2, 0, 0.9), (0.05, 0.2, 0.085)).open((-0.2, 0, 0.9), (0.05, 0.2, 0.085))
        f.put(b, [m], None, 74)
        if s == "vestido":
            with b.at(shift(0, 0, 0.5)):
                _oval(b, [(0.122, -0.02), (0.132, -0.015), (0.132, 0.015), (0.122, 0.02)], trim, 0.98)
    elif s in ("calca", "short"):
        low = 0.0 if s == "calca" else 0.5
        f = Flesh(blend=0.04)
        f.ball((0.05, 0.01, 0.86), (0.13, 0.12, 0.12)).limb([(0, 0, 1.0, 0.11), (0.05, 0, 0.98, 0.095)]).limb([(0.09, 0, 0.8, 0.095), (0.1, -0.01, 0.45, 0.075), (0.1, 0.01, 0.0 if s == "calca" else 0.35, 0.07)], 0.03)
        f.rough(0.12, 0.004, 5).hollow(t).open((0, 0, 1.14), (0.4, 0.4, 0.1)).open((0.1, 0, low - 0.12), (0.2, 0.3, 0.12)).put(b, [m], None, 92)
        b.verts = [v - Vector((0, 0, low)) for v in b.verts] if s == "short" else b.verts
        with b.at(shift(0, 0, 1.02 - low)):
            _oval(b, [(0.142, -0.02), (0.15, -0.015), (0.15, 0.015), (0.142, 0.02)], trim, 0.83)
        b.box(-0.02, 0.02, -0.136, -0.122, 1.005 - low, 1.035 - low, STEEL, 0.003)
    elif s in ("tenis", "sapato", "bota"):
        sole = a.side
        for q in (-1, 1):
            with b.at(shift(q * 0.075, 0, 0)):
                f = Flesh(sym=False, blend=0.03)
                f.limb([(0, 0.08, 0.055, 0.04), (0, -0.05, 0.05, 0.045), (q * 0.006, -0.12, 0.038, 0.036)]).ball((0, 0.06, 0.09), (0.038, 0.05, 0.05))
                if s == "bota":
                    f.limb([(0, 0.075, 0.1, 0.047), (0, 0.08, 0.22, 0.054), (0, 0.075, 0.34, 0.062)], 0.03)
                    f.hollow(0.01).open((0, 0.07, 0.38), (0.2, 0.2, 0.06))
                else:
                    f.hollow(0.009).open((0, 0.07, 0.16), (0.03, 0.045, 0.06))
                f.open((0, 0, -0.03), (0.2, 0.3, 0.045)).put(b, [m], None, 46)
                out = [(0.045 * math.cos(g) * (1.0 if math.sin(g) < 0 else 0.86), -0.018 + 0.138 * math.sin(g)) for g in [2 * math.pi * k / 28 for k in range(28)]]
                b.prism(out, 0, 0.022 if s != "tenis" else 0.03, sole)
                if s in ("sapato", "bota"):
                    b.box(-0.036, 0.036, 0.05, 0.115, -0.0, 0.014, sole)
                if s != "bota":
                    for k in range(4):
                        y, z = -0.005 - 0.022 * k, 0.103 - 0.009 * k
                        b.cyl((-0.022, y, z - 0.006), (0.022, y, z - 0.006), 0.0035, a.second or ("tecido", "#F2F2EE"), seg=8)
                else:
                    for z in (0.16, 0.3):
                        with b.at(shift(0, 0.077, z)):
                            _oval(b, [(0.054 + 0.05 * (z - 0.16), -0.008), (0.062 + 0.05 * (z - 0.16), 0), (0.054 + 0.05 * (z - 0.16), 0.008)], a.second or m, 1.0, 24)
    elif s == "luva":
        for q in (-1, 1):
            with b.at(shift(q * 0.08, 0, 0)):
                f = Flesh(sym=False, blend=0.014)
                f.limb([(0, 0, 0.0, 0.034), (0, 0, 0.06, 0.03)]).ball((0, 0, 0.11), (0.043, 0.018, 0.045))
                for k in range(4):
                    x = -0.032 + 0.0215 * k
                    f.limb([(x, 0, 0.13, 0.0105), (x * 1.25, 0, 0.19 + 0.012 * (k in (1, 2)), 0.0085)], 0.008)
                f.limb([(q * -0.03, 0, 0.085, 0.013), (q * -0.066, -0.006, 0.135, 0.0095)], 0.012).hollow(0.004).open((0, 0, -0.04), (0.1, 0.1, 0.05)).put(b, [m], None, 62)
    else:  # meia
        for q in (-1, 1):
            f = Flesh(sym=False, blend=0.02).limb([(q * 0.07, 0.05, 0.3, 0.046), (q * 0.07, 0.05, 0.07, 0.036), (q * 0.07, 0.0, 0.036, 0.036), (q * 0.07, -0.1, 0.03, 0.03)]).hollow(0.007).open((q * 0.07, 0.05, 0.33), (0.1, 0.1, 0.04))
            f.put(b, [m], None, 52)
            with b.at(shift(q * 0.07, 0.05, 0.27)):
                b.lathe([(0.046, -0.02), (0.049, 0), (0.046, 0.02)], trim, 24)
    _size(b, a)


# ------------------------------------------------------------------ acessório


def acessorio(b, a):
    """Os de cabeça foram desenhados para uma cabeça de 15,5 × 19,5 cm; a base é onde assentam."""
    s, m, d = a.style, a.main, a.side
    band = a.second or d
    if s in ("chapeu", "cowboy", "palha", "cartola"):
        r = 0.085
        brim = {"chapeu": 0.15, "cowboy": 0.19, "palha": 0.21, "cartola": 0.135}[s]
        h = {"chapeu": 0.12, "cowboy": 0.14, "palha": 0.1, "cartola": 0.19}[s]
        top = r * (1.04 if s == "cartola" else 0.8)
        _oval(b, [(r, 0.004), (r, h * 0.5), (top, h * 0.93), (top * 0.9, h), (0, h * (0.97 if s == "cartola" else 0.9))], m, 1.22)
        b0 = len(b.verts)
        _oval(b, [(r * 0.98, 0.0), (brim, 0.0), (brim + 0.003, 0.004), (brim, 0.008), (r * 0.98, 0.008)], m, 1.12, 48)
        inv = b.matrix.inverted()
        for i in range(b0, len(b.verts)):  # aba curvada
            v = inv @ b.verts[i]
            u = max(0.0, (math.hypot(v.x, v.y) - r) / (brim - r))
            lift = {"cowboy": 0.075 * u * u * abs(v.x) / max(0.001, math.hypot(v.x, v.y)) ** 1 - 0.012 * u, "chapeu": 0.012 * u * (1 if v.y > 0 else -1), "palha": -0.018 * u * u, "cartola": 0.012 * u * abs(v.x) / 0.1}[s]
            b.verts[i] = b.matrix @ Vector((v.x, v.y, v.z + lift))
        _oval(b, [(r * 1.0, 0.008), (r * 1.025, 0.01), (r * 1.02, 0.034), (r * 0.99, 0.036)], band, 1.22)
    elif s in ("bone", "capacete_obra"):
        hard = s != "bone"
        r, h = 0.086 if not hard else 0.098, 0.1 if not hard else 0.125
        prof = [(r * math.cos(t), h * math.sin(t)) for t in [math.pi / 2 * k / 8 for k in range(9)]]
        _oval(b, prof[:-1] + [(0, h)], m, 1.22)
        with b.at(shift(0, -0.075, 0.004) @ turn(12 if not hard else 6, "X")):
            arc = [(0.075 * math.cos(math.pi + math.pi * k / 14), (0.115 if not hard else 0.075) * math.sin(math.pi + math.pi * k / 14)) for k in range(15)]
            b.prism(arc, -0.004, 0.003, band if not hard else m)
        if hard:
            _oval(b, [(r, 0), (r + 0.016, 0), (r + 0.016, 0.006), (r, 0.01)], m, 1.2)
            for x in (-0.028, 0, 0.028):
                rope(b, [(x, -0.112, 0.03, 0.007), (x, -0.07, 0.104, 0.007), (x, 0, 0.127, 0.007), (x, 0.07, 0.104, 0.007), (x, 0.112, 0.03, 0.007)], m, 8)
        else:
            b.ball((0, 0, h), 0.007, band, 0.6, 10)
    elif s == "gorro":
        _oval(b, [(0.09, 0.0), (0.095, 0.02), (0.09, 0.045)], band, 1.22)
        _oval(b, [(0.088, 0.03), (0.09, 0.07), (0.07, 0.12), (0.035, 0.145), (0, 0.15)], m, 1.22)
        for k in range(40 if not b.low else 12):
            z = 1 - 2 * (k + 0.5) / (40 if not b.low else 12)
            g, q = k * 2.4, math.sqrt(1 - z * z)
            spike(b, (0, 0, 0.165), (q * math.cos(g), q * math.sin(g), z), 0.032, 0.007, band, (0, 0, 0), 5, 2)
    elif s == "bruxo":
        _oval(b, [(0.087, 0.0), (0.2, -0.006), (0.203, 0.0), (0.2, 0.006), (0.087, 0.01)], m, 1.08, 44)
        way, _ = rope(b, [(0, 0, 0.0, 0.092), (0, 0, 0.08, 0.075), (0.005, 0.01, 0.17, 0.05), (0.02, 0.03, 0.26, 0.028), (0.06, 0.06, 0.32, 0.012), (0.1, 0.07, 0.315, 0.002)], m, 24)
        with b.at(shift(0, 0, 0.02)):
            b.lathe([(0.088, -0.014), (0.094, -0.012), (0.088, 0.014), (0.08, 0.016)], band, 32)
        b.box(-0.018, 0.018, -0.1, -0.09, 0.006, 0.038, GOLD, 0.003)
    elif s == "capacete_moto":
        f = Flesh(blend=0.04)
        f.ball((0, 0.005, 0.13), (0.122, 0.145, 0.135)).ball((0, -0.075, 0.06), (0.085, 0.08, 0.055)).hollow(0.022).open((0, 0, -0.02), (0.3, 0.3, 0.03)).open((0, -0.16, 0.145), (0.098, 0.1, 0.04)).put(b, [m], None, 58)
        Flesh(blend=0.02).ball((0, 0.0, 0.13), (0.116, 0.142, 0.13)).hollow(0.012).open((0, 0.09, 0.13), (0.3, 0.13, 0.3)).open((0, -0.1, 0.27), (0.3, 0.3, 0.085)).open((0, -0.1, 0.01), (0.3, 0.3, 0.09)).put(b, [a.second or ("vidro_escuro", None)], None, 48)
    elif s == "coroa":
        n = a.n or 8
        r, seg = 0.088, n * 4
        for (z0, z1, k) in ((0.0, 0.03, 1.0),):
            _oval(b, [(r, z0), (r * 1.05, z0 + 0.004), (r * 1.05, z1 - 0.004), (r, z1), (r * 0.94, z1), (r * 0.94, z0), (r, z0)], m, 1.2, seg)
        for k in range(n):
            g = 2 * math.pi * (k + 0.5) / n
            c, si = math.cos(g), math.sin(g) * 1.2
            tg = Vector((-math.sin(g), math.cos(g) * 1.2, 0)).normalized()
            o, w = Vector((r * c, r * si, 0.026)), 0.03
            nrm = Vector((c, si, 0)).normalized()
            pts = [o - tg * w, o + tg * w, o + Vector((0, 0, 0.055)) + nrm * 0.008]
            pts = [p + nrm * 0.004 for p in pts] + [p - nrm * 0.004 for p in pts]
            b.add(pts, [(0, 1, 2), (5, 4, 3), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)], m)
            b.ball(pts[2] + Vector((0, 0, 0.005)), 0.007, m, 1.0, 10)
            b.ball((r * 1.05 * c, r * 1.05 * si, 0.015), 0.008, a.second or ("plastico", ("#B3121D", "#1F4E9C", "#1F7A45")[k % 3]), 1.0, 10)
    elif s in ("oculos", "oculos_escuros"):
        lens = a.second or (("vidro_escuro", None) if s != "oculos" else ("vidro", None))
        for q in (-1, 1):
            c, rx, rz = q * 0.034, 0.028, 0.021 if s == "oculos_escuros" else 0.023
            p = 2.0 if s == "oculos" else 3.2
            ring = []
            for k in range(24):
                g = 2 * math.pi * k / 24
                cx, sx = math.cos(g), math.sin(g)
                ring.append((c + rx * math.copysign(abs(cx) ** (2 / p), cx), rz * math.copysign(abs(sx) ** (2 / p), sx) + 0.024))
            b.prism(ring, -0.001, 0.001, lens, "y")
            rope(b, [(x, 0, z, 0.0022 if s == "oculos" else 0.0034) for x, z in ring + ring[:1]], m, 6)
            rope(b, [(q * 0.062, 0.0, 0.032, 0.003), (q * 0.074, 0.02, 0.033, 0.0028), (q * 0.077, 0.1, 0.03, 0.0026), (q * 0.075, 0.125, 0.012, 0.003)], m, 6)
        rope(b, [(-0.009, 0, 0.028, 0.0022), (0, -0.003, 0.032, 0.0022), (0.009, 0, 0.028, 0.0022)], m, 6)
    elif s == "mascara":
        f = Flesh(blend=0.02)
        f.ball((0, 0.09, 0.06), (0.084, 0.105, 0.085)).ball((0, -0.01, 0.065), (0.018, 0.02, 0.03)).hollow(0.007).open((0, 0.14, 0.06), (0.3, 0.12, 0.3)).open((0.034, 0.0, 0.085), (0.02, 0.05, 0.0085)).open((0, 0, -0.04), (0.3, 0.3, 0.035)).put(b, [m], None, 62)
        b.box(-0.022, 0.022, -0.0145, -0.008, 0.024, 0.028, a.second or ("plastico", "#B3121D"), 0.001)
    elif s == "tapa_olho":
        ring = [(0.034 + 0.026 * math.cos(2 * math.pi * k / 18), 0.03 + 0.022 * math.sin(2 * math.pi * k / 18)) for k in range(18)]
        b.prism(ring, -0.006, 0.0, m, "y")
        pts = [(0.079 * math.cos(g), 0.085 + 0.097 * math.sin(g), 0.05 - 0.012 * math.cos(g), 0.002) for g in [2 * math.pi * k / 28 - math.pi / 2 for k in range(29)]]
        rope(b, pts, m, 6)
    elif s == "cachecol":
        for z, r, k in ((0.0, 0.088, 0), (0.045, 0.078, 1)):
            rope(b, [((r + 0.004 * math.sin(3 * g + k)) * math.cos(g), (r * 0.98) * math.sin(g), z + 0.012 * math.sin(2 * g + k) + 0.03, 0.028) for g in [2 * math.pi * i / 20 for i in range(21)]], m, 12)
        f = Flesh(sym=False, blend=0.02)
        f.limb([(0.035, -0.1, 0.03, 0.026), (0.045, -0.125, -0.12, 0.024), (0.045, -0.12, -0.32, 0.024)]).limb([(-0.01, -0.105, 0.02, 0.026), (-0.03, -0.122, -0.1, 0.024), (-0.035, -0.118, -0.24, 0.024)]).put(b, [m], None, 58)
        for x, z in ((0.045, -0.33), (-0.035, -0.25)):
            for k in range(6):
                b.cyl((x - 0.018 + 0.007 * k, -0.12, z), (x - 0.02 + 0.008 * k, -0.12, z - 0.04), 0.0022, band, seg=5)
    elif s == "gravata":
        prof = [(-0.012, 0.0), (0.012, 0.0), (0.036, -0.38), (0.0, -0.43), (-0.036, -0.38)]
        b.prism(prof, -0.004, 0.0, m, "y")
        b.prism([(-0.02, 0.035), (0.02, 0.035), (0.013, -0.004), (-0.013, -0.004)], -0.012, 0.002, m, "y")
        for k in range(5):
            z = -0.06 - 0.07 * k
            w = 0.014 + 0.062 * -z * 0.95
            b.prism([(-w, z), (-w, z - 0.014), (w, z + 0.014), (w, z + 0.028)], -0.0052, -0.004, band, "y")
    elif s == "gravata_borboleta":
        for q in (-1, 1):
            b.prism([(q * 0.008, -0.008), (q * 0.055, -0.026), (q * 0.06, 0.0), (q * 0.055, 0.026), (q * 0.008, 0.008)], -0.008, 0.004, m, "y")
        b.box(-0.011, 0.011, -0.012, 0.006, -0.012, 0.012, m, 0.004)
    elif s == "colar":
        n = a.n or 34
        for k in range(n):
            g = 2 * math.pi * k / n
            b.ball((0.075 * math.cos(g), 0.07 * math.sin(g) - 0.005, -0.055 * max(0, -math.sin(g)) ** 1.6), 0.0065, m, 1.0, 10)
        b.ball((0, -0.078, -0.075), 0.015, a.second or ("plastico", "#1F4E9C"), 1.25, 14)
    elif s == "mochila":
        f = Flesh(sym=False, blend=0.02)
        f.box((0, 0.08, 0.22), (0.15, 0.075, 0.21), 0.06).put(b, [m], None, 40)
        Flesh(sym=False, blend=0.02).box((0, 0.165, 0.14), (0.11, 0.03, 0.1), 0.025).put(b, [band], None, 30)
        for q in (-1, 1):
            rope(b, [(q * 0.08, 0.02, 0.4, 0.014), (q * 0.1, -0.07, 0.46, 0.015), (q * 0.115, -0.19, 0.38, 0.015), (q * 0.12, -0.2, 0.2, 0.012), (q * 0.13, -0.09, 0.06, 0.01), (q * 0.12, 0.01, 0.05, 0.01)], d, 8)
            b.box(q * 0.05 - 0.01, q * 0.05 + 0.01, 0.15, 0.158, 0.25, 0.36, d)
        rope(b, [(-0.035, 0.05, 0.425, 0.008), (0, 0.05, 0.465, 0.008), (0.035, 0.05, 0.425, 0.008)], d, 8)
    elif s == "bolsa":
        Flesh(sym=False, blend=0.02).box((0, 0, 0.12), (0.15, 0.055, 0.12), 0.035).put(b, [m], None, 38)
        b.box(-0.152, 0.152, -0.06, 0.06, 0.205, 0.225, band, 0.008)
        b.box(-0.02, 0.02, -0.068, -0.05, 0.16, 0.2, GOLD, 0.004)
        for y in (-0.035, 0.035):
            rope(b, [(-0.08, y, 0.22, 0.007), (-0.075, y, 0.32, 0.007), (0, y, 0.38, 0.007), (0.075, y, 0.32, 0.007), (0.08, y, 0.22, 0.007)], d, 8)
    elif s == "cinto":
        _oval(b, [(0.15, 0.0), (0.157, 0.002), (0.157, 0.04), (0.15, 0.042), (0.149, 0.042), (0.149, 0.0), (0.15, 0.0)], m, 0.8, 48)
        for x0, x1, z0, z1 in ((-0.03, 0.03, -0.004, 0.005), (-0.03, 0.03, 0.037, 0.046), (-0.03, -0.022, 0.005, 0.037), (0.022, 0.03, 0.005, 0.037)):
            b.box(x0, x1, -0.137, -0.126, z0, z1, band, 0.002)
    elif s == "capa":
        n, rows = 26, 5 if b.low else 16
        L, front, back = 1.25, [], []
        for j in range(rows + 1):
            t = j / rows
            for i in range(n + 1):
                g = math.radians(-12 + 204 * i / n)
                r = 0.13 + 0.17 * t**0.8 + 0.022 * t * math.sin(i * 2 * math.pi * 6 / n)
                x, y = r * math.cos(g) * (1.35 - 0.2 * t), r * math.sin(g) * (0.75 + 0.75 * t)
                z = 0.03 - L * t + 0.025 * math.cos(g) ** 2 * (1 - t) * -2
                front.append(Vector((x, y, z)))
                back.append(Vector((x * 0.97, y - 0.007, z)))
        w = n + 1
        f = [(j * w + i, j * w + i + 1, (j + 1) * w + i + 1, (j + 1) * w + i) for j in range(rows) for i in range(n)]
        b.add(front, [q[::-1] for q in f], m, smooth=True)
        b.add(back, f, band, smooth=True)
        rope(b, [(0.165, -0.03, 0.02, 0.022), (0.09, -0.1, 0.02, 0.016), (0, -0.125, 0.0, 0.012), (-0.09, -0.1, 0.02, 0.016), (-0.165, -0.03, 0.02, 0.022)], m, 10)
        b.cyl((0, -0.13, 0.0), (0, -0.142, 0.0), 0.02, GOLD, seg=20)
    else:  # relógio de pulso
        with b.at(turn(90, "Y")):
            b.lathe([(0.029, -0.011), (0.032, -0.011), (0.032, 0.011), (0.029, 0.011), (0.029, -0.011)], m, 32)
        b.cyl((0, -0.031, 0), (0, -0.041, 0), 0.02, band, seg=28)
        b.cyl((0, -0.041, 0), (0, -0.042, 0), 0.0175, ("plastico", "#F4F4F0"), seg=28)
        b.box(-0.001, 0.001, -0.0436, -0.042, 0, 0.012, BLACK)
        b.box(0, 0.009, -0.0436, -0.042, -0.001, 0.001, BLACK)
    _size(b, a)


# ------------------------------------------------------------------ armadura e arma


def armadura(b, a):
    s, m, d = a.style, a.main, a.side
    gold = a.second or d
    if s == "elmo":
        f = Flesh(blend=0.02)
        f.ball((0, 0.0, 0.15), (0.108, 0.13, 0.125)).limb([(0, -0.0, 0.0, 0.098), (0, 0.0, 0.14, 0.106)], 0.03).hollow(0.012).open((0, 0, -0.05), (0.3, 0.3, 0.06)).open((0.045, -0.13, 0.15), (0.034, 0.08, 0.0065)).put(b, [m], None, 62)
        for k in range(4):
            for q in (-1, 1):
                b.cyl((q * (0.018 + 0.014 * k), -0.108 + 0.004 * k, 0.07), (q * (0.018 + 0.014 * k), -0.108 + 0.004 * k, 0.11), 0.004, BLACK, seg=8)
        rope(b, [(0, -0.128, 0.19, 0.006), (0, -0.07, 0.262, 0.008), (0, 0.0, 0.278, 0.009), (0, 0.07, 0.262, 0.008), (0, 0.128, 0.19, 0.006)], gold, 8)
        for k in range(26 if not b.low else 9):
            t = k / 26 if not b.low else k / 9
            g = math.radians(60 + 100 * t)
            spike(b, (0, -0.13 * math.cos(g), 0.15 + 0.128 * math.sin(g)), (0.15 * math.sin(k * 5), -math.cos(g) + 0.9, math.sin(g)), 0.13, 0.011, a.second or ("pelo", "#A3202A"), (0, 1.4, -0.9), 5, 5)
    elif s == "viking":
        prof = [(0.1 * math.cos(t), 0.13 * math.sin(t) + 0.02) for t in [math.pi / 2 * k / 8 for k in range(9)]]
        _oval(b, prof[:-1] + [(0, 0.15)], m, 1.22)
        _oval(b, [(0.1, 0.0), (0.107, 0.002), (0.107, 0.028), (0.1, 0.03)], gold, 1.22)
        b.box(-0.01, 0.01, -0.134, -0.122, -0.055, 0.02, gold, 0.003)
        for q in (-1, 1):
            rope(b, [(q * 0.095, 0, 0.055, 0.024), (q * 0.15, 0, 0.065, 0.022), (q * 0.19, -0.01, 0.11, 0.016), (q * 0.185, -0.02, 0.18, 0.002)], ("osso", None), 12)
    elif s == "peitoral":
        f = Flesh(blend=0.05)
        f.limb([(0, 0, 0.04, 0.115), (0, 0, 0.42, 0.12)]).ball((0.08, -0.02, 0.32), (0.135, 0.135, 0.14)).ball((0.06, 0, 0.1), (0.13, 0.125, 0.15)).limb([(0.05, 0, 0.44, 0.08), (0.15, 0.01, 0.42, 0.07)]).ball((0.075, -0.1, 0.33), (0.075, 0.055, 0.065), 0.03)
        for z in (0.12, 0.2):
            f.ball((0.035, -0.128, z), (0.032, 0.018, 0.032), 0.015)
        f.hollow(0.014).open((0, 0, -0.06), (0.4, 0.4, 0.08)).open((0, -0.02, 0.54), (0.095, 0.3, 0.09)).open((0.27, 0, 0.36), (0.075, 0.3, 0.1)).put(b, [m], None, 74)
        with b.at(shift(0, 0, 0.03)):
            _oval(b, [(0.178, -0.012), (0.186, 0), (0.178, 0.014)], gold, 0.74, 44)
        b.cyl((0, -0.148, 0.28), (0, -0.162, 0.28), 0.026, gold, seg=8)
    elif s == "ombreira":
        for k in range(3):
            r = 0.095 - 0.004 * k
            Flesh(sym=False, blend=0.01).ball((0.02 + 0.012 * k, 0, 0.0 - 0.045 * k), (r, r * 1.05, 0.075)).hollow(0.01).open((0, 0, -0.1 - 0.045 * k), (0.3, 0.3, 0.085)).put(b, [m], None, 36)
        if a.n:
            for k in range(a.n):
                spike(b, (0.035, -0.05 + 0.1 * k / max(1, a.n - 1) if a.n > 1 else 0, 0.06), (0.4, 0, 1), 0.09, 0.016, gold)
        b.ball((0.045, -0.07, 0.03), 0.009, gold, 1.0, 10)
    elif s in ("bracadeira", "greva"):
        L, r0, r1 = (0.22, 0.05, 0.038) if s == "bracadeira" else (0.38, 0.068, 0.052)
        f = Flesh(sym=False, blend=0.02).limb([(0, 0, 0, r0), (0, 0, -L, r1)])
        if s == "greva":
            f.ball((0, -0.045, 0.01), (0.055, 0.045, 0.06))
        f.hollow(0.009).open((0, 0, r0 + 0.045), (0.2, 0.2, 0.06 if s == "greva" else 0.075)).open((0, 0, -L - r1), (0.2, 0.2, r1)).put(b, [m], None, 58)
        for z in (-0.02, -L + 0.02):
            r = r0 + (r1 - r0) * -z / L
            with b.at(shift(0, 0, z)):
                b.lathe([(r, -0.009), (r + 0.006, 0), (r, 0.009)], gold, 28)
    elif s == "escudo":
        w, h = 0.27, 0.72
        out = [(-w, h * 0.62), (-w * 0.98, h * 0.3), (-w * 0.75, h * 0.0), (-w * 0.38, -h * 0.25), (0, -h * 0.38), (w * 0.38, -h * 0.25), (w * 0.75, 0), (w * 0.98, h * 0.3), (w, h * 0.62), (w * 0.5, h * 0.58), (0, h * 0.62), (-w * 0.5, h * 0.58)]
        depth = lambda x: -0.05 * (1 - (x / w) ** 2)
        c = (0, h * 0.2)
        for off, mat, flip in ((0.0, m, False), (0.014, d, True)):
            pts = [(c[0], depth(0) + off - 0.012, c[1])]
            rings = 4
            for r in range(1, rings + 1):
                pts += [(c[0] + (x - c[0]) * r / rings, depth(c[0] + (x - c[0]) * r / rings) + off, c[1] + (z - c[1]) * r / rings) for x, z in out]
            k = len(out)
            f = [(0, 1 + i, 1 + (i + 1) % k) for i in range(k)] + [(1 + (r - 1) * k + i, 1 + r * k + i, 1 + r * k + (i + 1) % k, 1 + (r - 1) * k + (i + 1) % k) for r in range(1, rings) for i in range(k)]
            area = sum(out[i][0] * out[(i + 1) % k][1] - out[(i + 1) % k][0] * out[i][1] for i in range(k))
            b.add(pts, f if (area > 0) != flip else [q[::-1] for q in f], mat, smooth=True)
        rope(b, [(x, depth(x) + 0.007, z, 0.012) for x, z in out + out[:1]], gold, 8)
        for x0, x1, z0, z1 in ((-0.018, 0.018, -h * 0.28, h * 0.58), (-w * 0.93, w * 0.93, h * 0.22, h * 0.27)):
            k = 8
            for i in range(k):
                p, q = x0 + (x1 - x0) * i / k, x0 + (x1 - x0) * (i + 1) / k
                b.add([(p, depth(p) - 0.008, z0), (q, depth(q) - 0.008, z0), (q, depth(q) - 0.008, z1), (p, depth(p) - 0.008, z1)], [(0, 1, 2, 3)], gold)
        rope(b, [(-0.07, 0.0, 0.14, 0.01), (0, 0.055, 0.14, 0.012), (0.07, 0.0, 0.14, 0.01)], LEATHER, 8)
    else:  # escudo redondo
        r = 0.36
        with b.at(turn(90, "X")):
            b.lathe([(0, -0.015), (r, -0.015), (r, 0.0), (0, 0.025)], m, 44)
            b.lathe([(r - 0.02, -0.02), (r + 0.012, -0.018), (r + 0.012, 0.006), (r - 0.02, 0.01)], gold, 44)
            b.lathe([(0.085, 0.015), (0.08, 0.045), (0.05, 0.07), (0, 0.08)], gold, 28)
            for k in range(8):
                g = 2 * math.pi * k / 8
                b.ball((0.27 * math.cos(g), 0.27 * math.sin(g), 0.01), 0.014, gold, 0.6, 10)
        rope(b, [(-0.07, 0.01, 0.0, 0.01), (0, 0.06, 0.0, 0.012), (0.07, 0.01, 0.0, 0.01)], LEATHER, 8)
    _size(b, a)


def _blade(b, w, t, z0, z1, mat, tip=0.12, curve=0.0, one_edge=False):
    n, pts = 14, []
    for i in range(n + 1):
        u = i / n
        z = z0 + (z1 - z0) * u
        k = 1.0 - 0.18 * u if u < 1 - tip else max(0.0, (1 - u) / tip) ** (0.6 if not one_edge else 0.9) * (1.0 - 0.18 * (1 - tip))
        y = curve * u * u
        left = w * k
        right = w * k * (0.6 if one_edge else 1.0)
        pts += [(0, y - left, z), (t * max(0.15, k), y, z), (0, y + right, z), (-t * max(0.15, k), y, z)]
    f = [(i * 4 + j, i * 4 + (j + 1) % 4, (i + 1) * 4 + (j + 1) % 4, (i + 1) * 4 + j) for i in range(n) for j in range(4)] + [(3, 2, 1, 0), tuple(4 * n + j for j in range(4))]
    b.add(pts, f, mat)


def arma(b, a):
    """A origem é onde a mão segura; a peça sobe em +Z."""
    s, m, d = a.style, a.main, a.side
    trim = a.second or GOLD
    if s in ("espada", "adaga", "katana"):
        L, w, grip = {"espada": (0.85, 0.026, 0.1), "adaga": (0.26, 0.019, 0.055), "katana": (0.74, 0.016, 0.13)}[s]
        _blade(b, w, 0.0045, grip * 0.75, grip * 0.75 + L, m, 0.1 if s != "adaga" else 0.4, 0.075 if s == "katana" else 0.0, s == "katana")
        b.cyl((0, 0, -grip * 0.7), (0, 0, grip * 0.72), 0.013, d, seg=14)
        for k in range(7):
            z = -grip * 0.6 + grip * 1.2 * k / 6
            with b.at(shift(0, 0, z)):
                b.lathe([(0.013, -0.004), (0.0152, 0), (0.013, 0.004)], d, 14)
        if s == "katana":
            with b.at(shift(0, 0, grip * 0.72)):
                b.lathe([(0, 0), (0.036, 0), (0.036, 0.006), (0, 0.006)], trim, 28)
        else:
            q = 0.095 if s == "espada" else 0.05
            rope(b, [(0, -q, grip * 0.82, 0.008), (0, -q * 0.6, grip * 0.74, 0.0105), (0, 0, grip * 0.72, 0.013), (0, q * 0.6, grip * 0.74, 0.0105), (0, q, grip * 0.82, 0.008)], trim, 10)
            b.ball((0, 0, -grip * 0.7 - 0.014), 0.02, trim, 1.0, 16)
    elif s in ("machado", "martelo", "foice", "picareta"):
        L = {"machado": 0.62, "martelo": 0.72, "foice": 1.3, "picareta": 0.66}[s]
        low = -0.2 if s != "foice" else -0.7
        b.cyl((0, 0, low), (0, 0, L), 0.015, d, r1=0.0165, seg=14)
        z = L - 0.07
        if s == "machado":
            for q in (1, -1) if a.n == 2 else (1,):
                prof = [(0, z + 0.035), (q * -0.05, z + 0.045), (q * -0.13, z + 0.12), (q * -0.165, z + 0.05), (q * -0.172, z), (q * -0.165, z - 0.06), (q * -0.12, z - 0.14), (q * -0.05, z - 0.04), (0, z - 0.035)]
                c = (q * -0.05, z)
                for sx in (-1, 1):
                    pts = [(sx * 0.016, *c)] + [(sx * (0.014 if abs(y) < 0.06 else 0.001), y, zz) for y, zz in prof]
                    k = len(prof)
                    f = [(0, 1 + i, 1 + (i + 1) % k) for i in range(k)]
                    b.add(pts, f if (sx > 0) == (q > 0) else [t[::-1] for t in f], m)
                pts = [(sx * (0.014 if abs(y) < 0.06 else 0.001), y, zz) for sx in (-1, 1) for y, zz in prof]
                f = [(i, k + i, k + (i + 1) % k, (i + 1) % k) for i in range(k)]
                b.add(pts, f if q > 0 else [t[::-1] for t in f], m)
            b.box(-0.02, 0.02, -0.024, 0.024, z - 0.04, z + 0.045, m, 0.004)
        elif s == "martelo":
            b.box(-0.055, 0.055, -0.13, 0.13, z - 0.05, z + 0.055, m, 0.018)
            for q in (-1, 1):
                b.box(-0.063, 0.063, q * 0.1, q * 0.125, z - 0.058, z + 0.063, trim, 0.006)
        elif s == "foice":
            pts = [(0, 0.03 - 0.62 * u, L - 0.03 + 0.16 * math.sin(math.pi * u) - 0.22 * u * u) for u in [i / 14 for i in range(15)]]
            v = []
            for i, p in enumerate(pts):
                k = 0.055 * (1 - (i / 14) ** 2) + 0.002
                v += [(0.005, p[1], p[2]), (0, p[1], p[2] - k), (-0.005, p[1], p[2])]
            f = [(i * 3 + j, (i + 1) * 3 + j, (i + 1) * 3 + (j + 1) % 3, i * 3 + (j + 1) % 3) for i in range(14) for j in range(3)]
            b.add(v, f + [(0, 1, 2), (44, 43, 42)], m)
            rope(b, [(0, 0, 0.1, 0.012), (0, -0.09, 0.12, 0.012)], d, 8)
        else:
            rope(b, [(0, -0.24, z - 0.05, 0.004), (0, -0.12, z + 0.015, 0.016), (0, 0, z + 0.03, 0.022), (0, 0.12, z + 0.015, 0.016), (0, 0.24, z - 0.05, 0.004)], m, 6)
    elif s in ("lanca", "tridente"):
        b.cyl((0, 0, -0.75), (0, 0, 1.0), 0.0135, d, seg=14)
        b.cyl((0, 0, 0.94), (0, 0, 1.04), 0.019, trim, r1=0.013, seg=14)
        if s == "lanca":
            _blade(b, 0.03, 0.008, 1.02, 1.28, m, 0.75)
        else:
            rope(b, [(0, -0.09, 1.12, 0.01), (0, -0.075, 1.06, 0.011), (0, 0, 1.03, 0.013), (0, 0.075, 1.06, 0.011), (0, 0.09, 1.12, 0.01)], m, 8)
            for y, z, L in ((-0.09, 1.1, 0.18), (0, 1.02, 0.32), (0.09, 1.1, 0.18)):
                with b.at(shift(0, y, 0)):
                    _blade(b, 0.014, 0.006, z, z + L, m, 0.6)
    elif s in ("cajado", "varinha"):
        if s == "cajado":
            rope(b, [(0, 0, -0.75, 0.016), (0.006, 0.0, -0.3, 0.017), (-0.004, 0, 0.2, 0.018), (0, 0, 0.6, 0.019), (0, 0.02, 0.78, 0.024)], d, 14)
            for k in range(4):
                g = math.pi / 2 * k + 0.4
                c, q = math.cos(g), math.sin(g)
                rope(b, [(0, 0.02, 0.74, 0.013), (0.06 * c, 0.02 + 0.06 * q, 0.84, 0.011), (0.055 * c, 0.02 + 0.055 * q, 0.93, 0.008), (0.02 * c, 0.02 + 0.02 * q, 0.985, 0.003)], d, 8)
            b.ball((0, 0.02, 0.88), 0.042, m, 1.0, 22)
        else:
            rope(b, [(0, 0, -0.06, 0.009), (0, 0, 0.0, 0.0105), (0, 0, 0.05, 0.007), (0.002, 0, 0.16, 0.0055), (0, 0, 0.27, 0.003)], d, 12)
            b.ball((0, 0, -0.065), 0.011, trim, 1.0, 12)
            b.ball((0, 0, 0.275), 0.007, m, 1.0, 12)
    else:  # arco
        rope(b, [(0, 0.12, -0.62, 0.006), (0, 0.02, -0.5, 0.0095), (0, -0.05, -0.25, 0.013), (0, -0.02, 0, 0.016), (0, -0.05, 0.25, 0.013), (0, 0.02, 0.5, 0.0095), (0, 0.12, 0.62, 0.006)], d, 12)
        b.cyl((0, 0.118, -0.615), (0, 0.118, 0.615), 0.0016, ("plastico", "#EDE8D8"), seg=5)
        b.cyl((0, -0.02, -0.06), (0, -0.02, 0.06), 0.0185, LEATHER, seg=14)
    _size(b, a)


KINDS = {
    "roupa": (roupa, (1.05, 0.34, 0.72), ("camiseta", "regata", "camisa", "moletom", "jaqueta", "vestido", "saia", "calca", "short", "tenis", "sapato", "bota", "luva", "meia"), CLOTH, ("plastico", "#F2F2EE"), "roupa solta, em pé como em manequim invisível"),
    "acessorio": (acessorio, (0.3, 0.34, 0.13), ("chapeu", "cowboy", "palha", "cartola", "bone", "gorro", "bruxo", "capacete_moto", "capacete_obra", "coroa", "oculos", "oculos_escuros", "mascara", "tapa_olho", "cachecol", "gravata", "gravata_borboleta", "colar", "mochila", "bolsa", "cinto", "capa", "relogio"), CLOTH, DARK, "acessório de vestir (wear_item põe no corpo)"),
    "armadura": (armadura, (0.23, 0.3, 0.34), ("elmo", "viking", "peitoral", "ombreira", "bracadeira", "greva", "escudo", "escudo_redondo"), STEEL, GOLD, "peça de armadura (wear_item põe no corpo)"),
    "arma": (arma, (0.06, 0.2, 1.05), ("espada", "katana", "adaga", "machado", "martelo", "foice", "picareta", "lanca", "tridente", "cajado", "varinha", "arco"), STEEL, WOOD, "arma ou ferramenta de fantasia; a origem é o punho"),
}
STYLES = {
    ("roupa", "camiseta"): ((0.8, 0.32, 0.68), ("tecido", "#D8DADC"), None), ("roupa", "regata"): ((0.5, 0.32, 0.68), ("tecido", "#3E6E8E"), None), ("roupa", "camisa"): (None, ("tecido", "#A9C4DE"), None), ("roupa", "moletom"): ((1.05, 0.34, 0.84), ("tecido", "#6B6F76"), None),
    ("roupa", "jaqueta"): (None, ("couro", "#2E2420"), None), ("roupa", "vestido"): ((0.76, 0.76, 0.92), ("tecido", "#B3324A"), None), ("roupa", "saia"): ((0.76, 0.76, 0.44), ("tecido", "#4A5D7E"), None), ("roupa", "calca"): ((0.36, 0.26, 1.04), ("tecido", "#34496B"), None), ("roupa", "short"): ((0.36, 0.26, 0.54), ("tecido", "#8E8A6B"), None),
    ("roupa", "tenis"): ((0.25, 0.3, 0.14), ("tecido", "#E9EAEB"), ("borracha", "#F4F4F2")), ("roupa", "sapato"): ((0.25, 0.3, 0.14), ("couro", "#3A2418"), BLACK), ("roupa", "bota"): ((0.27, 0.3, 0.33), ("couro", "#5B3A22"), BLACK), ("roupa", "luva"): ((0.28, 0.08, 0.22), ("couro", None), None), ("roupa", "meia"): ((0.24, 0.24, 0.3), ("tecido", "#F0F0EC"), None),
    ("acessorio", "chapeu"): ((0.31, 0.34, 0.13), ("tecido", "#4A3F36"), None), ("acessorio", "cowboy"): ((0.39, 0.43, 0.16), ("couro", "#8A5A34"), None), ("acessorio", "palha"): ((0.43, 0.47, 0.13), ("tecido", "#D9B873"), None), ("acessorio", "cartola"): ((0.28, 0.31, 0.2), ("tecido", "#17181A"), ("tecido", "#8E1F2E")),
    ("acessorio", "bone"): ((0.18, 0.31, 0.12), ("tecido", "#1F4E9C"), None), ("acessorio", "gorro"): ((0.2, 0.24, 0.2), ("tecido", "#A3303A"), ("tecido", "#F0EEE8")), ("acessorio", "bruxo"): ((0.41, 0.44, 0.35), ("tecido", "#3A2A56"), LEATHER), ("acessorio", "capacete_moto"): ((0.25, 0.31, 0.27), ("lataria", "#B3121D"), None),
    ("acessorio", "capacete_obra"): ((0.23, 0.32, 0.14), ("plastico", "#F2B81E"), None), ("acessorio", "coroa"): ((0.2, 0.24, 0.1), GOLD, None), ("acessorio", "oculos"): ((0.16, 0.13, 0.05), DARK, None), ("acessorio", "oculos_escuros"): ((0.16, 0.13, 0.05), ("plastico_preto", None), None),
    ("acessorio", "mascara"): ((0.17, 0.06, 0.15), ("plastico", "#F2EFE6"), None), ("acessorio", "tapa_olho"): ((0.17, 0.2, 0.07), ("couro", "#17181A"), None), ("acessorio", "cachecol"): ((0.24, 0.28, 0.5), ("tecido", "#A3303A"), ("tecido", "#F0E8D8")), ("acessorio", "gravata"): ((0.075, 0.014, 0.47), ("tecido", "#8E1F2E"), ("tecido", "#C9A24B")),
    ("acessorio", "gravata_borboleta"): ((0.12, 0.018, 0.055), ("tecido", "#17181A"), None), ("acessorio", "colar"): ((0.165, 0.16, 0.1), GOLD, None), ("acessorio", "mochila"): ((0.3, 0.42, 0.5), ("tecido", "#3E5E4A"), ("couro", None)), ("acessorio", "bolsa"): ((0.31, 0.14, 0.39), ("couro", "#8A4A2A"), ("couro", "#5B3423")),
    ("acessorio", "cinto"): ((0.32, 0.27, 0.05), LEATHER, GOLD), ("acessorio", "capa"): ((0.75, 0.6, 1.3), ("tecido", "#8E1F2E"), ("tecido", "#3A2A20")), ("acessorio", "relogio"): ((0.03, 0.08, 0.065), LEATHER, STEEL),
    ("armadura", "viking"): ((0.4, 0.27, 0.22), None, None), ("armadura", "peitoral"): ((0.42, 0.3, 0.46), None, None), ("armadura", "ombreira"): ((0.2, 0.2, 0.19), None, None), ("armadura", "bracadeira"): ((0.11, 0.11, 0.24), None, None), ("armadura", "greva"): ((0.15, 0.17, 0.43), None, None),
    ("armadura", "escudo"): ((0.57, 0.14, 0.74), ("metal_pintado", "#1F4E9C"), None), ("armadura", "escudo_redondo"): ((0.75, 0.16, 0.75), WOOD, STEEL),
    ("arma", "espada"): (None, None, LEATHER), ("arma", "katana"): ((0.075, 0.13, 0.95), None, ("couro", "#17181A")), ("arma", "adaga"): ((0.045, 0.12, 0.38), None, LEATHER), ("arma", "machado"): ((0.045, 0.2, 0.82), None, None), ("arma", "martelo"): ((0.13, 0.27, 0.92), DARK, None), ("arma", "foice"): ((0.04, 0.62, 2.1), None, None),
    ("arma", "picareta"): ((0.05, 0.5, 0.86), DARK, None), ("arma", "lanca"): ((0.04, 0.06, 2.03), None, None), ("arma", "tridente"): ((0.04, 0.21, 2.09), GOLD, None), ("arma", "cajado"): ((0.13, 0.15, 1.74), ("luz_azul", None), WOOD), ("arma", "varinha"): ((0.03, 0.03, 0.36), ("luz", None), ("madeira_escura", None)), ("arma", "arco"): ((0.04, 0.2, 1.25), None, WOOD),
}
SECOND = {"roupa": "tecido", "acessorio": "tecido", "armadura": "latao", "arma": "latao"}
SCALED = set(KINDS)

# Parte do corpo; e, para as de cabeça, quanto a base desce do topo da cabeça (fração da altura dela).
HEAD, NECK, CHEST, BACK, HIPS, SHOULDER, FOREARM, SHIN, HAND, WRIST = "cabeca", "pescoco", "peito", "costas", "quadril", "ombro", "antebraco", "canela", "mao", "pulso"
WEAR = {
    ("acessorio", "chapeu"): (HEAD, 0.34), ("acessorio", "cowboy"): (HEAD, 0.34), ("acessorio", "palha"): (HEAD, 0.33), ("acessorio", "cartola"): (HEAD, 0.33), ("acessorio", "bone"): (HEAD, 0.36), ("acessorio", "gorro"): (HEAD, 0.42), ("acessorio", "bruxo"): (HEAD, 0.33),
    ("acessorio", "capacete_moto"): (HEAD, 1.02), ("acessorio", "capacete_obra"): (HEAD, 0.38), ("acessorio", "coroa"): (HEAD, 0.27), ("armadura", "elmo"): (HEAD, 1.02), ("armadura", "viking"): (HEAD, 0.38),
    ("acessorio", "oculos"): ("rosto", 0.0), ("acessorio", "oculos_escuros"): ("rosto", 0.0), ("acessorio", "mascara"): ("rosto", -0.06), ("acessorio", "tapa_olho"): ("rosto", -0.005),
    ("acessorio", "cachecol"): (NECK, 0.0), ("acessorio", "gravata"): (NECK, 0.0), ("acessorio", "gravata_borboleta"): (NECK, 0.0), ("acessorio", "colar"): (NECK, 0.0), ("acessorio", "capa"): (NECK, 0.0), ("acessorio", "mochila"): (BACK, 0.0), ("acessorio", "cinto"): (HIPS, 0.0),
    ("acessorio", "relogio"): (WRIST, 0.0), ("acessorio", "bolsa"): (HAND, 0.0), ("armadura", "peitoral"): (CHEST, 0.0), ("armadura", "ombreira"): (SHOULDER, 0.0), ("armadura", "bracadeira"): (FOREARM, 0.0), ("armadura", "greva"): (SHIN, 0.0), ("armadura", "escudo"): (HAND, 0.0), ("armadura", "escudo_redondo"): (HAND, 0.0),
}
