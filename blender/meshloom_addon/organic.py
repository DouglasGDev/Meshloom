"""Carne para as peças vivas: volumes macios somados numa pele só (campo de distância → malha).

Desenha-se com bolas, membros e cortes em metros; `Flesh.mesh` devolve quads lisos, sem emenda.
"""

import math

import numpy as np
from mathutils import Vector

from .modules_nature import limb

AXES = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1]])


class Flesh:
    def __init__(self, sym=True, blend=0.06):
        self.ops, self.sym, self.blend, self.bumps = [], sym, blend, []
        self.wall, self.holes = 0.0, []

    def ball(self, c, r, k=None, turn=None):
        """r é um raio ou (x, y, z); turn = (eixo, graus) inclina a elipse."""
        r = (r, r, r) if isinstance(r, (int, float)) else r
        self.ops.append(("ball", np.array(c, float), np.array(r, float), self.blend if k is None else k, _matrix(turn), 1))
        return self

    def limb(self, points, k=None):
        """[(x, y, z, raio), ...]: membro que passa pelos pontos."""
        pts = np.array(points, float)
        for a, b in zip(pts, pts[1:]):
            self.ops.append(("limb", a, b, self.blend if k is None else k, None, 1))
        return self

    def box(self, c, half, round_=0.03, k=None, turn=None):
        self.ops.append(("box", np.array(c, float), np.array((*half, round_), float), self.blend if k is None else k, _matrix(turn), 1))
        return self

    def cut(self, c, r, k=0.03, turn=None):
        r = (r, r, r) if isinstance(r, (int, float)) else r
        self.ops.append(("ball", np.array(c, float), np.array(r, float), k, _matrix(turn), -1))
        return self

    def hollow(self, wall):
        """Só a casca, com esta espessura: roupa, capuz, bota."""
        self.wall = wall
        return self

    def open(self, c, half, turn=None):
        """Abre a casca com uma caixa: gola, barra, manga."""
        self.holes.append((np.array(c, float), np.array(half, float), _matrix(turn)))
        return self

    def rough(self, size, height, seed=0):
        """Relevo irregular na pele: size é o tamanho do calombo, height a altura."""
        rng = np.random.default_rng(seed + 5)
        self.bumps.append((rng.normal(0, 1, (7, 3)) * 2.2 / size, rng.uniform(0, 6.28, 7), height / 3.2))
        return self

    def field(self, p):
        q = p.copy()
        if self.sym:
            q[:, 0] = np.abs(q[:, 0])
        out = None
        for kind, a, b, k, m, sign in self.ops:
            if kind == "ball":
                v = q - a
                if m is not None:
                    v = v @ m
                n = np.linalg.norm(v / b, axis=1)
                d = (n - 1) * n / (np.linalg.norm(v / (b * b), axis=1) + 1e-9) if b.min() != b.max() else (n - 1) * b[0]
            elif kind == "box":
                v = q - a
                if m is not None:
                    v = v @ m
                e = np.abs(v) - (b[:3] - b[3])
                d = np.linalg.norm(np.maximum(e, 0), axis=1) + np.minimum(e.max(1), 0) - b[3]
            else:
                ab = b[:3] - a[:3]
                t = np.clip(((q - a[:3]) @ ab) / max(ab @ ab, 1e-12), 0, 1)
                d = np.linalg.norm(q - a[:3] - t[:, None] * ab, axis=1) - (a[3] + (b[3] - a[3]) * t)
            if out is None:
                out = d
            elif sign > 0:
                h = np.clip(0.5 + 0.5 * (out - d) / k, 0, 1)
                out = out * (1 - h) + d * h - k * h * (1 - h)
            else:
                h = np.clip(0.5 - 0.5 * (out + d) / k, 0, 1)
                out = out * (1 - h) - d * h + k * h * (1 - h)
        for waves, phase, height in self.bumps:
            out = out + np.sin(q @ waves.T + phase).sum(1) * height
        return out

    def bounds(self):
        lo, hi = np.full(3, 1e9), np.full(3, -1e9)
        for kind, a, b, k, m, sign in self.ops:
            if sign < 0:
                continue
            if kind == "limb":
                ends = [(a[:3], a[3]), (b[:3], b[3])]
            else:
                r = b[:3]
                ends = [(a, np.full(3, np.linalg.norm(r) if kind == "box" else r.max()) if m is not None else r)]
            for c, r in ends:
                lo, hi = np.minimum(lo, c - r), np.maximum(hi, c + r)
        if self.sym:
            far = max(abs(lo[0]), abs(hi[0]))
            lo[0], hi[0] = -far, far
        extra = sum(h * 3.2 for *_, h in self.bumps) + (hi - lo).max() * 0.03
        return lo - extra, hi + extra

    def mesh(self, res=52):
        """Rede de superfície: um vértice por célula cruzada, no meio dos cruzamentos."""
        lo, hi = self.bounds()
        cell = (hi - lo).max() / res
        n = np.ceil((hi - lo) / cell).astype(int) + 2
        if self.sym:  # o plano do meio cai entre duas células, para os lados saírem iguais
            half = int(math.ceil(hi[0] / cell)) + 1
            lo[0], n[0] = -half * cell, 2 * half + 1
        axes = [lo[i] + cell * np.arange(n[i]) for i in range(3)]
        grid = np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)
        f = np.concatenate([self.field(part) for part in np.array_split(grid, max(1, len(grid) // 200000))]).reshape(n)
        f = np.where(np.abs(f) < 1e-7, 1e-7, f)
        f[0], f[-1], f[:, 0], f[:, -1], f[:, :, 0], f[:, :, -1] = (np.maximum(v, cell * 0.1) for v in (f[0], f[-1], f[:, 0], f[:, -1], f[:, :, 0], f[:, :, -1]))
        inside = f < 0
        total, count = np.zeros((*(n - 1), 3)), np.zeros(n - 1)
        corners = [(i, j, k) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
        cut = lambda c: tuple(slice(c[i], n[i] - 1 + c[i]) for i in range(3))
        for c in corners:
            for ax in range(3):
                if c[ax]:
                    continue
                e = tuple(v + (i == ax) for i, v in enumerate(c))
                a, b = f[cut(c)], f[cut(e)]
                hit = (a < 0) != (b < 0)
                t = np.where(hit, a / np.where(hit, a - b, 1), 0)
                for i in range(3):
                    total[..., i] += np.where(hit, c[i] + (t if i == ax else 0), 0)
                count += hit
        used = count > 0
        index = np.full(n - 1, -1)
        index[used] = np.arange(used.sum())
        where = np.argwhere(used)
        points = lo + cell * (where + total[used] / count[used][:, None])
        faces = []
        for ax in range(3):
            u, v = (ax + 1) % 3, (ax + 2) % 3
            a = inside[tuple(slice(0, -1) if i == ax else slice(1, -1) for i in range(3))]
            b = inside[tuple(slice(1, None) if i == ax else slice(1, -1) for i in range(3))]
            at = np.argwhere(a != b)
            if not len(at):
                continue
            grow = a[tuple(at.T)]
            base = at.copy()
            base[:, u] += 1
            base[:, v] += 1
            pick = lambda du, dv: index[tuple((base - AXES[u] * du - AXES[v] * dv).T)]
            quad = np.stack([pick(1, 1), pick(0, 1), pick(0, 0), pick(1, 0)], 1)
            quad[~grow] = quad[~grow][:, ::-1]
            faces.append(quad)
        return points, np.concatenate(faces)

    def _shell(self, points, faces):
        """Corta as aberturas na pele, alinha a borda no corte e dá espessura para dentro."""
        inside = lambda p: [np.abs(((np.stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]], 1) if self.sym else p) - c) @ (np.eye(3) if m is None else m)) - half for c, half, m in self.holes]
        centre = points[faces].mean(1)
        gone = np.zeros(len(faces), bool)
        for e in inside(centre):
            gone |= e.max(1) < 0
        faces = faces[~gone]
        used, faces = np.unique(faces, return_inverse=True)
        points, faces = points[used].copy(), faces.reshape(-1, 4)
        edges = np.concatenate([faces[:, [i, (i + 1) % 4]] for i in range(4)])
        key = np.sort(edges, 1)
        _, first, count = np.unique(key, axis=0, return_index=True, return_counts=True)
        rim = edges[first[count == 1]]
        border = np.unique(rim)
        side = np.sign(points[border, 0]) if self.sym else np.ones(len(border))
        q = points[border].copy()
        q[:, 0] *= np.where(side == 0, 1, side)
        best, move = np.full(len(border), 1e9), np.zeros((len(border), 3))
        for c, half, m in self.holes:  # encosta na face da caixa mais próxima
            m = np.eye(3) if m is None else m
            v = (q - c) @ m
            e = np.abs(v) - half
            ax = e.argmax(1)
            d = np.take_along_axis(e, ax[:, None], 1)[:, 0]
            step = np.zeros_like(v)
            np.put_along_axis(step, ax[:, None], (-d * np.sign(np.take_along_axis(v, ax[:, None], 1)[:, 0]))[:, None], 1)
            near = np.abs(d) < best
            best, move = np.where(near, np.abs(d), best), np.where(near[:, None], step @ m.T, move)
        cell = np.linalg.norm(points[faces[:, 0]] - points[faces[:, 1]], axis=1).mean() if len(faces) else 0
        q += np.where(best[:, None] < cell * 1.6, move, 0)
        q[:, 0] *= np.where(side == 0, 1, side)
        points[border] = q
        for _ in range(4):  # a borda corre lisa, sem os dentes da grade
            total, count = np.zeros_like(points), np.zeros(len(points))
            for i, j in ((0, 1), (1, 0)):
                np.add.at(total, rim[:, i], points[rim[:, j]])
                np.add.at(count, rim[:, i], 1)
            points[border] = points[border] * 0.5 + total[border] / np.maximum(count[border], 1)[:, None] * 0.5
        tri = points[faces]
        n = np.cross(tri[:, 2] - tri[:, 0], tri[:, 3] - tri[:, 1])
        normal = np.zeros_like(points)
        for i in range(4):
            np.add.at(normal, faces[:, i], n)
        normal /= np.linalg.norm(normal, axis=1)[:, None] + 1e-12
        k = len(points)
        edge = np.stack([rim[:, 1], rim[:, 0], rim[:, 0] + k, rim[:, 1] + k], 1)
        return np.concatenate([points, points - normal * self.wall]), np.concatenate([faces, faces[:, ::-1] + k, edge])

    def put(self, b, mats, pick=None, res=52):
        """Põe a carne na peça. pick(centros, normais) devolve o índice de mats por face."""
        points, faces = self.mesh(max(14, res // 3) if b.low else res)
        if self.wall:
            points, faces = self._shell(points, faces)
        tri = points[faces]
        normal = np.cross(tri[:, 2] - tri[:, 0], tri[:, 3] - tri[:, 1])
        slot = np.zeros(len(faces), int) if pick is None else np.asarray(pick(tri.mean(1), normal / (np.linalg.norm(normal, axis=1)[:, None] + 1e-12)), int)
        flesh(b, points, faces, normal, [mats[i] for i in range(len(mats))], slot)
        return self


def _matrix(turn):
    if turn is None:
        return None
    axis, deg = turn
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return {"X": np.array([[1, 0, 0], [0, c, -s], [0, s, c]]), "Y": np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]), "Z": np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])}[axis]


