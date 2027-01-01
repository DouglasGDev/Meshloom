"""Modelagem de verdade: forma por perfil, booleana, edição de faces, cópias e exportação.

Até 2026-12 o agente só tinha add_primitive (cubo, esfera, cilindro, cone, toro), e todo
pedido virava pilha de caixas: a cadeira do turno ao vivo de 2026-10-30 fechou com 72 tris.
Aqui ficam as operações que um modelador usa para sair do blockout.

Convenção de coordenadas do add_shape: sem location_m, os pontos JÁ SÃO coordenadas do mundo
em metros (o bico da chaleira é descrito onde ele fica). Com location_m, o centro do bounding
box vai para lá, como em add_primitive. A origem do objeto é sempre o centro do bounding box.
"""

import json
import math
import os
import re
import struct
import time

import bmesh
import bpy
from mathutils import Matrix, Vector

from . import scene, tools

SHAPE_KINDS = ("lathe", "extrude", "sweep", "loft")
AXES = {"x": 0, "y": 1, "z": 2}
MAX_POINTS = 64
MAX_SHAPE_VERTS = 200000
# Aresta com ângulo maior que isto fica viva; abaixo, a normal é suavizada.
SHARP_ANGLE_DEG = 35.0
EXPORT_FORMATS = {"glb": ".glb", "stl": ".stl", "obj": ".obj", "fbx": ".fbx", "blend": ".blend"}


def _error(message, hint="", code="INVALID_PARAM"):
    return tools.ToolError(code, message, hint)


def _opt(value, label, low, high):
    """Número opcional: ausente é None, e quem chama escreve o erro com exemplo."""
    return None if value is None else tools._num(value, label, low, high)


def _points(raw, label, size, minimum, example):
    if not isinstance(raw, list) or not minimum <= len(raw) <= MAX_POINTS:
        raise _error(
            f"{label} precisa de {minimum} a {MAX_POINTS} pontos.", f"Ex.: {example}"
        )
    points = []
    for index, item in enumerate(raw):
        ok = isinstance(item, (list, tuple)) and len(item) == size
        if ok:
            ok = all(
                isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
                for v in item
            )
        if not ok:
            raise _error(
                f"{label}[{index}] precisa ter {size} números em metros.", f"Ex.: {example}"
            )
        points.append(tuple(float(v) for v in item))
    return points


def _dedupe(points, closed=False):
    out = []
    for point in points:
        if not out or max(abs(a - b) for a, b in zip(point, out[-1])) > 1e-7:
            out.append(point)
    if closed and len(out) > 1:
        if max(abs(a - b) for a, b in zip(out[0], out[-1])) <= 1e-7:
            out.pop()
    return out


def _catmull(points, steps, closed=False):
    """Catmull-Rom centrípeta: passa por todos os pontos e não faz laço em ponto próximo."""
    count = len(points)
    if count < 3 or steps < 2:
        return list(points)
    vectors = [Vector(p) for p in points]
    out = []
    for i in range(count if closed else count - 1):
        p1, p2 = vectors[i], vectors[(i + 1) % count]
        p0 = vectors[i - 1] if closed or i > 0 else p1 * 2 - p2
        p3 = vectors[(i + 2) % count] if closed or i + 2 < count else p2 * 2 - p1
        t1 = max((p1 - p0).length ** 0.5, 1e-6)
        t2 = t1 + max((p2 - p1).length ** 0.5, 1e-6)
        t3 = t2 + max((p3 - p2).length ** 0.5, 1e-6)
        for step in range(steps):
            t = t1 + (t2 - t1) * step / steps
            a1 = p0 * ((t1 - t) / t1) + p1 * (t / t1)
            a2 = p1 * ((t2 - t) / (t2 - t1)) + p2 * ((t - t1) / (t2 - t1))
            a3 = p2 * ((t3 - t) / (t3 - t2)) + p3 * ((t - t2) / (t3 - t2))
            b1 = a1 * ((t2 - t) / t2) + a2 * (t / t2)
            b2 = a2 * ((t3 - t) / (t3 - t1)) + a3 * ((t - t1) / (t3 - t1))
            out.append(tuple(b1 * ((t2 - t) / (t2 - t1)) + b2 * ((t - t1) / (t2 - t1))))
    if not closed:
        out.append(tuple(vectors[-1]))
    return out


def _skin(bm, rings, closed_ring=True, closed_path=False):
    """Liga anéis de mesmo tamanho; um anel de um vértice só vira polo (leque)."""
    pairs = list(zip(rings, rings[1:]))
    if closed_path:
        pairs.append((rings[-1], rings[0]))
    for a, b in pairs:
        count = max(len(a), len(b))
        for i in range(count if closed_ring else count - 1):
            j = (i + 1) % count
            quad = [a[i % len(a)], a[j % len(a)], b[j % len(b)], b[i % len(b)]]
            face = []
            for vert in quad:
                if vert not in face:
                    face.append(vert)
            if len(face) >= 3 and bm.faces.get(face) is None:
                bm.faces.new(face)


def _segments(args, default):
    value = args.get("segments", default)
    if isinstance(value, bool) or not isinstance(value, int) or not 3 <= value <= 256:
        raise _error("segments precisa ser inteiro entre 3 e 256.")
    return value


# ------------------------------------------------------------------ lathe


def _offset_profile(profile, wall):
    """Desloca o perfil para dentro (lado do eixo) com junta em esquadria."""
    out = []
    for i, (r, z) in enumerate(profile):
        normals = []
        for a, b in ((i - 1, i), (i, i + 1)):
            if a < 0 or b >= len(profile):
                continue
            dr, dz = profile[b][0] - profile[a][0], profile[b][1] - profile[a][1]
            length = math.hypot(dr, dz)
            if length > 1e-9:
                normals.append((-dz / length, dr / length))
        nr = sum(n[0] for n in normals)
        nz = sum(n[1] for n in normals)
        length = math.hypot(nr, nz)
        if length < 1e-6:
            nr, nz = normals[0]
            length = 1.0
        nr, nz = nr / length, nz / length
        dot = max(0.35, nr * normals[0][0] + nz * normals[0][1])
        # No eixo a normal tem de ser vertical, senão o fundo abre um furo.
        if r <= 1e-7:
            nr, nz, dot = 0.0, 1.0 if nz >= 0 else -1.0, 1.0
        out.append((max(0.0, r + nr * wall / dot), z + nz * wall / dot))
    return out


