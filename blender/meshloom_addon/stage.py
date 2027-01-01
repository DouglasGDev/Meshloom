"""Palco: luz pronta, versão low poly, vídeo com som e a ficha de ajuste que o painel do app mostra."""

import json
import math
import os
import re
import subprocess
import time

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

from . import assembly, cars, modules, scene, sounds, surfaces, tools, vehicles

error = modules._error

# ------------------------------------------------------------------ luz

# céu: (altura do sol, direção, força do céu, sol, cor, tamanho do sol, exposição)
SKIES = {
    "dia": (48, 35, 0.11, 4.2, "#FFF3E0", 0.6, 0.0),
    "manha": (17, 60, 0.15, 3.4, "#FFD9A8", 0.8, 0.1),
    "por_do_sol": (4.5, 75, 0.26, 3.0, "#FF9450", 1.2, 0.25),
    "nublado": (55, 20, 0.0, 1.3, "#E8EEF5", 40.0, 0.15),
    "noite": (38, -40, 0.0, 0.16, "#9DB8FF", 1.5, 0.6),
    "interior": (32, 40, 0.10, 6.5, "#FFE6C4", 1.0, 0.9),
}
STUDIOS = {
    # fundo, piso, mundo, luzes (dir. em graus, altura, distância, tamanho, força, cor)
    "estudio": ("#D9DBDE", 0.45, 0.45, ((-40, 50, 1.5, 1.1, 1.0, "#FFF8F0"), (55, 30, 1.6, 1.3, 0.45, "#EAF1FF"), (170, 55, 1.5, 0.9, 0.9, "#FFFFFF"), (0, 88, 1.35, 1.6, 0.6, "#FFFFFF"))),
    "estudio_escuro": ("#17181B", 0.22, 0.05, ((-75, 25, 1.3, 1.5, 0.9, "#FFFFFF"), (80, 22, 1.3, 1.5, 0.7, "#DCE8FF"), (178, 38, 1.4, 1.1, 1.3, "#FFFFFF"), (0, 87, 1.2, 1.9, 0.85, "#FFFFFF"))),
    "estudio_colorido": ("#6C5CE7", 0.5, 0.35, ((-45, 45, 1.5, 1.2, 1.0, "#FFF4EC"), (60, 25, 1.5, 1.2, 0.7, "#FFB3D9"), (170, 50, 1.5, 1.0, 1.0, "#B3D4FF"))),
}


def _clear_env():
    for o in [o for o in bpy.data.objects if o.get("meshloom_env")]:
        bpy.data.objects.remove(o)


def _link(name, data):
    obj = bpy.data.objects.new(name, data)
    obj["meshloom_env"] = True
    scene.ensure_collection().objects.link(obj)
    return obj


def _subject():
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in scene.meshloom_objects() if o.type in ("MESH", "CURVES") and not o.get("meshloom_env") and max(o.dimensions) < 200 for c in o.bound_box]
    if not pts:
        return Vector((0, 0, 0.5)), 1.0, 0.0
    lo, hi = [Vector([f(p[i] for p in pts) for i in range(3)]) for f in (min, max)]
    return (lo + hi) / 2, max(0.15, (hi - lo).length / 2), lo.z


def _backdrop(centre, size, floor, color, rough):
    """Fundo infinito: chão que sobe em curva atrás da peça."""
    w, near, far, high, r = size * 9, -size * 6, size * 4.2, size * 6, size * 2.0
    row = [(near, 0.0)] + [(far - r + r * math.sin(t), r - r * math.cos(t)) for t in np.linspace(0, math.pi / 2, 18)] + [(far, high)]
    pts = [(s * w, y, z) for y, z in row for s in (-1, 1)]
    mesh = bpy.data.meshes.new("SN_Fundo")
    mesh.from_pydata(pts, [], [(i * 2, i * 2 + 1, i * 2 + 3, i * 2 + 2) for i in range(len(row) - 1)])
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    old = bpy.data.materials.get("SN_Mat_Fundo")
    if old:
        bpy.data.materials.remove(old)
    mat = bpy.data.materials.new("SN_Mat_Fundo")
    mat.use_nodes = True
    node = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    node.inputs["Base Color"].default_value = tools._hex_to_linear(color)
    node.inputs["Roughness"].default_value = rough
    mat.diffuse_color = tools._hex_to_linear(color)
    mesh.materials.append(mat)
    obj = _link("SN_Fundo", mesh)
    obj.location = (centre.x, centre.y, floor - 0.002 * size)
    return obj