def flesh(b, points, faces, normal, mats, slot):
    """Malha lisa de vários materiais; a textura é projetada pelo eixo dominante de cada face."""
    from . import surfaces

    base = len(b.verts)
    m = b.matrix
    b.verts.extend(m @ Vector(p) for p in points)
    slots = [b.slot(mat) for mat in mats]
    sizes = [surfaces.size_of(b.materials[s][0]) for s in slots]
    main = np.abs(normal).argmax(1)
    flip = m.determinant() < 0
    pairs = {0: (1, 2), 1: (0, 2), 2: (0, 1)}
    for face, ax, k in zip(faces.tolist(), main.tolist(), slot.tolist()):
        u, v = pairs[ax]
        w, h = sizes[k]
        order = face[::-1] if flip else face
        b.faces.append([base + i for i in order])
        b.uvs.append([(points[i][u] / w, points[i][v] / h) for i in order])
        b.slots.append(slots[k])
        b.smooth.append(not b.low)


def spike(b, at, way, length, r, mat, bend=(0, 0, 0), seg=9, steps=6, tip=0.04):
    """Dente, garra, chifre ou espinho: cone que curva para bend."""
    p, d, g = Vector(at), Vector(way).normalized(), Vector(bend)
    steps = 3 if b.low else steps
    pts, radii = [], []
    for i in range(steps + 1):
        t = i / steps
        pts.append(p.copy())
        radii.append(max(r * tip, r * (1 - t) ** 0.8))
        d = (d + g / steps).normalized()
        p = p + d * (length / steps)
    limb(b, pts, radii, mat, 5 if b.low else seg)
    n = 5 if b.low else seg
    b.add([b_ for b_ in _ring(pts[0], pts[1] - pts[0], r, n)], [tuple(reversed(range(n)))], mat)
    return pts[-1]


