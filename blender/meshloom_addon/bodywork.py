"""Carroceria: uma casca contínua descrita por curvas, recortada em vidro, porta, farol e grade.

Tudo é calculado na metade esquerda e espelhado. `d` é a distância ao para-choque dianteiro, em
metros; a frente aponta para +X aqui dentro (vehicles.py gira a peça para -Y no fim).
"""

import math

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def curve(points):
    """Interpola pontos (d, valor) sem passar do ponto: teto não ondula entre dois controles."""
    x = np.array([p[0] for p in points], float)
    y = np.array([p[1] for p in points], float)
    if len(x) == 1:
        return lambda q: np.full_like(np.asarray(q, float), y[0])
    h = np.diff(x)
    m = np.diff(y) / h
    t = np.zeros_like(y)
    t[0], t[-1] = m[0], m[-1]
    for i in range(1, len(x) - 1):
        if m[i - 1] * m[i] > 0:
            a, b = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            t[i] = (a + b) / (a / m[i - 1] + b / m[i])

    def at(q):
        q = np.clip(np.asarray(q, float), x[0], x[-1])
        i = np.clip(np.searchsorted(x, q, "right") - 1, 0, len(h) - 1)
        s = (q - x[i]) / h[i]
        return (
            (1 + 2 * s) * (1 - s) ** 2 * y[i] + s * (1 - s) ** 2 * h[i] * t[i]
            + s * s * (3 - 2 * s) * y[i + 1] + s * s * (s - 1) * h[i] * t[i + 1]
        )

    return at


# Colunas dos dados de cada vértice da casca.
D, Y, Z, BELT, RAIL, UF, UR, SIDE, WIDE = range(9)


