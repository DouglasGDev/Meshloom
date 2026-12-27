"""Bancada das peças modulares: junta sólidos simples numa malha só, com UV em metros."""

import math

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import surfaces


LOW = [False]


class low_poly:
    """Dentro deste bloco toda peça nasce facetada, com poucos lados e cor chapada."""

    def __init__(self, on=True):
        self.on = bool(on)

    def __enter__(self):
        self.before, LOW[0] = LOW[0], self.on

    def __exit__(self, *_):
        LOW[0] = self.before


class Build:
    """Acumula faces por material. Tudo em metros, base da peça em z=0, frente para -Y."""

    def __init__(self):
        self.verts, self.faces, self.uvs, self.slots, self.smooth = [], [], [], [], []
        self.materials = []
        self.matrix = Matrix.Identity(4)
        self.low = LOW[0]
        self.world_uv = False  # casa: a textura segue sem emenda de uma parede para a outra

    # -- apoio

    def slot(self, mat):
        """mat é (superfície, cor) ou só superfície."""
        key = mat if isinstance(mat, tuple) else (mat, None)
        if key not in self.materials:
            self.materials.append(key)
        return self.materials.index(key)

    def at(self, matrix):
        return _Placed(self, matrix)

    def add(self, points, faces, mat, smooth=False, grain=None, uvs=None):
        """grain: direção do veio; a textura corre por ela em cada face plana."""
        slot = self.slot(mat)
        smooth = smooth and not self.low
        w, h = surfaces.size_of(self.materials[slot][0])
        points = [Vector(p) for p in points]
        flip = self.matrix.determinant() < 0
        base = len(self.verts)
        self.verts.extend(self.matrix @ p for p in points)
        for index, face in enumerate(faces):
            if uvs is not None:
                uv = [(u / w, v / h) for u, v in uvs[index]]
            else:
                corner = [points[i] for i in face]
                if self.world_uv and grain is None:
                    corner = [self.matrix @ p for p in corner]
                n = Vector((0, 0, 0))
                for a, b in zip(corner, corner[1:] + corner[:1]):
                    n += a.cross(b)
                n = n.normalized() if n.length > 1e-12 else Vector((0, 0, 1))
                if grain is not None:
                    g = Vector(grain)
                    u = g - n * g.dot(n)
                    if u.length < 1e-3:
                        u = n.orthogonal()
                else:
                    u = Vector((0, 0, 1)).cross(n) if abs(n.z) < 0.999 else Vector((1, 0, 0))
                u.normalize()
                v = n.cross(u)
                uv = [(p.dot(u) / w, p.dot(v) / h) for p in corner]
            order = list(range(len(face)))
            if flip:
                order.reverse()
            self.faces.append([base + face[i] for i in order])
            self.uvs.append([uv[i] for i in order])
            self.slots.append(slot)
            self.smooth.append(smooth)

    def skin(self, points, groups, smooth=True):
        """Pele contínua com vários materiais: {material: faces}. Os vértices são de todos, sem emenda na luz."""
        smooth = smooth and not self.low
        base = len(self.verts)
        flip = self.matrix.determinant() < 0
        self.verts.extend(self.matrix @ Vector(p) for p in points)
        for mat, faces in groups.items():
            slot = self.slot(mat)
            w, h = surfaces.size_of(self.materials[slot][0])
            for face in faces:
                order = face[::-1] if flip else face
                self.faces.append([base + i for i in order])
                self.uvs.append([(points[i][0] / w, (points[i][1] + points[i][2]) / h) for i in order])
                self.slots.append(slot)
                self.smooth.append(smooth)

    # -- sólidos

    def box(self, x0, x1, y0, y1, z0, z1, mat, bevel=0.0):
        x0, x1, y0, y1, z0, z1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1), min(z0, z1), max(z0, z1)
        size = (x1 - x0, y1 - y0, z1 - z0)
        if min(size) < 1e-5:
            return
        grain = [0, 0, 0]
        grain[size.index(max(size))] = 1
        if not surfaces.has_grain(mat):  # tijolo e pedra ficam sempre deitados
            grain = None
        b = 0.0 if self.low else min(bevel, min(size) * 0.3)
        lo, hi = (x0, y0, z0), (x1, y1, z1)
        if b < 1e-4:
            p = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
            f = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
            return self.add(p, f, mat, grain=grain)
        # Caixa chanfrada: 24 vértices, 6 faces, 12 chanfros e 8 cantos.
        p, where = [], {}
        for sx in (0, 1):
            for sy in (0, 1):
                for sz in (0, 1):
                    s = (sx, sy, sz)
                    for axis in range(3):
                        where[(s, axis)] = len(p)
                        p.append(tuple(
                            (hi[i] if s[i] else lo[i]) + (0 if i == axis else (-b if s[i] else b)) for i in range(3)
                        ))
        f = []
        middle = Vector([(lo[i] + hi[i]) / 2 for i in range(3)])

        def face(keys):
            ids = [where[k] for k in keys]
            c = [Vector(p[i]) for i in ids]
            n = (c[1] - c[0]).cross(c[2] - c[0])
            f.append(ids if n.dot(sum(c, Vector()) / len(c) - middle) > 0 else ids[::-1])

        for axis in range(3):
            i, j = [k for k in range(3) if k != axis]
            for side in (0, 1):
                corners = []
                for si, sj in ((0, 0), (1, 0), (1, 1), (0, 1)):
                    s = [0, 0, 0]
                    s[axis], s[i], s[j] = side, si, sj
                    corners.append((tuple(s), axis))
                face(corners)
            for si in (0, 1):
                for sj in (0, 1):
                    s0, s1 = [0, 0, 0], [0, 0, 0]
                    s0[i] = s1[i] = si
                    s0[j] = s1[j] = sj
                    s1[axis] = 1
                    face([(tuple(s0), i), (tuple(s1), i), (tuple(s1), j), (tuple(s0), j)])
        for sx in (0, 1):
            for sy in (0, 1):
                for sz in (0, 1):
                    face([((sx, sy, sz), k) for k in range(3)])
        self.add(p, f, mat, grain=grain)

    def cyl(self, a, b, r0, mat, r1=None, seg=20, caps=True, smooth=True):
        a, b = Vector(a), Vector(b)
        if self.low:
            seg = max(3, min(seg, 5 if r0 < 0.02 else 7 if r0 < 0.12 else 10))
        r1 = r0 if r1 is None else r1
        axis = b - a
        length = axis.length
        if length < 1e-6:
            return
        turn = axis.to_track_quat("Z", "Y").to_matrix()
        p, f, uv = [], [], []
        for end, r in ((a, r0), (b, r1)):
            p += [end + turn @ Vector((r * math.cos(2 * math.pi * i / seg), r * math.sin(2 * math.pi * i / seg), 0)) for i in range(seg)]
        big = max(r0, r1)
        for i in range(seg):
            j = (i + 1) % seg
            f.append((i, j, seg + j, seg + i))
            u0, u1 = 2 * math.pi * i / seg * big, 2 * math.pi * (i + 1) / seg * big
            uv.append([(0, u0), (0, u1), (length, u1), (length, u0)])
        self.add(p, f, mat, smooth=smooth, uvs=uv)
        if caps:
            for ring, r, flip in ((p[:seg], r0, True), (p[seg:], r1, False)):
                if r > 1e-5:
                    self.add(ring, [tuple(reversed(range(seg))) if flip else tuple(range(seg))], mat)

    def lathe(self, profile, mat, seg=28, smooth=True, close=False):
        """Perfil [(raio, z)] de baixo para cima girado em Z; raio 0 fecha no eixo."""
        if self.low:
            seg = max(4, min(seg, 12 if max(r for r, _ in profile) > 0.1 else 8))
            if len(profile) > 7 and not close:  # guarda as pontas e os pontos mais salientes
                keep = sorted({0, len(profile) - 1, *(round(i * (len(profile) - 1) / 6) for i in range(7))})
                profile = [profile[i] for i in keep]
        p, rings = [], []
        for r, z in profile:
            if r < 1e-6:
                rings.append([len(p)])
                p.append((0, 0, z))
            else:
                rings.append(list(range(len(p), len(p) + seg)))
                p += [(r * math.cos(2 * math.pi * i / seg), r * math.sin(2 * math.pi * i / seg), z) for i in range(seg)]
        path = [0.0]
        for (r0, z0), (r1, z1) in zip(profile, profile[1:]):
            path.append(path[-1] + math.hypot(r1 - r0, z1 - z0))
        big = max(r for r, _ in profile)
        # Número inteiro de repetições na volta: a textura fecha sem emenda.
        tile = surfaces.size_of(mat[0] if isinstance(mat, tuple) else mat)[0]
        if 2 * math.pi * big > tile * 0.6:
            big = max(1, round(2 * math.pi * big / tile)) * tile / (2 * math.pi)
        f, uv = [], []
        pairs = list(range(len(rings) - 1)) + ([-1] if close else [])
        for k in pairs:
            a, b = rings[k], rings[k + 1] if k >= 0 else rings[0]
            for i in range(seg):
                j = (i + 1) % seg
                u0, u1 = 2 * math.pi * i / seg * big, 2 * math.pi * (i + 1) / seg * big
                v0, v1 = path[k], path[k + 1] if k >= 0 else path[-1] + 0.01
                ids = [(a[i % len(a)], (u0, v0)), (a[j % len(a)], (u1, v0)), (b[j % len(b)], (u1, v1)), (b[i % len(b)], (u0, v1))]
                keep = []
                for item in ids:
                    if item[0] not in [q[0] for q in keep]:
                        keep.append(item)
                if len(keep) > 2:
                    f.append([q[0] for q in keep])
                    uv.append([q[1] for q in keep])
        self.add(p, f, mat, smooth=smooth, uvs=uv)

    def lathe_at(self, at, profile, mat, seg=28):
        with self.at(Matrix.Translation(Vector(at))):
            self.lathe(profile, mat, seg)

    def ball(self, centre, r, mat, squash=1.0, seg=20):
        c = Vector(centre)
        n = 4 if self.low else max(6, seg // 2)
        with self.at(Matrix.Translation(c)):
            self.lathe([(r * math.sin(math.pi * i / n), -r * squash * math.cos(math.pi * i / n)) for i in range(n + 1)], mat, seg)

    def prism(self, outline, lo, hi, mat, axis="z", smooth=False):
        """Contorno 2D anti-horário estendido no eixo: z usa (x,y), y usa (x,z), x usa (y,z)."""
        place = {"z": lambda u, v, t: (u, v, t), "y": lambda u, v, t: (u, t, v), "x": lambda u, v, t: (t, u, v)}[axis]
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(outline, outline[1:] + outline[:1]))
        ring = list(outline) if area > 0 else list(outline)[::-1]
        n = len(ring)
        p = [place(u, v, lo) for u, v in ring] + [place(u, v, hi) for u, v in ring]
        ends = [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
        sides = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
        if axis == "y":  # (x, z, y) troca a mão do sistema
            ends = [e[::-1] for e in ends]
            sides = [s[::-1] for s in sides]
        self.add(p, ends, mat)
        self.add(p, sides, mat, smooth=smooth)

    def tube(self, path, r, mat, seg=14):
        """Tubo por pontos, com cotovelo redondo em cada curva."""
        path = [Vector(q) for q in path]
        for a, b in zip(path, path[1:]):
            self.cyl(a, b, r, mat, seg=seg)
        for q in path[1:-1]:
            self.ball(q, r, mat, seg=seg)

    def text(self, words, width, height, depth, mat, outline=0.0):
        """Letras em pé, centradas na origem, crescendo para -Y; cabem na caixa pedida."""
        curve = bpy.data.curves.new("_letras", "FONT")
        curve.body, curve.align_x, curve.align_y = words, "CENTER", "CENTER"
        curve.resolution_u = 1 if self.low else 4
        obj = bpy.data.objects.new("_letras", curve)
        try:
            bpy.context.view_layer.update()
            box = obj.dimensions
            size = min(width / max(box.x, 1e-3), height / max(box.y, 1e-3))
            if outline:  # tubo de neon no contorno
                curve.fill_mode, curve.bevel_depth, curve.bevel_resolution = "NONE", outline / 2 / size, 0 if self.low else 1
            else:
                curve.extrude = depth / 2 / size
            mesh = bpy.data.meshes.new_from_object(obj)
        finally:
            bpy.data.objects.remove(obj)
            bpy.data.curves.remove(curve)
        xs, ys = [v.co.x for v in mesh.vertices], [v.co.y for v in mesh.vertices]
        if xs:
            cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
            size = min(size, width / (max(xs) - min(xs)), height / (max(ys) - min(ys)))
            points = [((v.co.x - cx) * size, -v.co.z * size - depth / 2, (v.co.y - cy) * size) for v in mesh.vertices]
            self.add(points, [tuple(p.vertices) for p in mesh.polygons if p.area > 1e-9], mat)
        bpy.data.meshes.remove(mesh)

    # -- fim

    def repeat(self, counts, step):
        """Repete tudo o que já foi feito numa grade, encostando ou com folga."""
        verts, faces, uvs, slots, smooth = self.verts, self.faces, self.uvs, self.slots, self.smooth
        out = []
        for k in range(counts[2]):
            for j in range(counts[1]):
                for i in range(counts[0]):
                    out.append(Vector((i * step[0], j * step[1], k * step[2])))
        self.verts = [v + d for d in out for v in verts]
        n = len(verts)
        self.faces = [[q + n * c for q in f] for c in range(len(out)) for f in faces]
        self.uvs, self.slots, self.smooth = uvs * len(out), slots * len(out), smooth * len(out)

    def bounds(self):
        a = np.array([tuple(v) for v in self.verts])
        return a.min(0), a.max(0)

    def mesh(self, name):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([tuple(v) for v in self.verts], [], self.faces)
        layer = mesh.uv_layers.new(name="UVMap")
        layer.data.foreach_set("uv", np.array([c for f in self.uvs for uv in f for c in uv], np.float32))
        for kind, color in self.materials:
            mesh.materials.append(surfaces.flat(kind, color) if self.low else surfaces.material(kind, color))
        mesh.polygons.foreach_set("material_index", self.slots)
        mesh.polygons.foreach_set("use_smooth", self.smooth)
        mesh.update()
        return mesh


class _Placed:
    def __init__(self, build, matrix):
        self.build, self.matrix = build, matrix

    def __enter__(self):
        self.before = self.build.matrix
        self.build.matrix = self.before @ self.matrix
        return self.build

    def __exit__(self, *_):
        self.build.matrix = self.before


def shift(x=0.0, y=0.0, z=0.0):
    return Matrix.Translation((x, y, z))


def turn(degrees, axis="Z"):
    return Matrix.Rotation(math.radians(degrees), 4, axis)
