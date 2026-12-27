"""Natureza: árvore, arbusto, flor, grama, pedra, morro e água, com o mesmo contrato das outras peças.

Folha é malha de verdade (sai no GLB sem transparência) e `count` é a semente: mude o número e
nasce outra planta da mesma espécie.
"""

import math

import numpy as np
from mathutils import Matrix, Vector, noise

from .buildkit import turn

BARK, WOODY = ("casca", None), ("casca", "#8A7A66")
LEAF, PINE, STEM = ("folha", None), ("folha", "#2F5A33"), ("folha", "#5E8C3A")
ROCK, FLATGREEN, FLATWOOD = ("rocha", None), ("plastico", "#4F9A4A"), ("plastico", "#7A5236")


def _rng(a, salt=0):
    return np.random.default_rng((a.n or 1) * 7919 + salt)


def _dir(rng, axis, spread, spin=None):
    """Direção a `spread` graus do eixo."""
    axis = Vector(axis).normalized()
    side = axis.orthogonal().normalized()
    ang = rng.uniform(0, 2 * math.pi) if spin is None else spin
    side.rotate(Matrix.Rotation(ang, 3, axis))
    t = math.radians(spread)
    return (axis * math.cos(t) + side * math.sin(t)).normalized()


def _path(rng, start, way, length, steps, wander=0.12, lift=0.0):
    """Galho: anda na direção com pequenos desvios; lift > 0 busca a luz, < 0 pende."""
    pts, p, d = [Vector(start)], Vector(start), Vector(way).normalized()
    for _ in range(steps):
        d = (d + Vector(rng.normal(0, wander, 3)) + Vector((0, 0, lift / steps))).normalized()
        p = p + d * (length / steps)
        pts.append(p.copy())
    return pts, d


def limb(b, pts, radii, mat, seg=8, flare=0.0):
    """Tronco ou galho: anéis que seguem o caminho, com a casca correndo ao longo."""
    rings, faces, uvs = [], [], []
    tangent = (pts[1] - pts[0]).normalized()
    side = tangent.orthogonal().normalized()
    gone = 0.0
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        side = (side - t * side.dot(t)).normalized()
        up = t.cross(side)
        for k in range(seg):
            a = 2 * math.pi * k / seg
            r = radii[i]
            if flare and i < 3:  # raízes na base
                r *= 1 + flare * (1 - i / 3) ** 2 * (0.55 + 0.45 * math.cos(a * 4 + 1))
            rings.append(p + (side * math.cos(a) + up * math.sin(a)) * r)
    big = max(radii)
    for i in range(len(pts) - 1):
        step = (pts[i + 1] - pts[i]).length
        for k in range(seg):
            j = (k + 1) % seg
            faces.append((i * seg + k, i * seg + j, (i + 1) * seg + j, (i + 1) * seg + k))
            u0, u1 = 2 * math.pi * k / seg * big, 2 * math.pi * (k + 1) / seg * big
            uvs.append([(u0, gone), (u1, gone), (u1, gone + step), (u0, gone + step)])
        gone += step
    b.add(rings, faces, mat, smooth=True, uvs=uvs)
    if radii[-1] > 0.004:
        n = len(rings)
        b.add(rings[n - seg :], [tuple(range(seg))], mat)