def _build_lathe(bm, args):
    example = '"profile":[[0,0],[0.05,0],[0.06,0.1],[0.04,0.16]] (raio, altura)'
    profile = _dedupe(_points(args.get("profile"), "profile", 2, 2, example))
    if any(r < 0 for r, _ in profile):
        raise _error("O raio do profile não pode ser negativo.", f"Ex.: {example}")
    if max(r for r, _ in profile) < 1e-5:
        raise _error("O profile está todo no eixo: raio zero não gera volume.", f"Ex.: {example}")
    if args.get("smooth", False):
        profile = [(max(0.0, r), z) for r, z in _catmull(profile, 6)]
    wall = tools._num(args.get("wall_m"), "wall_m", 0.0, 1.0, 0.0)
    height = _opt(args.get("height_m"), "height_m", 0.0001, 100.0)
    if height is not None:
        # Modelo pequeno acerta a silhueta e erra a escala: a medida pedida manda.
        top = max(z for _, z in profile)
        base = min(z for _, z in profile)
        if top - base < 1e-5:
            raise _error("height_m precisa de um profile com altura.", f"Ex.: {example}")
        # Numa boca inclinada a borda interna sobe acima do profile. A sobra depende só do
        # ângulo e da parede, não da escala, então dá para descontar antes de escalar.
        lip = max(0.0, max(z for _, z in _offset_profile(profile, wall)) - top) if wall else 0.0
        if lip >= height:
            raise _error("wall_m é grande demais para height_m.")
        factor = (height - lip) / (top - base)
        profile = [(r * factor, base + (z - base) * factor) for r, z in profile]
    if wall:
        if wall >= max(r for r, _ in profile):
            raise _error("wall_m precisa ser menor que o maior raio do profile.")
        inner = _offset_profile(profile, wall)
        profile = _dedupe(profile + inner[::-1])
    segments = _segments(args, 48)
    rings = []
    for r, z in profile:
        if r <= 1e-7:
            rings.append([bm.verts.new((0.0, 0.0, z))])
        else:
            rings.append(
                [
                    bm.verts.new(
                        (
                            r * math.cos(2 * math.pi * i / segments),
                            r * math.sin(2 * math.pi * i / segments),
                            z,
                        )
                    )
                    for i in range(segments)
                ]
            )
    closed = bool(wall) and len(rings[0]) > 1 and len(rings[-1]) > 1
    _skin(bm, rings, closed_path=closed)
    if not wall:
        for ring in (rings[0], rings[-1]):
            if len(ring) > 2:
                bm.faces.new(ring)


# ------------------------------------------------------------------ extrude


def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _crosses_itself(points):
    count = len(points)
    for i in range(count):
        a, b = points[i], points[(i + 1) % count]
        for j in range(i + 2, count):
            if i == 0 and j == count - 1:
                continue
            c, d = points[j], points[(j + 1) % count]
            if (
                _cross(a, b, c) * _cross(a, b, d) < 0
                and _cross(c, d, a) * _cross(c, d, b) < 0
            ):
                return True
    return False


def _build_extrude(bm, args):
    example = '"outline":[[-0.2,0],[0.2,0],[0.15,0.4],[-0.15,0.4]],"depth_m":0.03'
    smooth = bool(args.get("smooth", False))
    outline = _dedupe(_points(args.get("outline"), "outline", 2, 3, example), True)
    raw_holes = args.get("holes") or []
    if not isinstance(raw_holes, list) or len(raw_holes) > 16:
        raise _error("holes precisa ser uma lista de até 16 contornos.")
    holes = [
        _dedupe(_points(h, f"holes[{i}]", 2, 3, example), True) for i, h in enumerate(raw_holes)
    ]
    if smooth:
        outline = _catmull(outline, 6, closed=True)
        holes = [_catmull(h, 6, closed=True) for h in holes]
    for label, loop in [("outline", outline)] + [(f"holes[{i}]", h) for i, h in enumerate(holes)]:
        if len(loop) < 3:
            raise _error(f"{label} precisa de ao menos 3 pontos distintos.", f"Ex.: {example}")
        if _crosses_itself(loop):
            raise _error(
                f"{label} cruza a si mesmo.",
                "Liste os pontos na ordem do contorno, sem pular de um lado para o outro.",
            )
    depth = _opt(args.get("depth_m"), "depth_m", 0.0001, 100.0)
    if depth is None:
        raise _error("Falta depth_m, a espessura da extrusão em metros.", f"Ex.: {example}")
    axis = str(args.get("axis", "z")).lower()
    if axis not in AXES:
        raise _error("axis precisa ser x, y ou z.")
    # O contorno é lido de frente: em y, [x, z]; em x, [y, z]; em z, [x, y] visto de cima.
    place = {
        "z": lambda u, v, w: (u, v, w),
        "y": lambda u, v, w: (u, w, v),
        "x": lambda u, v, w: (w, u, v),
    }[axis]

    edges = []
    for loop in [outline] + holes:
        verts = [bm.verts.new(place(u, v, -depth / 2)) for u, v in loop]
        edges += [bm.edges.new((verts[i], verts[(i + 1) % len(verts)])) for i in range(len(verts))]
    if holes:
        bmesh.ops.triangle_fill(bm, edges=edges, use_beauty=True, use_dissolve=False)
    else:
        bm.faces.new([v for v in bm.verts])
    if not bm.faces:
        raise _error("O contorno não fechou uma face.", "Confira se os holes ficam dentro do outline.")
    rim = list(edges)
    out = bmesh.ops.extrude_face_region(bm, geom=list(bm.faces))
    moved = [g for g in out["geom"] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=moved, vec=place(0.0, 0.0, depth))
    moved_set = set(moved)
    rim += [
        e
        for e in out["geom"]
        if isinstance(e, bmesh.types.BMEdge)
        and all(v in moved_set for v in e.verts)
        and any(len(f.verts) == 4 and not all(v in moved_set for v in f.verts) for f in e.link_faces)
    ]
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bevel = tools._num(args.get("bevel_m"), "bevel_m", 0.0, 1.0, 0.0)
    if bevel:
        bevel = min(bevel, depth * 0.49)
        # Quina vertical viva também leva o chanfro; contorno curvo, só a borda.
        corners = [
            e
            for e in bm.edges
            if e not in set(rim)
            and len(e.link_faces) == 2
            and e.calc_face_angle(0.0) > math.radians(SHARP_ANGLE_DEG)
        ]
        bmesh.ops.bevel(
            bm,
            geom=[e for e in rim if e.is_valid] + corners,
            offset=bevel,
            offset_type="OFFSET",
            segments=3,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )


# ------------------------------------------------------------------ sweep


def _per_point(value, label, count, low, high, default):
    if value is None:
        value = default
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        value = [value] * count
    if not isinstance(value, list) or len(value) < 2:
        raise _error(f"{label} precisa ser um número ou uma lista com um valor por ponto do path.")
    values = [tools._num(v, label, low, high) for v in value]
    if len(values) == count:
        return values
    # Lista menor que o path (ex.: [início, fim]) é esticada ao longo dele.
    out = []
    for i in range(count):
        t = i / (count - 1) * (len(values) - 1)
        k = min(int(t), len(values) - 2)
        out.append(values[k] + (values[k + 1] - values[k]) * (t - k))
    return out


