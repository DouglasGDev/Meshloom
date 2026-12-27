"""Casa em componentes (a mesma planta do build_house, com cada parede e janela solta) e a troca
entre as duas versões de qualquer conjunto: inteira, numa malha só, ou picotada em peças.
"""

import json
import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import assembly, modules, modules_build, scene, surfaces, tools
from .assembly import Piece

ORIGIN = "meshloom_piece"
KEYS = set(modules.HOUSE_KEYS) - {"name", "location_m", "version"}


def check(args):
    spec = {k: v for k, v in args.items() if k in KEYS}
    _plan(spec)  # os erros da planta aparecem aqui, antes de mexer na cena
    return spec


def _plan(spec):
    parts = []
    info = modules._house(dict(spec), "SN_Casa", parts)
    return parts, info


def plan(spec):
    parts, _ = _plan(spec)
    first = next(i for i, p in enumerate(parts) if p[0].startswith("Laje1"))
    parts.insert(0, parts.pop(first))
    base = parts[0][2].translation
    out = []
    for name, piece, matrix in parts:
        at = matrix.translation - (Vector((0, 0, 0)) if name == parts[0][0] else base)
        turn = math.degrees(matrix.to_euler().z)
        piece = {k: round(v, 5) if isinstance(v, float) else [{a: round(b, 5) if isinstance(b, float) else b for a, b in o.items()} for o in v] if k == "openings" else v for k, v in piece.items()}
        out.append(Piece("" if name == parts[0][0] else name, piece, tuple(round(v, 5) for v in (at if out else (0, 0, 0))), round(turn, 4)))
    return out


def _shift(spec):
    """Do centro da casa para o centro da laje que serve de raiz."""
    parts, _ = _plan(spec)
    return next(p[2].translation for p in parts if p[0].startswith("Laje1"))


def summary(root, spec, names):
    _, info = _plan(spec)
    w, d = info["size_m"]
    count = lambda word: sum(1 for n in names if word in n[len(root.name) :])
    text = f"{root.name}: casa em componentes, {w:g} × {d:g} m, {count('Parede')} partes de parede e janela, {len(info['doors'])} porta(s), {info['windows']} janela(s). Mude tudo com edit_house."
    return text, {"doors": info["doors"], "storey_m": info["storey_m"]}


def fields(s, field):
    pick = lambda key, label, options, default: field(key, label, "enum", s.get(key, default), options=list(options))
    outer = s.get("wall_material", "reboco")
    return [
        field("floors", "Andares", "integer", s.get("floors", 1), min=1, max=10, step=1), field("cell_m", "Tamanho da célula", "number", s.get("cell_m", 1.0), min=0.5, max=4, step=0.1, unit="m"),
        field("wall_height_m", "Pé-direito", "number", s.get("wall_height_m", 2.7), min=2, max=6, step=0.1, unit="m"),
        pick("wall_material", "Parede", ("reboco", "tijolo", "pedra", "concreto", "madeira", "madeira_escura", "madeira_pintada"), "reboco"), field("wall_color", "Cor da parede", "color", s.get("wall_color") or surfaces.SURFACES[outer][2]),
        field("trim_color", "Caixilhos", "color", s.get("trim_color", "#F1EFE9")), field("door_color", "Cor da porta", "color", s.get("door_color") or surfaces.SURFACES["madeira"][2]),
        pick("window_style", "Janelas", modules_build.KINDS["janela"][2], "correr"), pick("door_style", "Porta da rua", modules_build.KINDS["porta"][2], "almofadada"),
        pick("roof", "Telhado", (*modules_build.KINDS["telhado"][2], "nenhum"), "duas_aguas"), pick("roof_material", "Telha", ("telha", "telha_plana", "metal", "madeira_escura", "grama"), "telha"),
        field("roof_color", "Cor da telha", "color", s.get("roof_color") or surfaces.SURFACES[s.get("roof_material", "telha")][2]), field("roof_pitch_deg", "Inclinação", "number", s.get("roof_pitch_deg", 30), min=5, max=65, step=1, unit="°"),
    ]


FAMILY = assembly.Family("casa", "edit_house", KEYS, check, plan, fields, summary)


def add(args):
    spec = check(args)
    spot = Vector(tools._vec(args.get("location_m", [0, 0, 0]), "location_m")) + _shift(spec)
    return assembly.add(FAMILY, {**{k: v for k, v in args.items() if k != "version"}, "location_m": list(spot)})


# ------------------------------------------------------------------ inteira ou picotada