class Shell:
    """spec: L, W, top, belt, low, wide (curvas em d), roof (fração), front/rear (perfil da ponta)."""

    def __init__(self, spec):
        self.spec = spec
        self.L, self.half = spec["L"], spec["W"] / 2
        self.top, self.belt, self.low, self.wide = (curve(spec[k]) for k in ("top", "belt", "low", "wide"))
        self._grid()

    def _section(self, d):
        """Contorno em y >= 0, do meio do assoalho ao meio do teto: [(y, z, trecho, dist. do trilho)]."""
        s = self.spec
        top, belt, low = float(self.top(d)), float(self.belt(d)), float(self.low(d))
        w = self.half * float(self.wide(d))
        peak = s["peak"]
        crown = s.get("crown", 0.05)
        belt = min(belt, top - 0.015)
        cabin = max(0.0, top - crown - belt)
        full = max(0.05, s["roof_z"] - crown - s["belt_z"])
        k = min(1.0, cabin / full)
        out = [(0.0, low, 0), (w * 0.45, low, 0), (w * 0.80, low, 0)]
        shape = s.get("side") or [(0, 0.90), (0.03, 0.935), (0.10, 0.962), (0.24, 0.978), (0.50, 0.998), (0.70, 1.0), (0.80, 0.992), (0.90, 0.968), (0.97, 0.94), (1, 0.915)]
        prof = curve(shape)
        edge = w * shape[-1][1]
        steps = [0, 0.10, 0.45, 0.72, 1] if s.get("coarse") else np.concatenate([[0, 0.015, 0.035, 0.065], np.linspace(0.1, 0.9, s.get("rows", 20)), [0.93, 0.955, 0.975, 0.99, 1]])
        for q in steps:
            out.append((w * float(prof(q)), low + (belt - low) * float(q), 1))
        # Lateral dos vidros: sobe do ombro ao trilho do teto; no capô ela é só a dobra do para-lama.
        inner = edge - 0.03
        yc = inner + (self.half * s["roof"] - inner) * k
        zc = belt + max(cabin, min(0.012, (top - belt) * 0.5))
        bow = s.get("bow", 0.018) * k
        n = s.get("glass_rows", 14)
        length = math.hypot(inner - yc + 0.03, zc - belt)
        for i in range(1, n + 1):
            t = i / n
            y = edge + (yc - edge) * (t if k > 0.02 else t) + bow * 4 * t * (1 - t)
            out.append((y, belt + (zc - belt) * t, 2, (1 - t) * length))
        m = s.get("crown_rows", 14)
        for i in range(1, m + 1):
            t = i / m
            y = yc * (1 - t)
            # Quina arredondada no trilho e barriga suave até o meio.
            z = zc + (top - zc) * (1 - (1 - t) ** peak)
            out.append((y, z, 3, -(yc - y)))
        return out, belt

    def _grid(self):
        s = self.spec
        f, r = s["front"], s["rear"]
        df, dr = curve(f["profile"]), curve(r["profile"])
        step = s.get("step", 0.032)
        a, b = f["edge"], self.L - r["edge"]
        main = list(np.linspace(a, b, max(8, int((b - a) / step))))
        if s.get("coarse"):  # poucas seções, nos pontos que dão a silhueta
            keys = [s.get(k) for k in ("cowl", "roof_front", "pillar_b", "roof_rear", "deck")] + [q for q, _ in s["top"]]
            main = [a, b] + [q for q in keys if q and a + 0.1 < q < b - 0.1]
            main = [q for i, q in enumerate(sorted(main)) if i == 0 or q - sorted(main)[i - 1] > 0.09 or q == b]
        for k in s.get("marks", []):  # onde a curva dobra forte, mais seções
            main += [k] if s.get("coarse") else [k - 0.02, k, k + 0.02]
        main = sorted({round(float(x), 4) for x in main if a <= x <= b})
        caps = s.get("caps", 15)
        cap = [math.sin(math.pi / 2 * i / caps) for i in range(caps)]
        rows = []
        first, belt_a = self._section(a)
        last, belt_b = self._section(b)

        def capped(section, belt, turn, where, depth, sign, n):
            row = []
            for p in section:
                far = float(depth(p[1])) * (1 - turn**n) ** (1 / n)
                row.append((where - sign * far, p[0] * turn, p[1], belt, p[3] if len(p) > 3 else 9.0, p[2]))
            return row

        for c in cap:
            rows.append(capped(first, belt_a, c, a, df, 1, f.get("round", 2.8)))
        for d in main:
            section, belt = self._section(d)
            rows.append([(d, p[0], p[1], belt, p[3] if len(p) > 3 else 9.0, p[2]) for p in section])
        for c in reversed(cap):
            rows.append(capped(last, belt_b, c, b, dr, -1, r.get("round", 2.8)))
        g = np.array(rows, float)  # [seção, ponto, (d, y, z, cinto, trilho, trecho)]
        flat = np.hypot(np.diff(g[:, :, 0], axis=0), np.diff(g[:, :, 1], axis=0))
        uf = np.concatenate([np.zeros((1, g.shape[1])), np.cumsum(flat, 0)])
        ur = uf[-1:] - uf
        wide = np.repeat(self.half * self.wide(np.clip(g[:, :1, 0], 0, self.L)), g.shape[1], 1)
        self.v = np.stack([g[:, :, 0], g[:, :, 1], g[:, :, 2], g[:, :, 3], g[:, :, 4], uf, ur, g[:, :, 5], wide], 2).reshape(-1, 9)
        ns, np_ = g.shape[:2]
        self.f = []
        for i in range(ns - 1):
            for j in range(np_ - 1):
                q = [i * np_ + j, i * np_ + j + 1, (i + 1) * np_ + j + 1, (i + 1) * np_ + j]
                self.f.append(q)
        self._weld()

    def _weld(self):
        key, where, new = {}, [], []
        for p in self.v:
            k = (round(p[0], 5), round(p[1], 5), round(p[2], 5))
            if k not in key:
                key[k] = len(new)
                new.append(p)
            where.append(key[k])
        self.v = np.array(new)
        out = []
        for f in self.f:
            q = []
            for i in (where[i] for i in f):
                if i not in q:
                    q.append(i)
            if len(q) > 2:
                out.append(q)
        self.f = out

    # -- recorte

    def cut(self, field):
        """Divide as faces na linha onde field(v) = 0."""
        val = np.asarray(field(self.v), float)
        val[np.abs(val) < 2e-4] = 0.0
        if val.max() <= 0 or val.min() >= 0:
            return
        extra, edges, out = [], {}, []
        n = len(self.v)
        for f in self.f:
            s = [val[i] for i in f]
            if min(s) >= 0 or max(s) <= 0:
                out.append(f)
                continue
            plus, minus = [], []
            for k, i in enumerate(f):
                j = f[(k + 1) % len(f)]
                a, b = val[i], val[j]
                if a >= 0:
                    plus.append(i)
                if a <= 0:
                    minus.append(i)
                if a * b < 0:
                    key = (min(i, j), max(i, j))
                    if key not in edges:
                        t = val[key[0]] / (val[key[0]] - val[key[1]])
                        edges[key] = n + len(extra)
                        extra.append(self.v[key[0]] * (1 - t) + self.v[key[1]] * t)
                    plus.append(edges[key])
                    minus.append(edges[key])
            for part in (plus, minus):
                if len(part) > 2:
                    out.append(part)
        if extra:
            self.v = np.vstack([self.v, extra])
        self.f = out

    def centres(self):
        # Soma ponta a ponta, na ordem da face: outra ordem muda a última casa decimal, e com ela
        # o lado em que cai uma face bem em cima da linha de corte.
        size = np.array([len(f) for f in self.f])
        out = self.v[[f[0] for f in self.f]].copy()
        for k in range(1, size.max()):
            has = np.flatnonzero(size > k)
            out[has] += self.v[[self.f[i][k] for i in has]]
        return out / size[:, None]

    def drop(self, field):
        """Remove as faces em que field(centro) < 0."""
        keep = np.asarray(field(self.centres())) >= 0
        self.f = [f for f, k in zip(self.f, keep) if k]

    def border(self, test):
        """Arestas soltas (de uma face só) com as duas pontas em test, no sentido da face."""
        seen = {}
        for f in self.f:
            for i, j in zip(f, f[1:] + f[:1]):
                seen[(i, j)] = True
        ok = test(self.v)
        return [(i, j) for i, j in seen if (j, i) not in seen and ok[i] and ok[j]]

    # -- saída

    def world(self, v=None):
        v = self.v if v is None else v
        return np.stack([self.L / 2 - v[:, D], v[:, Y], v[:, Z]], 1)

    def normals(self, pts):
        n = np.zeros_like(pts)
        groups = {}
        for f in self.f:
            groups.setdefault(len(f), []).append(f)
        for size, faces in groups.items():  # todas as faces de mesmo tamanho de uma vez
            faces = np.array(faces)
            p = pts[faces]
            c = np.cross(p[:, 1:-1] - p[:, :1], p[:, 2:] - p[:, :1]).sum(1)
            np.add.at(n, faces.ravel(), np.repeat(c, size, 0))
        return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)

    def finish(self):
        """Orienta para fora e prepara o raio que encosta detalhe na lataria."""
        pts = self.world()
        n = self.normals(pts)
        if (n[:, 1] * pts[:, 1]).sum() < 0:
            self.f = [f[::-1] for f in self.f]
            n = -n
        flat = pts[:, 1] < 1e-5
        n[flat, 1] = 0
        self.n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        self.pts = pts
        self.tree = BVHTree.FromPolygons([tuple(p) for p in pts], self.f)

    def touch(self, origin, direction):
        """Ponto e normal da casca na direção; None se passar direto."""
        hit, normal, _, _ = self.tree.ray_cast(Vector(origin), Vector(direction).normalized())
        if hit is None:
            return None
        if normal.dot(Vector(direction)) > 0:
            normal = -normal
        return hit, normal

    def mirrored(self, faces, offset=0.0, flip=False):
        """(pontos, faces) dos dois lados, só com os vértices usados."""
        used = sorted({i for f in faces for i in f})
        pts = self.pts + self.n * offset
        at = {i: k for k, i in enumerate(used)}
        points = [tuple(pts[i]) for i in used]
        other = {}
        for i in used:
            if self.pts[i][1] < 1e-5:
                points[at[i]] = (pts[i][0], 0.0, pts[i][2])
                other[i] = at[i]
            else:
                other[i] = len(points)
                points.append((pts[i][0], -pts[i][1], pts[i][2]))
        a = [[at[i] for i in f] for f in faces]
        c = [[other[i] for i in f][::-1] for f in faces]
        if flip:
            a, c = [f[::-1] for f in a], [f[::-1] for f in c]
        return points, a, c


def inside(*parts):
    """Campo positivo dentro de todos os meio-planos (a menor folga)."""
    return np.minimum.reduce([np.asarray(p, float) for p in parts])


def poly(u, v, corners, radius=0.0):
    """Folga dentro de um polígono convexo (qualquer sentido); radius arredonda os cantos."""
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(corners, corners[1:] + corners[:1]))
    if area < 0:
        corners = corners[::-1]
    planes = []
    for (x0, y0), (x1, y1) in zip(corners, corners[1:] + corners[:1]):
        length = math.hypot(x1 - x0, y1 - y0)
        planes.append(((x1 - x0) * (v - y0) - (y1 - y0) * (u - x0)) / length)
    if radius <= 0:
        return np.minimum.reduce(planes)
    # Mínimo suave: canto redondo sem perder a reta.
    k = radius
    out = planes[0]
    for p in planes[1:]:
        h = np.maximum(k - np.abs(out - p), 0) / k
        out = np.minimum(out, p) - h * h * k * 0.25
    return out
