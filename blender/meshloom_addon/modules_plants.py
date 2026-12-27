"""Plantas em peças: vaso, folha solta, galho, trepadeira, horta, cogumelo e vida do fundo do mar.

`count` é a semente da planta (ou a quantidade, onde a tabela diz). Folha é malha de um lado só,
como em modules_nature.
"""

import math

import numpy as np
from mathutils import Matrix, Vector

from .buildkit import shift, turn
from .modules_nature import LEAF, STEM, Foliage, _dir, _path, _rng, limb

SOIL = ("terra", "#3E2C1E")


def leaf(b, at, way, length, width, mat, shape="oval", bend=0.5, fold=0.25, up=None):
    """Folha de perto: nervura curva, contorno próprio e leve dobra no meio."""
    at, way = Vector(at), Vector(way).normalized()
    up = Vector(up) if up is not None else Vector((0, 0, 1))
    side = way.cross(up)
    side = side.normalized() if side.length > 1e-3 else way.orthogonal().normalized()
    outline = {
        "oval": lambda t: math.sin(math.pi * min(1, t * 0.96 + 0.02)) ** 0.75,
        "lanca": lambda t: math.sin(math.pi * t**0.7) * (1 - 0.15 * t) if t < 1 else 0,
        "fita": lambda t: min(1, t * 8 + 0.3) * (1 - t**5),
        "coracao": lambda t: (0.75 + 0.5 * math.sin(math.pi * min(1, t * 1.6))) * (1 - t**2.2) if t < 1 else 0,
        "redonda": lambda t: math.sqrt(max(0.0, 1 - (2 * t - 1) ** 2)),
    }.get(shape, lambda t: math.sin(math.pi * min(1, t * 0.96 + 0.02)) ** 0.75)
    n = 4 if b.low else 10
    spine, d, p = [], way, at.copy()
    for i in range(n + 1):
        spine.append((p.copy(), d.copy()))
        p = p + d * (length / n)
        d = (d + Vector((0, 0, -bend / n * (0.4 + 1.2 * i / n)))).normalized()
    points, faces, uvs = [], [], []

    def strip(rows):
        base = len(points)
        for left, mid, right in rows:
            points.extend((left, mid, right))
        for i in range(len(rows) - 1):
            k = base + i * 3
            for q in (0, 1):
                faces.append((k + q, k + q + 1, k + q + 4, k + q + 3))
                uvs.append([(0.1 * q, 0.1 * i), (0.1 * q + 0.1, 0.1 * i), (0.1 * q + 0.1, 0.1 * i + 0.1), (0.1 * q, 0.1 * i + 0.1)])

    lift = lambda i: side.cross(spine[i][1])
    if shape == "costela" and not b.low:  # recortes entre as nervuras
        for i in range(1, n):
            c, d = spine[i]
            t = i / n
            w = width / 2 * (0.35 + 0.65 * math.sin(math.pi * min(1, t * 0.9 + 0.12))) if t < 0.92 else width * 0.18
            for s in (-1, 1):
                root0, root1 = spine[i - 1][0], spine[min(n, i + 1)][0]
                tip = c + side * s * w + d * length * 0.06 + lift(i) * w * fold
                mid = (c + tip) / 2
                gap = length / n * 0.42
                o = len(points)
                points.extend((c - d * gap * 1.25, c + d * gap * 1.25, mid + d * gap * 1.1, tip + d * gap * 0.3, tip - d * gap * 0.5, mid - d * gap * 1.0))
                face = (o, o + 1, o + 2, o + 5), (o + 5, o + 2, o + 3, o + 4)
                for f in face:
                    faces.append(f if s < 0 else f[::-1])
                    uvs.append([(0.1, 0.1), (0.2, 0.1), (0.2, 0.2), (0.1, 0.2)])
        o = len(points)
        c, d = spine[n - 1]
        points.extend((c - side * width * 0.16, c + side * width * 0.16, spine[n][0] + d * length * 0.05))
        faces.append((o, o + 1, o + 2))
        uvs.append([(0.1, 0.1), (0.2, 0.1), (0.15, 0.2)])
    elif shape == "bordo":
        c, d = spine[0]
        nrm = side.cross(way)
        lobes = ((0, 1.0, 0.3), (38, 0.92, 0.27), (-38, 0.92, 0.27), (82, 0.68, 0.24), (-82, 0.68, 0.24))
        for ang, size, wide in lobes:
            q = way.copy()
            q.rotate(Matrix.Rotation(math.radians(ang), 3, nrm))
            s = q.cross(nrm)
            m = length * size
            o = len(points)
            points.extend((c, c + q * m * 0.5 + s * m * wide, c + q * m * 0.62 + s * m * wide * 0.55, c + q * m - nrm * m * 0.12, c + q * m * 0.62 - s * m * wide * 0.55, c + q * m * 0.5 - s * m * wide))
            faces.append((o, o + 1, o + 2, o + 3, o + 4, o + 5))
            uvs.append([(0.1, 0.1), (0.15, 0.12), (0.17, 0.15), (0.2, 0.2), (0.12, 0.17), (0.1, 0.14)])
    else:
        rows = []
        for i, (c, d) in enumerate(spine):
            w = max(0.0005, width / 2 * outline(i / n))
            rows.append((c - side * w + lift(i) * w * fold, c, c + side * w + lift(i) * w * fold))
        strip(rows)
    b.add(points, faces, mat, smooth=True, uvs=uvs)
    return spine