def _ring(c, d, r, n):
    d = Vector(d).normalized()
    s = d.orthogonal().normalized()
    u = d.cross(s)
    return [c + (s * math.cos(2 * math.pi * k / n) + u * math.sin(2 * math.pi * k / n)) * r for k in range(n)]


def rope(b, points, mat, seg=12):
    """Cauda, tentáculo ou osso: [(x, y, z, raio)], suavizado por Catmull-Rom."""
    pts = [np.array(p, float) for p in points]
    if len(pts) > 2:
        ext = [2 * pts[0] - pts[1], *pts, 2 * pts[-1] - pts[-2]]
        fine, k = [], 2 if b.low else 5
        for i in range(1, len(ext) - 2):
            p0, p1, p2, p3 = ext[i - 1 : i + 3]
            for j in range(k):
                t = j / k
                fine.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (3 * p1 - p0 - 3 * p2 + p3) * t**3))
        pts = [*fine, pts[-1]]
    way = [Vector(p[:3]) for p in pts]
    radii = [max(0.0008, float(p[3])) for p in pts]
    n = 6 if b.low else seg
    b.add(_ring(way[0], way[1] - way[0], radii[0], n), [tuple(reversed(range(n)))], mat)
    limb(b, way, radii, mat, n)
    return way, radii