def _build_sweep(bm, args):
    example = '"path":[[0.1,0,0.2],[0.2,0,0.25],[0.2,0,0.05]],"radius_m":0.01'
    closed = bool(args.get("closed", False))
    path = _dedupe(_points(args.get("path"), "path", 3, 2, example), closed)
    if len(path) < (3 if closed else 2):
        raise _error("path precisa de pontos distintos.", f"Ex.: {example}")
    section = args.get("section_m")
    if section is not None:
        if not isinstance(section, list) or len(section) != 2:
            raise _error("section_m precisa ser [largura, altura] em metros.")
        section = [tools._num(v, "section_m", 0.0001, 10.0) for v in section]
    base = 1.0 if section else 0.01
    radii = _per_point(args.get("radius_m"), "radius_m", len(path), 0.0001, 10.0, base)
    if section and args.get("radius_m") is not None:
        top = max(radii)
        radii = [r / top for r in radii]  # com section_m, radius_m só afina
    if args.get("smooth", True) and len(path) > 2:
        dense = _catmull([p + (r,) for p, r in zip(path, radii)], 8, closed)
    else:
        dense = [p + (r,) for p, r in zip(path, radii)]
    points = [Vector(p[:3]) for p in dense]
    radii = [max(1e-5, p[3]) for p in dense]
    count = len(points)

    segments = _segments(args, 20)
    if section:
        half_w, half_h = section[0] / 2, section[1] / 2
        corner = min(half_w, half_h) * 0.35
        shape = []
        for cx, cy, start in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
            for k in range(4):
                a = math.radians(start + 30 * k)
                shape.append(
                    (
                        cx * (half_w - corner) + corner * math.cos(a),
                        cy * (half_h - corner) + corner * math.sin(a),
                    )
                )
    else:
        shape = [
            (math.cos(2 * math.pi * k / segments), math.sin(2 * math.pi * k / segments))
            for k in range(segments)
        ]

    tangents = []
    for i in range(count):
        before = points[i - 1] if closed or i > 0 else points[i]
        after = points[(i + 1) % count] if closed or i + 1 < count else points[i]
        a = (points[i] - before).normalized() if before != points[i] else Vector()
        b = (after - points[i]).normalized() if after != points[i] else Vector()
        tangent = a + b
        if tangent.length < 1e-6:
            raise _error(f"path volta sobre si mesmo no ponto {i}.", "Abra a curva com um ponto a mais.")
        tangents.append(tangent.normalized())
    # Transporte paralelo: o quadro acompanha a curva sem torcer. A referência é o Z do mundo,
    # então a "altura" de section_m aponta para cima num trecho horizontal.
    ref = Vector((0, 0, 1)) if abs(tangents[0].z) < 0.95 else Vector((0, 1, 0))
    side = tangents[0].cross(ref).normalized()
    sides = [side]
    for i in range(1, count):
        side = tangents[i - 1].rotation_difference(tangents[i]) @ side
        sides.append((side - tangents[i] * side.dot(tangents[i])).normalized())
    if closed:
        last = tangents[-1].rotation_difference(tangents[0]) @ sides[-1]
        twist = math.atan2(last.cross(sides[0]).dot(tangents[0]), last.dot(sides[0]))
        sides = [
            Matrix.Rotation(twist * i / count, 3, tangents[i]) @ s for i, s in enumerate(sides)
        ]
    rings = []
    for i in range(count):
        up = sides[i].cross(tangents[i]).normalized()
        ring = [
            bm.verts.new(points[i] + (sides[i] * u + up * v) * radii[i]) for u, v in shape
        ]
        rings.append(ring)
    cap = str(args.get("cap", "round")).lower()
    if cap not in {"round", "flat"}:
        raise _error("cap precisa ser round ou flat.")
    if not closed and cap == "round" and not section:
        for end, sign in ((0, -1), (-1, 1)):
            extra = []
            for k in range(1, 4):
                a = math.radians(30 * k)
                centre = points[end] + tangents[end] * sign * radii[end] * math.sin(a)
                if k == 3:
                    extra.append([bm.verts.new(centre)])
                else:
                    extra.append(
                        [
                            bm.verts.new(centre + (v.co - points[end]) * math.cos(a))
                            for v in rings[end]
                        ]
                    )
            if sign < 0:
                rings = extra[::-1] + rings
            else:
                rings = rings + extra
    _skin(bm, rings, closed_path=closed)
    if not closed:
        for ring in (rings[0], rings[-1]):
            if len(ring) > 2:
                bm.faces.new(ring)


# ------------------------------------------------------------------ loft


def _build_loft(bm, args):
    example = (
        '"sections":[{"at_m":0.4,"size_m":[0.44,0.42],"round":0.3},'
        '{"at_m":0.46,"size_m":[0.46,0.44],"round":0.4}]'
    )
    raw = args.get("sections")
    if not isinstance(raw, list) or not 2 <= len(raw) <= 32:
        raise _error("sections precisa de 2 a 32 seções.", f"Ex.: {example}")
    axis = str(args.get("axis", "z")).lower()
    if axis not in AXES:
        raise _error("axis precisa ser x, y ou z.")
    rows = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise _error(f"sections[{index}] precisa ser um objeto.", f"Ex.: {example}")
        unknown = sorted(set(item) - {"at_m", "size_m", "center_m", "round", "twist_deg"})
        if unknown:
            raise _error(
                f"sections[{index}] tem campo desconhecido: {', '.join(unknown)}.",
                f"Use at_m, size_m, center_m, round, twist_deg. Ex.: {example}",
            )
        at = _opt(item.get("at_m"), f"sections[{index}].at_m", -100.0, 100.0)
        if at is None or item.get("size_m") is None:
            raise _error(f"sections[{index}] precisa de at_m e size_m.", f"Ex.: {example}")
        size = _points([item["size_m"]], f"sections[{index}].size_m", 2, 1, example)[0]
        if min(size) <= 0:
            raise _error(f"sections[{index}].size_m precisa ser positivo.")
        centre = _points(
            [item.get("center_m", [0.0, 0.0])], f"sections[{index}].center_m", 2, 1, example
        )[0]
        rows.append(
            (
                at,
                centre[0],
                centre[1],
                size[0],
                size[1],
                tools._num(item.get("round"), f"sections[{index}].round", 0.0, 1.0, 1.0),
                math.radians(
                    tools._num(item.get("twist_deg"), f"sections[{index}].twist_deg", -720.0, 720.0, 0.0)
                ),
            )
        )
    steps = [b[0] - a[0] for a, b in zip(rows, rows[1:])]
    if not (all(s > 1e-6 for s in steps) or all(s < -1e-6 for s in steps)):
        raise _error("at_m das sections precisa crescer (ou decrescer) sem repetir.")
    if args.get("smooth", True) and len(rows) > 2:
        tangents = []
        for i in range(len(rows)):
            lo, hi = max(0, i - 1), min(len(rows) - 1, i + 1)
            span = rows[hi][0] - rows[lo][0]
            slope = [(b - a) / span for a, b in zip(rows[lo], rows[hi])]
            for c in range(1, 7):
                left = (rows[i][c] - rows[lo][c]) if i > lo else 0.0
                right = (rows[hi][c] - rows[i][c]) if hi > i else 0.0
                # Monotônica: tamanho nunca passa do valor pedido em nenhuma seção.
                if 0 < i < len(rows) - 1 and left * right <= 0:
                    slope[c] = 0.0
            tangents.append(slope)
        dense = []
        for i in range(len(rows) - 1):
            h = rows[i + 1][0] - rows[i][0]
            for k in range(6):
                t = k / 6
                h00, h10 = 2 * t**3 - 3 * t**2 + 1, t**3 - 2 * t**2 + t
                h01, h11 = -2 * t**3 + 3 * t**2, t**3 - t**2
                dense.append(
                    (rows[i][0] + h * t,)
                    + tuple(
                        h00 * rows[i][c]
                        + h10 * h * tangents[i][c]
                        + h01 * rows[i + 1][c]
                        + h11 * h * tangents[i + 1][c]
                        for c in range(1, 7)
                    )
                )
        dense.append(rows[-1])
        rows = dense
    place = {
        "z": lambda u, v, w: (u, v, w),
        "y": lambda u, v, w: (u, w, v),
        "x": lambda u, v, w: (w, u, v),
    }[axis]
    segments = max(8, _segments(args, 40)) // 4 * 4
    rings = []
    for at, cx, cy, width, depth, roundness, twist in rows:
        # Superelipse: round 1 é elipse, round 0 é quase um retângulo (expoente 10).
        exponent = 2.0 / (2.0 + 8.0 * (1.0 - max(0.0, min(1.0, roundness))) ** 2)
        ring = []
        for k in range(segments):
            a = 2 * math.pi * k / segments
            c, s = math.cos(a), math.sin(a)
            u = math.copysign(abs(c) ** exponent, c) * max(width, 1e-5) / 2
            v = math.copysign(abs(s) ** exponent, s) * max(depth, 1e-5) / 2
            ring.append(
                bm.verts.new(
                    place(
                        cx + u * math.cos(twist) - v * math.sin(twist),
                        cy + u * math.sin(twist) + v * math.cos(twist),
                        at,
                    )
                )
            )
        rings.append(ring)
    _skin(bm, rings)
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1])