def tool_make_version(args):
    args = {k: v for k, v in args.items() if v is not None}
    tools._reject_unknown(args, {"object", "version", "name", "keep_original"}, 'Ex.: {"object":"SN_Predio","version":"inteira"}.')
    obj = tools._lookup(args.get("object"))
    version = args.get("version")
    if version not in ("inteira", "componentes"):
        raise modules._error("version é inteira ou componentes.", "inteira junta tudo numa malha só; componentes separa em peças.")
    keep = args.get("keep_original", True)
    if not isinstance(keep, bool):
        raise modules._error("keep_original é true ou false.")
    top = obj
    while top.parent is not None and top.parent.type == "MESH":
        top = top.parent
    from . import people

    if people.person_rig(obj) is not None or any(m.type == "ARMATURE" for m in obj.modifiers):
        raise modules._error("Pessoa e animal com esqueleto não se juntam nem se picotam: o esqueleto deixaria de mexer.", "Para exportar, export_model já leva tudo num arquivo.")
    name = args.get("name") or modules_name(top.name + ("_Inteira" if version == "inteira" else "_Pecas"))
    return (_join if version == "inteira" else _split)(top, modules._free(name), keep)


def modules_name(base):
    name, n = base, 2
    while bpy.data.objects.get(name) is not None:
        name, n = f"{base}{n}", n + 1
    return name