def frond(b, at, way, length, width, mat, bend=0.9, pairs=14, slim=0.16, stem=STEM):
    """Fronde: nervura curva com folíolos dos dois lados (samambaia, palmeira)."""
    pairs = 6 if b.low else pairs
    n = 8
    spine, d, p = [], Vector(way).normalized(), Vector(at)
    for _ in range(n + 1):
        spine.append(p.copy())
        p = p + d * (length / n)
        d = (d + Vector((0, 0, -bend / n))).normalized()
    limb(b, spine, [max(0.0006, length * 0.011 * (1 - i / (n + 1))) for i in range(n + 1)], stem, 4)
    for k in range(pairs):
        t = 0.12 + 0.86 * k / (pairs - 1)
        i = min(n - 1, int(t * n))
        c = spine[i].lerp(spine[i + 1], t * n - i)
        d = (spine[i + 1] - spine[i]).normalized()
        side = d.cross(Vector((0, 0, 1)))
        side = side.normalized() if side.length > 1e-3 else d.orthogonal().normalized()
        size = width / 2 * math.sin(math.pi * (0.18 + 0.78 * t)) ** 0.8
        for s in (-1, 1):
            q = (side * s + d * 0.55 - Vector((0, 0, 0.15))).normalized()
            up = side.cross(d) * -1
            tip = c + q * size
            wide = (length / pairs) * (0.5 + slim)
            o = [c - d * wide * 0.4, c + d * wide * 0.4, c + q * size * 0.55 + d * wide * 0.32, tip, c + q * size * 0.55 - d * wide * 0.36]
            f = (0, 1, 2, 3, 4) if s < 0 else (4, 3, 2, 1, 0)
            b.add(o, [f], mat, smooth=False, uvs=[[(0.1, 0.1), (0.14, 0.1), (0.14, 0.15), (0.12, 0.2), (0.1, 0.15)]])


def pot(b, r, h, mat, style="barro"):
    if style == "quadrado":
        t = r * 0.12
        for x0, x1, y0, y1 in ((-r, r, -r, -r + t), (-r, r, r - t, r), (-r, -r + t, -r + t, r - t), (r - t, r, -r + t, r - t)):
            b.box(x0, x1, y0, y1, 0, h, mat, 0.004)
        b.box(-r + t, r - t, -r + t, r - t, 0, h * 0.88, SOIL)
        return
    shape = {
        "barro": [(0, 0), (r * 0.68, 0), (r * 0.92, h * 0.78), (r, h * 0.78), (r, h), (r * 0.88, h), (r * 0.84, h * 0.88), (0, h * 0.88)],
        "ceramica": [(0, 0), (r * 0.5, 0), (r * 0.8, h * 0.15), (r, h * 0.45), (r * 0.92, h * 0.8), (r * 0.76, h), (r * 0.7, h), (r * 0.78, h * 0.86), (0, h * 0.86)],
        "cilindro": [(0, 0), (r, 0), (r, h), (r * 0.9, h), (r * 0.9, h * 0.88), (0, h * 0.88)],
    }[style if style in ("ceramica", "cilindro") else "barro"]
    b.lathe(shape[:-2], mat, 32)
    b.lathe([shape[-2], shape[-1]], SOIL, 32)