def tool_set_environment(args):
    args = {k: v for k, v in args.items() if v is not None}
    tools._reject_unknown(args, {"preset", "sun_height_deg", "sun_turn_deg", "strength", "exposure", "background", "background_color"}, 'Ex.: {"preset":"por_do_sol"}.')
    preset = args.get("preset") or "dia"
    if preset not in SKIES and preset not in STUDIOS:
        raise error(f"preset não tem {preset!r}.", f"Céu: {', '.join(SKIES)}. Estúdio: {', '.join(STUDIOS)}.")
    power = tools._num(args.get("strength"), "strength", 0.0, 20.0, 1.0)
    before = scene.snapshot_state()
    _clear_env()
    sc = bpy.context.scene
    world = bpy.data.worlds.get("SN_Mundo") or bpy.data.worlds.new("SN_Mundo")
    sc.world = world
    world.use_nodes = True
    tree = world.node_tree
    tree.nodes.clear()
    out, back = tree.nodes.new("ShaderNodeOutputWorld"), tree.nodes.new("ShaderNodeBackground")
    tree.links.new(back.outputs[0], out.inputs[0])
    centre, size, floor = _subject()
    if preset in SKIES:
        height, turn, sky, sun, tint, wide, exposure = SKIES[preset]
        height = tools._num(args.get("sun_height_deg"), "sun_height_deg", -5.0, 90.0, height)
        turn = tools._num(args.get("sun_turn_deg"), "sun_turn_deg", -360.0, 360.0, turn)
        if sky:
            tex = tree.nodes.new("ShaderNodeTexSky")
            tex.sky_type = "MULTIPLE_SCATTERING"
            tex.sun_disc = False
            tex.sun_elevation = math.radians(max(0.5, height))
            tex.sun_rotation = math.radians(180 - turn)
            tree.links.new(tex.outputs[0], back.inputs[0])
            # Abaixo do horizonte o céu continua, em vez da faixa escura do chão que não existe.
            where, split, top, join = [tree.nodes.new(n) for n in ("ShaderNodeTexCoord", "ShaderNodeSeparateXYZ", "ShaderNodeMath", "ShaderNodeCombineXYZ")]
            top.operation = "MAXIMUM"
            top.inputs[1].default_value = 0.012
            tree.links.new(where.outputs["Generated"], split.inputs[0])
            tree.links.new(split.outputs[2], top.inputs[0])
            for i, socket in enumerate((split.outputs[0], split.outputs[1], top.outputs[0])):
                tree.links.new(socket, join.inputs[i])
            tree.links.new(join.outputs[0], tex.inputs[0])
            back.inputs[1].default_value = sky * power
        else:
            back.inputs[0].default_value = tools._hex_to_linear("#C9D3DE" if preset == "nublado" else "#0B1430")
            back.inputs[1].default_value = (0.95 if preset == "nublado" else 0.35) * power
        lamp = bpy.data.lights.new("SN_Sol", "SUN")
        lamp.energy, lamp.angle, lamp.color = sun * power, math.radians(wide), tools._hex_to_linear(tint)[:3]
        obj = _link("SN_Sol", lamp)
        # turn 0: sol vindo da frente (-Y), por trás de quem olha a peça de frente.
        obj.rotation_euler = Euler((math.radians(90 - height), 0, math.radians(turn)), "XYZ")
        obj.location = centre + Vector((0, 0, size * 3))
        text = f"sol a {height:g}° de altura"
        if preset == "interior":  # luz quente que rebateria no teto
            soft = bpy.data.lights.new("SN_LuzTeto", "AREA")
            soft.size, soft.energy, soft.color = min(4.0, size), 34 * power * min(4.0, size), tools._hex_to_linear("#FFE9D2")[:3]
            _link("SN_LuzTeto", soft).location = (centre.x, centre.y, floor + 2.45)
            text += " e luz quente no teto"
    else:
        color, rough, ambient, lamps = STUDIOS[preset]
        color = args.get("background_color") or color
        if not re.match(r"^#[0-9A-Fa-f]{6}$", str(color)):
            raise error("background_color precisa ser hex #RRGGBB.")
        back.inputs[0].default_value = tools._hex_to_linear("#FFFFFF")
        back.inputs[1].default_value = ambient * power
        exposure = 0.0
        if args.get("background", True):
            _backdrop(centre, size, floor, color, rough)
        for i, (ang, up, far, wide, force, tint) in enumerate(lamps):
            t, u = math.radians(ang), math.radians(up)
            way = Vector((math.sin(t) * math.cos(u), -math.cos(t) * math.cos(u), math.sin(u)))
            lamp = bpy.data.lights.new(f"SN_Luz_{i + 1}", "AREA")
            lamp.shape, lamp.size, lamp.size_y = "RECTANGLE", size * wide, size * wide * 0.6
            d = size * far * 1.35
            lamp.energy = force * power * (20 if preset != "estudio_escuro" else 26) * d * d
            lamp.color = tools._hex_to_linear(tint)[:3]
            obj = _link(f"SN_Luz_{i + 1}", lamp)
            obj.location = centre + way * d
            obj.rotation_euler = (-way).to_track_quat("-Z", "Y").to_euler()
        text = f"{len(lamps)} luzes no tamanho da cena"
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass
    sc.view_settings.exposure = tools._num(args.get("exposure"), "exposure", -10.0, 10.0, exposure)
    ee = sc.eevee
    for key, value in (("use_raytracing", True), ("use_shadows", True), ("use_fast_gi", True), ("fast_gi_distance", 0.0)):
        if hasattr(ee, key):
            setattr(ee, key, value)
    changed = scene.diff_state(before, scene.snapshot_state())
    scene.bump()
    return {
        "summary": f"Ambiente {preset}: {text}, reflexo e luz indireta ligados. Chamar de novo troca a luz inteira; veja com render_camera.",
        "data": {"preset": preset, "exposure": sc.view_settings.exposure}, "changed": changed,
    }


# ------------------------------------------------------------------ low poly