BUILDERS = {
    "lathe": _build_lathe,
    "extrude": _build_extrude,
    "sweep": _build_sweep,
    "loft": _build_loft,
}
KIND_FIELDS = {
    "lathe": {"profile", "height_m", "wall_m", "smooth", "segments"},
    "extrude": {"outline", "holes", "depth_m", "axis", "bevel_m", "smooth"},
    "sweep": {"path", "radius_m", "section_m", "closed", "cap", "smooth", "segments"},
    "loft": {"sections", "axis", "smooth", "segments"},
}
COMMON_FIELDS = {"kind", "name", "location_m", "rotation_deg", "rest_on", "parent", "material"}


def _finish_normals(bm, angle_deg=SHARP_ANGLE_DEG):
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    limit = math.radians(angle_deg)
    for face in bm.faces:
        face.smooth = True
    for edge in bm.edges:
        edge.smooth = len(edge.link_faces) == 2 and edge.calc_face_angle(0.0) <= limit


def _open_edges(mesh):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    count = sum(1 for e in bm.edges if len(e.link_faces) != 2)
    volume = abs(bm.calc_volume()) if count == 0 else None
    bm.free()
    return count, volume


def _describe(obj):
    width, depth, height = obj.dimensions
    centre = obj.matrix_world.translation
    f = tools._fmt
    return (
        f"{f(width)} × {f(depth)} × {f(height)} m, "
        f"centro ({f(centre.x)}, {f(centre.y)}, {f(centre.z)})"
    )


def _material(name):
    if name is None:
        return None
    mat = bpy.data.materials.get(name) if isinstance(name, str) else None
    if mat is None:
        known = sorted(m.name for m in bpy.data.materials if tools.MAT_NAME_RE.match(m.name))
        raise tools.ToolError(
            "MATERIAL_NOT_FOUND",
            f"Material {name} não existe.",
            ("Existentes: " + ", ".join(known) + ".") if known else "Crie antes com create_material.",
        )
    return mat


def tool_add_shape(args):
    kind = args.get("kind")
    if kind not in BUILDERS:
        raise _error(
            f"kind precisa ser um de {', '.join(SHAPE_KINDS)}.",
            "lathe: peça redonda por perfil; extrude: chapa por contorno; sweep: tubo por "
            "caminho; loft: corpo por seções.",
        )
    allowed = COMMON_FIELDS | KIND_FIELDS[kind]
    given = {key: value for key, value in args.items() if value is not None}
    tools._reject_unknown(given, allowed, f"Esses são os campos do kind {kind}.")
    name = tools._check_name(given.get("name"))
    if bpy.data.objects.get(name) is not None:
        raise tools.ToolError(
            "OBJECT_EXISTS",
            f"Já existe um objeto chamado {name}.",
            "Para refazer a forma, chame delete_object e crie de novo; para mover, set_transform.",
        )
    material = _material(given.get("material"))
    location = tools._vec(given["location_m"], "location_m") if "location_m" in given else None
    rotation = tools._vec(given.get("rotation_deg", [0, 0, 0]), "rotation_deg")
    parent_name = given.get("rest_on") or given.get("parent")
    if parent_name is not None:
        tools._lookup(parent_name)

    before = scene.snapshot_state()
    bm = bmesh.new()
    try:
        BUILDERS[kind](bm, given)
        if len(bm.verts) > MAX_SHAPE_VERTS:
            raise _error(f"A forma passou de {MAX_SHAPE_VERTS} vértices.", "Reduza segments.")
        _finish_normals(bm)
        xs = [v.co for v in bm.verts]
        lo = Vector([min(c[i] for c in xs) for i in range(3)])
        hi = Vector([max(c[i] for c in xs) for i in range(3)])
        centre = (lo + hi) / 2
        bmesh.ops.translate(bm, verts=list(bm.verts), vec=-centre)
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
    finally:
        bm.free()
    obj = bpy.data.objects.new(name, mesh)
    scene.ensure_collection().objects.link(obj)
    if material is not None:
        mesh.materials.append(material)
    obj.rotation_euler = [math.radians(v) for v in rotation]
    obj.location = centre if location is None else location
    if given.get("rest_on"):
        _, obj.location = tools._rest_location(
            obj,
            given["rest_on"],
            x=None if location is None else location[0],
            y=None if location is None else location[1],
        )
    if parent_name is not None:
        tools._parent(obj, parent_name)
    scene.select_only(obj)
    bpy.context.view_layer.update()
    open_edges, volume = _open_edges(mesh)
    changed = scene.diff_state(before, scene.snapshot_state())
    scene.bump()
    tris = scene.triangles(obj)
    summary = f"{name} modelado ({kind}): {_describe(obj)}, {tris} tris."
    if given.get("rest_on"):
        summary += f" Apoiado em {given['rest_on']}."
    if open_edges:
        summary += f" Atenção: {open_edges} arestas abertas; a malha não é fechada."
    return {
        "summary": summary,
        "data": {
            "name": name,
            "kind": kind,
            "tris": tris,
            "watertight": open_edges == 0,
            "volume_m3": round(volume, 8) if volume is not None else None,
            "bbox_world": tools._bbox_world(obj),
            "parent": parent_name,
        },
        "changed": changed,
    }