def _grow(b, a, style, r, z, h):
    """Planta que nasce em z, dentro de um raio r de vaso, com altura h."""
    rng, leaves = _rng(a), a.side
    spin = lambda k, n: 2 * math.pi * k / n + float(rng.uniform(-0.25, 0.25))
    ring = lambda k, n, tilt: Vector((math.cos(spin(k, n)) * math.sin(math.radians(tilt)), math.sin(spin(k, n)) * math.sin(math.radians(tilt)), math.cos(math.radians(tilt))))
    base = Vector((0, 0, z))
    if style in ("costela_de_adao", "ficus_lira"):
        n = 9
        for k in range(n):
            d = ring(k * 2.4, n, 20 + 38 * (k / n))
            tall = h * float(rng.uniform(0.5, 0.78)) * (1 - 0.25 * k / n)
            pts, way = _path(rng, base + d * r * 0.2, d + Vector((0, 0, 0.6)), tall, 6, 0.04, 0.1)
            limb(b, pts, [0.009 - 0.0007 * i for i in range(7)], STEM, 6)
            out = Vector((d.x, d.y, 0.12)).normalized()
            leaf(b, pts[-1], out, h * 0.36, h * 0.34, leaves, "costela" if style == "costela_de_adao" else "coracao", 0.9)
    elif style == "samambaia":
        for k in range(26):
            d = ring(k * 1.618 * 3, 26, 18 + 62 * (k / 26))
            frond(b, base + d * r * 0.15, d, h * float(rng.uniform(0.85, 1.15)), h * 0.24, leaves, 1.25, 16)
    elif style == "espada":
        for k in range(13):
            d = ring(k * 2.4, 13, 3 + 13 * (k / 13))
            spot = base + Vector((d.x, d.y, 0)) * r * 2.2
            leaf(b, spot, d, h * float(rng.uniform(0.6, 0.98)), h * 0.1, leaves, "lanca", 0.05, 0.35, up=Vector((-d.y, d.x, 0.01)))
    elif style in ("bananeira", "ave_do_paraiso"):
        n = 8
        limb(b, [base, base + Vector((0, 0, h * 0.25)), base + Vector((0, 0, h * 0.45))], [r * 0.22, r * 0.18, r * 0.12], STEM, 12)
        for k in range(n):
            d = ring(k * 2.4, n, 12 + 40 * (k / n))
            pts, way = _path(rng, base + Vector((0, 0, h * 0.3)), d, h * 0.3, 5, 0.02)
            limb(b, pts, [0.014, 0.013, 0.012, 0.011, 0.01, 0.008], STEM, 6)
            leaf(b, pts[-1], way, h * 0.5, h * 0.17, leaves, "oval", 0.9, 0.3)
        if style == "ave_do_paraiso":
            for k in range(3):
                d = ring(k, 3, 22)
                pts, way = _path(rng, base, d, h * 0.85, 6, 0.02)
                limb(b, pts, [0.01] * 7, STEM, 6)
                for m in range(5):
                    q = _dir(rng, (d.x, d.y, 0.8), 12 + 10 * m, m)
                    leaf(b, pts[-1], q, h * 0.14, h * 0.03, ("petala", "#F28A1C") if m < 4 else ("petala", "#2B4FC4"), "lanca", 0.0)
    elif style in ("cacto", "cacto_mandacaru"):
        def column(p, q, rad):
            axis = (q - p)
            with b.at(Matrix.Translation(p) @ axis.to_track_quat("Z", "Y").to_matrix().to_4x4()):
                m, seg, L = 8, 10 if b.low else 24, axis.length
                rows = [(0, 0.8), (0.1, 1), (0.8, 1), (0.92, 0.85), (0.98, 0.5), (1, 0.1)]
                v, f = [], []
                for t, k in rows:
                    for i in range(seg):
                        w = rad * k * (1 + 0.12 * math.cos(2 * math.pi * i / seg * (seg // 3 if b.low else 8)))
                        v.append((w * math.cos(2 * math.pi * i / seg), w * math.sin(2 * math.pi * i / seg), L * t))
                for i in range(len(rows) - 1):
                    for j in range(seg):
                        f.append((i * seg + j, i * seg + (j + 1) % seg, (i + 1) * seg + (j + 1) % seg, (i + 1) * seg + j))
                b.add(v, f, leaves, smooth=True)
                b.add(v[-seg:], [tuple(range(seg))], leaves)
                for t in range(2, 0 if b.low else 18):
                    for i in range(8):
                        ang = 2 * math.pi * i / 8
                        c = Vector((math.cos(ang), math.sin(ang), 0))
                        o = c * rad * 1.1 + Vector((0, 0, L * t / 19))
                        for e in (-0.5, 0.5):
                            tip = o + c * rad * 0.3 + Vector((-c.y, c.x, 0)) * rad * e * 0.4
                            b.cyl(o, tip, 0.0012, ("plastico", "#EDE6CF"), r1=0.0004, seg=3, caps=False)

        top = base + Vector((0, 0, h * (0.98 if style == "cacto_mandacaru" else 0.9)))
        rad = h * 0.09 if style == "cacto_mandacaru" else h * 0.2
        column(base, top, rad)
        if style == "cacto_mandacaru":
            for s, at, up in ((1, 0.38, 0.38), (-1, 0.52, 0.3)):
                p = base + Vector((s * rad * 0.7, 0, h * at))
                e = p + Vector((s * rad * 1.9, 0, rad * 0.4))
                column(p, e, rad * 0.72)
                column(e - Vector((0, 0, rad * 0.5)), e + Vector((0, 0, h * up)), rad * 0.72)
        else:
            for k in range(5):
                leaf(b, top - Vector((0, 0, 0.004)), ring(k, 5, 50), h * 0.14, h * 0.07, ("petala", "#E0457B"), "oval", 0.1)
    elif style in ("suculenta", "aloe"):
        n = 26 if style == "suculenta" else 14
        for k in range(n):
            t = k / n
            tilt = 12 + 74 * t if style == "suculenta" else 8 + 55 * t
            d = ring(k * 1.618 * (n / 2), n, tilt)
            size = h * (0.45 + 0.75 * t) if style == "suculenta" else h * float(rng.uniform(0.75, 1.0))
            thick = size * (0.34 if style == "suculenta" else 0.12)
            side = d.cross(Vector((0, 0, 1))).normalized() if d.z < 0.999 else Vector((1, 0, 0))
            nrm = d.cross(side)
            v, f, seg = [], [], 6
            rows = ((0, 0.45), (0.3, 0.85), (0.65, 1.0), (0.88, 0.6), (1.0, 0.06)) if style == "suculenta" else ((0, 1.0), (0.35, 0.8), (0.7, 0.45), (1.0, 0.04))
            for u, w in rows:
                c = base + d * size * u + Vector((0, 0, h * 0.12 * u * u if style == "suculenta" else -h * 0.12 * t * u * u))
                for i in range(seg):
                    g = 2 * math.pi * i / seg
                    v.append(c + side * math.cos(g) * thick * w + nrm * math.sin(g) * thick * w * 0.4)
            for i in range(len(rows) - 1):
                for j in range(seg):
                    f.append((i * seg + j, i * seg + (j + 1) % seg, (i + 1) * seg + (j + 1) % seg, (i + 1) * seg + j))
            f.append(tuple(range((len(rows) - 1) * seg, len(rows) * seg)))
            b.add(v, f, leaves, smooth=True)
    elif style == "bambu":
        for k in range(7):
            spot = base + Vector((float(rng.uniform(-0.6, 0.6)) * r, float(rng.uniform(-0.6, 0.6)) * r, 0))
            tall = h * float(rng.uniform(0.7, 0.98))
            m = 7
            lean = Vector((float(rng.uniform(-0.05, 0.05)), float(rng.uniform(-0.05, 0.05)), 1))
            for i in range(m):
                p, q = spot + lean * tall * i / m, spot + lean * tall * (i + 1) / m
                b.cyl(p, q, h * 0.012, ("folha", "#8FA84A"), seg=10, caps=i == m - 1)
                b.cyl(q - Vector((0, 0, h * 0.004)), q + Vector((0, 0, h * 0.004)), h * 0.0145, ("folha", "#74893A"), seg=10)
                if i > 1:
                    for _ in range(5):
                        d = _dir(rng, (0, 0, 1), float(rng.uniform(45, 85)))
                        leaf(b, q, d, h * 0.17, h * 0.028, leaves, "lanca", 0.8)
    elif style in ("lavanda", "orquidea", "rosa"):
        n = {"lavanda": 22, "orquidea": 3, "rosa": 6}[style]
        for k in range(n):
            d = ring(k * 2.4, n, float(rng.uniform(2, 24)))
            tall = h * float(rng.uniform(0.75, 0.97))
            pts, way = _path(rng, base + Vector((d.x, d.y, 0)) * r, d, tall, 8, 0.03, 0.15 if style != "orquidea" else -0.7)
            limb(b, pts, [h * 0.006] * 9, STEM, 5)
            if style == "lavanda":
                for i in range(9):
                    c = pts[6].lerp(pts[8], i / 8)
                    b.ball(c, h * 0.017 * (1.15 - i * 0.07), ("petala", "#7E5BB8"), 1.0, 6)
            elif style == "orquidea":
                for i in range(4, 9):
                    c = pts[i]
                    face = _dir(rng, (d.x, d.y, 0.2), 20)
                    for m in range(5):
                        q = face.orthogonal()
                        q.rotate(Matrix.Rotation(2 * math.pi * m / 5, 3, face))
                        leaf(b, c + face * 0.01, (q + face * 0.2), h * 0.075, h * 0.06, ("petala", "#F0D5EA"), "redonda", 0.0, up=face)
                    b.ball(c + face * 0.012, h * 0.012, ("petala", "#C23A86"), 1.0, 8)
            else:
                for turn_ in range(4):
                    m = 4 + turn_
                    for i in range(m):
                        g = 2 * math.pi * i / m + turn_
                        q = _dir(rng, way, 8 + 18 * turn_, g)
                        leaf(b, pts[-1] + way * h * 0.0, q, h * (0.09 + 0.008 * turn_), h * 0.085, ("petala", "#C2183A"), "redonda", -0.4, 0.5, up=-way)
                for i in (3, 5):
                    for s in (-1, 1):
                        leaf(b, pts[i], _dir(rng, (s, 0.4 * k, 0.4), 20), h * 0.13, h * 0.075, leaves, "oval", 0.5)
        if style != "rosa":
            for k in range(8):
                leaf(b, base, ring(k, 8, 52), h * 0.32, h * (0.02 if style == "lavanda" else 0.1), leaves, "fita", 0.8)
    elif style == "jiboia":  # pendente: desce pela borda do vaso
        for k in range(12):
            d = ring(k, 12, 80)
            p = base + Vector((d.x, d.y, 0)) * r * 0.95
            m, drop = 12, h * float(rng.uniform(0.55, 0.98))
            pts = [base] + [p + Vector((d.x, d.y, 0)) * r * 0.25 * min(1, i / 2) + Vector((0, 0, 0.02 - drop * (i / m) ** 1.2)) for i in range(m + 1)]
            limb(b, pts, [0.004] * len(pts), STEM, 5)
            for i in range(1, len(pts), 1):
                q = _dir(rng, (d.x, d.y, -0.2), 40)
                leaf(b, pts[i], q, h * 0.11, h * 0.085, leaves, "coracao", 0.9)
    elif style == "palmeirinha":
        for k in range(11):
            d = ring(k * 2.4, 11, 8 + 50 * (k / 11))
            frond(b, base + d * r * 0.1, d, h * float(rng.uniform(0.8, 1.02)), h * 0.42, leaves, 1.0, 16, 0.02)
    else:  # girassol, tulipa e afins ficam em flor
        for k in range(16):
            leaf(b, base, ring(k, 16, 15 + 50 * (k % 3) / 3), h * 0.9, h * 0.12, leaves, "fita", 0.9)


HANGING = {"jiboia"}
POTTED = ("costela_de_adao", "samambaia", "espada", "ficus_lira", "bananeira", "ave_do_paraiso", "palmeirinha", "cacto", "cacto_mandacaru", "suculenta", "aloe", "bambu", "lavanda", "orquidea", "rosa", "jiboia", "clorofito")


def _scale(b, a, height=True):
    """Ajusta a planta à largura e altura pedidas, com o pé no lugar."""
    pts = np.array([tuple(v) for v in b.verts])
    lo, hi = pts.min(0), pts.max(0)
    k = min(a.W / max(hi[0] - lo[0], 1e-6), a.D / max(hi[1] - lo[1], 1e-6))
    kz = a.H / max(hi[2] - lo[2], 1e-6) if height else k
    c = (lo + hi) / 2
    b.verts = [Vector(((v.x - c[0]) * k, (v.y - c[1]) * k, (v.z - lo[2]) * kz)) for v in b.verts]


def planta(b, a):
    r, pot_h = a.W * 0.24, a.H * 0.26
    if a.style in ("suculenta", "cacto"):
        r, pot_h = a.W * 0.4, a.H * 0.42
    if a.style in HANGING:
        z = a.H - pot_h
        with b.at(shift(0, 0, z)):
            pot(b, r, pot_h, a.main)
        _grow(b, a, a.style, r, z + pot_h * 0.9, a.H * 0.95)
        return
    pot(b, r, pot_h, a.main)
    _grow(b, a, a.style, r * 0.55, pot_h * 0.88, a.H - pot_h * 0.88)


def _ground(b):
    low = min(v.z for v in b.verts)
    b.verts = [Vector((v.x, v.y, v.z - low)) for v in b.verts]


def folha(b, a):
    _leaf_piece(b, a)
    _ground(b)


def galho(b, a):
    _branch(b, a)
    _ground(b)


def _leaf_piece(b, a):
    """Uma folha solta, deitada no chão com a ponta em +Y; peça para montar planta própria."""
    L, w = a.D, a.W
    if a.style in ("samambaia", "palmeira"):
        frond(b, (0, -L / 2, a.H * 0.4), (0, 1, 0.25), L, w, a.main, 0.45, 26 if a.style == "samambaia" else 22, 0.02 if a.style == "palmeira" else 0.16, a.side)
        return
    if a.style == "trevo":
        limb(b, [Vector((0, -L / 2, 0.002)), Vector((0, -L * 0.2, a.H * 0.5)), Vector((0, 0, a.H * 0.6))], [L * 0.012] * 3, a.side, 6)
        for k in range(a.n or 3):
            g = 2 * math.pi * k / (a.n or 3) + math.pi / 2
            leaf(b, (0, 0, a.H * 0.6), (math.cos(g), math.sin(g), 0.1), L * 0.42, L * 0.42, a.main, "redonda", 0.2)
        return
    shape = {"costela": "costela", "bananeira": "oval", "bordo": "bordo", "capim": "fita", "coracao": "coracao", "vitoria_regia": "redonda", "seca": "bordo"}.get(a.style, "oval")
    stalk = L * (0.3 if shape in ("bordo", "coracao", "costela") else 0.12)
    limb(b, [Vector((0, -L / 2, 0.003)), Vector((0, -L / 2 + stalk * 0.5, a.H * 0.35)), Vector((0, -L / 2 + stalk, a.H * 0.45))], [L * 0.008] * 3, a.side, 6)
    leaf(b, (0, -L / 2 + stalk, a.H * 0.45), (0, 1, 0.2 if shape != "bordo" else 0.02), (L - stalk) * (0.98 if shape != "bordo" else 1.0), w, a.main, shape, 0.45 if shape != "bordo" else 0.0)


def folhas_soltas(b, a):
    rng = _rng(a)
    n = min(1500, a.n or int(a.W * a.D * 40))
    tones = [a.main] if a.main[1] else [("folha", c) for c in {"outono": ("#C8641E", "#D99A2B", "#A83A1C", "#8A5A2A"), "verdes": ("#4E7F33", "#6E9A3C", "#3F6E2C"), "petalas": ("#F1C3D2", "#F7DDE6", "#E89AB6")}[a.style]]
    for i in range(n):
        at = (float(rng.uniform(-0.5, 0.5)) * a.W, float(rng.uniform(-0.5, 0.5)) * a.D, float(rng.uniform(0.002, max(0.004, a.H * 0.6))))
        g = float(rng.uniform(0, 2 * math.pi))
        size = float(rng.uniform(0.05, 0.1)) * (0.4 if a.style == "petalas" else 1)
        mat = tones[i % len(tones)]
        o = Foliage(rng)
        o.leaf(Vector(at), (math.cos(g), math.sin(g), float(rng.uniform(-0.05, 0.35))), size, 0.7, 0.3, 0.3, fine=not b.low and n < 400)
        o.done(b, mat, smooth=True)


def _branch(b, a):
    """Galho em X, da ponta grossa em -X para a fina em +X."""
    rng = _rng(a)
    L = a.W
    pts, d = _path(rng, (-L / 2, 0, a.H * 0.35), (1, 0, 0.1), L * 0.96, 10, 0.08, 0.05)
    limb(b, pts, [L * 0.022 * (1 - 0.075 * i) for i in range(11)], a.side, 10)
    for k in range(7):
        i = 2 + k
        s = 1 if k % 2 else -1
        way = _dir(rng, (0.7, s * 0.7, 0.25), 15)
        sub, e = _path(rng, pts[i], way, L * float(rng.uniform(0.18, 0.32)), 5, 0.12, 0.1)
        limb(b, sub, [L * 0.009 * (1 - 0.16 * j) for j in range(6)], a.side, 6)
        if a.style == "seco":
            for j in (2, 4):
                t, _ = _path(rng, sub[j], _dir(rng, way, 45), L * 0.09, 3, 0.1)
                limb(b, t, [L * 0.004, L * 0.003, L * 0.002, L * 0.001], a.side, 5)
            continue
        for j in range(1, 6):
            for m in range(2):
                q = _dir(rng, way, 55, m * math.pi + j)
                if a.style == "florido":
                    for p in range(5):
                        z = _dir(rng, q, 65, p * 2 * math.pi / 5)
                        leaf(b, sub[j], z, L * 0.025, L * 0.02, ("petala", "#F3BBD0"), "redonda", 0.0)
                    b.ball(sub[j], L * 0.005, ("petala", "#F2B81E"), 1.0, 6)
                else:
                    leaf(b, sub[j], q, L * 0.085, L * 0.045, a.main, "oval", 0.5)
        if a.style == "frutas":
            c = sub[3] - Vector((0, 0, L * 0.045))
            limb(b, [sub[3], c + Vector((0, 0, L * 0.02))], [L * 0.002] * 2, a.side, 5)
            b.ball(c, L * 0.028, ("plastico", "#C4271C"), 0.95, 18)


def trepadeira(b, a):
    """Trepadeira encostada na parede: o plano é y=0 e as folhas saem para -Y."""
    rng, w, h = _rng(a), a.W / 2, a.H
    stems = max(3, round(a.W / 0.35))
    fol = Foliage(rng)
    for k in range(stems):
        x = -w + a.W * (k + 0.5) / stems
        tall = h * float(rng.uniform(0.6, 1.0))
        m = max(6, round(tall / 0.16))
        pts, p = [], Vector((x, -0.015, 0 if a.style != "cascata" else h))
        for i in range(m + 1):
            pts.append(p.copy())
            p = p + Vector((float(rng.normal(0, 0.05)), 0, tall / m * (1 if a.style != "cascata" else -1)))
            p.x = max(-w + 0.04, min(w - 0.04, p.x))
        limb(b, pts, [0.009 * (1 - 0.7 * i / m) + 0.002 for i in range(m + 1)], a.side, 5)
        for q in pts[1:]:
            for _ in range(6 if b.low else 22):
                at = q + Vector((float(rng.normal(0, 0.1)), -float(rng.uniform(0.005, a.D * 0.6)), float(rng.normal(0, 0.06))))
                at.x, at.z = max(-w, min(w, at.x)), max(0.01, min(h, at.z))
                fol.leaf(at, (float(rng.normal(0, 0.7)), -0.5, -0.5), float(rng.uniform(0.06, 0.11)), 0.8, 0.2, 0.2, fine=False)
            if a.style == "florida" and rng.uniform() < 0.5:
                c = q + Vector((float(rng.normal(0, 0.08)), -a.D * 0.55, 0))
                for m2 in range(3):
                    g = 2 * math.pi * m2 / 3
                    leaf(b, c, (math.cos(g), -0.6, math.sin(g)), 0.06, 0.055, a.second or ("petala", "#C2257E"), "redonda", 0.0, up=(0, -1, 0))
    fol.done(b, a.main)


def horta(b, a):
    rng, W, H = _rng(a), min(a.W, a.D), a.H
    ring = lambda k, n, tilt: Vector((math.cos(2 * math.pi * k / n) * math.sin(math.radians(tilt)), math.sin(2 * math.pi * k / n) * math.sin(math.radians(tilt)), math.cos(math.radians(tilt))))
    s = a.style
    if s in ("alface", "repolho"):
        for j in range(4):
            n = 6 + j * 2
            for k in range(n):
                tilt = (10, 32, 54, 74)[j]
                leaf(b, (0, 0, H * 0.05), ring(k + j * 0.4, n, tilt), W * (0.42 + 0.06 * j), W * 0.36, a.main, "redonda", -0.5 if j < 2 else 0.4, 0.4)
        if s == "repolho":
            b.ball((0, 0, H * 0.45), W * 0.27, ("folha", "#A9C77B"), 0.95, 20)
    elif s in ("cenoura", "beterraba", "nabo"):
        c = {"cenoura": "#E8741C", "beterraba": "#7A1F3D", "nabo": "#EFE3EA"}[s]
        root = H * 0.45
        if s == "cenoura":
            b.lathe([(0, 0), (W * 0.04, H * 0.03), (W * 0.15, root * 0.6), (W * 0.18, root * 0.92), (W * 0.1, root), (0, root)], ("plastico", c), 18)
        else:
            b.ball((0, 0, root * 0.55), root * 0.46, ("plastico", c), 1.0, 20)
            b.cyl((0, 0, root * 0.16), (0, 0, 0), root * 0.08, ("plastico", c), r1=0.001, seg=8)
        for k in range(8):
            if s == "cenoura":
                frond(b, (0, 0, root * 0.95), ring(k, 8, 14 + 14 * (k % 2)), H * 0.55, W * 0.3, a.main, 0.8, 9)
            else:
                leaf(b, (0, 0, root * 0.95), ring(k, 8, 14 + 14 * (k % 2)), H * 0.55, W * 0.24, a.main, "oval", 0.7)
    elif s == "milho":
        pts, _ = _path(rng, (0, 0, 0), (0, 0, 1), H * 0.92, 9, 0.015, 0.1)
        limb(b, pts, [W * 0.03 * (1 - 0.06 * i) for i in range(10)], ("folha", "#7C9A45"), 8)
        for i in range(1, 9):
            leaf(b, pts[i], ring(i * 2.2, 4.4, 38), W * 0.95, W * 0.15, a.main, "fita", 1.7)
        for i, g in ((4, 0.6), (5, 3.6)):
            d = Vector((math.cos(g) * 0.4, math.sin(g) * 0.4, 1)).normalized()
            with b.at(Matrix.Translation(pts[i]) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4()):
                b.lathe([(0, 0), (W * 0.045, H * 0.02), (W * 0.055, H * 0.07), (W * 0.035, H * 0.13), (0, H * 0.15)], ("plastico", "#F0C53A"), 12)
                for k in range(3):
                    leaf(b, (0, 0, 0), ring(k, 3, 8), H * 0.13, W * 0.12, a.main, "lanca", 0.1)
        for k in range(8):
            t, _ = _path(rng, pts[-1], ring(k, 8, 22), H * 0.09, 3, 0.05)
            limb(b, t, [0.004, 0.004, 0.003, 0.002], ("folha", "#C9A94E"), 4)
    elif s in ("tomate", "pimentao", "morango", "berinjela"):
        colour, squash, size = {"tomate": ("#C8281C", 0.88, 0.1), "pimentao": ("#D8A21C", 1.15, 0.09), "morango": ("#C41C2E", 1.2, 0.055), "berinjela": ("#3A1F4A", 1.9, 0.07)}[s]
        n = 5
        for k in range(n):
            pts, _ = _path(rng, (0, 0, 0), ring(k, n, 14 if s != "morango" else 48), H * 0.95, 8, 0.06, 0.12)
            limb(b, pts, [W * 0.014 * (1 - 0.08 * i) for i in range(9)], STEM, 6)
            for i in range(2, 9):
                leaf(b, pts[i], ring(i * 2.4 + k, 5, 62), W * 0.28, W * 0.15, a.main, "oval", 0.8)
            c = pts[5] + ring(k, n, 80) * W * 0.12 - Vector((0, 0, W * size * squash))
            b.ball(c, W * size, ("plastico", colour), squash, 16)
            for m in range(5):
                leaf(b, c + Vector((0, 0, W * size * squash * 0.97)), ring(m, 5, 75), W * size * 0.9, W * size * 0.3, STEM, "lanca", 0.6)
    else:  # abóbora ou melancia
        r = W * 0.42
        m, seg = 10, 40 if not b.low else 16
        v, f, sq = [], [], (0.78 if s == "abobora" else 0.95)
        for j in range(m + 1):
            t = math.pi * j / m
            for i in range(seg):
                g = 2 * math.pi * i / seg
                rib = 1 - (0.1 * abs(math.cos(g * 5)) ** 6 if s == "abobora" else 0)
                q = max(1e-4, math.sin(t)) * r * rib
                v.append((q * math.cos(g), q * math.sin(g), r * sq * (1 - math.cos(t)) - (r * 0.12 * math.exp(-((math.pi - t) * 3) ** 2) if s == "abobora" else 0)))
        dark = {}
        for j in range(m):
            for i in range(seg):
                dark.setdefault(s == "melancia" and (i // 2) % 5 == 0, []).append((j * seg + i, j * seg + (i + 1) % seg, (j + 1) * seg + (i + 1) % seg, (j + 1) * seg + i))
        body = ("plastico", "#DE7A1C") if s == "abobora" else ("plastico", "#6FA04A")
        b.skin(v, {body: dark.get(False, []), **({("plastico", "#1F4A22"): dark[True]} if True in dark else {})})
        top = r * sq * 2 - (r * 0.12 if s == "abobora" else 0)
        b.tube([(0, 0, top - 0.01), (0, r * 0.05, top + r * 0.18), (r * 0.12, r * 0.08, top + r * 0.3)], r * 0.06, STEM, 8)
        for k in range(3):
            leaf(b, (0, 0, top + r * 0.05), ring(k, 3, 80), r * 0.9, r * 0.8, a.main, "coracao", 0.9)
    _scale(b, a)


def cogumelo(b, a):
    rng, n = _rng(a, 5), {"vermelho": 1, "marrom": 3, "brilhante": 5, "gigante": 1, "orelha": 6}[a.style]
    cap = {"vermelho": ("plastico", "#C4201C"), "marrom": ("plastico", "#9A6A42"), "brilhante": ("luz_azul", "#4FE0C8"), "gigante": ("plastico", "#7E4FA0"), "orelha": ("plastico", "#D9A566")}[a.style] if a.main[1] is None else a.main
    for k in range(n):
        s = 1.0 if k == 0 else float(rng.uniform(0.35, 0.7))
        g = 2.4 * k
        at = Vector((0, 0, 0)) if k == 0 else Vector((math.cos(g), math.sin(g), 0)) * a.W * 0.34
        h, r = a.H * s, a.W * 0.5 * s * (1 if n == 1 else 0.62)
        if a.style == "orelha":
            with b.at(shift(0, 0, a.H * k / n) @ turn(-90 + 25 * (k % 3 - 1))):
                rad = a.W * 0.5 * (0.6 + 0.4 * (k % 2))
                arc = [(rad * math.cos(math.pi * i / 14), rad * 0.8 * math.sin(math.pi * i / 14)) for i in range(15)]
                b.prism(arc, 0, a.H * 0.05, cap)
            continue
        with b.at(Matrix.Translation(at) @ turn(float(rng.uniform(-7, 7)) if k else 0, "X")):
            b.lathe([(0, 0), (r * 0.24, 0), (r * 0.17, h * 0.2), (r * 0.15, h * 0.6)], a.side, 18)
            b.lathe([(r * 0.14, h * 0.6), (r * 0.95, h * 0.58), (r, h * 0.6)], ("plastico", "#EDE3CE") if a.style != "brilhante" else cap, 30)
            b.lathe([(r, h * 0.6), (r * 0.96, h * 0.7), (r * 0.75, h * 0.86), (r * 0.4, h * 0.97), (0, h)], cap, 30)
            if a.style in ("vermelho", "gigante"):
                b.lathe([(r * 0.16, h * 0.5), (r * 0.32, h * 0.44), (r * 0.17, h * 0.53)], a.side, 18)
                for i in range(16):
                    t, q = float(rng.uniform(0.1, 1.35)), 2.4 * i
                    p = Vector((math.cos(q) * math.sin(t) * r * 0.97, math.sin(q) * math.sin(t) * r * 0.97, h * (0.6 + 0.395 * math.cos(t) ** 0.8)))
                    b.ball(p, r * float(rng.uniform(0.05, 0.1)), ("plastico", "#F6F1E4"), 0.7, 8)


def aquatica(b, a):
    rng, s = _rng(a), a.style
    if s == "vitoria_regia":
        r = a.W / 2
        seg = 40
        gap = 0.12
        pts = [(r * 0.96 * math.cos(gap + (2 * math.pi - 2 * gap) * k / seg), r * 0.96 * math.sin(gap + (2 * math.pi - 2 * gap) * k / seg)) for k in range(seg + 1)]
        b.prism([(r * 0.1, 0)] + pts, 0.0, 0.012, a.main)
        for p, q in zip(pts, pts[1:]):
            m = 1.04
            b.add([(p[0], p[1], 0.01), (q[0], q[1], 0.01), (q[0] * m, q[1] * m, a.H * 0.35), (p[0] * m, p[1] * m, a.H * 0.35)], [(0, 1, 2, 3)], ("folha", "#8A3B46"))
        for j in range(3):
            for k in range(9):
                g = 2 * math.pi * k / 9 + j
                t = math.radians(20 + 24 * j)
                leaf(b, (-r * 0.2, 0, 0.012), (math.cos(g) * math.sin(t), math.sin(g) * math.sin(t), math.cos(t)), a.H * 0.95, a.H * 0.3, ("petala", "#F4D3E1"), "lanca", -0.3)
    elif s == "junco":
        for k in range(a.n or 24):
            at = Vector((float(rng.normal(0, 0.2)) * a.W, float(rng.normal(0, 0.2)) * a.D, 0))
            d = _dir(rng, (0, 0, 1), float(rng.uniform(0, 9)))
            tall = a.H * float(rng.uniform(0.6, 1.0))
            if k % 3 == 0:
                top = at + d * tall
                b.cyl(at, top, 0.005, STEM, seg=6)
                b.cyl(top - d * a.H * 0.17, top - d * a.H * 0.05, 0.016, ("casca", "#5A3822"), seg=12)
            else:
                leaf(b, at, d, tall, 0.022, a.main, "fita", 0.5)
    elif s == "alga":
        for k in range(a.n or 9):
            at = Vector((float(rng.uniform(-0.35, 0.35)) * a.W, float(rng.uniform(-0.35, 0.35)) * a.D, 0))
            tall, m = a.H * float(rng.uniform(0.6, 1.0)), 16
            ph = float(rng.uniform(0, 6))
            v, f = [], []
            for i in range(m + 1):
                t = i / m
                c = at + Vector((math.sin(t * 7 + ph) * a.W * 0.06, math.cos(t * 5 + ph) * a.W * 0.04, tall * t))
                w = a.W * 0.05 * (1 - t**4) + 0.002
                q = Vector((math.cos(ph + t), math.sin(ph + t), 0)) * w
                v += [c - q, c + q]
            for i in range(m):
                f.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
            b.add(v, f, a.main, smooth=True, uvs=[[(0.1, 0.1), (0.2, 0.1), (0.2, 0.2), (0.1, 0.2)]] * m)
    elif s == "coral":
        colour = a.main if a.main[1] else ("plastico", "#E5633F")

        def grow(p, d, size, rad, level):
            pts, way = _path(rng, p, d, size, 4, 0.1, 0.25)
            limb(b, pts, [rad, rad * 0.95, rad * 0.9, rad * 0.86, rad * 0.8], colour, 8)
            b.ball(pts[-1], rad * 0.82, colour, 1.0, 8)
            if level:
                for _ in range(3):
                    grow(pts[-1], _dir(rng, way, float(rng.uniform(20, 48))), size * 0.72, rad * 0.75, level - 1)

        for k in range(4):
            grow(Vector((0, 0, 0)), _dir(rng, (0, 0, 1), 22 + 12 * (k % 2), k * 1.6), a.H * 0.4, a.H * 0.05, 1 if b.low else 3)
        _scale(b, a)
    else:  # anêmona
        colour = a.main if a.main[1] else ("plastico", "#C65A9A")
        b.lathe([(0, 0), (a.W * 0.3, 0), (a.W * 0.22, a.H * 0.2), (a.W * 0.28, a.H * 0.35), (0, a.H * 0.36)], colour, 24)
        for k in range(46):
            d = _dir(rng, (0, 0, 1), 8 + 62 * math.sqrt(k / 46), k * 2.4)
            p = Vector((d.x, d.y, 0)) * a.W * 0.24 + Vector((0, 0, a.H * 0.34))
            pts, _ = _path(rng, p, d, a.H * 0.5, 6, 0.12, 0.25)
            limb(b, pts, [a.W * 0.026 * (1 - 0.08 * i) for i in range(7)], colour, 6)
            b.ball(pts[-1], a.W * 0.022, ("plastico", "#F6D3E6"), 1.0, 6)


def vaso(b, a):
    if a.style == "pendente":
        r, h = a.W / 2, a.H * 0.35
        pot(b, r, h, a.main)
        for k in range(3):
            g = 2 * math.pi * k / 3
            b.cyl((r * 0.92 * math.cos(g), r * 0.92 * math.sin(g), h), (0, 0, a.H), 0.003, a.side, seg=5)
        return
    pot(b, a.W / 2, a.H, a.main, {"barro": "barro", "ceramica": "ceramica", "quadrado": "quadrado", "cilindro": "cilindro"}[a.style])


CLAY = ("reboco", "#B5633F")
BARK = ("casca", None)
CREAM = ("plastico", "#EFE6D2")
KINDS = {
    "planta": (planta, (0.8, 0.8, 1.1), POTTED, CLAY, LEAF, "planta em vaso; detail_color é a folha; count muda o formato"),
    "folha": (folha, (0.3, 0.45, 0.06), ("oval", "costela", "bananeira", "samambaia", "palmeira", "bordo", "coracao", "capim", "trevo", "seca"), LEAF, STEM, "folha solta com cabo, ponta em +Y, para montar planta própria"),
    "folhas_soltas": (folhas_soltas, (2.0, 2.0, 0.04), ("outono", "verdes", "petalas"), LEAF, STEM, "folhas caídas no chão; count = quantas"),
    "galho": (galho, (1.2, 0.8, 0.4), ("folhas", "seco", "florido", "frutas"), LEAF, BARK, "galho deitado em X; count muda o formato"),
    "trepadeira": (trepadeira, (2.0, 0.15, 2.4), ("hera", "florida", "cascata"), LEAF, BARK, "planta de parede, sai para -Y"),
    "horta": (horta, (0.5, 0.5, 0.4), ("alface", "repolho", "cenoura", "beterraba", "nabo", "milho", "tomate", "pimentao", "berinjela", "morango", "abobora", "melancia"), LEAF, STEM, "pé de verdura, legume ou fruta"),
    "cogumelo": (cogumelo, (0.14, 0.14, 0.16), ("vermelho", "marrom", "brilhante", "gigante", "orelha"), ("plastico", None), CREAM, "cogumelo; brilhante acende"),
    "aquatica": (aquatica, (0.6, 0.6, 0.8), ("alga", "coral", "anemona", "junco", "vitoria_regia"), LEAF, STEM, "planta de água, coral ou anêmona"),
    "vaso": (vaso, (0.36, 0.36, 0.34), ("barro", "ceramica", "quadrado", "cilindro", "pendente"), CLAY, ("metal_escuro", None), "vaso com terra"),
}
STYLES = {
    ("planta", "samambaia"): ((0.9, 0.9, 0.8), None, None), ("planta", "espada"): ((0.4, 0.4, 0.9), CREAM, ("folha", "#5A7A48")), ("planta", "cacto"): ((0.2, 0.2, 0.3), None, ("folha", "#4F7A45")),
    ("planta", "cacto_mandacaru"): ((0.8, 0.8, 1.6), None, ("folha", "#5B7F4C")), ("planta", "suculenta"): ((0.18, 0.18, 0.16), CREAM, ("folha", "#8DB39A")), ("planta", "aloe"): ((0.5, 0.5, 0.55), None, ("folha", "#6E9A6A")),
    ("planta", "bananeira"): ((1.6, 1.6, 2.2), None, None), ("planta", "ave_do_paraiso"): ((1.2, 1.2, 1.7), CREAM, None), ("planta", "ficus_lira"): ((0.9, 0.9, 1.6), CREAM, None), ("planta", "palmeirinha"): ((1.3, 1.3, 1.6), None, None),
    ("planta", "bambu"): ((0.8, 0.8, 2.0), ("concreto", None), None), ("planta", "lavanda"): ((0.45, 0.45, 0.55), None, ("folha", "#8FA38A")), ("planta", "orquidea"): ((0.45, 0.45, 0.65), CREAM, None), ("planta", "rosa"): ((0.5, 0.5, 0.7), None, None),
    ("planta", "jiboia"): ((0.5, 0.5, 1.1), CREAM, None), ("planta", "clorofito"): ((0.55, 0.55, 0.5), CREAM, ("folha", "#8DB35A")),
    ("folha", "costela"): ((0.45, 0.6, 0.08), None, None), ("folha", "bananeira"): ((0.5, 1.8, 0.2), None, None), ("folha", "samambaia"): ((0.22, 0.8, 0.12), None, None), ("folha", "palmeira"): ((0.9, 2.2, 0.3), None, None),
    ("folha", "bordo"): ((0.16, 0.18, 0.03), ("folha", "#B8421E"), None), ("folha", "coracao"): ((0.2, 0.28, 0.05), None, None), ("folha", "capim"): ((0.015, 0.5, 0.1), None, None), ("folha", "trevo"): ((0.08, 0.1, 0.03), None, None),
    ("folha", "seca"): ((0.16, 0.18, 0.04), ("folha", "#8A5A2A"), ("folha", "#6B4527")),
    ("horta", "repolho"): ((0.4, 0.4, 0.24), ("folha", "#7FA85E"), None), ("horta", "alface"): ((0.36, 0.36, 0.24), ("folha", "#8CBF4A"), None), ("horta", "cenoura"): ((0.22, 0.22, 0.5), None, None), ("horta", "beterraba"): ((0.3, 0.3, 0.5), None, None),
    ("horta", "nabo"): ((0.3, 0.3, 0.5), None, None), ("horta", "milho"): ((0.9, 0.9, 2.2), None, None), ("horta", "tomate"): ((0.7, 0.7, 1.3), None, None), ("horta", "pimentao"): ((0.55, 0.55, 0.7), None, None),
    ("horta", "berinjela"): ((0.6, 0.6, 0.8), None, None), ("horta", "morango"): ((0.4, 0.4, 0.22), None, None), ("horta", "abobora"): ((0.42, 0.42, 0.38), None, None), ("horta", "melancia"): ((0.4, 0.4, 0.42), None, None),
    ("cogumelo", "gigante"): ((2.0, 2.0, 2.6), None, None), ("cogumelo", "marrom"): ((0.2, 0.2, 0.14), None, None), ("cogumelo", "brilhante"): ((0.3, 0.3, 0.2), None, None), ("cogumelo", "orelha"): ((0.24, 0.24, 0.4), None, None),
    ("aquatica", "vitoria_regia"): ((1.4, 1.4, 0.22), None, None), ("aquatica", "junco"): ((0.8, 0.8, 1.6), None, None), ("aquatica", "coral"): ((0.6, 0.6, 0.55), ("plastico", None), None), ("aquatica", "anemona"): ((0.4, 0.4, 0.35), ("plastico", None), None),
    ("vaso", "ceramica"): (None, ("plastico", "#2F5D73"), None), ("vaso", "quadrado"): (None, ("concreto", None), None), ("vaso", "cilindro"): (None, CREAM, None), ("vaso", "pendente"): ((0.26, 0.26, 0.6), CREAM, None),
}
for _key, (_size, _main, _side) in list(STYLES.items()):
    STYLES[_key] = (_size, _main, _side)
SCALED = {"planta", "folha", "horta", "cogumelo", "aquatica", "vaso", "galho"}