def _face_colours(mesh, mats):
    """Cor sRGB de cada face, lendo a textura no meio dela."""
    n = len(mesh.polygons)
    index = np.empty(n, np.int32)
    mesh.polygons.foreach_get("material_index", index)
    out = np.full((n, 3), 0.7)
    layer = mesh.uv_layers.active
    uv = None
    if layer:
        flat = np.empty(len(mesh.loops) * 2, np.float32)
        layer.data.foreach_get("uv", flat)
        flat = flat.reshape(-1, 2)
        start, total = np.empty(n, np.int32), np.empty(n, np.int32)
        mesh.polygons.foreach_get("loop_start", start)
        mesh.polygons.foreach_get("loop_total", total)
        uv = np.add.reduceat(flat, start) / total[:, None]
    for k, mat in enumerate(mats or [None]):
        pick = index == k
        if mat is None or not pick.any():
            continue
        color, image = np.array(mat.diffuse_color[:3]), None
        if mat.use_nodes:
            node = next((x for x in mat.node_tree.nodes if x.type == "BSDF_PRINCIPLED"), None)
            if node:
                color = np.array(node.inputs["Base Color"].default_value[:3])
                stack, seen = [l.from_node for l in node.inputs["Base Color"].links], set()
                while stack and image is None:
                    item = stack.pop()
                    if item.type == "TEX_IMAGE":
                        image = item.image
                    elif item.name not in seen:
                        seen.add(item.name)
                        stack += [l.from_node for i in item.inputs for l in i.links]
        srgb = np.where(color <= 0.0031308, color * 12.92, 1.055 * np.clip(color, 0, None) ** (1 / 2.4) - 0.055)
        out[pick] = np.clip(srgb, 0, 1)
        if image is not None and image.size[0] and uv is not None:
            w, h = image.size
            px = np.empty(w * h * image.channels, np.float32)
            image.pixels.foreach_get(px)
            px = px.reshape(h, w, image.channels)
            # Média de blocos grandes: jeans desbotado vira azul, não camuflagem.
            bh, bw = max(1, h // 40), max(1, w // 40)
            shrink = px[: h // bh * bh, : w // bw * bw, :3].reshape(h // bh, bh, w // bw, bw, 3).mean((1, 3))
            hh, ww = shrink.shape[:2]
            u, v = uv[pick, 0] % 1.0, uv[pick, 1] % 1.0
            out[pick] = shrink[np.minimum((v * hh).astype(int), hh - 1), np.minimum((u * ww).astype(int), ww - 1)]
    return out, index


def _palette(colours, weight, k, rng):
    """k cores que melhor representam as faces (k-médias ponderado pela área)."""
    uniq = np.unique(np.round(colours, 2), axis=0)
    if len(uniq) <= k:
        return uniq, np.argmin(((colours[:, None] - uniq[None]) ** 2).sum(2), 1)
    centres = [colours[int(np.argmax(weight))]]
    for _ in range(k - 1):
        d = np.min(((colours[:, None] - np.array(centres)[None]) ** 2).sum(2), 1) * weight
        centres.append(colours[int(np.argmax(d))])
    centres = np.array(centres)
    for _ in range(8):
        near = np.argmin(((colours[:, None] - centres[None]) ** 2).sum(2), 1)
        for i in range(k):
            m = near == i
            if m.any():
                centres[i] = (colours[m] * weight[m, None]).sum(0) / weight[m].sum()
    return centres, np.argmin(((colours[:, None] - centres[None]) ** 2).sum(2), 1)


# Miudeza que numa cara facetada vira sujeira.
FINE_PARTS = re.compile(r"(Dentes|Lingua|Cilios|Sobrancelha)$")


def _simplify(lab, owner, mesh, goal, merge):
    """Reduz cada parte solta com a sua cota de área: junto, o dente gastava os triângulos do braço."""
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(mesh)
    fine = {i for i, m in enumerate(mesh.materials) if m and FINE_PARTS.search(m.name)}
    if fine and len(fine) < len(mesh.materials):
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in fine], context="FACES")
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=merge)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    if len(bm.faces) <= goal:
        bm.to_mesh(mesh)
        bm.free()
        return mesh
    label = bm.faces.layers.int.new("parte")
    areas, n = [], 0
    for face in bm.faces:
        if face[label]:
            continue
        n += 1
        stack, total = [face], 0.0
        face[label] = n
        while stack:
            f = stack.pop()
            total += f.calc_area()
            for e in f.edges:
                for g in e.link_faces:
                    if not g[label]:
                        g[label] = n
                        stack.append(g)
        areas.append(total)
    whole = sum(areas) or 1.0
    big = {i + 1 for i, a in enumerate(areas) if a > whole * 0.015}
    out = bmesh.new()
    for group in [{i} for i in sorted(big)] + [set(range(1, n + 1)) - big]:
        if not group:
            continue
        part = bm.copy()
        layer = part.faces.layers.int["parte"]
        bmesh.ops.delete(part, geom=[f for f in part.faces if f[layer] not in group], context="FACES")
        have = len(part.faces)
        small = bpy.data.meshes.new("SN_Parte")
        for m in mesh.materials:
            small.materials.append(m)
        part.to_mesh(small)
        part.free()
        want = max(12, goal * sum(areas[i - 1] for i in group) / whole)
        if have > want:
            temp = bpy.data.objects.new("SN_Temp", small)
            lab.collection.objects.link(temp)
            for g in owner.vertex_groups:
                temp.vertex_groups.new(name=g.name)
            mod = temp.modifiers.new("d", "DECIMATE")
            mod.ratio = want / have
            lab.view_layers[0].update()
            graph = lab.view_layers[0].depsgraph
            less = bpy.data.meshes.new_from_object(temp.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
            bpy.data.objects.remove(temp)
            bpy.data.meshes.remove(small)
            small = less
        out.from_mesh(small)
        bpy.data.meshes.remove(small)
    out.to_mesh(mesh)
    out.free()
    bm.free()
    return mesh


def _hair_volume(lab, hair, rig, tris):
    """Cabelo em fios vira um volume facetado preso ao osso da cabeça."""
    graph = bpy.context.evaluated_depsgraph_get()
    data = hair.evaluated_get(graph).data
    n = len(data.points)
    if n < 50:
        return None
    pts = np.empty(n * 3, np.float32)
    data.points.foreach_get("position", pts)
    m = np.array(hair.matrix_world)
    pts = pts.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
    cell = max(0.016, float(np.ptp(pts[:, 2])) / 26)
    spots, count = np.unique(np.floor(pts / cell).astype(int), axis=0, return_counts=True)
    spots = spots[count >= max(2, np.percentile(count, 18))]
    mesh = bpy.data.meshes.new(hair.name + "_low")
    k = np.array([(x, y, z) for z in (-0.12, 1.12) for y in (-0.12, 1.12) for x in (-0.12, 1.12)])
    faces = np.array([(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)])
    mesh.from_pydata(((spots[:, None] + k[None]) * cell).reshape(-1, 3).tolist(), [], (faces[None] + np.arange(len(spots))[:, None, None] * 8).reshape(-1, 4).tolist())
    temp = bpy.data.objects.new("SN_Temp", mesh)
    lab.collection.objects.link(temp)
    remesh = temp.modifiers.new("r", "REMESH")
    remesh.mode, remesh.voxel_size = "VOXEL", cell * 0.8
    soft = temp.modifiers.new("s", "SMOOTH")
    soft.factor, soft.iterations = 0.6, 6
    lab.view_layers[0].update()
    big = len(temp.evaluated_get(lab.view_layers[0].depsgraph).data.polygons) * 2
    less = temp.modifiers.new("d", "DECIMATE")
    less.ratio = min(1.0, tris / max(1, big))
    lab.view_layers[0].update()
    graph = lab.view_layers[0].depsgraph
    small = bpy.data.meshes.new_from_object(temp.evaluated_get(graph), depsgraph=graph)
    bpy.data.objects.remove(temp)
    bpy.data.meshes.remove(mesh)
    color = next((s.material.diffuse_color for s in hair.material_slots if s.material), (0.05, 0.03, 0.02, 1))
    small.name = hair.name + "_low"
    small.materials.append(surfaces.material("plastico", _hex(color)))
    small.polygons.foreach_set("use_smooth", np.zeros(len(small.polygons), bool))
    obj = bpy.data.objects.new(hair.name + "_low", small)
    scene.ensure_collection().objects.link(obj)
    if rig is not None and "head" in rig.pose.bones:
        obj.parent, obj.parent_type, obj.parent_bone = rig, "BONE", "head"
        bpy.context.view_layer.update()
        obj.matrix_world = Matrix.Identity(4)
    return obj


def _hex(linear):
    srgb = [12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055 for v in (max(0.0, min(1.0, x)) for x in linear[:3])]
    return "#" + "".join(f"{int(round(v * 255)):02X}" for v in srgb)


def _calm(mesh, part, k):
    """Face ilhada pega a cor da maioria dos vizinhos: tira o salpico de tecido e pelo."""
    pairs = {}
    for f in mesh.polygons:
        for key in f.edge_keys:
            pairs.setdefault(key, []).append(f.index)
    link = np.array([p for p in pairs.values() if len(p) == 2])
    if not len(link):
        return part
    for _ in range(3):
        votes = np.zeros((len(part), k))
        votes[np.arange(len(part)), part] += 1.1
        np.add.at(votes, (link[:, 0], part[link[:, 1]]), 1)
        np.add.at(votes, (link[:, 1], part[link[:, 0]]), 1)
        part = votes.argmax(1)
    return part


def tool_make_low_poly(args):
    args = {k: v for k, v in args.items() if v is not None}
    tools._reject_unknown(args, {"object", "triangles", "colors", "saturation"}, 'Ex.: {"object":"SN_Carro","triangles":1500}.')
    root = tools._lookup(args.get("object"))
    from . import people

    top = root
    while top is not None and "meshloom_vehicle" not in top:
        top = top.parent
    if top is not None:  # peça de catálogo tem versão simples própria, melhor que triturar a detalhada
        return vehicles.tool_edit_vehicle({"object": top.name, "low_poly": True})
    if assembly.TAG in root:
        return assembly.edit(assembly.read(root)[0], {"object": root.name, "low_poly": True})
    if "meshloom_spec" in root:
        return modules.tool_edit_module({"object": root.name, "low_poly": True})
    root = people.person_rig(root) or root
    group = [root, *root.children_recursive]
    meshes = [o for o in group if o.type == "MESH" and len(o.data.polygons) and not o.hide_render]
    if not meshes:
        raise error(f"{root.name} não tem malha para simplificar.")
    want = tools._int(args.get("triangles"), "triangles", 20, 200000, 1500)
    k = tools._int(args.get("colors"), "colors", 1, 32, 8)
    vivid = tools._num(args.get("saturation"), "saturation", 0.0, 3.0, 1.15)
    before = scene.snapshot_state()
    # Cena à parte: a de verdade tem física de cabelo e recalcularia tudo a cada peça.
    lab = bpy.data.scenes.new("SN_Lab")
    hair = [o for o in group if o.type == "CURVES"]
    rig = root if root.type == "ARMATURE" else None
    volumes = [v for v in (_hair_volume(lab, o, rig, max(60, want // 6)) for o in hair if not o.hide_render) if v]
    for o in hair:  # fio não combina com faceta
        o.hide_render = o.hide_viewport = True
    counts = {}
    for o in meshes:
        counts.setdefault(o.data.name, sum(len(p.vertices) - 2 for p in o.data.polygons))
    total = sum(counts[o.data.name] for o in meshes)
    areas = {}
    for o in meshes:
        areas[o.data.name] = max(1e-9, sum(p.area for p in o.data.polygons) * abs(o.matrix_world.determinant()) ** (2 / 3))
    whole = sum(areas[o.data.name] for o in meshes)
    done, faces, colours, weights = {}, [], [], []
    for o in meshes:
        if o.data.name in done:
            o.data = done[o.data.name]
            continue
        old = o.data
        # Orçamento pela área que se vê, não por quantos triângulos a peça tinha.
        goal = max(12, int(want * (0.75 * areas[old.name] / whole + 0.25 * counts[old.name] / total)))
        mesh = old.copy()
        if mesh.shape_keys:  # expressões do rosto somem: numa cara de faceta elas não se leem
            temp = bpy.data.objects.new("SN_Temp", mesh)
            temp.shape_key_clear()
            bpy.data.objects.remove(temp)
        mesh = _simplify(lab, o, mesh, goal, max(o.dimensions) * 0.0008 / max(1e-6, max(o.matrix_world.to_scale())))
        mesh.name = old.name + "_low"
        rgb, _ = _face_colours(mesh, list(mesh.materials))
        area = np.empty(len(mesh.polygons), np.float32)
        mesh.polygons.foreach_get("area", area)
        faces.append(mesh)
        colours.append(rgb)
        weights.append(area + 1e-9)
        done[old.name] = mesh
        o.data = mesh
        for m in [m for m in o.modifiers if m.type in ("SUBSURF", "BEVEL", "MULTIRES", "SMOOTH", "CLOTH")]:
            o.modifiers.remove(m)
        if old.users == 0:
            bpy.data.meshes.remove(old)
    bpy.data.scenes.remove(lab)
    centres, near = _palette(np.concatenate(colours), np.concatenate(weights), k, None)
    grey = centres.mean(1, keepdims=True)
    centres = np.clip(grey + (centres - grey) * vivid, 0, 1)
    mats = []
    for c in centres:
        color = "#" + "".join(f"{int(round(v * 255)):02X}" for v in c)
        mats.append(surfaces.material("plastico", color))
    pos = 0
    for mesh in faces:
        n = len(mesh.polygons)
        part = _calm(mesh, near[pos : pos + n].copy(), k)
        pos += n
        used = sorted(set(part.tolist()))
        mesh.materials.clear()
        for i in used:
            mesh.materials.append(mats[i])
        mesh.polygons.foreach_set("material_index", np.searchsorted(used, part).astype(np.int32))
        mesh.polygons.foreach_set("use_smooth", np.zeros(n, bool))
        if mesh.has_custom_normals:
            mesh.normals_split_custom_set([(0, 0, 0)] * len(mesh.loops))
        mesh.update()
    for o in group:
        o.pop("meshloom_print", None)
    changed = scene.diff_state(before, scene.snapshot_state())
    scene.bump()
    after = sum(scene.triangles(o) for o in meshes)
    note = " O cabelo em fios virou um volume facetado." if volumes else ""
    return {
        "summary": f"{root.name} em low poly: {total} → {after} tris em {len(meshes)} malha(s), {len(centres)} cor(es) chapadas, facetado. Esqueleto e animação continuam.{note}",
        "data": {"name": root.name, "triangles": after, "colors": [m.name for m in mats]}, "changed": changed,
    }


# ------------------------------------------------------------------ câmera em volta


def tool_orbit_camera(args):
    """A câmera gira em volta do assunto, presa a um vazio no centro: o alvo não sai do lugar no quadro."""
    args = {k: v for k, v in args.items() if v is not None}
    tools._reject_unknown(args, {"camera", "target", "degrees", "seconds", "zoom"}, 'Ex.: {"degrees":360,"seconds":6}.')
    sc = bpy.context.scene
    degrees = tools._num(args.get("degrees"), "degrees", -1080.0, 1080.0, 360.0)
    seconds = tools._num(args.get("seconds"), "seconds", 0.5, 120.0, 6.0)
    zoom = tools._num(args.get("zoom"), "zoom", 0.3, 3.0, 1.0)
    if abs(degrees) < 1 and abs(zoom - 1) < 0.01:
        raise error("Sem giro e sem aproximação a câmera fica parada.", "Use degrees, zoom ou os dois.")
    cam = tools._lookup(args["camera"]) if args.get("camera") else sc.camera
    if cam is not None and cam.type != "CAMERA":
        raise error(f"{cam.name} não é câmera.")
    target = tools._scene_point(args["target"], "target") if args.get("target") is not None else _subject()[0]
    before = scene.snapshot_state()
    if cam is None:
        cam = bpy.data.objects[tools.tool_add_camera({"look_at": list(target)})["data"]["name"]]
    current = sc.frame_current
    sc.frame_set(1)
    bpy.context.view_layer.update()
    place = cam.matrix_world.translation.copy()
    if (target - place).length < 1e-4:
        raise error("A câmera está em cima do alvo.", "Afaste a câmera com set_transform ou mude target.")
    old = cam.parent
    cam.animation_data_clear()  # um caminho próprio somaria com o giro
    cam.parent = None
    if old is not None and old.get("meshloom_orbit"):
        bpy.data.objects.remove(old)
    pivot = bpy.data.objects.new(f"{cam.name}_Pivo", None)
    pivot["meshloom_orbit"] = True
    pivot.empty_display_size = 0.05
    scene.ensure_collection().objects.link(pivot)
    pivot.location = target
    bpy.context.view_layer.update()
    cam.parent = pivot
    cam.matrix_parent_inverse = pivot.matrix_world.inverted()
    cam.location = place
    cam.scale = (1, 1, 1)
    cam.rotation_mode = "XYZ"
    cam.rotation_euler = (target - place).to_track_quat("-Z", "Y").to_euler("XYZ")
    frames = max(2, round(seconds * sc.render.fps))
    loop = abs(zoom - 1) < 0.01 and abs(degrees) >= 360 and abs(degrees % 360) < 1e-3
    # Volta completa repete sem tranco: o último quadro é o anterior ao primeiro. O resto para nas pontas.
    keys = ((1, 0.0, 1.0), (1 + frames, degrees, 1.0)) if loop else ((10, -degrees / 2, 1.0), (10 + frames, degrees / 2, zoom))
    last = frames if loop else 20 + frames
    for frame, turn, size in keys:
        pivot.rotation_euler = (0, 0, math.radians(turn))
        pivot.scale = (size,) * 3
        pivot.keyframe_insert("rotation_euler", frame=frame)
        pivot.keyframe_insert("scale", frame=frame)
    for curve in tools._action_fcurves(pivot.animation_data.action):
        for point in curve.keyframe_points:
            point.interpolation = "LINEAR" if loop else "BEZIER"
    # Com outra animação na cena, a linha do tempo não encolhe.
    others = any(o is not pivot and o.animation_data and o.animation_data.action for o in scene.meshloom_objects())
    sc.frame_start, sc.frame_end = 1, max(last, sc.frame_end) if others else last
    sc.camera = cam
    sc.frame_set(min(current, sc.frame_end) if others else 1)
    bpy.context.view_layer.update()
    changed = scene.diff_state(before, scene.snapshot_state())
    scene.bump()
    far = (target - place).length
    move = f"volta de {degrees:g}°" + (", em laço" if loop else "") if abs(degrees) >= 1 else "sem giro"
    near = "" if abs(zoom - 1) < 0.01 else f", terminando a {far * zoom:.2g} m"
    return {
        "summary": f"{cam.name} em volta de {[round(v, 2) for v in target]}: {move} em {seconds:g} s, a {far:.2g} m{near}. Quadros 1–{sc.frame_end}. Confira com render_camera no meio; gravar é export_video.",
        "data": {"camera": cam.name, "pivot": pivot.name, "frame_start": 1, "frame_end": sc.frame_end, "loop": loop, "target_m": [round(v, 4) for v in target]}, "changed": changed,
    }


# ------------------------------------------------------------------ vídeo

_video = {}


def tool_export_video(args):
    """Renderiza noutro Blender escondido, para o app continuar respondendo."""
    args = {k: v for k, v in args.items() if v is not None}
    tools._reject_unknown(args, {"name", "camera", "width_px", "height_px", "frame_start", "frame_end", "quality", "cancel"}, 'Ex.: {"name":"passeio","width_px":1280}. Chame sem nada para ver o andamento.')
    job = _video.get("process")
    if job is not None and (job.poll() is None or not args):
        return _video_state(bool(args.get("cancel")))
    sc = bpy.context.scene
    if args.get("camera"):
        cam = tools._lookup(args["camera"])
        if cam.type != "CAMERA":
            raise error(f"{cam.name} não é câmera.")
        sc.camera = cam
    if sc.camera is None:
        raise error("A cena não tem câmera.", "Crie com add_camera e anime se quiser.", "NO_CAMERA")
    first = tools._int(args.get("frame_start"), "frame_start", 0, 200000, sc.frame_start)
    last = tools._int(args.get("frame_end"), "frame_end", first, 200000, sc.frame_end)
    width = tools._int(args.get("width_px"), "width_px", 128, 3840, 1280)
    height = tools._int(args.get("height_px"), "height_px", 128, 2160, round(width * sc.render.resolution_y / sc.render.resolution_x))
    quality = args.get("quality") or "normal"
    if quality not in ("rascunho", "normal", "alta"):
        raise error("quality é rascunho, normal ou alta.")
    base = os.environ.get("MESHLOOM_STATE_DIR") or os.path.join(os.path.expanduser("~"), ".meshloom")
    folder = os.path.join(base, "exports")
    os.makedirs(folder, exist_ok=True)
    label = re.sub(r"[^A-Za-z0-9_-]+", "_", str(args.get("name") or "video"))[:60]
    out = os.path.join(folder, label + ".mp4")
    n = 2
    while os.path.exists(out):
        out, n = os.path.join(folder, f"{label}_{n}.mp4"), n + 1
    copy = os.path.join(sounds._out_dir(), "video.blend")
    bpy.ops.wm.save_as_mainfile(filepath=copy, copy=True, compress=False)
    script = os.path.join(sounds._out_dir(), "video.py")
    samples = {"rascunho": 8, "normal": 32, "alta": 96}[quality]
    part = out[:-4] + ".parcial.mp4"
    with open(script, "w", encoding="utf-8") as f:
        f.write(
            "import bpy,os\n"
            f"s=bpy.context.scene;r=s.render\ns.frame_start,s.frame_end={first},{last}\n"
            "r.engine='BLENDER_EEVEE'\n"
            f"s.eevee.taa_render_samples={samples}\nr.resolution_x,r.resolution_y,r.resolution_percentage={width // 2 * 2},{height // 2 * 2},100\n"
            "r.image_settings.media_type='VIDEO';r.image_settings.file_format='FFMPEG'\n"
            "g=r.ffmpeg;g.format='MPEG4';g.codec='H264';g.constant_rate_factor='HIGH';g.audio_codec='AAC';g.audio_bitrate=192\n"
            f"r.use_file_extension=False;r.filepath={part!r};r.use_sequencer=True\n"
            "bpy.app.handlers.render_write.append(lambda *a:print('QUADRO',s.frame_current,flush=True))\n"
            f"bpy.ops.render.render(animation=True)\nos.replace({part!r},{out!r});print('PRONTO',flush=True)\n"
        )
    log = open(os.path.join(sounds._out_dir(), "video.log"), "w", encoding="utf-8", errors="replace")
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    # O stdin do motor é a linha de vida do app, com uma leitura sempre pendente: quem herda essa
    # ponta trava ao ligar, e o vídeo só começava depois que o app fechava.
    job = subprocess.Popen([bpy.app.binary_path, "--background", "--factory-startup", copy, "--python", script], stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
    _video.update(process=job, out=out, log=log.name, first=first, last=last, began=time.time())
    heard = "com o som da cena" if sounds.signature() else "sem som (a cena não tem faixa)"
    return {"summary": f"Vídeo começou: quadros {first}–{last}, {width}×{height}, {heard}. Fica em {out}. Chame export_video sem nada para ver o andamento.", "data": {"path": out, "frames": last - first + 1}, "changed": scene.empty_changes()}


def _video_state(cancel=False):
    job, total = _video["process"], _video["last"] - _video["first"] + 1
    if cancel and job.poll() is None:
        job.kill()
        _video.pop("process")
        return {"summary": "Vídeo cancelado.", "data": {}, "changed": scene.empty_changes()}
    text = open(_video["log"], encoding="utf-8", errors="replace").read()
    done = text.count("QUADRO")
    if job.poll() is None:
        spent = time.time() - _video["began"]
        left = f", faltam uns {spent / done * (total - done):.0f} s" if done > 2 else ""
        return {"summary": f"Renderizando: {done} de {total} quadros{left}.", "data": {"done": done, "total": total, "running": True}, "changed": scene.empty_changes()}
    _video.pop("process")
    if "PRONTO" in text and os.path.isfile(_video["out"]):
        return {"summary": f"Vídeo pronto: {_video['out']} ({os.path.getsize(_video['out']) / 2**20:.1f} MB, {total} quadros).", "data": {"path": _video["out"], "running": False}, "changed": scene.empty_changes()}
    lines = [l for l in text.splitlines() if "rror" in l][-3:]
    raise error("O vídeo falhou: " + (" | ".join(lines) or "o Blender fechou antes do fim."), "Tente quality rascunho ou menos quadros.", "RENDER_FAILED")


# ------------------------------------------------------------------ ficha de ajuste

LABELS = {
    "width_m": "Largura", "depth_m": "Profundidade", "height_m": "Altura", "kind": "Peça", "style": "Estilo", "material": "Material", "color": "Cor", "detail_material": "Material do detalhe",
    "detail_color": "Cor do detalhe", "second_material": "Segundo material", "second_color": "Segunda cor", "count": "Quantidade", "open_deg": "Abertura", "overhang_m": "Beiral", "rail": "Corrimão", "floors": "Andares", "text": "Texto",
}
COUNT = {
    "engrenagem": "Dentes", "estante": "Prateleiras", "armario": "Portas ou gavetas", "escada": "Degraus", "sofa": "Lugares", "helice": "Pás", "mola": "Voltas", "roda": "Raios", "pistao": "Extensão (%)",
    "fachada": "Janelas por andar", "revestimento": "Divisões", "divisoria": "Módulos", "forro": "Ripas", "calha": "Descidas", "andaime": "Vãos", "telhado_industrial": "Dentes",
    "semaforo": "Luz acesa", "arvore": "Formato (semente)", "pedra": "Formato (semente)", "terreno": "Formato (semente)", "arbusto": "Formato (semente)", "flor": "Flores", "capim": "Densidade",
}


FLOORS = {"fachada", "estrutura", "escada_incendio", "andaime"}
OPENS = {"porta", "portao", "porta_automatica", "portao_garagem", "elevador", "divisoria"}


def _field(key, label, kind, value, **extra):
    return {"key": key, "label": label, "type": kind, "value": value, **extra}


def _module_fields(obj):
    spec = json.loads(obj["meshloom_spec"])
    kind = spec["kind"]
    a = modules._params({k: v for k, v in spec.items() if k != "repeat"})[1]
    styles = modules.KINDS[kind][2]
    out = []
    if styles:
        out.append(_field("style", "Estilo", "enum", a.style, options=list(styles)))
    for key, value in (("width_m", a.W), ("depth_m", a.D), ("height_m", a.H)):
        out.append(_field(key, LABELS[key], "number", round(value, 4), min=0.001, max=max(1.0, round(value * 4, 1)), step=0.001 if value < 0.2 else 0.01, unit="m"))
    out.append(_field("low_poly", "Low poly", "bool", bool(spec.get("low_poly"))))
    mats = list(surfaces.SURFACES)
    out.append(_field("material", "Material", "enum", a.main[0], options=mats))
    out.append(_field("color", "Cor", "color", a.main[1] or surfaces.SURFACES[a.main[0]][2]))
    out.append(_field("detail_material", LABELS["detail_material"], "enum", a.side[0], options=mats))
    out.append(_field("detail_color", LABELS["detail_color"], "color", a.side[1] or surfaces.SURFACES[a.side[0]][2]))
    if kind in modules.SECOND or a.second:
        second = a.second or (modules.SECOND[kind], None)
        out.append(_field("second_material", LABELS["second_material"], "enum", second[0], options=mats))
        out.append(_field("second_color", LABELS["second_color"], "color", second[1] or surfaces.SURFACES[second[0]][2]))
    if kind in COUNT or a.n:
        out.append(_field("count", COUNT.get(kind, "Quantidade"), "integer", a.n or 1, min=0 if kind == "pistao" else 8 if kind == "engrenagem" else 1, max=100, step=1))
    if kind in FLOORS:
        out.append(_field("floors", "Andares", "integer", a.floors or max(1, round(a.H / 3.0)), min=1, max=80, step=1))
    if kind == "letreiro":
        out.append(_field("text", "Texto", "text", a.text or "LOJA"))
    if kind in OPENS:
        out.append(_field("open_deg", "Abertura", "number", a.open_deg, min=0, max=170, step=1, unit="°"))
    return out


def _vehicle_fields(root):
    spec = json.loads(root["meshloom_vehicle"])
    model = vehicles.MODELS[spec["kind"]]
    bike = spec["kind"] in vehicles.bikes.MODELS
    known = vehicles.bikes.EXTRAS if bike else cars.EXTRAS
    out = [
        _field("kind", "Modelo", "enum", spec["kind"], options=[k for k in vehicles.KINDS if (k in vehicles.bikes.MODELS) == bike]),
        _field("color", "Cor", "color", spec["color"] or model["color"]),
        _field("second_color", "Segunda cor", "color", spec["second"] or "#F4F4F2"),
        _field("wheels", "Rodas", "enum", spec["wheel"] or model["wheel"], options=["esportiva", "raiada"] if bike else list(cars.WHEELS)),
        _field("wheel_color", "Cor das rodas", "color", spec["wheel_color"] or "#B9BDC2"),
        _field("lights", "Faróis", "enum", spec["light"] or model["light"], options=list(cars.LIGHTS)),
    ]
    if not bike:
        out.append(_field("grille", "Grade", "enum", spec["grille"] or model["grille"], options=list(cars.GRILLES)))
    if spec["kind"] == "caminhao":
        out.append(_field("body", "Carroceria", "enum", spec["body"] or "bau", options=list(vehicles.BODIES)))
    out.append(_field("low_poly", "Low poly", "bool", bool(spec.get("low"))))
    out.append(_field("scale", "Tamanho", "number", spec["scale"], min=0.05, max=3, step=0.01, unit="×"))
    names = {o.name[len(root.name) + 1 :] for o in root.children_recursive}
    for key, label, test in (("portas", "Portas", "PortaDE"), ("porta_lateral", "Porta lateral", "PortaCE"), ("capo", "Capô", "Capo"), ("porta_malas", "Porta-malas", "PortaMalas"), ("guidao", "Guidão", "Direcao")):
        if test in names:
            turn = key == "guidao"
            out.append(_field("open." + key, label, "number", spec["open"].get(key, 0), min=-45 if turn else 0, max=45 if turn else 90, step=1, unit="°"))
    out.append(_field("extras", "Acessórios", "multi", spec["extras"], options=list(known), hints=dict(known)))
    return out


FACE_SLIDERS = (
    "rosto_largura", "olhos_tamanho", "olhos_distancia", "olhos_abertura", "sobrancelha_altura", "nariz_largura", "nariz_comprimento", "nariz_tamanho", "boca_largura", "labio_superior",
    "labio_inferior", "queixo_largura", "queixo_projecao", "mandibula", "macas_do_rosto", "bochechas", "orelhas", "linhas_de_expressao",
)


def _person_fields(rig):
    look = json.loads(rig["meshloom_look"])
    # O que ela pediu mais o que o Meshloom escolheu sozinho (penteado, pele, altura).
    body = next((o for o in rig.children if "meshloom_human" in o), None)
    if body is not None:
        born = json.loads(body["meshloom_human"])
        look = {**{k: born[k] for k in ("age", "skin", "hair", "face_seed") if born.get(k) is not None}, "height_m": round(body.dimensions.z + body.bound_box[0][2], 2), **{k: v for k, v in look.items() if v is not None}}
    props = next(s["function"]["parameters"]["properties"] for s in tools.SCHEMAS if s["function"]["name"] == "add_human")
    out = [
        _field("age", "Idade", "number", look.get("age", 30), min=1, max=95, step=1),
        _field("height_m", "Altura", "number", look.get("height_m", 1.7), min=0.6, max=2.2, step=0.01, unit="m"),
        _field("weight", "Peso", "number", look.get("weight", 0.5), min=0, max=1, step=0.02), _field("muscle", "Músculo", "number", look.get("muscle", 0.5), min=0, max=1, step=0.02),
        _field("skin", "Pele", "enum", look.get("skin", "parda"), options=props["skin"]["enum"]),
        _field("face_shape", "Rosto", "enum", look.get("face_shape") or "", options=props["face_shape"]["enum"]),
        _field("face_seed", "Sortear rosto", "integer", look.get("face_seed", 1), min=0, max=9999, step=1),
        _field("hair", "Cabelo", "enum", look.get("hair") or "", options=props["hair"]["enum"]), _field("hair_texture", "Fio", "enum", look.get("hair_texture") or "", options=props["hair_texture"]["enum"]),
        _field("hair_color", "Cor do cabelo", "color", look.get("hair_color") if str(look.get("hair_color", "")).startswith("#") else "#3B2417"),
        _field("beard", "Barba", "enum", look.get("beard") or "nenhuma", options=props["beard"]["enum"]),
        _field("expression", "Expressão", "enum", look.get("expression") or "", options=props["expression"]["enum"]),
    ]
    face = look.get("face", {})
    for key in FACE_SLIDERS:
        out.append(_field("face." + key, key.replace("_", " ").capitalize(), "number", face.get(key, 0), min=-1, max=1, step=0.05))
    return out


def tool_object_form(args):
    """Campos que o painel do app mostra para a peça escolhida; não altera nada."""
    obj = tools._lookup(args.get("object"))
    top = obj
    while top is not None and "meshloom_vehicle" not in top:
        top = top.parent
    from . import people

    rig = people.person_rig(obj)
    tool, target, fields, title = None, obj, [], obj.type.lower()
    if top is not None:
        tool, target, fields = "edit_vehicle", top, _vehicle_fields(top)
        title = "peça do veículo" if obj is not top else "veículo"
    elif assembly.TAG in obj:
        family, spec = assembly.read(obj)
        tool, fields, title = family.tool, family.fields(spec, _field), family.name
    elif "meshloom_spec" in obj:
        tool, fields, title = "edit_module", _module_fields(obj), json.loads(obj["meshloom_spec"])["kind"]
    elif rig is not None:
        tool, target, fields, title = "edit_human", rig, _person_fields(rig), "pessoa"
    whole = assembly.root_of(obj)
    whole = whole.name if whole is not None and whole is not obj else None
    place = rig if rig is not None and "meshloom_human" in obj else obj  # quem anda é o esqueleto
    _, strips = tools._audio_strips(bpy.context.scene)
    tracks = [{"name": s.name, "volume": round(s.volume, 2), "frame": int(s.frame_final_start), "mute": s.mute} for s in strips or [] if s.type == "SOUND"]
    mats = []
    for slot in obj.material_slots if hasattr(obj, "material_slots") else []:
        if slot.material:
            c = slot.material.diffuse_color
            hexed = "#" + "".join(f"{int(round(255 * (12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055))):02X}" for v in (max(0.0, min(1.0, x)) for x in c[:3]))
            mats.append({"name": slot.material.name, "color": hexed})
    return {
        "summary": f"Ficha de {obj.name}.",
        "data": {
            "object": obj.name, "title": title, "can_copy": obj.type == "MESH" and rig is None and (top is None or obj is top), "copy_step_m": round(obj.dimensions.x + 0.3, 3), "tool": tool, "target": target.name, "whole": whole, "fields": fields, "materials": mats, "sounds": tracks,
            "moves": place.name, "transform": {"location_m": [round(v, 3) for v in place.location], "rotation_deg": [round(math.degrees(v), 1) for v in place.rotation_euler], "scale": [round(v, 3) for v in place.scale]},
        },
        "changed": scene.empty_changes(),
    }


def tool_scene_sound(args):
    """Mixagem da cena para o app tocar junto com a animação."""
    return {"summary": "Som da cena.", "data": sounds.mixdown(), "changed": scene.empty_changes()}


HANDLERS = {
    "set_environment": tool_set_environment, "make_low_poly": tool_make_low_poly, "export_video": tool_export_video, "orbit_camera": tool_orbit_camera,
    "object_form": tool_object_form, "scene_sound": tool_scene_sound,
}
MUTATING = {"set_environment", "make_low_poly", "orbit_camera"}
SCHEMAS = modules.load_schemas("catalog")  # os de vehicles e sounds vêm no mesmo arquivo