# ------------------------------------------------------------------ boolean


def _mesh_object(name, label="object"):
    if not isinstance(name, str):
        raise _error(f"{label} precisa ser o nome SN_* de um objeto.")
    obj = tools._lookup(name)
    if obj.type != "MESH" or obj.data is None:
        raise _error(f"{name} não é um mesh.")
    return obj


def _no_keys(obj, what):
    if obj.data.shape_keys is not None:
        raise tools.ToolError(
            "UNSUPPORTED",
            f"{obj.name} tem shape keys; {what} destruiria a animação do rosto.",
            "Use uma peça separada em vez de cortar esta malha.",
        )


def _own_mesh(obj):
    if obj.data.users > 1:
        obj.data = obj.data.copy()


def tool_boolean_op(args):
    tools._reject_unknown(
        args, {"object", "cutter", "operation", "keep_cutter"}, "object é a peça que fica."
    )
    obj = _mesh_object(args.get("object"))
    cutter = _mesh_object(args.get("cutter"), "cutter")
    if obj is cutter:
        raise _error("object e cutter precisam ser peças diferentes.")
    operation = str(args.get("operation", "difference")).upper()
    if operation not in {"DIFFERENCE", "UNION", "INTERSECT"}:
        raise _error("operation precisa ser difference, union ou intersect.")
    _no_keys(obj, "a booleana")
    a, b = tools._bbox_world(obj), tools._bbox_world(cutter)
    if any(a["max"][i] < b["min"][i] or b["max"][i] < a["min"][i] for i in range(3)):
        raise _error(
            f"{cutter.name} não encosta em {obj.name}: a booleana não faria nada.",
            f"{obj.name} vai de {a['min']} a {a['max']}; {cutter.name}, de {b['min']} a {b['max']}. "
            "Mova o cutter com set_transform para atravessar a peça.",
        )
    before = scene.snapshot_state()
    _, volume_before = _open_edges(obj.data)
    backup = obj.data.copy()
    _own_mesh(obj)
    modifier = obj.modifiers.new("SN_Boolean", "BOOLEAN")
    modifier.operation = operation
    modifier.solver = "EXACT"
    modifier.object = cutter
    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()
    # Só a booleana é assada: os outros modificadores da peça continuam editáveis.
    others = [(m, m.show_viewport) for m in obj.modifiers if m != modifier]
    for m, _ in others:
        m.show_viewport = False
    try:
        depsgraph.update()
        result = bpy.data.meshes.new_from_object(
            obj.evaluated_get(depsgraph), preserve_all_data_layers=True, depsgraph=depsgraph
        )
    finally:
        for m, shown in others:
            m.show_viewport = shown
        obj.modifiers.remove(modifier)
    bm = bmesh.new()
    bm.from_mesh(result)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-6)
    _finish_normals(bm)
    # Caixas que só se encostavam saem soldadas, com três faces na mesma quina, e a sombra da
    # vista risca a tela inteira. Soltas, voltam a ser as peças vizinhas que eram.
    bmesh.ops.split_edges(bm, edges=[e for e in bm.edges if len(e.link_faces) > 2])
    bm.to_mesh(result)
    faces = len(bm.faces)
    bm.free()
    open_edges, volume = _open_edges(result)
    same = (
        volume_before is not None
        and volume is not None
        and abs(volume - volume_before) <= max(volume_before, 1e-12) * 1e-6
    )
    if faces == 0 or same:
        bpy.data.meshes.remove(result)
        obj.data = backup
        raise tools.ToolError(
            "EMPTY_RESULT",
            f"{operation} de {cutter.name} em {obj.name} "
            + ("apagaria a peça inteira." if faces == 0 else "não mudou o volume."),
            "A cena ficou como estava. Confira posição e tamanho do cutter no digest.",
        )
    name = obj.data.name
    old = obj.data
    obj.data = result
    for mesh in (old, backup):
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)
    result.name = name
    cutter_name = cutter.name
    if not args.get("keep_cutter", False):
        for child in list(cutter.children):
            tools._parent(child, None)
        data = cutter.data
        bpy.data.objects.remove(cutter, do_unlink=True)
        if data.users == 0:
            bpy.data.meshes.remove(data)
    scene.select_only(obj)
    bpy.context.view_layer.update()
    changed = scene.diff_state(before, scene.snapshot_state())
    tools._mark_modified(changed, obj.name)
    scene.bump()
    summary = f"{operation.lower()} de {cutter_name} em {obj.name}: {scene.triangles(obj)} tris"
    if volume is not None and volume_before:
        summary += f", volume {100 * (volume / volume_before - 1):+.1f}%"
    # Peça que já era aberta (parede, folha) não ficou pior com o corte.
    summary += f"; {open_edges} arestas abertas." if open_edges and volume_before is not None else "."
    return {
        "summary": summary,
        "data": {
            "object": obj.name,
            "operation": operation.lower(),
            "tris": scene.triangles(obj),
            "watertight": open_edges == 0,
            "volume_before_m3": volume_before,
            "volume_after_m3": volume,
            "cutter_removed": not args.get("keep_cutter", False),
        },
        "changed": changed,
    }


# ------------------------------------------------------------------ edit_faces


def _select_faces(bm, obj, faces):
    if not isinstance(faces, dict) or not (
        faces.get("normal") is not None or faces.get("bbox_min") is not None
    ):
        raise _error(
            "faces precisa de normal ou bbox_min/bbox_max (coordenadas do mundo).",
            'Ex.: "faces":{"normal":[0,0,1]} pega o topo.',
        )
    if (faces.get("bbox_min") is None) != (faces.get("bbox_max") is None):
        raise _error("Envie bbox_min e bbox_max juntos.")
    normal = None
    if faces.get("normal") is not None:
        normal = Vector(tools._vec(faces["normal"], "faces.normal"))
        if normal.length < 1e-9:
            raise _error("faces.normal não pode ser zero.")
        normal.normalize()
    cosine = math.cos(
        math.radians(tools._num(faces.get("tolerance_deg"), "faces.tolerance_deg", 0.0, 180.0, 15.0))
    )
    lo = hi = None
    if faces.get("bbox_min") is not None:
        lo = tools._vec(faces["bbox_min"], "faces.bbox_min")
        hi = tools._vec(faces["bbox_max"], "faces.bbox_max")
    matrix = obj.matrix_world
    normal_matrix = matrix.to_3x3().inverted().transposed()
    picked = []
    for face in bm.faces:
        if lo is not None:
            centre = matrix @ face.calc_center_median()
            if not all(lo[i] <= centre[i] <= hi[i] for i in range(3)):
                continue
        if normal is not None and (normal_matrix @ face.normal).normalized().dot(normal) < cosine:
            continue
        picked.append(face)
    if not picked:
        raise tools.ToolError(
            "EMPTY_SELECTION",
            "Nenhuma face corresponde ao seletor.",
            "Ajuste normal/tolerância ou bbox; confira dimensões e centro no digest.",
        )
    return picked