class Foliage:
    """Junta folhas soltas e põe tudo na malha de uma vez."""

    def __init__(self, rng):
        self.rng, self.p, self.f, self.uv = rng, [], [], []

    def leaf(self, at, way, size, slim=0.5, fold=0.18, droop=0.15, fine=False):
        """Folha dobrada na nervura; fine arredonda o contorno, para planta vista de perto."""
        rng = self.rng
        way = Vector(way).normalized()
        side = way.cross(Vector(rng.normal(0, 1, 3)))
        if side.length < 1e-4:
            side = way.orthogonal()
        side.normalize()
        up = side.cross(way)
        o = len(self.p)
        w = size * slim * 0.5
        if fine:
            u, v = float(rng.uniform(0, 1)), float(rng.uniform(0, 1))
            cuts = ((0.0, 0.10), (0.18, 0.72), (0.42, 1.0), (0.70, 0.80), (0.90, 0.36), (1.0, 0.0))
            for t, k in cuts:
                c = at + way * size * t - up * size * droop * t * t
                self.p += [c + side * w * k + up * w * fold * 2 * k, c, c - side * w * k + up * w * fold * 2 * k]
            for i in range(len(cuts) - 1):
                a = o + i * 3
                self.f += [(a, a + 1, a + 4, a + 3), (a + 1, a + 2, a + 5, a + 4)]
                self.uv += [[(u, v + 0.01 * i)] * 4, [(u + 0.004, v + 0.01 * i)] * 4]
            return
        self.p += [
            at, at + way * size * 0.42 + side * w + up * w * fold * 2, at + way * size * 0.45 - up * w * 0.1, at + way * size * 0.42 - side * w + up * w * fold * 2,
            at + way * size - up * size * droop,
        ]
        self.f += [(o, o + 2, o + 1), (o, o + 3, o + 2), (o + 1, o + 2, o + 4), (o + 2, o + 3, o + 4)]
        u, v = float(rng.uniform(0, 1)), float(rng.uniform(0, 1))  # cada folha pega um tom da textura
        q = [(u, v), (u + 0.02, v + 0.02), (u, v + 0.02), (u - 0.02, v + 0.02), (u, v + 0.05)]
        self.uv += [[q[0], q[2], q[1]], [q[0], q[3], q[2]], [q[1], q[2], q[4]], [q[2], q[3], q[4]]]

    def tuft(self, centre, radius, count, size, slim=0.5, out=0.6, fine=False):
        """Tufo: folhas espalhadas num volume, apontando para fora e para a luz."""
        rng = self.rng
        for _ in range(count):
            d = Vector(rng.normal(0, 1, 3)).normalized()
            at = centre + d * radius * float(rng.uniform(0.25, 1.0)) ** 0.5
            way = d * out + Vector(rng.normal(0, 0.5, 3)) + Vector((0, 0, 0.25))
            self.leaf(at, way, size * float(rng.uniform(0.7, 1.25)), slim, fine=fine)

    def blade(self, at, way, length, width, bend, steps=4):
        """Lâmina de capim, folíolo ou agulha: fita que curva com o peso."""
        way = Vector(way).normalized()
        flat = way.cross(Vector((0, 0, 1)))
        side = flat.normalized() if flat.length > 1e-3 else Vector((1, 0, 0))
        o, p, d = len(self.p), Vector(at), way
        u, v = float(self.rng.uniform(0, 1)), float(self.rng.uniform(0, 1))
        for i in range(steps):
            t = i / steps
            w = width * 0.5 * (1 - t * t)
            self.p += [p - side * w, p + side * w]
            p = p + d * (length / steps)
            d = (d + Vector((0, 0, -bend / steps))).normalized()
        self.p.append(p.copy())
        for i in range(steps - 1):
            a = o + i * 2
            self.f.append((a, a + 1, a + 3, a + 2))
            self.uv.append([(u, v), (u + 0.01, v), (u + 0.01, v + 0.02), (u, v + 0.02)])
        a = o + (steps - 1) * 2
        self.f.append((a, a + 1, o + steps * 2))
        self.uv.append([(u, v), (u + 0.01, v), (u, v + 0.02)])

    def done(self, b, mat, smooth=False):
        if self.p:
            b.add(self.p, self.f, mat, smooth=smooth, uvs=self.uv)


def _fit(b, a, crown=True):
    """Leva a planta às medidas pedidas: altura exata e copa na largura."""
    pts = np.array([tuple(v) for v in b.verts])
    kz = a.H / max(pts[:, 2].max(), 1e-6)
    kx, ky = (a.W / max(2 * np.abs(pts[:, 0]).max(), 1e-6), a.D / max(2 * np.abs(pts[:, 1]).max(), 1e-6)) if crown else (kz, kz)
    b.verts = [Vector((v.x * kx, v.y * ky, v.z * kz)) for v in b.verts]


def arvore(b, a):
    style = a.style
    if b.low:
        style = {"pinheiro": "pinheiro_desenho", "cipreste": "pinheiro_desenho", "carvalho": "desenho", "betula": "desenho"}.get(style, style)
    fn = {"carvalho": _broad, "betula": _birch, "pinheiro": _pine, "palmeira": _palm, "seca": _broad, "cipreste": _cypress, "desenho": _toon, "pinheiro_desenho": _toon_pine}[style]
    fn(b, a)
    _fit(b, a)