def _baked(obj):
    """Malha já com modificadores, no mundo."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(depsgraph), depsgraph=depsgraph)
    mesh.transform(obj.matrix_world)
    if obj.matrix_world.determinant() < 0:
        mesh.flip_normals()
    return mesh


def _join(top, name, keep):
    group = [o for o in (top, *top.children_recursive) if o.type == "MESH" and not o.hide_viewport and len(o.data.polygons)]
    if len(group) < 2:
        raise modules._error(f"{top.name} já é uma malha só.", "Para separar, version componentes.")
    before = scene.snapshot_state()
    bpy.context.view_layer.update()
    base = top.matrix_world.translation.copy()
    materials = []
    bm = bmesh.new()
    bm.loops.layers.uv.new("UVMap")
    for number, obj in enumerate(group):
        mesh = _baked(obj)
        # Cada face lembra de que peça veio: picotar de novo devolve as mesmas peças.
        mesh.attributes.new(ORIGIN, "INT", "FACE").data.foreach_set("value", np.full(len(mesh.polygons), number, np.int32))
        slots = []
        for mat in mesh.materials:
            if mat not in materials:
                materials.append(mat)
            slots.append(materials.index(mat))
        remap = np.empty(len(mesh.polygons), np.int32)
        mesh.polygons.foreach_get("material_index", remap)
        if slots:
            remap = np.array(slots, np.int32)[np.clip(remap, 0, len(slots) - 1)]
        mesh.polygons.foreach_set("material_index", remap)
        if mesh.uv_layers and mesh.uv_layers[0].name != "UVMap":
            mesh.uv_layers[0].name = "UVMap"
        bm.from_mesh(mesh)
        bpy.data.meshes.remove(mesh)
    joined = bpy.data.meshes.new(name)
    bmesh.ops.translate(bm, verts=bm.verts, vec=-base)
    bm.to_mesh(joined)
    bm.free()
    for mat in materials:
        joined.materials.append(mat)
    new = bpy.data.objects.new(name, joined)
    scene.ensure_collection().objects.link(new)
    new.location = base
    new["meshloom_version"] = "inteira"
    new["meshloom_origin"] = json.dumps([o.name[len(top.name) :].strip("_") or "Base" for o in group])
    count = len(group)
    note = _retire(top, new, keep)
    return modules._finish(before, [new], f"{name}: {count} peças de {top_name(top, keep)} numa malha só, {scene.triangles(new)} tris.{note}", {"name": name, "pieces": count})


def top_name(top, keep):
    return top.name if keep else "conjunto"


def _retire(top, new, keep):
    if keep:
        new.location.x += max(1.0, (assembly.bounds(top)["max"][0] - assembly.bounds(top)["min"][0]) * 1.15)
        return " A versão original continua na cena; a nova está ao lado dela."
    tree = [top, *top.children_recursive]
    actions = scene.actions_of(tree)
    assembly.remove(top)
    scene.purge_actions(actions)
    return " A versão original foi trocada por esta."


def _split(top, name, keep):
    if assembly.TAG in top or "meshloom_vehicle" in top or len([c for c in top.children if c.type == "MESH"]) > 1 and top.get("meshloom_module") != "casa":
        raise modules._error(f"{top.name} já está em peças: {', '.join(o.name for o in list(top.children_recursive)[:12])}...", "Ajuste cada uma com edit_module; version inteira junta tudo.")
    before = scene.snapshot_state()
    bpy.context.view_layer.update()
    sources = [o for o in (top, *top.children_recursive) if o.type == "MESH" and len(o.data.polygons)]
    whole = []
    for obj in sources:
        mesh = _baked(obj)
        names = json.loads(obj.get("meshloom_origin", "[]"))
        whole.append((mesh, _origins(mesh, names) or _islands(mesh)))
    # Ilhas que se tocam e têm o mesmo material formam um componente: a esquadria, as folhas, as telhas.
    parts = []
    for mesh, islands in whole:
        parts += [(mesh, faces, label) for label, faces in islands]
    if len(parts) < 2:
        for mesh, _ in whole:
            bpy.data.meshes.remove(mesh)
        raise modules._error(f"{top.name} é uma peça só: não há partes soltas nem materiais diferentes para separar.", "Para cortar, boolean_op ou mesh_edit.")
    made, seen = [], {}
    for mesh, faces, label in parts:
        seen[label] = seen.get(label, 0) + 1
        piece = _extract(mesh, faces, f"{name}_{label}{seen[label] if seen[label] > 1 or not label[-1].isdigit() else ''}")
        obj = bpy.data.objects.new(piece.name, piece)
        scene.ensure_collection().objects.link(obj)
        co = np.empty(len(piece.vertices) * 3, np.float32)
        piece.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        lo, hi = co.min(0), co.max(0)
        origin = Vector(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]))
        piece.transform(Matrix.Translation(-origin))
        obj.location = origin
        made.append(obj)
    for mesh, _ in whole:
        bpy.data.meshes.remove(mesh)
    made.sort(key=lambda o: -math.prod(max(1e-4, d) for d in o.dimensions))
    root = made[0]
    root.name = name
    bpy.context.view_layer.update()
    for obj in made[1:]:
        world = obj.matrix_world.copy()
        obj.parent = root
        obj.matrix_parent_inverse = root.matrix_world.inverted()
        obj.matrix_world = world
    root["meshloom_version"] = "componentes"
    bpy.context.view_layer.update()
    note = _retire(top, root, keep)
    names = [o.name for o in made]
    return modules._finish(before, [root], f"{name}: {len(made)} componentes separados: {', '.join(names[:16])}{'...' if len(names) > 16 else ''}. Cada um se move e muda de cor sozinho; mover {name} leva todos.{note}", {"name": name, "objects": names})


def _origins(mesh, names):
    layer = mesh.attributes.get(ORIGIN)
    if layer is None or not names:
        return None
    value = np.empty(len(mesh.polygons), np.int32)
    layer.data.foreach_get("value", value)
    return [(names[k] if k < len(names) else "Parte", np.flatnonzero(value == k).tolist()) for k in np.unique(value)]


def _islands(mesh, limit=160):
    """[(rótulo, faces)]: partes soltas; as miúdas do mesmo material e vizinhas andam juntas."""
    n = len(mesh.vertices)
    edges = np.empty(len(mesh.edges) * 2, np.int32)
    mesh.edges.foreach_get("vertices", edges)
    edges = edges.reshape(-1, 2)
    co = np.empty(n * 3, np.float32)
    mesh.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    size = float((co.max(0) - co.min(0)).max()) or 1.0
    _, weld = np.unique(np.round(co / (size * 1e-5)).astype(np.int64), axis=0, return_inverse=True)
    parent = np.arange(weld.max() + 1)

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for a, b in weld.reshape(-1)[edges]:
        a, b = find(a), find(b)
        if a != b:
            parent[a] = b
    root = np.array([find(i) for i in range(len(parent))])[weld.reshape(-1)]
    first = np.array([p.vertices[0] for p in mesh.polygons])
    mat = np.empty(len(mesh.polygons), np.int32)
    mesh.polygons.foreach_get("material_index", mat)
    where = root[first]
    out = {}
    for face, key in enumerate(where):
        out.setdefault(int(key), []).append(face)
    label = lambda faces: (mesh.materials[int(np.bincount(mat[faces]).argmax())].name.split("_")[2] if len(mesh.materials) and mesh.materials[int(np.bincount(mat[faces]).argmax())] and mesh.materials[int(np.bincount(mat[faces]).argmax())].name.startswith("SN_Mat_") else "Parte")
    items = [(label(f), f) for f in out.values()]
    if len(items) > limit:  # folhagem, telhas, rebites: um componente por material
        merged = {}
        for name, faces in items:
            merged.setdefault(name, []).extend(faces)
        items = list(merged.items())
    return items


def _extract(mesh, faces, name):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.faces.ensure_lookup_table()
    keep = np.zeros(len(bm.faces), bool)
    keep[faces] = True
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if not keep[f.index]], context="FACES")
    used = sorted({f.material_index for f in bm.faces})
    for f in bm.faces:
        f.material_index = used.index(f.material_index)
    piece = bpy.data.meshes.new(name)
    bm.to_mesh(piece)
    bm.free()
    for i in used:
        if i < len(mesh.materials):
            piece.materials.append(mesh.materials[i])
    return piece


HANDLERS = {"edit_house": lambda args: assembly.edit(FAMILY, args), "make_version": tool_make_version}
MUTATING = set(HANDLERS)
SCHEMAS = []