def tool_edit_faces(args):
    tools._reject_unknown(
        args,
        {"object", "faces", "op", "amount_m", "scale", "segments"},
        "op: extrude, inset, bevel, scale, subdivide ou delete.",
    )
    obj = _mesh_object(args.get("object"))
    _no_keys(obj, "editar faces")
    op = args.get("op")
    if op not in {"extrude", "inset", "bevel", "scale", "subdivide", "delete"}:
        raise _error("op precisa ser extrude, inset, bevel, scale, subdivide ou delete.")
    amount = _opt(args.get("amount_m"), "amount_m", -10.0, 10.0)
    factor = _opt(args.get("scale"), "scale", 0.0, 10.0)
    if op in {"extrude", "inset", "bevel"} and not amount:
        raise _error(f"{op} precisa de amount_m em metros, diferente de zero.")
    if op in {"inset", "bevel"} and amount < 0:
        raise _error(f"{op} precisa de amount_m positivo.")
    if op == "scale" and factor is None:
        raise _error("scale precisa do campo scale (1 = igual, 0,8 = afina a face).")
    segments = tools._int(args.get("segments"), "segments", 1, 12, 3)

    before = scene.snapshot_state()
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        faces = _select_faces(bm, obj, args.get("faces"))
        count = len(faces)
        total = len(bm.faces)
        if op == "delete" and count == total:
            raise _error("Isso apagaria todas as faces.", "Use delete_object para remover a peça.")

        def rescale(target):
            if factor is None:
                return
            verts = {v for f in target for v in f.verts}
            centre = sum((v.co for v in verts), Vector()) / len(verts)
            for v in verts:
                v.co = centre + (v.co - centre) * factor

        if op == "extrude":
            normal = sum((f.normal * f.calc_area() for f in faces), Vector())
            if normal.length < 1e-9:
                raise _error(
                    "As faces escolhidas apontam para lados opostos.",
                    "Restrinja com normal ou bbox para extrudar um lado só.",
                )
            normal.normalize()
            out = bmesh.ops.extrude_face_region(bm, geom=faces)
            fresh = [g for g in out["geom"] if isinstance(g, bmesh.types.BMFace)]
            # A região antiga fica no miolo e quebraria a malha fechada.
            bmesh.ops.delete(bm, geom=[f for f in faces if f.is_valid], context="FACES")
            verts = {v for f in fresh for v in f.verts}
            bmesh.ops.translate(bm, verts=list(verts), vec=normal * amount)
            rescale(fresh)
        elif op == "inset":
            bmesh.ops.inset_region(bm, faces=faces, thickness=amount, use_even_offset=True)
        elif op == "bevel":
            chosen = set(faces)
            rim = [
                e
                for e in {e for f in faces for e in f.edges}
                if len(e.link_faces) == 2 and sum(f in chosen for f in e.link_faces) == 1
            ]
            if not rim:
                raise _error("A seleção não tem borda para chanfrar.")
            bmesh.ops.bevel(
                bm, geom=rim, offset=amount, offset_type="OFFSET", segments=segments,
                profile=0.5, affect="EDGES", clamp_overlap=True,
            )
        elif op == "scale":
            rescale(faces)
        elif op == "subdivide":
            bmesh.ops.subdivide_edges(
                bm, edges=list({e for f in faces for e in f.edges}), cuts=segments, use_grid_fill=True
            )
        else:
            bmesh.ops.delete(bm, geom=faces, context="FACES")
        if op != "delete":
            _finish_normals(bm)
        _own_mesh(obj)
        bm.to_mesh(obj.data)
    finally:
        bm.free()
    obj.data.update()
    scene.select_only(obj)
    bpy.context.view_layer.update()
    open_edges, _ = _open_edges(obj.data)
    changed = scene.diff_state(before, scene.snapshot_state())
    tools._mark_modified(changed, obj.name)
    scene.bump()
    summary = (
        f"{op} em {count} de {total} faces de {obj.name}: {_describe(obj)}, "
        f"{scene.triangles(obj)} tris."
    )
    if open_edges:
        summary += f" A malha tem {open_edges} arestas abertas."
    return {
        "summary": summary,
        "data": {
            "object": obj.name,
            "op": op,
            "faces": count,
            "tris": scene.triangles(obj),
            "watertight": open_edges == 0,
            "bbox_world": tools._bbox_world(obj),
        },
        "changed": changed,
    }


# ------------------------------------------------------------------ duplicate


SIDES = {"L": "R", "R": "L", "E": "D", "D": "E", "Esq": "Dir", "Dir": "Esq", "Esquerda": "Direita", "Direita": "Esquerda", "Esquerdo": "Direito", "Direito": "Esquerdo"}


def _other_side(name):
    """SN_BracoL espelhado é SN_BracoR, e não SN_BracoL_2; None se o nome não diz o lado."""
    found = re.match(r"^(SN_.*[a-z0-9_])(L|R|E|D|Esq|Dir|Esquerd[oa]|Direit[oa])$", name)
    other = found and found[1] + SIDES[found[2]]
    return other if other and bpy.data.objects.get(other) is None else None


def tool_duplicate_object(args):
    names = tools.names_in(args.get("object"))
    if not isinstance(names, list):
        return _duplicate(args)
    names = list(dict.fromkeys(names)) if all(isinstance(n, str) for n in names) else []
    if not 1 <= len(names) <= 64:
        raise _error("object é um nome SN_* ou uma lista de 1 a 64 nomes.")
    for name in names:  # confere todas antes de copiar a primeira
        _mesh_object(name)
    made = []
    try:
        for name in names:
            made.append(_duplicate({**args, "object": name}))
    except tools.ToolError:
        for done in made:  # a lista inteira ou nada
            for created in done["data"]["created"]:
                tools.tool_delete_object({"object": created})
        raise
    created = [n for done in made for n in done["data"]["created"]]
    return {
        "summary": f"{len(names)} peças copiadas ({args.get('mode')}): {', '.join(created)}.",
        "data": {"object": names[0], "objects": names, "mode": args.get("mode"), "created": created},
        "changed": {key: list(dict.fromkeys(n for done in made for n in done["changed"][key])) for key in ("added", "modified", "removed")},
    }