def _broad(b, a):
    rng, leaves = _rng(a), Foliage(_rng(a, 1))
    bare = a.style == "seca"
    h = 8.0
    trunk, d = _path(rng, (0, 0, -0.05), (0, 0, 1), h * 0.34, 7, 0.05, 0.3)
    r0 = 0.30
    limb(b, trunk, [r0 * (1.25 - 0.45 * i / 7) for i in range(8)], a.main, 14, 0.45)
    tips = []

    def grow(start, way, length, radius, level):
        pts, end = _path(rng, start, way, length, 5 if level < 3 else 3, 0.13 + 0.04 * level, 0.35)
        n = len(pts) - 1
        limb(b, pts, [max(0.006, radius * (1 - 0.62 * i / n)) for i in range(n + 1)], a.main, max(4, 10 - level * 2))
        if level >= 3:
            tips.append(pts[-1])
            tips.append(pts[len(pts) // 2])
            return
        for i in range(3 + (level == 0)):
            at = pts[min(n, 2 + int(i * (n - 1) / 3))]
            way2 = _dir(rng, end if i else (pts[-1] - pts[0]), float(rng.uniform(24, 58)), i * 2.4 + float(rng.uniform(0, 0.8)))
            grow(at, way2, length * float(rng.uniform(0.55, 0.72)), radius * 0.56, level + 1)
        tips.append(pts[-1])

    n = 6
    for i in range(n):
        at = trunk[-1 - (i % 3 == 2)]
        way = _dir(rng, d, float(rng.uniform(40, 74)) if i else 12, i * 2 * math.pi / (n - 1) + float(rng.uniform(-0.3, 0.3)))
        grow(at, way, h * float(rng.uniform(0.26, 0.34)), r0 * 0.50, 1)
    if not bare:
        for t in tips:
            leaves.tuft(t, 0.50, 62, 0.19, 0.62)
        leaves.done(b, a.side)


def _birch(b, a):
    rng, leaves = _rng(a), Foliage(_rng(a, 1))
    trunk, _ = _path(rng, (0, 0, -0.05), (0.03, 0, 1), 8.6, 16, 0.035, 0.5)
    limb(b, trunk, [0.15 * (1 - 0.9 * i / 16) + 0.008 for i in range(17)], ("casca_clara", None) if a.main == BARK else a.main, 12, 0.2)
    for i in range(5, 16):
        for k in range(3):
            way = _dir(rng, (0, 0, 1), float(rng.uniform(35, 65)), i * 1.9 + k * 2.1)
            pts, _ = _path(rng, trunk[i], way, 1.9 * (1 - 0.62 * (i - 5) / 11) * float(rng.uniform(0.7, 1.1)), 6, 0.10, -0.5)
            limb(b, pts, [0.028 * (1 - 0.8 * j / 6) for j in range(7)], WOODY, 5)
            for p in pts[2:]:
                leaves.tuft(p, 0.32, 30, 0.12, 0.70, 0.3)
    leaves.done(b, a.side)


def _pine(b, a):
    rng, leaves = _rng(a), Foliage(_rng(a, 1))
    h = 10.0
    trunk, _ = _path(rng, (0, 0, -0.05), (0, 0, 1), h, 14, 0.012, 0.4)
    limb(b, trunk, [0.21 * (1 - 0.95 * i / 14) + 0.006 for i in range(15)], a.main, 12, 0.3)
    z = 1.1
    while z < h - 0.25:
        reach = (h - z) * 0.25 + 0.18
        turnoff = float(rng.uniform(0, 6))
        for k in range(int(7 + 2 * (z < h * 0.6))):
            ang = turnoff + 2 * math.pi * k / 9 + float(rng.uniform(-0.2, 0.2))
            long = reach * float(rng.uniform(0.75, 1.1))
            way = Vector((math.cos(ang), math.sin(ang), 0.18 - 0.35 * (1 - z / h)))
            at = Vector((0, 0, z + float(rng.uniform(-0.08, 0.08))))
            pts, _ = _path(rng, at, way, long, 6, 0.04, 0.12)
            limb(b, pts, [0.030 * (long / 2.5) * (1 - 0.85 * j / 6) + 0.003 for j in range(7)], a.main, 5)
            for j in range(1, 7):
                p, back = pts[j], (pts[j] - pts[j - 1]).normalized()
                flat = back.cross(Vector((0, 0, 1))).normalized()
                span = long * 0.42 * (1.05 - 0.62 * j / 6)
                for s in (-1, 1):  # ramo lateral com agulhas dos dois lados
                    for m in range(3):
                        o = p - back * (long / 6) * m / 3
                        way2 = (back * 0.75 + flat * s + Vector((0, 0, float(rng.uniform(-0.18, 0.05))))).normalized()
                        for q in range(3):
                            base = o + way2 * span * q / 3
                            for e in (-1, 1):
                                n = (way2 * 0.9 + way2.cross(Vector((0, 0, 1))) * e * 0.8 + Vector(rng.normal(0, 0.18, 3))).normalized()
                                leaves.blade(base, n, 0.26, 0.085, 0.15, 1)
        z += 0.30 + 0.07 * (1 - z / h)
    leaves.done(b, PINE if a.side == LEAF else a.side)


def _cypress(b, a):
    rng, leaves = _rng(a), Foliage(_rng(a, 1))
    limb(b, [Vector((0, 0, z)) for z in (-0.05, 0.4, 0.9, 6.5)], [0.17, 0.13, 0.11, 0.01], a.main, 10, 0.3)
    for _ in range(620):
        z = float(rng.uniform(0.45, 7.8))
        t = (z - 0.45) / 7.35
        r = 0.72 * math.sin(math.pi * min(1, t * 0.86 + 0.14)) ** 0.7 * (1 - t * 0.35)
        ang = float(rng.uniform(0, 2 * math.pi))
        leaves.tuft(Vector((math.cos(ang) * r * 0.8, math.sin(ang) * r * 0.8, z)), 0.17, 16, 0.15, 0.22, 0.2)
    leaves.done(b, PINE if a.side == LEAF else a.side)


def _palm(b, a):
    rng, leaves = _rng(a), Foliage(_rng(a, 1))
    trunk, _ = _path(rng, (0, 0, -0.05), (0.16, 0.05, 1), 6.2, 22, 0.012, 0.5)
    limb(b, trunk, [0.17 * (1 - 0.35 * i / 22) + (0.014 if i % 2 else 0) + (0.07 if i == 0 else 0) for i in range(23)], a.main, 14)
    top = trunk[-1]
    n = 17
    for k in range(n):
        ang = k * 2.399 + float(rng.uniform(-0.15, 0.15))
        rise = 0.95 - 1.35 * (k / n)
        d = Vector((math.cos(ang), math.sin(ang), rise)).normalized()
        p, pts = top.copy(), [top.copy()]
        steps, long = 16, 2.6 * float(rng.uniform(0.85, 1.08))
        for i in range(steps):
            d = (d + Vector((0, 0, -0.105 - 0.05 * (i / steps)))).normalized()
            p = p + d * (long / steps)
            pts.append(p.copy())
        limb(b, pts, [0.022 * (1 - 0.85 * i / steps) + 0.003 for i in range(steps + 1)], STEM, 5)
        for i in range(2, steps + 1):
            fwd = (pts[i] - pts[i - 1]).normalized()
            side = fwd.cross(Vector((0, 0, 1))).normalized()
            size = 0.62 * math.sin(math.pi * min(1, (i + 1.5) / (steps + 2.2))) + 0.10
            for m in range(3):
                o = pts[i - 1].lerp(pts[i], m / 3)
                for s in (-1, 1):
                    leaves.blade(o, side * s + fwd * 0.55 + Vector((0, 0, 0.18)), size * float(rng.uniform(0.9, 1.08)), 0.042, 0.75, 4)
    for k in range(5):  # cocos
        ang = k * 1.3
        b.ball(top + Vector((math.cos(ang) * 0.17, math.sin(ang) * 0.17, -0.16)), 0.10, ("madeira_escura", None), 1.15, 14)
    leaves.done(b, STEM if a.side == LEAF else a.side)


def _toon(b, a):
    """Desenho: copa de bolotas facetadas, tronco liso."""
    rng = _rng(a)
    limb(b, [Vector((0, 0, z)) for z in (0, 0.5, 1.7)], [0.22, 0.15, 0.12], FLATWOOD if a.main == BARK else a.main, 7)
    mat = FLATGREEN if a.side == LEAF else a.side
    _blob(b, rng, Vector((0, 0, 2.6)), 1.15, mat, 2)
    for k in range(4):
        ang = k * 1.6 + float(rng.uniform(0, 0.5))
        _blob(b, rng, Vector((math.cos(ang) * 0.75, math.sin(ang) * 0.75, 2.2 + 0.45 * (k % 2))), 0.72, mat, 1)


def _toon_pine(b, a):
    mat = ("plastico", "#2F7A4C") if a.side == LEAF else a.side
    limb(b, [Vector((0, 0, 0)), Vector((0, 0, 0.8))], [0.15, 0.13], FLATWOOD if a.main == BARK else a.main, 7)
    for k in range(4):
        z, r = 0.6 + k * 0.62, 1.05 - k * 0.22
        with b.at(turn(k * 23)):
            b.lathe([(0.02, z + 0.06), (r, z), (r * 0.16, z + 0.98), (0, z + 1.02)], mat, 9, smooth=False)


def _sphere(level):
    """Icosfera unitária: (pontos, faces)."""
    t = (1 + math.sqrt(5)) / 2
    p = [Vector(v).normalized() for v in ((-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1))]
    f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    for _ in range(level):
        mid, out = {}, []

        def half(i, j):
            k = (min(i, j), max(i, j))
            if k not in mid:
                mid[k] = len(p)
                p.append(((p[i] + p[j]) / 2).normalized())
            return mid[k]

        for x, y, z in f:
            q, r, s = half(x, y), half(y, z), half(z, x)
            out += [(x, q, s), (y, r, q), (z, s, r), (q, r, s)]
        f = out
    return p, f


def _blob(b, rng, centre, r, mat, level):
    p, f = _sphere(level)
    pts = [centre + v * r * (1 + float(rng.uniform(-0.09, 0.09))) for v in p]
    b.add(pts, f, mat)


def arbusto(b, a):
    rng, leaves = _rng(a), Foliage(_rng(a, 1))
    if b.low:
        if a.style == "cerca_viva":
            b.box(-a.W / 2, a.W / 2, -a.D / 2, a.D / 2, 0, a.H, a.main)
            return
        for k in range(4):
            _blob(b, rng, Vector((math.cos(k * 1.7) * 0.32 * (k > 0), math.sin(k * 1.7) * 0.32 * (k > 0), 0.5 - 0.06 * k)), 0.52 - 0.05 * k, a.main, 1)
        if a.style == "florido":
            for _ in range(9):
                d = Vector(rng.normal(0, 1, 3)).normalized()
                _blob(b, rng, Vector((d.x * 0.6, d.y * 0.6, 0.55 + abs(d.z) * 0.42)), 0.07, a.side if a.side[0] != "folha" else ("petala", "#E05A8A"), 0)
        _fit(b, a)
        return
    if a.style == "topiaria":  # aparado em bola
        limb(b, [Vector((0, 0, -0.02)), Vector((0, 0, 0.5))], [0.05, 0.04], BARK, 8)
        for _ in range(420):
            d = Vector(rng.normal(0, 1, 3)).normalized()
            leaves.tuft(Vector((0, 0, 0.55)) + d * 0.46, 0.05, 10, 0.06, 0.62, 0.9)
    elif a.style == "cerca_viva":
        for _ in range(int(500 * max(1, a.W * a.H))):
            face = int(rng.integers(5))
            q = rng.uniform(-0.5, 0.5, 3)
            q[(0, 0, 1, 1, 2)[face]] = (0.5, -0.5, 0.5, -0.5, 0.5)[face]
            leaves.tuft(Vector((q[0] * a.W, q[1] * a.D, (q[2] + 0.5) * a.H)), 0.05, 6, 0.06, 0.6, 0.8)
        b.box(-a.W * 0.47, a.W * 0.47, -a.D * 0.44, a.D * 0.44, 0, a.H * 0.95, ("folha", "#28401F"))
        leaves.done(b, a.main)
        return
    else:
        for k in range(15):
            way = _dir(rng, (0, 0, 1), float(rng.uniform(8, 62)), k * 2.4)
            pts, _ = _path(rng, (0, 0, -0.02), way, float(rng.uniform(0.7, 1.05)), 6, 0.12, 0.25)
            limb(b, pts, [0.016 * (1 - 0.7 * j / 6) for j in range(7)], WOODY, 5)
            for p in pts[2:]:
                leaves.tuft(p, 0.17, 26, 0.085, 0.58, fine=True)
    leaves.done(b, a.main, smooth=a.style != "topiaria")
    if a.style == "florido":
        bloom = a.side if a.side[0] != "folha" else ("petala", "#E05A8A")
        flowers = Foliage(rng)
        for _ in range(70):
            d = Vector(rng.normal(0, 1, 3)).normalized()
            d.z = abs(d.z)
            o = Vector((d.x * 0.62, d.y * 0.62, 0.35 + d.z * 0.68))
            for m in range(6):
                flowers.leaf(o, _dir(rng, d, 62, m * math.pi / 3), 0.06, 0.85, 0.1, -0.1, True)
        flowers.done(b, bloom)
    _fit(b, a)


def flor(b, a):
    """count é quantas flores; a semente sai da contagem."""
    rng, leaves = _rng(a), Foliage(_rng(a, 1))
    n = a.n or 5
    petals = Foliage(rng)
    for k in range(n):
        spot = Vector((0, 0, 0)) if n == 1 else Vector((float(rng.uniform(-0.5, 0.5)), float(rng.uniform(-0.5, 0.5)), 0))
        h = float(rng.uniform(0.8, 1.0))
        pts, d = _path(rng, spot, (0, 0, 1), h, 7, 0.05, 0.2)
        limb(b, pts, [0.016 - 0.0008 * i for i in range(8)], ("plastico", "#5E8C3A"), 6)
        head = pts[-1]
        for m in range(3):
            leaves.leaf(pts[1 + m], _dir(rng, (0, 0, 1), 55, m * 2.3 + k), 0.30, 0.32, 0.25, 0.25, True)
        if a.style == "tulipa":
            for m in range(6):
                way = _dir(rng, d, 20 if m % 2 else 13, m * math.pi / 3)
                petals.leaf(head - d * 0.02, way, 0.23, 0.72, 0.35, -0.10, True)
        elif a.style == "girassol":
            tilt = _dir(rng, d, 42)
            with b.at(Matrix.Translation(head) @ tilt.to_track_quat("Z", "Y").to_matrix().to_4x4()):
                b.lathe([(0, -0.03), (0.10, -0.02), (0.125, 0.0), (0.11, 0.022), (0, 0.030)], ("terra", "#4A2E17"), 24)
            for m in range(26):
                way = _dir(rng, tilt, 84 + 8 * (m % 2), m * 2 * math.pi / 26)
                petals.leaf(head + way * 0.10, way, 0.17, 0.36, 0.1, 0.06, True)
        else:  # margarida
            with b.at(Matrix.Translation(head) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4()):
                b.lathe([(0, -0.02), (0.04, -0.012), (0.046, 0.006), (0.03, 0.022), (0, 0.026)], ("petala", "#F2B81E"), 18)
            for m in range(15):
                way = _dir(rng, d, 78, m * 2 * math.pi / 15)
                petals.leaf(head + way * 0.035, way, 0.125, 0.34, 0.12, 0.05, True)
    leaves.done(b, STEM, smooth=True)
    colour = {"margarida": "#F7F5EE", "tulipa": "#D8354A", "girassol": "#F4B41A"}[a.style]
    petals.done(b, a.main if a.main[1] else ("petala", colour), smooth=True)
    _fit(b, a, n > 1)


def grama_alta(b, a):
    """Canteiro de capim: count é a densidade em hastes por metro quadrado."""
    rng, leaves = np.random.default_rng(11), Foliage(np.random.default_rng(12))
    total = int(min(40000, max(20, (a.n or 90) * (1.2 if b.low else 15) * a.W * a.D)))
    for _ in range(total):
        at = Vector((float(rng.uniform(-0.5, 0.5)) * a.W, float(rng.uniform(-0.5, 0.5)) * a.D, 0))
        clump = 0.65 + 0.45 * noise.noise(at * 1.7)
        way = Vector((*rng.normal(0, 0.22, 2), 1))
        size = a.H * float(rng.uniform(0.55, 1.05)) * clump
        leaves.blade(at, way, size, max(0.004, size * (0.22 if b.low else 0.045)), float(rng.uniform(0.3, 1.5)), 1 if b.low else 4)
    leaves.done(b, a.main)
    if a.style == "trigo":
        for _ in range(total // 6):
            at = Vector((float(rng.uniform(-0.5, 0.5)) * a.W, float(rng.uniform(-0.5, 0.5)) * a.D, 0))
            top = at + Vector((*rng.normal(0, 0.05, 2), a.H))
            b.cyl(at, top, 0.0022, ("folha", "#C9A94E"), seg=4, caps=False)
            b.cyl(top - Vector((0, 0, 0.09)), top + Vector((0, 0, 0.01)), 0.006, ("folha", "#D8B75A"), r1=0.003, seg=6)


def pedra(b, a):
    """Bloco de rocha: planos de fratura mais relevo fino. count muda o formato."""
    rng = _rng(a)
    level = 1 if b.low else {"rocha": 5, "seixo": 4, "desenho": 2}[a.style]
    p, f = _sphere(level)
    off = Vector(rng.uniform(-50, 50, 3))
    cuts = [(Vector(rng.normal(0, 1, 3)).normalized(), float(rng.uniform(0.62, 0.92))) for _ in range(0 if a.style == "seixo" else 13)]
    out = []
    for v in p:
        q = v * (1 + (0.22 if a.style != "seixo" else 0.10) * noise.noise(v * 1.1 + off))
        for n, d in cuts:
            over = q.dot(n) - d
            if over > 0:
                q = q - n * over * 0.94
        if a.style == "rocha":
            q = q * (1 + 0.035 * noise.fractal(v * 3.2 + off, 1.0, 2.0, 4) + 0.012 * noise.noise(v * 17 + off))
        out.append(q)
    low, high = min(q.z for q in out), max(q.z for q in out)
    sx, sy = max(abs(q.x) for q in out), max(abs(q.y) for q in out)
    out = [Vector((q.x / sx * a.W / 2, q.y / sy * a.D / 2, (q.z - low) / (high - low) * a.H * 1.12 - a.H * 0.12)) for q in out]
    tile = 1.0
    uv = []
    for t in f:  # projeção pela direção mais de frente
        c = [out[i] for i in t]
        n = p[t[0]] + p[t[1]] + p[t[2]]
        axis = max(range(3), key=lambda k: abs(n[k]))
        i, j = [k for k in range(3) if k != axis]
        uv.append([(q[i] / tile, q[j] / tile) for q in c])
    b.add(out, f, a.main if a.style != "desenho" or a.main != ROCK else ("plastico", "#8C9196"), smooth=a.style != "desenho", uvs=uv)


def morro(b, a):
    """Terreno com relevo: W × D no chão, H no ponto mais alto. count é a semente."""
    rng = _rng(a)
    off = Vector((*rng.uniform(-80, 80, 2), 0))
    n = 30 if b.low or a.style == "desenho" else 200
    big = max(a.W, a.D)
    grid = np.zeros((n + 1, n + 1))
    for j in range(n + 1):
        for i in range(n + 1):
            u, v = i / n - 0.5, j / n - 0.5
            p = Vector((u * 3.2 * a.W / big, v * 3.2 * a.D / big, 0)) + off
            edge = max(0.0, 1 - (max(abs(u), abs(v)) * 2) ** 3.0)
            if a.style in ("montanha", "desenho", "vulcao"):
                peak = max(0.0, 1 - math.hypot(u, v) * 2.05)
                ridge = 1 - abs(noise.noise(p * 1.25)) * 1.9
                h = peak**1.15 * (0.62 + 0.55 * ridge) + 0.12 * peak * noise.fractal(p * 3.1, 0.9, 2.1, 5)
                if a.style == "vulcao":
                    h = min(h, 0.74 - max(0, 0.13 - math.hypot(u, v)) * 2.6)
                h *= edge**0.4
            elif a.style == "dunas":
                h = (0.5 + 0.5 * math.sin((u * 13 + noise.noise(p * 1.1) * 3.2) + v * 3)) ** 1.6 * 0.6 * edge + 0.10 * noise.noise(p * 2) * edge
            else:  # colinas
                h = (0.5 + 0.5 * noise.fractal(p * 0.9, 1.0, 2.0, 4)) ** 1.4 * edge
            grid[j, i] = h
    grid -= grid.min()
    grid *= a.H / max(grid.max(), 1e-6)
    pts = [((i / n - 0.5) * a.W, (j / n - 0.5) * a.D, grid[j, i]) for j in range(n + 1) for i in range(n + 1)]
    dz = np.hypot(np.gradient(grid, a.D / n, axis=0), np.gradient(grid, a.W / n, axis=1))
    flat = {"montanha": ("grama", "#5B7344"), "colinas": ("grama", None), "dunas": ("areia", None), "vulcao": ("terra", "#4B4038"), "desenho": ("plastico", "#6FA85A")}[a.style]
    steep = {"dunas": flat, "desenho": ("plastico", "#8C8378")}.get(a.style, ("rocha", None) if a.style != "vulcao" else ("rocha", "#4A4543"))
    snow = ("neve", None) if a.style == "montanha" else ("plastico", "#F2F5F7") if a.style == "desenho" else None
    if a.main != ("grama", None):
        flat = a.main
    if b.low or a.style == "desenho":
        groups = {}
        for j in range(n):
            for i in range(n):
                q = j * (n + 1) + i
                mat = steep if dz[j, i] > 0.75 else flat
                if snow and grid[j, i] / a.H > 0.62 and dz[j, i] < 1.9:
                    mat = snow
                groups.setdefault(mat, []).append((q, q + 1, q + n + 2, q + n + 1))
        for mat, faces in groups.items():
            b.add(pts, [t for f in faces for t in ((f[0], f[1], f[2]), (f[0], f[2], f[3]))], mat)
        return
    # A linha da neve e da rocha corta as faces onde ela passa, em vez de seguir a grade.
    wob = np.array([[noise.fractal(Vector((i * 0.16, j * 0.16, 3)), 1.0, 2.0, 4) for i in range(n + 1)] for j in range(n + 1)])
    fields = [(steep, (dz - 0.72 - 0.30 * wob).ravel())]
    if snow:
        fields.append((snow, np.minimum(grid / a.H - 0.62 - 0.11 * wob, (1.7 - dz) * 0.4).ravel()))
    if a.style == "vulcao":
        far = np.array([[math.hypot(i / n - 0.5, j / n - 0.5) for i in range(n + 1)] for j in range(n + 1)])
        fields.append((("lava", None), (0.055 + 0.012 * wob - far).ravel()))
    faces = {flat: [(q, q + 1, q + n + 2, q + n + 1) for j in range(n) for q in range(j * (n + 1), j * (n + 1) + n)]}
    data = np.concatenate([np.array(pts), np.stack([f for _, f in fields], 1)], 1)
    for k, (mat, _) in enumerate(fields):
        got = []
        for owner in list(faces):
            data, inside, outside = _divide(data, faces[owner], 3 + k)
            faces[owner] = outside
            got += inside
        faces[mat] = faces.get(mat, []) + got
    b.skin([tuple(p) for p in data[:, :3]], {mat: fs for mat, fs in faces.items() if fs})


def _divide(data, faces, column):
    """Corta as faces onde a coluna passa por zero: (dados com vértices novos, dentro, fora)."""
    val = data[:, column]
    extra, edges, inside, outside = [], {}, [], []
    for f in faces:
        s = [val[i] for i in f]
        if min(s) >= 0:
            inside.append(f)
            continue
        if max(s) <= 0:
            outside.append(f)
            continue
        plus, minus = [], []
        for i, j in zip(f, f[1:] + f[:1]):
            a, c = val[i], val[j]
            (plus if a >= 0 else minus).append(i)
            if a * c < 0:
                key = (min(i, j), max(i, j))
                if key not in edges:
                    t = val[key[0]] / (val[key[0]] - val[key[1]])
                    edges[key] = len(data) + len(extra)
                    extra.append(data[key[0]] * (1 - t) + data[key[1]] * t)
                plus.append(edges[key])
                minus.append(edges[key])
        for part, where in ((plus, inside), (minus, outside)):
            if len(part) > 2:
                where.append(tuple(part))
    return (np.vstack([data, extra]) if extra else data), inside, outside


def agua(b, a):
    """Lago, rio ou mar: superfície com ondas, W × D; H é a altura da onda."""
    n = 16 if b.low else 90
    w = a.H * 0.5
    pts = []
    for j in range(n + 1):
        for i in range(n + 1):
            x, y = (i / n - 0.5) * a.W, (j / n - 0.5) * a.D
            p = Vector((x * 0.55, y * 0.55, 0))
            pts.append((x, y, w * (noise.noise(p) + 0.45 * noise.noise(p * 2.6) + 0.2 * noise.noise(p * 6)) if w else 0))
    faces = [(j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1, (j + 1) * (n + 1) + i) for j in range(n) for i in range(n)]
    if a.style == "lago":  # margem irregular
        keep = lambda f: (lambda c: math.hypot(c[0] / a.W, c[1] / a.D) * 2 < 0.93 + 0.13 * noise.noise(Vector((c[0] / a.W * 4, c[1] / a.D * 4, 9))))([sum(pts[k][m] for k in f) / 4 for m in range(2)])
        faces = [f for f in faces if keep(f)]
    b.skin(pts, {a.main: faces})


def tronco(b, a):
    """Tora cortada, deitada em X, ou toco em pé."""
    rng = _rng(a)
    r = a.H / 2
    if a.style == "toco":
        limb(b, [Vector((0, 0, z * a.H)) for z in (-0.05, 0.12, 0.3, 0.6, 1)], [a.W / 2 * k for k in (0.98, 0.84, 0.78, 0.76, 0.75)], a.main, 22, 0.35)
        b.cyl((0, 0, a.H - 0.001), (0, 0, a.H + 0.004), a.W / 2 * 0.70, ("madeira", None), seg=32)
        return
    pts = [Vector((-a.W / 2 + a.W * i / 8, 0, r)) + Vector((0, *rng.normal(0, r * 0.03, 2))) for i in range(9)]
    limb(b, pts, [r * float(rng.uniform(0.93, 1.0)) for _ in pts], a.main, 20)
    for x, s in ((-a.W / 2, -1), (a.W / 2, 1)):
        b.cyl((x, 0, r), (x + s * 0.006, 0, r), r * 0.93, ("madeira", None), seg=32)


KINDS = {
    "arvore": (arvore, (6.0, 6.0, 7.5), ("carvalho", "pinheiro", "palmeira", "betula", "cipreste", "seca", "desenho", "pinheiro_desenho"), BARK, LEAF, "árvore com galhos e folhas; detail_color é a folha; count muda o formato"),
    "arbusto": (arbusto, (1.4, 1.4, 1.1), ("natural", "florido", "topiaria", "cerca_viva"), LEAF, ("petala", "#E05A8A"), "arbusto, moita ou cerca viva"),
    "flor": (flor, (0.4, 0.4, 0.45), ("margarida", "tulipa", "girassol"), ("petala", None), STEM, "flores; count = quantas"),
    "capim": (grama_alta, (2.0, 2.0, 0.22), ("gramado", "trigo"), ("folha", "#6E9A3C"), STEM, "canteiro de grama com fios; count = densidade"),
    "pedra": (pedra, (1.2, 1.0, 0.8), ("rocha", "seixo", "desenho"), ROCK, ROCK, "pedra; count muda o formato"),
    "terreno": (morro, (60.0, 60.0, 12.0), ("colinas", "montanha", "dunas", "vulcao", "desenho"), ("grama", None), ROCK, "relevo: colina, montanha com neve, dunas; count muda o formato"),
    "agua": (agua, (20.0, 20.0, 0.08), ("mar", "lago"), ("agua", None), ("agua", None), "superfície de água; H é a altura da onda"),
    "tronco": (tronco, (2.4, 0.4, 0.4), ("tora", "toco"), BARK, BARK, "tora deitada em X ou toco em pé"),
}
STYLES = {
    ("arvore", "pinheiro"): ((4.6, 4.6, 10.0), None, None), ("arvore", "palmeira"): ((5.0, 5.0, 7.5), None, None), ("arvore", "betula"): ((3.6, 3.6, 8.5), None, None),
    ("arvore", "cipreste"): ((1.5, 1.5, 7.5), None, None), ("arvore", "desenho"): ((2.8, 2.8, 3.8), None, None), ("arvore", "pinheiro_desenho"): ((2.2, 2.2, 3.6), None, None),
    ("arbusto", "topiaria"): ((1.0, 1.0, 1.05), None, None), ("arbusto", "cerca_viva"): ((2.0, 0.5, 1.2), None, None), ("flor", "girassol"): ((0.8, 0.8, 1.6), None, None),
    ("capim", "trigo"): ((2.0, 2.0, 0.85), ("folha", "#C2A24A"), None), ("pedra", "seixo"): ((0.35, 0.28, 0.14), None, None), ("terreno", "montanha"): ((120.0, 120.0, 45.0), None, None),
    ("terreno", "dunas"): ((80.0, 80.0, 6.0), None, None), ("terreno", "vulcao"): ((120.0, 120.0, 40.0), None, None), ("agua", "lago"): ((14.0, 10.0, 0.03), None, None), ("tronco", "toco"): ((0.6, 0.6, 0.45), None, None),
}
SCALED = {"arvore", "arbusto", "flor", "pedra"}