def _duplicate(args):
    tools._reject_unknown(
        args,
        {"object", "mode", "count", "offset_m", "axis", "center_m", "angle_deg"},
        "mode: mirror, radial ou linear.",
    )
    source = _mesh_object(args.get("object"))
    mode = args.get("mode")
    whole = "meshloom_vehicle" in source or "meshloom_set" in source
    if whole and mode == "mirror":
        raise _error("Conjunto montado não se espelha: placa, letreiro e volante sairiam trocados.", "Use mode linear ou radial.")
    if mode not in {"mirror", "radial", "linear"}:
        raise _error(
            "mode precisa ser mirror, radial ou linear.",
            'Quatro pernas: {"object":"SN_Perna","mode":"mirror","axis":"xy"}.',
        )
    axis = str(args.get("axis", "z" if mode == "radial" else "x")).lower()
    centre = Vector(tools._vec(args.get("center_m", [0.0, 0.0, 0.0]), "center_m"))
    bpy.context.view_layer.update()
    world = source.matrix_world.copy()
    transforms = []
    if mode == "mirror":
        options = {
            "x": [(-1, 1, 1)],
            "y": [(1, -1, 1)],
            "z": [(1, 1, -1)],
            "xy": [(-1, 1, 1), (1, -1, 1), (-1, -1, 1)],
        }
        if axis not in options:
            raise _error("No mirror, axis precisa ser x, y, z ou xy (xy faz as 4 posições).")
        for signs in options[axis]:
            transforms.append(
                Matrix.Translation(centre)
                @ Matrix.Diagonal(Vector(signs)).to_4x4()
                @ Matrix.Translation(-centre)
            )
    else:
        if args.get("count") is None:
            raise _error("Falta count: o total de peças, já contando a original.")
        count = tools._int(args["count"], "count", 2, 64)
        if mode == "radial":
            if axis not in AXES:
                raise _error("No radial, axis precisa ser x, y ou z.")
            sweep = tools._num(args.get("angle_deg"), "angle_deg", -360.0, 360.0, 360.0)
            step = sweep / count if abs(abs(sweep) - 360.0) < 1e-6 else sweep / (count - 1)
            for i in range(1, count):
                transforms.append(
                    Matrix.Translation(centre)
                    @ Matrix.Rotation(math.radians(step * i), 4, axis.upper())
                    @ Matrix.Translation(-centre)
                )
        else:
            if "offset_m" not in args:
                raise _error("linear precisa de offset_m [x,y,z] entre uma peça e a próxima.")
            offset = Vector(tools._vec(args["offset_m"], "offset_m"))
            if offset.length < 1e-6:
                raise _error("offset_m não pode ser zero: as cópias ficariam sobrepostas.")
            transforms = [Matrix.Translation(offset * i) for i in range(1, count)]
    origin = world.translation
    if any(((t @ world).translation - origin).length < 1e-5 for t in transforms):
        raise _error(
            "A cópia cairia em cima da original.",
            f"{source.name} está no plano/eixo da cópia, em {[round(v, 4) for v in origin]}. "
            "Mova a peça para fora do centro ou ajuste center_m.",
        )

    before = scene.snapshot_state()
    coll = scene.ensure_collection()
    base = re.sub(r"_?\d+$", "", source.name)
    names = []
    index = 2
    for transform in transforms:
        if whole:
            from . import assembly, vehicles

            if "meshloom_set" in source:
                while bpy.data.objects.get(f"{base}_{index}") is not None:
                    index += 1
                names.append(assembly.copy(source, f"{base}_{index}", transform @ world).name)
            else:
                names.append(vehicles.copy_vehicle(source, transform @ world).name)
            continue
        while bpy.data.objects.get(f"{base}_{index}") is not None:
            index += 1
        label = (_other_side(source.name) if mode == "mirror" and axis == "x" else None) or f"{base}_{index}"
        copy = source.copy()
        copy.data = source.data.copy()
        copy.animation_data_clear()
        copy.name = label
        copy.data.name = copy.name
        coll.objects.link(copy)
        target = transform @ world
        if transform.determinant() < 0:
            # Espelho assado na malha: escala negativa inverte normal no GLB e na física.
            flip = Matrix.Diagonal(Vector((-1, 1, 1))).to_4x4()
            copy.data.transform(flip)
            copy.data.flip_normals()
            target = target @ flip
        copy.parent = source.parent
        copy.matrix_parent_inverse = source.matrix_parent_inverse.copy()
        copy.matrix_world = target
        names.append(copy.name)
    bpy.context.view_layer.update()
    changed = scene.diff_state(before, scene.snapshot_state())
    scene.bump()
    where = "; ".join(
        f"{n} ({', '.join(tools._fmt(v) for v in bpy.data.objects[n].matrix_world.translation)})"
        for n in names[:8]
    )
    return {
        "summary": f"{source.name} copiado {len(names)}× ({mode}): {where}.",
        "data": {"object": source.name, "mode": mode, "created": names},
        "changed": changed,
    }


# ------------------------------------------------------------------ export


def export_dir():
    base = os.environ.get("MESHLOOM_STATE_DIR") or os.path.join(os.path.expanduser("~"), ".meshloom")
    path = os.path.join(base, "exports")
    os.makedirs(path, exist_ok=True)
    return path


def _glb_stats(path):
    """Lê o GLB do disco: a prova do arquivo é o arquivo, não o objeto que o originou."""
    with open(path, "rb") as fh:
        magic, version, length = struct.unpack("<4sII", fh.read(12))
        if magic != b"glTF" or length != os.path.getsize(path):
            raise ValueError("cabeçalho GLB inválido")
        size, _ = struct.unpack("<I4s", fh.read(8))
        doc = json.loads(fh.read(size))
    tris = 0
    accessors = doc.get("accessors", [])
    for mesh in doc.get("meshes", []):
        for prim in mesh["primitives"]:
            ref = prim.get("indices", prim["attributes"]["POSITION"])
            tris += accessors[ref]["count"] // 3
    return {
        "tris": tris,
        "meshes": len(doc.get("meshes", [])),
        "materials": [m.get("name") for m in doc.get("materials", [])],
        "animations": len(doc.get("animations", [])),
    }


def _with_ribbons(chosen, fmt):
    """Troca o cabelo em fios por fitas na exportação: GLB, FBX e OBJ não guardam Curves."""
    if fmt == "blend":
        return chosen, []
    from . import hair

    strands = {o for o in chosen if o.type == "CURVES"}
    for o in chosen:
        if o.type == "ARMATURE":
            strands |= {c for c in o.children if c.type == "CURVES" and not c.hide_render}
    chosen = [o for o in chosen if o.type != "CURVES"]
    if fmt == "stl":
        return chosen, []
    made = []
    for source in sorted(strands, key=lambda o: o.name):
        verts, faces = hair.ribbons(source)
        mesh = bpy.data.meshes.new(source.name + "_Fitas")
        mesh.from_pydata(verts.tolist(), [], faces.tolist())
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
        for slot in source.material_slots:
            mesh.materials.append(slot.material)
        obj = bpy.data.objects.new(source.name + "_Fitas", mesh)
        scene.ensure_collection().objects.link(obj)
        rig = source.parent
        if rig is not None and rig.type == "ARMATURE":
            obj.parent = rig
            obj.vertex_groups.new(name=source.parent_bone or "head").add(range(len(verts)), 1.0, "REPLACE")
            obj.modifiers.new("Meshloom_Armature", "ARMATURE").object = rig
        else:
            obj.matrix_world = source.matrix_world
        made.append(obj)
    bpy.context.view_layer.update()
    return chosen + made, made


def tool_export_model(args):
    tools._reject_unknown(args, {"objects", "filename", "format"}, "O arquivo vai para a pasta exports.")
    fmt = str(args.get("format", "glb")).lower()
    if fmt not in EXPORT_FORMATS:
        raise _error(f"format precisa ser um de {', '.join(EXPORT_FORMATS)}.")
    names = args.get("objects")
    if names is None:
        chosen = [o for o in scene.meshloom_objects() if o.type in {"MESH", "ARMATURE", "EMPTY", "CURVES"} and not o.get("meshloom_env")]  # o fundo do estúdio não é peça
    else:
        if not isinstance(names, list) or not names:
            raise _error("objects precisa ser uma lista de nomes SN_*.")
        chosen = [tools._lookup(n) for n in names]
        # Pessoa e animal são um conjunto: pedir o nome leva esqueleto, roupa e peças.
        from . import animals, people

        for o in list(chosen):
            top = people.person_rig(o) if "meshloom_human" in o or "meshloom_look" in o else animals.animal_root(o)
            if top is None and o.children:  # carro com as rodas, mapa com as peças
                top = o
            if top is not None:
                chosen += [c for c in (top, *top.children_recursive) if c not in chosen and not c.hide_render]
    if not any(o.type == "MESH" for o in chosen):
        raise _error("Não há malha para exportar.", "Modele algo antes ou confira os nomes no digest.")
    stem = args.get("filename") or (chosen[0].name if len(chosen) == 1 else "Meshloom")
    if not isinstance(stem, str) or not re.match(r"^\w[\w\- ]{0,63}$", stem):
        raise _error("filename: só letras, números, espaço, - e _, sem pasta nem extensão.")
    path = os.path.join(export_dir(), stem + EXPORT_FORMATS[fmt])
    had_hair = any(o.type == "CURVES" or any(c.type == "CURVES" for c in o.children) for o in chosen)
    chosen, ribbons = _with_ribbons(chosen, fmt)
    if os.path.exists(path):  # nunca sobrescreve um trabalho anterior
        path = os.path.join(
            export_dir(), f"{stem}_{time.strftime('%Y%m%d-%H%M%S')}{EXPORT_FORMATS[fmt]}"
        )
    names_out = [o.name for o in chosen]
    ribbons_out, hair_left = len(ribbons), fmt == "stl" and had_hair
    selected = [o for o in bpy.context.view_layer.objects if o is not None and o.select_get()]
    active = bpy.context.view_layer.objects.active
    # O exportador percorre todos os quadros de todos os clipes. O cabelo já virou fita: simular
    # os fios a cada quadro só faria a exportação passar de segundos para minutos.
    asleep = [
        m
        for o in (bpy.data.objects if fmt != "blend" else ())
        if o.type == "CURVES" or o.name.endswith("_Colisor")
        for m in o.modifiers
        if m.show_viewport
    ]
    try:
        for m in asleep:
            m.show_viewport = False
        for o in selected:
            o.select_set(False)
        for o in chosen:
            o.select_set(True)
        if fmt == "blend":
            bpy.ops.wm.save_as_mainfile(filepath=path, copy=True, check_existing=False)
        elif fmt == "glb":
            bpy.ops.export_scene.gltf(
                filepath=path,
                export_format="GLB",
                use_selection=True,
                export_apply=True,
                # Com outro esqueleto animado na cena, o exportador poria os clipes dele neste.
                export_anim_single_armature=not scene.actions_of(
                    o for o in bpy.data.objects if o.type == "ARMATURE" and o not in chosen
                ),
            )
        elif fmt == "fbx":
            bpy.ops.export_scene.fbx(filepath=path, use_selection=True)
        elif fmt == "stl":
            bpy.ops.wm.stl_export(filepath=path, export_selected_objects=True, global_scale=1000.0)
        else:
            bpy.ops.wm.obj_export(filepath=path, export_selected_objects=True)
    except Exception as exc:
        raise tools.ToolError("EXPORT_FAILED", f"A exportação falhou: {exc}")
    finally:
        for m in asleep:
            m.show_viewport = True
        for o in chosen:
            o.select_set(False)
        chosen = [o for o in chosen if o not in ribbons]
        for o in ribbons:
            mesh = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.meshes.remove(mesh)
        for o in selected:
            o.select_set(True)
        bpy.context.view_layer.objects.active = active
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        raise tools.ToolError("EXPORT_FAILED", "O Blender não gravou o arquivo.")
    data = {"path": path, "format": fmt, "bytes": os.path.getsize(path), "objects": names_out}
    summary = f"Exportado {os.path.basename(path)} ({data['bytes'] / 1024:.0f} KB)"
    if fmt == "glb":
        try:
            data["verified"] = _glb_stats(path)
        except Exception as exc:
            raise tools.ToolError("EXPORT_FAILED", f"O GLB gravado não abre: {exc}")
        summary += (
            f", relido do disco com {data['verified']['tris']} tris e "
            f"{len(data['verified']['materials'])} material(is)"
        )
        procedural = sorted(
            {
                slot.material.name
                for o in chosen
                for slot in o.material_slots
                if slot.material
                and slot.material.get("meshloom_texture", "none") not in {"none", "image"}
            }
        )
        if procedural:
            data["flattened_materials"] = procedural
            summary += (
                f". A textura procedural de {', '.join(procedural)} não cabe em GLB: "
                "fora do Blender aparece só a cor"
            )
    if ribbons_out:
        summary += f". O cabelo em fios virou {ribbons_out} malha(s) de fitas presas à cabeça, sem a física"
    elif hair_left:
        summary += ". STL não leva o cabelo em fios: são finos demais para imprimir"
    if fmt == "stl":
        summary += ", em milímetros para impressão 3D"
    return {
        "summary": f"{summary}. Arquivo: {path}",
        "data": data,
        "changed": {"added": [], "modified": [], "removed": []},
    }


HANDLERS = {
    "add_shape": tool_add_shape,
    "boolean_op": tool_boolean_op,
    "edit_faces": tool_edit_faces,
    "duplicate_object": tool_duplicate_object,
    "export_model": tool_export_model,
}
MUTATING = {"add_shape", "boolean_op", "edit_faces", "duplicate_object"}


def _load_schemas():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modeling_schemas.json")
    with open(path, encoding="utf-8") as fh:
        return [{"type": "function", "function": item} for item in json.load(fh)]


# Fonte única: o app lê o mesmo JSON (toolschemas.cjs), então os dois lados não divergem.
SCHEMAS = _load_schemas()
