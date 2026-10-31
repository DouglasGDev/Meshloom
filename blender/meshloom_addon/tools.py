import ast
import contextlib
import io
import math
import os
import re
import time

import bmesh
import bpy
import mathutils
from mathutils import Euler, Vector

from . import capture, scene

NAME_RE = re.compile(r"^SN_[A-Za-z][A-Za-z0-9_]{1,63}$")
MAT_NAME_RE = re.compile(r"^SN_Mat_[A-Za-z0-9_]{2,48}$")
HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
PRIMITIVES = {"cube", "cylinder", "cone", "sphere", "torus"}
STAGES = {"prep", "blockout", "refine", "materials", "animation", "validate", "export"}
STAGE_ALIASES = {
    "done": "validate",
    "finish": "validate",
    "finished": "validate",
    "final": "validate",
    "finalizado": "validate",
    "concluido": "validate",
    "concluído": "validate",
    "validacao": "validate",
    "validação": "validate",
    "modeling": "refine",
    "modelagem": "refine",
    "material": "materials",
    "materiais": "materials",
    "animacao": "animation",
    "animação": "animation",
    "exportar": "export",
}
PLAN_STATUS = {"pending", "in_progress", "done", "blocked"}
PLAN_STATUS_ALIASES = {
    "completed": "done",
    "complete": "done",
    "finished": "done",
    "finish": "done",
    "feito": "done",
    "concluido": "done",
    "concluído": "done",
    "terminado": "done",
    "in progress": "in_progress",
    "in-progress": "in_progress",
    "inprogress": "in_progress",
    "em andamento": "in_progress",
    "em_andamento": "in_progress",
    "andamento": "in_progress",
    "active": "in_progress",
    "doing": "in_progress",
    "todo": "pending",
    "queued": "pending",
    "waiting": "pending",
    "pendente": "pending",
    "bloqueado": "blocked",
}
MATERIAL_PRESETS = {"fabric", "wood", "leather", "metal", "glass", "plastic", "custom"}
TEXTURE_KINDS = {"none", "noise", "wave", "voronoi", "image"}
SHADING_MODES = {"solid": "SOLID", "material": "MATERIAL", "rendered": "RENDERED"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp", ".exr"}
MODEL_EXTENSIONS = {".gltf", ".glb"}
MAX_MODEL_BYTES = 64 * 1024 * 1024
MAX_MODEL_TRIS = 300000
CAMERA_TYPES = {"persp": "PERSP", "ortho": "ORTHO"}
LIGHT_TYPES = {"sun": "SUN", "area": "AREA", "point": "POINT", "spot": "SPOT"}
LIGHT_ENERGY = {"sun": 3.0, "area": 150.0, "point": 100.0, "spot": 200.0}
ENGINE_CANDIDATES = {
    "eevee": ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"),
    "cycles": ("CYCLES",),
    "workbench": ("BLENDER_WORKBENCH",),
}
AUDIO_EXTENSIONS = {".wav", ".mp3", ".ogg", ".flac"}
MAX_AUDIO_BYTES = 50 * 1024 * 1024

PRESET_DEFAULTS = {
    "fabric": {"roughness": 0.9, "metallic": 0.0, "sheen": 0.3, "texture": "noise", "scale": 80.0, "bump": 0.12},
    "wood": {"roughness": 0.45, "metallic": 0.0, "sheen": 0.0, "texture": "wave", "scale": 4.0, "bump": 0.18},
    "leather": {"roughness": 0.55, "metallic": 0.0, "sheen": 0.1, "texture": "voronoi", "scale": 35.0, "bump": 0.22},
    "metal": {"roughness": 0.3, "metallic": 1.0, "sheen": 0.0, "texture": "none", "scale": 6.0, "bump": 0.0},
    "glass": {"roughness": 0.06, "metallic": 0.0, "sheen": 0.0, "texture": "none", "scale": 6.0, "bump": 0.0},
    "plastic": {"roughness": 0.35, "metallic": 0.0, "sheen": 0.0, "texture": "none", "scale": 6.0, "bump": 0.0},
    "custom": {"roughness": 0.5, "metallic": 0.0, "sheen": 0.0, "texture": "none", "scale": 6.0, "bump": 0.0},
}


class ToolError(Exception):
    def __init__(self, code, message, hint=""):
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint


def _fmt(value):
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return text.replace(".", ",") if text else "0"


def _vec(values, label, positive=False, allow_zero=True):
    if not isinstance(values, (list, tuple)) or len(values) != 3:
        raise ToolError("INVALID_PARAM", f"{label} precisa ser uma lista de 3 números.")
    out = []
    for value in values:
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ToolError("INVALID_PARAM", f"{label} contém valor não numérico.")
        if positive and value <= 0:
            raise ToolError("INVALID_PARAM", f"{label} precisa ser positiva.")
        if not allow_zero and abs(value) < 1e-9:
            raise ToolError("INVALID_PARAM", f"{label} não pode ser zero.")
        out.append(float(value))
    return out


def _check_name(name):
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise ToolError(
            "INVALID_PARAM",
            f"Nome inválido: {name!r}.",
            "Use o padrão SN_Nome em CamelCase, ex.: SN_Cube_Base.",
        )
    return name


def _check_material_name(name):
    if not isinstance(name, str) or not MAT_NAME_RE.match(name):
        raise ToolError(
            "INVALID_PARAM",
            f"Nome de material inválido: {name!r}.",
            'Use SN_Mat_Nome com 2 a 48 caracteres alfanuméricos, ex.: "SN_Mat_Madeira".',
        )
    return name


def _hex_to_linear(hex_color):
    if not isinstance(hex_color, str) or not HEX_RE.match(hex_color):
        raise ToolError(
            "INVALID_PARAM",
            "base_color precisa ser hex sRGB no formato #RRGGBB.",
            'Ex.: "#8B5A2B".',
        )
    raw = [int(hex_color[i : i + 2], 16) / 255.0 for i in (1, 3, 5)]

    def linear(channel):
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    return tuple(linear(channel) for channel in raw) + (1.0,)


def _linear_to_hex(rgba):
    def srgb(channel):
        channel = max(0.0, min(1.0, channel))
        if channel <= 0.0031308:
            return channel * 12.92
        return 1.055 * (channel ** (1.0 / 2.4)) - 0.055

    return "#" + "".join(f"{round(srgb(channel) * 255):02X}" for channel in rgba[:3])


def _float_arg(args, key, default, low=0.0, high=1.0):
    value = args.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ToolError("INVALID_PARAM", f"{key} precisa ser numero entre {low} e {high}.")
    value = float(value)
    if not low <= value <= high:
        raise ToolError("INVALID_PARAM", f"{key} precisa ficar entre {low} e {high}.")
    return value


def _node_input(node, *names):
    for name in names:
        socket = node.inputs.get(name)
        if socket is not None:
            return socket
    return None


def _set_node_input(node, names, value):
    socket = _node_input(node, *names)
    if socket is not None:
        socket.default_value = value
        return True
    return False


def _lookup(name):
    coll = bpy.data.collections.get(scene.COLLECTION_NAME)
    if coll is not None:
        obj = coll.all_objects.get(name)
        if obj is not None:
            return obj
    if bpy.data.objects.get(name) is not None:
        raise ToolError(
            "OUTSIDE_WORKSPACE",
            f"{name} existe fora da coleção Meshloom.",
            "Opere apenas objetos SN_* dentro da coleção Meshloom.",
        )
    raise ToolError(
        "OBJECT_NOT_FOUND",
        f"{name} não existe na coleção Meshloom.",
        "Chame scene_digest para conferir os nomes atuais antes de repetir.",
    )


def _bbox_world(obj):
    bpy.context.view_layer.update()
    pts = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    mins = [round(min(p[i] for p in pts), 5) for i in range(3)]
    maxs = [round(max(p[i] for p in pts), 5) for i in range(3)]
    return {"min": mins, "max": maxs}


def _rest_location(obj, support_name, x=None, y=None):
    support = _lookup(support_name)
    if support is obj:
        raise ToolError("INVALID_PARAM", "Um objeto não pode repousar sobre si mesmo.")
    bpy.context.view_layer.update()
    box = _bbox_world(support)
    height = obj.dimensions[2]
    location = [
        (box["min"][0] + box["max"][0]) / 2 if x is None else x,
        (box["min"][1] + box["max"][1]) / 2 if y is None else y,
        box["max"][2] + height / 2,
    ]
    return support, location


def _parent(obj, parent_name):
    if parent_name is None:
        bpy.context.view_layer.update()
        world = obj.matrix_world.copy()
        obj.parent = None
        obj.matrix_world = world
        return
    parent = _lookup(parent_name)
    if parent is obj:
        raise ToolError("INVALID_PARAM", "Um objeto não pode ser pai de si mesmo.")
    bpy.context.view_layer.update()
    world = obj.matrix_world.copy()
    obj.parent = parent
    obj.matrix_parent_inverse = parent.matrix_world.inverted()
    obj.matrix_world = world


def _build_mesh(kind, name, dims, segments):
    bm = bmesh.new()
    if kind == "cube":
        bmesh.ops.create_cube(bm, size=1.0)
        target_scale = dims
    elif kind == "sphere":
        bmesh.ops.create_uvsphere(
            bm, u_segments=segments, v_segments=max(4, segments // 2), radius=0.5
        )
        target_scale = dims
    elif kind == "cylinder":
        bmesh.ops.create_cone(
            bm,
            cap_ends=True,
            cap_tris=False,
            segments=segments,
            radius1=0.5,
            radius2=0.5,
            depth=1.0,
        )
        target_scale = dims
    elif kind == "cone":
        bmesh.ops.create_cone(
            bm,
            cap_ends=True,
            cap_tris=False,
            segments=segments,
            radius1=0.5,
            radius2=0.0,
            depth=1.0,
        )
        target_scale = dims
    elif kind == "torus":
        bm.free()
        return _build_torus_mesh(name, dims, segments)
    else:
        bm.free()
        raise ToolError("UNSUPPORTED", f"Primitiva desconhecida: {kind}.")
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    return mesh, target_scale


def _build_torus_mesh(name, dims, segments):
    outer = dims[0]
    tube = dims[2]
    if tube >= outer:
        raise ToolError(
            "INVALID_PARAM",
            "O diâmetro do tubo do toro precisa ser menor que o diâmetro externo.",
        )
    major = outer / 2.0 - tube / 2.0
    minor = tube / 2.0
    major_segs = max(8, segments)
    minor_segs = max(6, segments // 2)
    verts = []
    for i in range(major_segs):
        a = 2.0 * math.pi * i / major_segs
        ca, sa = math.cos(a), math.sin(a)
        for j in range(minor_segs):
            b = 2.0 * math.pi * j / minor_segs
            r = major + minor * math.cos(b)
            verts.append((r * ca, r * sa, minor * math.sin(b)))
    faces = []
    for i in range(major_segs):
        i2 = (i + 1) % major_segs
        for j in range(minor_segs):
            j2 = (j + 1) % minor_segs
            faces.append(
                (
                    i * minor_segs + j,
                    i2 * minor_segs + j,
                    i2 * minor_segs + j2,
                    i * minor_segs + j2,
                )
            )
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    return mesh, (dims[0] / outer if outer else 1.0, dims[1] / outer, 1.0)


def tool_scene_digest(args):
    include = args.get("include") or [
        "objects",
        "materials",
        "actions",
        "hierarchy",
        "selection",
    ]
    if not isinstance(include, list) or any(
        item
        not in {
            "objects",
            "materials",
            "actions",
            "hierarchy",
            "selection",
            "camera",
            "render",
            "world",
            "audio",
        }
        for item in include
    ):
        raise ToolError("INVALID_PARAM", "include inválido.")
    max_objects = args.get("max_objects", 300)
    if not isinstance(max_objects, int) or isinstance(max_objects, bool):
        raise ToolError("INVALID_PARAM", "max_objects precisa ser inteiro.")
    max_objects = max(1, min(2000, max_objects))
    data = scene.digest(include=include, max_objects=max_objects)
    count = data["object_count"]
    summary = (
        f"Cena rev {data['rev']}: {count} objeto(s), {data['total_tris']} tris, "
        f"frame {data['frame']}."
    )
    return {"summary": summary, "data": data, "changed": {"added": [], "modified": [], "removed": []}}


def _unique_primitive_name(kind):
    base = "SN_" + kind.capitalize()
    name = base
    index = 2
    while bpy.data.objects.get(name) is not None:
        name = f"{base}_{index}"
        index += 1
    return name


def _reject_unknown(args, allowed, hint):
    unknown = sorted(key for key in args if key not in allowed)
    if unknown:
        raise ToolError(
            "INVALID_PARAM",
            f"Argumentos desconhecidos: {', '.join(unknown)}.",
            f"Use apenas: {', '.join(sorted(allowed))}. {hint}".strip(),
        )


def tool_add_primitive(args):
    _reject_unknown(
        args,
        {
            "type",
            "name",
            "dimensions_m",
            "location_m",
            "rest_on",
            "rotation_deg",
            "segments",
            "shade_smooth",
            "parent",
            "collection",
        },
        "Posições vão em location_m e tamanhos em dimensions_m, em metros.",
    )
    kind_given = args.get("type")
    kind = "cube" if kind_given is None else kind_given
    omitted = []
    if kind not in PRIMITIVES:
        raise ToolError(
            "INVALID_PARAM",
            f"type precisa ser um de {sorted(PRIMITIVES)}.",
            'Ex.: {"type":"cube","name":"SN_Caixa","dimensions_m":[0.5,0.5,0.5],'
            '"location_m":[0,0,0.25]}. Se omitir type, o padrão é cube.',
        )
    if kind_given is None:
        omitted.append("type=cube")
    raw_name = args.get("name")
    if raw_name is None or raw_name == "":
        name = _unique_primitive_name(kind)
        omitted.append(f"name={name}")
    else:
        name = _check_name(raw_name)
    default_dims = [1.0, 1.0, 0.25] if kind == "torus" else [1.0, 1.0, 1.0]
    if "dimensions_m" not in args:
        omitted.append(
            "dimensions_m=" + "×".join(_fmt(v) for v in default_dims) + " m"
        )
    dims = _vec(args.get("dimensions_m", default_dims), "dimensions_m", positive=True)
    rest_on = args.get("rest_on")
    if rest_on is not None and not isinstance(rest_on, str):
        raise ToolError(
            "INVALID_PARAM",
            "rest_on precisa ser o nome do objeto de apoio.",
            "Use o nome SN_* do apoio, ex.: rest_on: \"SN_CuboBase\".",
        )
    if "location_m" in args:
        has_location = True
        location = _vec(args["location_m"], "location_m")
    elif rest_on is None:
        has_location = True
        location = [0.0, 0.0, dims[2] / 2.0]
        omitted.append("location_m=(0, 0, altura/2) no chão")
    else:
        has_location = False
        location = [0.0, 0.0, 0.0]
    rotation = _vec(args.get("rotation_deg", [0.0, 0.0, 0.0]), "rotation_deg")
    segments = args.get("segments", 32)
    if not isinstance(segments, int) or isinstance(segments, bool) or not 8 <= segments <= 128:
        raise ToolError("INVALID_PARAM", "segments precisa ser inteiro entre 8 e 128.")
    collection = args.get("collection", scene.COLLECTION_NAME)
    if collection != scene.COLLECTION_NAME:
        raise ToolError(
            "OUTSIDE_WORKSPACE",
            f"Coleção {collection!r} fora do escopo.",
            "Use a coleção Meshloom.",
        )
    if bpy.data.objects.get(name) is not None:
        raise ToolError(
            "OBJECT_EXISTS",
            f"Já existe um objeto chamado {name}.",
            "Não repita esta criação. Use set_transform para ajustar o objeto existente "
            "ou delete_object e crie com outro nome.",
        )
    parent_name = rest_on if rest_on is not None else args.get("parent")
    if parent_name is not None:
        _lookup(parent_name)

    before = scene.snapshot_state()
    coll = scene.ensure_collection()
    mesh, target_scale = _build_mesh(kind, name, dims, segments)
    obj = bpy.data.objects.new(name, mesh)
    coll.objects.link(obj)
    obj.rotation_euler = Euler([math.radians(v) for v in rotation], "XYZ")
    obj.location = location
    obj.scale = target_scale
    if args.get("shade_smooth"):
        for poly in mesh.polygons:
            poly.use_smooth = True
    scene.apply_scale(obj)
    if rest_on is not None:
        support, rest_location = _rest_location(
            obj,
            rest_on,
            x=location[0] if has_location else None,
            y=location[1] if has_location else None,
        )
        obj.location = rest_location
    if parent_name is not None:
        _parent(obj, parent_name)
    scene.select_only(obj)
    bpy.context.view_layer.update()
    world_location = obj.matrix_world.translation
    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()
    width, depth, height = obj.dimensions
    summary = (
        f"{name} criado: {_fmt(width)} × {_fmt(depth)} × {_fmt(height)} m, "
        f"centro ({_fmt(world_location.x)}, {_fmt(world_location.y)}, {_fmt(world_location.z)})."
    )
    if rest_on is not None:
        summary += f" Apoiado em {rest_on}."
        if not has_location:
            summary += (
                " rest_on sem location_m centraliza em x=0, y=0;"
                " para cantos, informe location_m [x, y]."
            )
    if omitted:
        summary += " Padrões aplicados: " + ", ".join(omitted) + "."
    data = {
        "name": name,
        "polygons": len(mesh.polygons),
        "verts": len(mesh.vertices),
        "dims_m": [round(v, 5) for v in (width, depth, height)],
        "location_m": [
            round(world_location.x, 5),
            round(world_location.y, 5),
            round(world_location.z, 5),
        ],
        "parent": parent_name,
        "bbox_world": _bbox_world(obj),
    }
    return {"summary": summary, "data": data, "changed": changed}


def tool_set_transform(args):
    _reject_unknown(
        args,
        {
            "object",
            "location_m",
            "delta_m",
            "rotation_deg",
            "scale",
            "rest_on",
            "parent",
            "apply_scale",
        },
        "Posição absoluta em location_m; deslocamento relativo em delta_m.",
    )
    name = args.get("object")
    if not isinstance(name, str):
        raise ToolError(
            "INVALID_PARAM",
            "object precisa ser o nome de um objeto.",
            "Informe object com o nome SN_* do alvo, ex.: object: \"SN_CuboBase\". "
            "Use delta_m para deslocamento relativo e rotation_deg/scale para o resto; "
            "não envie object_name, translation ou action.",
        )
    rest_on = args.get("rest_on")
    if rest_on is not None:
        if not isinstance(rest_on, str):
            raise ToolError(
                "INVALID_PARAM",
                "rest_on precisa ser o nome do objeto de apoio.",
                "Use o nome SN_* do apoio, ex.: rest_on: \"SN_CuboBase\".",
            )
        if "location_m" in args:
            raise ToolError(
                "INVALID_PARAM",
                "Use location_m ou rest_on, não ambos.",
                "rest_on calcula x, y e z sobre o apoio e define o parent.",
            )
    if "delta_m" in args and ("location_m" in args or rest_on is not None):
        raise ToolError(
            "INVALID_PARAM",
            "Use delta_m sozinho, sem location_m ou rest_on.",
            "delta_m é um deslocamento relativo em metros a partir da posição atual.",
        )
    if not any(
        key in args
        for key in ("location_m", "delta_m", "rotation_deg", "scale", "parent", "rest_on")
    ):
        raise ToolError(
            "INVALID_PARAM",
            "Informe location_m, delta_m, rotation_deg, scale, parent ou rest_on.",
        )
    obj = _lookup(name)
    location = delta = rotation = scale = None
    if "location_m" in args:
        location = _vec(args["location_m"], "location_m")
    if "delta_m" in args:
        delta = _vec(args["delta_m"], "delta_m")
    if "rotation_deg" in args:
        rotation = _vec(args["rotation_deg"], "rotation_deg")
    if "scale" in args:
        scale = _vec(args["scale"], "scale", positive=True)
    parent_name = rest_on if rest_on is not None else args.get("parent", "__absent__")
    if parent_name != "__absent__" and parent_name is not None:
        _lookup(parent_name)

    before = scene.snapshot_state()
    if location is not None:
        if obj.parent is None:
            obj.location = location
        else:
            bpy.context.view_layer.update()
            matrix = obj.matrix_world.copy()
            matrix.translation = Vector(location)
            obj.matrix_world = matrix
    if delta is not None:
        bpy.context.view_layer.update()
        matrix = obj.matrix_world.copy()
        matrix.translation = matrix.translation + Vector(delta)
        obj.matrix_world = matrix
    if rotation is not None:
        obj.rotation_euler = Euler([math.radians(v) for v in rotation], "XYZ")
    if scale is not None:
        obj.scale = scale
    if args.get("apply_scale", True):
        scene.apply_scale(obj)
    bpy.context.view_layer.update()
    if rest_on is not None:
        _, rest_location = _rest_location(obj, rest_on)
        matrix = obj.matrix_world.copy()
        matrix.translation = Vector(rest_location)
        obj.matrix_world = matrix
    if parent_name != "__absent__":
        _parent(obj, parent_name)
    bpy.context.view_layer.update()
    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    if changed["added"] or changed["modified"] or changed["removed"]:
        scene.bump()
    world_location = obj.matrix_world.translation
    loc, dims = world_location, obj.dimensions
    summary = (
        f"{name} em ({_fmt(loc.x)}, {_fmt(loc.y)}, {_fmt(loc.z)}) m, "
        f"dims {_fmt(dims.x)} × {_fmt(dims.y)} × {_fmt(dims.z)} m."
    )
    if rest_on is not None:
        summary += f" Apoiado em {rest_on}."
    data = {
        "object": name,
        "location_m": [round(loc.x, 5), round(loc.y, 5), round(loc.z, 5)],
        "rotation_deg": [round(math.degrees(a), 3) for a in obj.rotation_euler],
        "dimensions_m": [round(d, 5) for d in obj.dimensions],
        "parent": obj.parent.name if obj.parent else None,
        "bbox_world": _bbox_world(obj),
    }
    return {"summary": summary, "data": data, "changed": changed}


def tool_delete_object(args):
    name = args.get("object")
    if not isinstance(name, str):
        raise ToolError(
            "INVALID_PARAM",
            "object precisa ser o nome do objeto a remover.",
            'Informe o nome SN_* exato do digest, ex.: object: "SN_Perna_FE".',
        )
    obj = _lookup(name)
    before = scene.snapshot_state()
    children = [child.name for child in obj.children]
    for child_name in children:
        _parent(bpy.data.objects[child_name], None)
    data_block = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    if data_block is not None and data_block.users == 0:
        if isinstance(data_block, bpy.types.Mesh):
            bpy.data.meshes.remove(data_block)
        elif isinstance(data_block, bpy.types.Camera):
            bpy.data.cameras.remove(data_block)
        elif isinstance(data_block, bpy.types.Light):
            bpy.data.lights.remove(data_block)
    bpy.context.view_layer.update()
    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()
    summary = f"{name} removido."
    if children:
        summary += f" Filhos soltos: {', '.join(children)}."
    return {
        "summary": summary,
        "data": {"name": name, "children_unparented": children},
        "changed": changed,
    }


def _remove_rigid_body(obj):
    if obj.rigid_body is None:
        return False
    world = bpy.context.scene.rigidbody_world
    if world is None or obj.name not in world.collection.objects:
        return False
    override = dict(
        active_object=obj,
        object=obj,
        selected_objects=[obj],
        selected_editable_objects=[obj],
    )
    with bpy.context.temp_override(**override):
        try:
            bpy.ops.rigidbody.object_remove()
        except Exception:
            world.collection.objects.unlink(obj)
    return obj.rigid_body is None


def tool_group_objects(args):
    _reject_unknown(
        args,
        {"objects", "mode", "name", "root"},
        'Peças vão em objects; use mode "join" ou "parent".',
    )
    names = args.get("objects")
    if not isinstance(names, list) or not 2 <= len(names) <= 64:
        raise ToolError(
            "INVALID_PARAM",
            "objects precisa ser uma lista de 2 a 64 nomes SN_*.",
            'Ex.: {"objects": ["SN_Perna_1", "SN_Perna_2", "SN_Assento"], "mode": "join"}.',
        )
    if any(not isinstance(item, str) for item in names):
        raise ToolError("INVALID_PARAM", "objects precisa conter apenas nomes SN_*.")
    if len(set(names)) != len(names):
        raise ToolError("INVALID_PARAM", "objects tem nomes repetidos.")
    members = [_lookup(_check_name(item)) for item in names]
    member_names = [obj.name for obj in members]
    mode = args.get("mode", "join")
    if mode not in {"join", "parent"}:
        raise ToolError(
            "INVALID_PARAM", f"mode inválido: {mode!r}.", 'Use "join" ou "parent".'
        )
    new_name = args.get("name")
    if new_name is not None:
        _check_name(new_name)
    before = scene.snapshot_state()
    stripped = [obj.name for obj in members if _remove_rigid_body(obj)]
    if stripped:
        world = bpy.context.scene.rigidbody_world
        if world is not None and world.point_cache.is_baked:
            try:
                with bpy.context.temp_override(scene=bpy.context.scene):
                    bpy.ops.ptcache.free_bake_all()
            except Exception:
                pass

    if mode == "join":
        non_mesh = [obj.name for obj in members if obj.type != "MESH" or obj.data is None]
        if non_mesh:
            raise ToolError(
                "INVALID_PARAM",
                f"join só aceita malhas: {', '.join(non_mesh)} não é mesh.",
                "Use mode parent para agrupar objetos que não são malha.",
            )
        animated = [
            obj.name
            for obj in members
            if obj.animation_data is not None and obj.animation_data.action is not None
        ]
        if animated:
            raise ToolError(
                "INVALID_PARAM",
                f"Peças animadas não podem ser unidas: {', '.join(animated)}.",
                "Una as peças primeiro; anime o objeto final depois.",
            )
        roots = [
            obj for obj in members if obj.parent is None or obj.parent not in members
        ]
        active = max(
            roots or members, key=lambda obj: obj.dimensions.x * obj.dimensions.y * obj.dimensions.z
        )
        if new_name is not None and new_name != active.name:
            existing = bpy.data.objects.get(new_name)
            if existing is not None and existing.name not in member_names:
                raise ToolError(
                    "OBJECT_EXISTS",
                    f"Já existe um objeto chamado {new_name}.",
                    "Escolha outro name ou delete_object antes.",
                )
        if bpy.context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        scene.deselect_all()
        for obj in members:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = active
        orphan_meshes = [
            obj.data for obj in members if obj is not active and obj.data is not None
        ]
        bpy.ops.object.join()
        joined = active
        if new_name is not None and joined.name != new_name:
            joined.name = new_name
        for mesh in orphan_meshes:
            if mesh.users == 0:
                bpy.data.meshes.remove(mesh)
        scene.apply_scale(joined)
        joined.data.update()
        bpy.context.view_layer.update()
        after = scene.snapshot_state()
        changed = scene.diff_state(before, after)
        scene.bump()
        summary = (
            f"{len(member_names)} peças unidas em {joined.name}: "
            f"{len(joined.data.polygons)} faces, {len(joined.material_slots)} materiais, "
            f"{scene.triangles(joined)} tris."
        )
        if stripped:
            summary += (
                f" Física removida de {', '.join(stripped)}; reaplique add_rigid_body "
                f"em {joined.name} se o pedido for de física."
            )
        data = scene.object_state(joined)
        data["mode"] = "join"
        data["members"] = member_names
        data["bbox_world"] = _bbox_world(joined)
        if stripped:
            data["rigid_bodies_removed"] = stripped
        return {"summary": summary, "data": data, "changed": changed}

    root_name = args.get("root")
    root = _lookup(_check_name(root_name)) if root_name is not None else members[0]
    targets = [obj for obj in members if obj is not root]
    if not targets:
        raise ToolError(
            "INVALID_PARAM",
            "parent precisa de ao menos um objeto além do root.",
            "Inclua as peças filhas em objects ou omita root para usar o primeiro como raiz.",
        )
    for obj in targets:
        ancestor = root
        while ancestor is not None:
            if ancestor is obj:
                raise ToolError(
                    "INVALID_PARAM",
                    f"{obj.name} é ancestral de {root.name}; o parent criaria um ciclo.",
                )
            ancestor = ancestor.parent
    for obj in targets:
        _parent(obj, root.name)
    bpy.context.view_layer.update()
    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()
    target_names = [obj.name for obj in targets]
    summary = (
        f"{len(target_names)} peças fixadas sob {root.name}: "
        f"{', '.join(target_names)}. Posições no mundo mantidas."
    )
    if stripped:
        summary += (
            f" Física removida de {', '.join(stripped)}; para simular, use mode join "
            "e aplique add_rigid_body no objeto unido."
        )
    data = {
        "mode": "parent",
        "root": root.name,
        "members": target_names,
        "parent": root.parent.name if root.parent else None,
        "bbox_world": _bbox_world(root),
    }
    if stripped:
        data["rigid_bodies_removed"] = stripped
    return {"summary": summary, "data": data, "changed": changed}


def _alive(obj):
    try:
        return obj.name
    except ReferenceError:
        return None


def _cleanup_imported(imported, extra_meshes=()):
    for obj in imported:
        name = _alive(obj)
        if name is None:
            continue
        target = bpy.data.objects.get(name)
        if target is not None:
            bpy.data.objects.remove(target, do_unlink=True)
    for mesh in extra_meshes:
        try:
            users = mesh.users
            name = mesh.name
        except ReferenceError:
            continue
        if users == 0:
            leftover = bpy.data.meshes.get(name)
            if leftover is not None:
                bpy.data.meshes.remove(leftover)


def _rename_imported_materials(obj):
    renamed = []
    for slot in obj.material_slots:
        mat = slot.material
        if mat is None or MAT_NAME_RE.match(mat.name):
            continue
        raw = re.sub(r"[^A-Za-z0-9]+", "_", mat.name or "Material").strip("_") or "Material"
        base = ("SN_Mat_" + raw)[:48].rstrip("_")
        if not MAT_NAME_RE.match(base):
            base = "SN_Mat_Material"
        candidate = base
        counter = 2
        while True:
            existing = bpy.data.materials.get(candidate)
            if existing is None or existing is mat:
                break
            tail = f"_{counter}"
            candidate = base[: 48 - len(tail)] + tail
            counter += 1
        mat.name = candidate
        renamed.append(candidate)
    return renamed


def tool_import_model(args):
    _reject_unknown(
        args,
        {"path", "name", "location_m", "rotation_deg", "scale"},
        'Use o path devolvido por download_model e um name SN_*.',
    )
    name = _check_name(args.get("name"))
    raw_path = args.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ToolError(
            "INVALID_PARAM",
            "Falta path.",
            'Passe o caminho absoluto devolvido por download_model, ex.: '
            '{"path": "C:/Users/<voce>/.meshloom/models/WoodenChair_01_1k/WoodenChair_01_1k.gltf", "name": "SN_Cadeira"}.',
        )
    path = os.path.abspath(os.path.expanduser(raw_path.strip()))
    ext = os.path.splitext(path)[1].lower()
    if ext not in MODEL_EXTENSIONS:
        raise ToolError(
            "INVALID_PARAM",
            f"Extensão não suportada: {ext or 'sem extensão'}.",
            "import_model aceita .gltf ou .glb baixados por download_model.",
        )
    if not os.path.isfile(path):
        raise ToolError(
            "MODEL_NOT_FOUND",
            f"Arquivo não encontrado: {path}.",
            "Use o path exato devolvido por download_model; nunca invente caminhos.",
        )
    try:
        file_size = os.path.getsize(path)
    except OSError as exc:
        raise ToolError("MODEL_NOT_FOUND", f"Não foi possível ler {path}: {exc}", "Baixe o modelo de novo.")
    if file_size > MAX_MODEL_BYTES:
        raise ToolError(
            "INVALID_PARAM",
            f"Arquivo grande demais ({round(file_size / 1048576)} MB).",
            "Use download_model com size 1k ou escolha um modelo mais leve.",
        )
    if scene.get_object(name) is not None or bpy.data.objects.get(name) is not None:
        raise ToolError(
            "OBJECT_EXISTS",
            f"Já existe um objeto chamado {name}.",
            "Escolha outro name ou delete_object antes de importar.",
        )
    location = _vec(args["location_m"], "location_m") if args.get("location_m") is not None else None
    rotation = _vec(args.get("rotation_deg", [0.0, 0.0, 0.0]), "rotation_deg")
    scale = _vec(args["scale"], "scale", positive=True) if args.get("scale") is not None else None

    before = scene.snapshot_state()
    existing = set(bpy.data.objects)
    scene.deselect_all()
    try:
        bpy.ops.import_scene.gltf(filepath=path)
    except Exception as exc:
        raise ToolError(
            "IMPORT_FAILED",
            f"Blender não conseguiu importar {os.path.basename(path)}: {exc}",
            "Confira se o download veio completo; se persistir, escolha outro modelo.",
        )
    imported = [obj for obj in bpy.data.objects if obj not in existing]
    orphan_meshes = []
    try:
        meshes = [obj for obj in imported if obj.type == "MESH" and obj.data is not None]
        if not meshes:
            raise ToolError(
                "IMPORT_FAILED",
                "O arquivo não produziu malha.",
                "Escolha outro modelo; para formas simples use add_primitive.",
            )
        coll = scene.ensure_collection()
        for obj in imported:
            if coll not in obj.users_collection:
                coll.objects.link(obj)
            for other in list(obj.users_collection):
                if other is not coll:
                    other.objects.unlink(obj)
        bpy.context.view_layer.update()
        active = max(
            meshes, key=lambda obj: obj.dimensions.x * obj.dimensions.y * obj.dimensions.z
        )
        scene.deselect_all()
        for obj in meshes:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = active
        active_name = active.name
        imported_names = [obj.name for obj in imported]
        orphan_meshes = [obj.data for obj in meshes if obj is not active and obj.data is not None]
        if len(meshes) > 1:
            bpy.ops.object.join()
        joined = bpy.data.objects.get(active_name)
        if joined is None:
            raise ToolError(
                "IMPORT_FAILED",
                "A junção das malhas importadas falhou.",
                "Escolha outro modelo; para formas simples use add_primitive.",
            )
        imported = [joined]
        world = joined.matrix_world.copy()
        joined.parent = None
        joined.matrix_world = world
        for leftover_name in imported_names:
            if leftover_name == joined.name:
                continue
            leftover = bpy.data.objects.get(leftover_name)
            if leftover is not None:
                bpy.data.objects.remove(leftover, do_unlink=True)
        for mesh in orphan_meshes:
            try:
                users = mesh.users
                mesh_name = mesh.name
            except ReferenceError:
                continue
            if users == 0:
                leftover_mesh = bpy.data.meshes.get(mesh_name)
                if leftover_mesh is not None:
                    bpy.data.meshes.remove(leftover_mesh)
        orphan_meshes = []

        scene.select_only(joined)
        bpy.context.view_layer.objects.active = joined
        try:
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        except Exception:
            pass
        if any(abs(value) > 1e-9 for value in rotation):
            joined.rotation_mode = "XYZ"
            joined.rotation_euler = Euler([math.radians(value) for value in rotation], "XYZ")
        if scale is not None:
            joined.scale = scale
            try:
                bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
            except Exception:
                pass
        bpy.context.view_layer.update()

        tris = scene.triangles(joined)
        if tris > MAX_MODEL_TRIS:
            raise ToolError(
                "MODEL_TOO_HEAVY",
                f"{tris} tris é pesado demais para o viewport ao vivo (limite {MAX_MODEL_TRIS}).",
                "Escolha um modelo mais leve em find_model.",
            )

        box = _bbox_world(joined)
        center = [(box["min"][i] + box["max"][i]) / 2.0 for i in range(3)]
        if location is None:
            target = [0.0, 0.0, (box["max"][2] - box["min"][2]) / 2.0]
        else:
            target = location
        joined.location = [joined.location[i] + target[i] - center[i] for i in range(3)]
        joined.name = name
        if joined.data is not None:
            joined.data.name = name
        renamed_materials = _rename_imported_materials(joined)
        scene.apply_scale(joined)
        bpy.context.view_layer.update()
    except ToolError:
        _cleanup_imported(imported, orphan_meshes)
        raise
    except Exception as exc:
        _cleanup_imported(imported, orphan_meshes)
        raise ToolError(
            "IMPORT_FAILED",
            f"Falha ao preparar o modelo importado: {exc}",
            "Tente outro modelo ou monte com primitivas.",
        )
    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()
    final_box = _bbox_world(joined)
    dims = [round(final_box["max"][i] - final_box["min"][i], 3) for i in range(3)]
    summary = (
        f"Modelo importado como {joined.name}: {scene.triangles(joined)} tris, "
        f"{_fmt(dims[0])} × {_fmt(dims[1])} × {_fmt(dims[2])} m, "
        f"{len([slot for slot in joined.material_slots if slot.material])} material(is) SN_Mat_*, "
        f"base em z={_fmt(final_box['min'][2])} m."
    )
    if renamed_materials:
        summary += f" Materiais renomeados: {', '.join(renamed_materials)}."
    data = scene.object_state(joined)
    data["mode"] = "import"
    data["source_path"] = path
    data["source"] = "Poly Haven (CC0)"
    data["bbox_world"] = final_box
    if renamed_materials:
        data["materials_renamed"] = renamed_materials
    return {"summary": summary, "data": data, "changed": changed}


def _build_texture_nodes(node_tree, bsdf, base_color, kind, scale, bump_strength, image_path):
    nodes = node_tree.nodes
    links = node_tree.links
    if kind == "none":
        return "none"
    if kind == "image":
        try:
            image = bpy.data.images.load(image_path, check_existing=True)
        except Exception as exc:
            raise ToolError(
                "INVALID_PARAM",
                f"Não foi possível carregar a imagem: {exc}",
                "Verifique se o caminho existe e é um arquivo de imagem suportado.",
            )
        if image.size[0] == 0 or image.size[1] == 0:
            raise ToolError(
                "INVALID_PARAM",
                f"Imagem sem pixels legíveis: {image_path}.",
                "Use PNG/JPG/WebP válido.",
            )
        texture = nodes.new("ShaderNodeTexImage")
        texture.image = image
        texture.extension = "REPEAT"
        links.new(texture.outputs["Color"], bsdf.inputs["Base Color"])
        return "image"

    if kind == "noise":
        texture = nodes.new("ShaderNodeTexNoise")
        texture.inputs["Scale"].default_value = scale
        texture.inputs["Detail"].default_value = 4.0
        texture.inputs["Roughness"].default_value = 0.6
        source = texture.outputs["Fac"]
    elif kind == "wave":
        texture = nodes.new("ShaderNodeTexWave")
        texture.wave_type = "BANDS"
        texture.bands_direction = "X"
        texture.inputs["Scale"].default_value = scale
        texture.inputs["Distortion"].default_value = 6.0
        texture.inputs["Detail"].default_value = 2.0
        source = texture.outputs["Fac"]
    else:
        texture = nodes.new("ShaderNodeTexVoronoi")
        texture.feature = "F1"
        texture.inputs["Scale"].default_value = scale
        source = texture.outputs["Distance"]

    if kind == "wave":
        mix = nodes.new("ShaderNodeMixRGB")
        mix.blend_type = "MIX"
        mix.inputs["Color1"].default_value = base_color
        mix.inputs["Color2"].default_value = tuple(c * 0.72 for c in base_color[:3]) + (1.0,)
        links.new(source, mix.inputs["Fac"])
        links.new(mix.outputs["Color"], bsdf.inputs["Base Color"])

    if bump_strength > 0:
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_strength
        bump.inputs["Distance"].default_value = 0.02
        links.new(source, bump.inputs["Height"])
        links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return kind


def tool_create_material(args):
    name = _check_material_name(args.get("name"))
    preset = args.get("preset", "custom")
    if preset not in MATERIAL_PRESETS:
        raise ToolError(
            "INVALID_PARAM",
            f"preset inválido: {preset!r}.",
            'Use "fabric", "wood", "leather", "metal", "glass", "plastic" ou "custom".',
        )
    base_hex = args.get("base_color", "#B8B8B8")
    base_color = _hex_to_linear(base_hex)
    defaults = PRESET_DEFAULTS[preset]
    roughness = _float_arg(args, "roughness", defaults["roughness"])
    metallic = _float_arg(args, "metallic", defaults["metallic"])
    sheen = _float_arg(args, "sheen", defaults["sheen"])
    transmission = _float_arg(
        args, "transmission", 1.0 if preset == "glass" else 0.0
    )
    emission_strength = _float_arg(args, "emission_strength", 0.0, 0.0, 20.0)
    texture_kind = args.get("texture", defaults["texture"])
    if texture_kind not in TEXTURE_KINDS:
        raise ToolError(
            "INVALID_PARAM",
            f"texture inválida: {texture_kind!r}.",
            'Use "none", "noise", "wave", "voronoi" ou "image".',
        )
    scale = args.get("texture_scale", defaults["scale"])
    if isinstance(scale, bool) or not isinstance(scale, (int, float)) or scale <= 0:
        raise ToolError("INVALID_PARAM", "texture_scale precisa ser número maior que zero.")
    bump_strength = _float_arg(args, "bump_strength", defaults["bump"])
    image_path = args.get("image_path")
    if texture_kind == "image":
        if not isinstance(image_path, str) or not os.path.isfile(image_path):
            raise ToolError(
                "INVALID_PARAM",
                "texture image exige image_path de um arquivo existente.",
                "Use um caminho local fornecido pelo usuário; não invente caminhos.",
            )
        if os.path.splitext(image_path)[1].lower() not in IMAGE_EXTENSIONS:
            raise ToolError(
                "INVALID_PARAM",
                f"Extensão de imagem não suportada: {os.path.splitext(image_path)[1]}.",
                "Use PNG, JPG, WebP, TIFF, BMP ou EXR.",
            )
    if bpy.data.materials.get(name) is not None:
        raise ToolError(
            "MATERIAL_EXISTS",
            f"Já existe um material chamado {name}.",
            "Use assign_material para aplicar o existente ou escolha outro nome.",
        )

    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    node_tree = mat.node_tree
    node_tree.nodes.clear()
    output = node_tree.nodes.new("ShaderNodeOutputMaterial")
    output.location = (320, 0)
    bsdf = node_tree.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (0, 0)
    node_tree.links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
    _set_node_input(bsdf, ("Base Color",), base_color)
    _set_node_input(bsdf, ("Roughness",), roughness)
    _set_node_input(bsdf, ("Metallic",), metallic)
    _set_node_input(bsdf, ("Sheen Weight", "Sheen"), sheen)
    _set_node_input(bsdf, ("Transmission Weight", "Transmission"), transmission)
    _set_node_input(bsdf, ("Emission Color",), base_color)
    _set_node_input(bsdf, ("Emission Strength",), emission_strength)
    if preset == "glass":
        _set_node_input(bsdf, ("IOR",), 1.45)
    texture_used = _build_texture_nodes(
        node_tree, bsdf, base_color, texture_kind, float(scale), bump_strength, image_path
    )

    mat.diffuse_color = base_color
    mat.roughness = roughness
    mat.metallic = metallic
    mat["meshloom_preset"] = preset
    mat["meshloom_texture"] = texture_used
    mat["meshloom_base_color"] = _linear_to_hex(base_color)
    mat["meshloom_roughness"] = round(roughness, 3)
    mat["meshloom_metallic"] = round(metallic, 3)
    if texture_used == "image":
        mat["meshloom_image"] = os.path.basename(image_path)
    scene.bump()
    if texture_used == "image":
        texture_text = f"imagem {os.path.basename(image_path)}"
    elif texture_used == "noise":
        texture_text = f"ruído procedimental (escala {_fmt(float(scale))})"
    elif texture_used == "wave":
        texture_text = f"veios procedimentais (escala {_fmt(float(scale))})"
    elif texture_used == "voronoi":
        texture_text = f"voronoi procedimental (escala {_fmt(float(scale))})"
    else:
        texture_text = "sem textura"
    summary = (
        f"Material {name} criado: {_linear_to_hex(base_color)}, preset {preset}, "
        f"roughness {_fmt(roughness)}, metallic {_fmt(metallic)}, {texture_text}."
    )
    data = scene.material_state(mat)
    data["nodes"] = len(node_tree.nodes)
    return {
        "summary": summary,
        "data": data,
        "changed": {"added": [], "modified": [], "removed": []},
    }


def tool_assign_material(args):
    raw_object = args.get("object")
    raw_material = args.get("material")
    known_materials = sorted(mat.name for mat in bpy.data.materials if MAT_NAME_RE.match(mat.name))
    swapped_object = None
    if raw_object is None and isinstance(raw_material, str):
        candidate = raw_material.strip()
        if (
            scene.get_object(candidate) is not None
            and bpy.data.materials.get(candidate) is None
            and len(known_materials) == 1
        ):
            swapped_object = candidate
            raw_object = candidate
            raw_material = known_materials[0]
    if raw_object is None:
        material_hint = (
            "Materiais existentes: " + ", ".join(known_materials) + "."
            if known_materials
            else "Crie antes com create_material, ex.: name SN_Mat_Madeira."
        )
        if isinstance(raw_material, str) and scene.get_object(raw_material.strip()) is not None:
            raise ToolError(
                "INVALID_PARAM",
                f"{raw_material.strip()} é um objeto, não um material: object e material estão trocados.",
                f'Use assign_material {{"object": "{raw_material.strip()}", "material": "<nome SN_Mat_*>"}}. {material_hint}',
            )
        objects = sorted(obj.name for obj in scene.meshloom_objects())
        object_hint = (
            "Objetos existentes: " + ", ".join(objects) + "."
            if objects
            else "Crie o objeto antes com add_primitive."
        )
        raise ToolError(
            "INVALID_PARAM",
            "Falta object: informe qual objeto recebe o material.",
            f"{object_hint} {material_hint}",
        )
    name = _check_name(raw_object)
    obj = _lookup(name)
    if obj.type != "MESH" or obj.data is None:
        raise ToolError(
            "INVALID_PARAM",
            f"{name} não é um mesh.",
            "Materiais só podem ser atribuídos a objetos de malha.",
        )
    material_name = raw_material
    if isinstance(material_name, str):
        material_name = material_name.strip()
    known = known_materials
    valid_name = isinstance(material_name, str) and MAT_NAME_RE.match(material_name)
    material = bpy.data.materials.get(material_name) if valid_name else None
    fallback_from = None
    if (
        material is None
        and isinstance(material_name, str)
        and material_name
        and scene.get_object(material_name) is not None
    ):
        hint = (
            "Materiais existentes: " + ", ".join(known) + ". Use um desses nomes."
            if known
            else 'Crie antes com create_material, ex.: name "SN_Mat_Madeira".'
        )
        raise ToolError(
            "INVALID_PARAM",
            f"{material_name} é um objeto, não um material.",
            f'Use assign_material {{"object": "{name}", "material": "<nome SN_Mat_*>"}}. {hint}',
        )
    if material is None:
        if len(known) == 1:
            material = bpy.data.materials[known[0]]
            fallback_from = material_name
            material_name = material.name
        else:
            hint = (
                "Materiais existentes: " + ", ".join(known) + ". Use um desses nomes."
                if known
                else 'Crie antes com create_material, ex.: name "SN_Mat_Madeira".'
            )
            if valid_name:
                raise ToolError(
                    "MATERIAL_NOT_FOUND", f"Material {material_name} não existe.", hint
                )
            raise ToolError(
                "INVALID_PARAM",
                "material precisa ser o nome SN_Mat_* de um material existente.",
                hint,
            )
    faces = args.get("faces")
    if faces is not None and not isinstance(faces, dict):
        raise ToolError("INVALID_PARAM", "faces precisa ser um objeto com normal ou bbox.")

    before = scene.snapshot_state()
    if faces is None:
        obj.data.materials.clear()
        obj.data.materials.append(material)
        for polygon in obj.data.polygons:
            polygon.material_index = 0
        assigned = len(obj.data.polygons)
        selector = "objeto inteiro"
    else:
        normal = faces.get("normal")
        bbox_min = faces.get("bbox_min")
        bbox_max = faces.get("bbox_max")
        if normal is None and bbox_min is None:
            raise ToolError(
                "INVALID_PARAM",
                "faces precisa de normal ou bbox_min/bbox_max.",
                "Sem faces, o material é aplicado ao objeto inteiro.",
            )
        if (bbox_min is None) != (bbox_max is None):
            raise ToolError("INVALID_PARAM", "Envie bbox_min e bbox_max juntos.")
        target_normal = None
        if normal is not None:
            target_normal = _vec(normal, "faces.normal")
            length = math.sqrt(sum(v * v for v in target_normal))
            if length < 1e-9:
                raise ToolError("INVALID_PARAM", "faces.normal não pode ser zero.")
            target_normal = [v / length for v in target_normal]
        tolerance = faces.get("tolerance_deg", 15)
        if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)):
            raise ToolError("INVALID_PARAM", "faces.tolerance_deg precisa ser número.")
        if not 0 <= tolerance <= 180:
            raise ToolError("INVALID_PARAM", "faces.tolerance_deg precisa ficar entre 0 e 180.")
        minimum = _vec(bbox_min, "faces.bbox_min") if bbox_min is not None else None
        maximum = _vec(bbox_max, "faces.bbox_max") if bbox_max is not None else None
        if minimum is not None and any(a > b for a, b in zip(minimum, maximum)):
            raise ToolError("INVALID_PARAM", "faces.bbox_min precisa ser menor que bbox_max.")
        matrix = obj.matrix_world
        normal_matrix = matrix.to_3x3().inverted().transposed()
        cosine = math.cos(math.radians(float(tolerance)))
        selected = []
        for polygon in obj.data.polygons:
            if minimum is not None:
                center = matrix @ polygon.center
                if not all(minimum[i] <= center[i] <= maximum[i] for i in range(3)):
                    continue
            if target_normal is not None:
                world_normal = (normal_matrix @ polygon.normal).normalized()
                if sum(a * b for a, b in zip(world_normal, target_normal)) < cosine:
                    continue
            selected.append(polygon.index)
        if not selected:
            raise ToolError(
                "EMPTY_SELECTION",
                "Nenhuma face corresponde ao seletor.",
                "Ajuste normal/tolerância ou bbox; confira dimensões e centro no digest.",
            )
        slot_index = next(
            (
                index
                for index, slot in enumerate(obj.material_slots)
                if slot.material is material
            ),
            None,
        )
        if slot_index is None:
            obj.data.materials.append(material)
            slot_index = len(obj.material_slots) - 1
        for index in selected:
            obj.data.polygons[index].material_index = slot_index
        assigned = len(selected)
        selector = "faces"
    obj.data.update()
    bpy.context.view_layer.update()
    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()
    summary = (
        f"{material_name} atribuído a {name}: {assigned} de {len(obj.data.polygons)} faces "
        f"({selector})."
    )
    if fallback_from is not None:
        summary += (
            f" Material {fallback_from!r} não existe; usei o único SN_Mat_* da cena "
            f"({material_name})."
        )
    if swapped_object is not None:
        summary = (
            f"{swapped_object} é um objeto, não um material: object e material foram "
            f"trocados e corrigidos. " + summary
        )
    data = {
        "object": name,
        "material": material_name,
        "faces_assigned": assigned,
        "total_faces": len(obj.data.polygons),
        "selector": selector,
        "material_slots": [
            slot.material.name for slot in obj.material_slots if slot.material
        ],
    }
    if fallback_from is not None:
        data["requested_material"] = fallback_from
        data["fallback_used"] = True
    if swapped_object is not None:
        data["swapped_args_fixed"] = True
    return {"summary": summary, "data": data, "changed": changed}


def tool_uv_unwrap(args):
    name = _check_name(args.get("object"))
    obj = _lookup(name)
    if obj.type != "MESH" or obj.data is None:
        raise ToolError("INVALID_PARAM", f"{name} não é um mesh.")
    mode = args.get("mode", "smart")
    if mode not in {"smart", "cube"}:
        raise ToolError(
            "INVALID_PARAM",
            f"mode inválido: {mode!r}.",
            'Use "smart" (smart project) ou "cube".',
        )
    margin = args.get("margin", 0.02)
    if isinstance(margin, bool) or not isinstance(margin, (int, float)):
        raise ToolError("INVALID_PARAM", "margin precisa ser número entre 0 e 0,2.")
    if not 0 <= margin <= 0.2:
        raise ToolError("INVALID_PARAM", "margin precisa ficar entre 0 e 0,2.")
    if obj.name not in bpy.context.view_layer.objects:
        raise ToolError("CONTEXT_LOST", f"{name} não está no view layer atual.")
    scene.select_only(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        bpy.ops.mesh.select_all(action="SELECT")
        if mode == "smart":
            bpy.ops.uv.smart_project(
                angle_limit=math.radians(66.0), island_margin=float(margin)
            )
        else:
            bpy.ops.uv.cube_project(
                cube_size=1.0, correct_aspect=True, scale_to_bounds=False
            )
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    obj.data.update()
    scene.bump()
    layers = [layer.name for layer in obj.data.uv_layers]
    summary = (
        f"UV de {name} gerado ({mode}): {len(layers)} mapa(s), "
        f"margem {_fmt(float(margin))}, {len(obj.data.loops)} loops."
    )
    return {
        "summary": summary,
        "data": {
            "object": name,
            "mode": mode,
            "uv_layers": layers,
            "loops": len(obj.data.loops),
            "margin": float(margin),
        },
        "changed": {"added": [], "modified": [], "removed": []},
    }


def tool_set_shading(args):
    mode = args.get("mode", "material")
    if mode not in SHADING_MODES:
        raise ToolError(
            "INVALID_PARAM",
            f"mode inválido: {mode!r}.",
            'Use "solid", "material" ou "rendered".',
        )
    _, _, space, _ = scene.find_view3d()
    if space is None:
        raise ToolError(
            "CONTEXT_LOST",
            "Nenhum viewport 3D disponível.",
            "Abra o viewport do Blender e tente novamente.",
        )
    space.shading.type = SHADING_MODES[mode]
    if isinstance(args.get("overlays"), bool):
        space.overlay.show_overlays = args["overlays"]
    summary = f"Viewport em modo {mode}."
    return {
        "summary": summary,
        "data": {
            "mode": mode,
            "overlays": bool(space.overlay.show_overlays),
        },
        "changed": {"added": [], "modified": [], "removed": []},
    }


def _hide_outside(flag):
    """Hide/show objects outside Meshloom; return the previous hidden state."""
    if not flag:
        return []
    prev = []
    allowed = {o.name for o in scene.meshloom_objects()}
    for obj in bpy.context.view_layer.objects:
        if obj.name not in allowed and not obj.hide_get():
            obj.hide_set(True)
            prev.append(obj.name)
    return prev


CAPTURE_VIEWS = {"current", "front", "back", "left", "right", "top", "iso"}


def tool_capture_viewport(args):
    view = args.get("view", "current")
    if isinstance(view, str):
        view = view.strip().lower()
    if not isinstance(view, str) or view not in CAPTURE_VIEWS:
        raise ToolError(
            "INVALID_PARAM",
            f"view inválida: {view!r}.",
            'view é string fixa: "current", "front", "back", "left", "right", "top" ou "iso". '
            "Não envie objeto, câmera ou lista em view; omita para manter a vista atual.",
        )
    width_px = args.get("width_px", 768)
    if not isinstance(width_px, int) or isinstance(width_px, bool):
        raise ToolError("INVALID_PARAM", "width_px precisa ser inteiro.")
    label = args.get("label", "")
    if not isinstance(label, str) or len(label) > 80:
        raise ToolError("INVALID_PARAM", "label precisa ser string de até 80 caracteres.")
    overlays = bool(args.get("overlays", False))
    hide_others = bool(args.get("hide_others", False))

    _, _, space, _ = scene.find_view3d()
    if space is None:
        raise ToolError("CONTEXT_LOST", "Nenhum viewport 3D disponível para captura.")
    prev_overlays = space.overlay.show_overlays
    hidden = []
    try:
        hidden = _hide_outside(hide_others)
        space.overlay.show_overlays = overlays
        info = capture.capture_to_png(width_px=width_px, view=view)
    finally:
        space.overlay.show_overlays = prev_overlays
        for name in hidden:
            obj = bpy.data.objects.get(name)
            if obj is not None:
                obj.hide_set(False)

    artifact_id = os.path.splitext(os.path.basename(info["path"]))[0]
    objects = [
        o.name
        for o in scene.meshloom_objects()
        if not o.hide_viewport and (bpy.context.view_layer.objects.get(o.name))
    ]
    summary = (
        f"Viewport capturado ({info['width']}×{info['height']}, {info['bytes']} bytes, "
        f"{info['ms']} ms)."
    )
    data = {
        "artifact_id": artifact_id,
        "path": info["path"],
        "width": info["width"],
        "height": info["height"],
        "bytes": info["bytes"],
        "ms": info["ms"],
        "objects_in_frame": objects,
        "label": label,
        "fit": info.get("fit"),
    }
    return {"summary": summary, "data": data, "changed": {"added": [], "modified": [], "removed": []}}


def _unique_name(base):
    name = base
    index = 2
    while bpy.data.objects.get(name) is not None:
        name = f"{base}_{index}"
        index += 1
    return name


def _scene_point(value, label):
    if isinstance(value, str):
        obj = _lookup(value)
        bpy.context.view_layer.update()
        corners = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
        return sum(corners, Vector()) / max(1, len(corners))
    return Vector(_vec(value, label))


def _collection_center():
    points = []
    for obj in scene.meshloom_objects():
        if obj.type != "MESH" or obj.hide_viewport:
            continue
        points.extend(obj.matrix_world @ Vector(corner) for corner in obj.bound_box)
    if not points:
        return Vector((0.0, 0.0, 0.5)), 1.0
    mins = Vector(
        (
            min(p.x for p in points),
            min(p.y for p in points),
            min(p.z for p in points),
        )
    )
    maxs = Vector(
        (
            max(p.x for p in points),
            max(p.y for p in points),
            max(p.z for p in points),
        )
    )
    center = (mins + maxs) * 0.5
    axes = maxs - mins
    return center, max(0.5, axes.x, axes.y, axes.z)


def _orient(obj, rotation, look_at, location, default_target):
    if rotation is not None and look_at is not None:
        raise ToolError(
            "INVALID_PARAM",
            "Use rotation_deg ou look_at, nunca os dois.",
            "look_at aponta para um ponto ou objeto; rotation_deg define os eixos manualmente.",
        )
    if rotation is not None:
        obj.rotation_mode = "XYZ"
        obj.rotation_euler = Euler([math.radians(v) for v in rotation], "XYZ")
        return None
    target = _scene_point(look_at, "look_at") if look_at is not None else default_target
    direction = target - Vector(location)
    if direction.length < 1e-6:
        raise ToolError(
            "INVALID_PARAM",
            "look_at coincide com location_m.",
            "Afaste a câmera/luz do alvo ou omita look_at.",
        )
    obj.rotation_mode = "XYZ"
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler("XYZ")
    return target


def _vec_round(vector):
    return [round(float(value), 5) for value in vector]


def tool_add_camera(args):
    _reject_unknown(
        args,
        {
            "name",
            "location_m",
            "look_at",
            "rotation_deg",
            "lens_mm",
            "type",
            "ortho_scale_m",
            "activate",
            "look_through",
        },
        "look_at aceita nome SN_* de objeto ou [x, y, z]; location_m é a posição da câmera em metros.",
    )
    raw_name = args.get("name")
    if raw_name is None or raw_name == "":
        name = _unique_name("SN_Camera")
    else:
        name = _check_name(raw_name)
    if bpy.data.objects.get(name) is not None:
        raise ToolError(
            "OBJECT_EXISTS",
            f"Já existe um objeto chamado {name}.",
            "Use set_transform para reposicionar a câmera existente ou outro name.",
        )
    camera_type = str(args.get("type", "persp")).lower()
    if camera_type not in CAMERA_TYPES:
        raise ToolError(
            "INVALID_PARAM",
            f"type inválido: {camera_type!r}.",
            'Use "persp" (perspectiva) ou "ortho" (ortográfica).',
        )
    lens = _num(args.get("lens_mm"), "lens_mm", 8.0, 300.0, 50.0)
    ortho_scale = (
        _num(args.get("ortho_scale_m"), "ortho_scale_m", 0.1, 500.0)
        if args.get("ortho_scale_m") is not None
        else None
    )
    center, size = _collection_center()
    if "location_m" in args:
        location = _vec(args["location_m"], "location_m")
    else:
        distance = max(2.0, size * 2.2)
        location = [
            round(center.x, 5),
            round(center.y - distance, 5),
            round(center.z + distance * 0.55, 5),
        ]
    rotation = (
        _vec(args["rotation_deg"], "rotation_deg")
        if args.get("rotation_deg") is not None
        else None
    )
    look_at = args.get("look_at")
    if look_at is not None and not isinstance(look_at, (str, list, tuple)):
        raise ToolError(
            "INVALID_PARAM",
            "look_at precisa ser nome SN_* ou [x, y, z].",
        )
    activate = args.get("activate", True)
    if not isinstance(activate, bool):
        raise ToolError("INVALID_PARAM", "activate precisa ser booleano.")
    look_through = args.get("look_through", False)
    if not isinstance(look_through, bool):
        raise ToolError("INVALID_PARAM", "look_through precisa ser booleano.")

    before = scene.snapshot_state()
    data = bpy.data.cameras.new(name)
    data.type = CAMERA_TYPES[camera_type]
    data.lens = lens
    if ortho_scale is not None:
        data.ortho_scale = ortho_scale
    obj = bpy.data.objects.new(name, data)
    scene.ensure_collection().objects.link(obj)
    obj.location = location
    target = _orient(obj, rotation, look_at, location, center)
    if activate:
        bpy.context.scene.camera = obj
    if look_through:
        _, _, space, _ = scene.find_view3d()
        if space is not None and space.region_3d is not None:
            space.region_3d.view_perspective = "CAMERA"
    scene.select_only(obj)
    bpy.context.view_layer.update()
    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()
    degrees = [round(math.degrees(value), 2) for value in obj.rotation_euler]
    summary = (
        f"{name} criada: {'perspectiva ' + _fmt(lens) + ' mm' if camera_type == 'persp' else 'ortográfica ' + _fmt(obj.data.ortho_scale) + ' m'}, "
        f"em ({_fmt(location[0])}, {_fmt(location[1])}, {_fmt(location[2])}) m"
    )
    if target is not None:
        summary += (
            f", mirada em ({_fmt(target.x)}, {_fmt(target.y)}, {_fmt(target.z)}) m"
        )
    if activate:
        summary += "; câmera ativa da cena"
    summary += "."
    if look_through:
        summary += " Viewport em visão da câmera."
    return {
        "summary": summary,
        "data": {
            "name": name,
            "type": camera_type,
            "lens_mm": round(lens, 1),
            "ortho_scale_m": round(float(obj.data.ortho_scale), 3),
            "location_m": _vec_round(obj.matrix_world.translation),
            "rotation_deg": degrees,
            "look_at": _vec_round(target) if target is not None else None,
            "scene_camera": bpy.context.scene.camera.name
            if bpy.context.scene.camera is not None
            else None,
            "viewport_camera": look_through,
        },
        "changed": changed,
    }


def tool_add_light(args):
    _reject_unknown(
        args,
        {
            "name",
            "type",
            "location_m",
            "look_at",
            "rotation_deg",
            "energy",
            "color",
            "size_m",
            "angle_deg",
            "spot_blend",
        },
        'type é "sun", "area", "point" ou "spot"; energy em watts (sun em W/m²).',
    )
    kind = str(args.get("type", "area")).lower()
    if kind not in LIGHT_TYPES:
        raise ToolError(
            "INVALID_PARAM",
            f"type inválido: {kind!r}.",
            'Use "sun", "area", "point" ou "spot".',
        )
    raw_name = args.get("name")
    if raw_name is None or raw_name == "":
        name = _unique_name("SN_Luz")
    else:
        name = _check_name(raw_name)
    if bpy.data.objects.get(name) is not None:
        raise ToolError(
            "OBJECT_EXISTS",
            f"Já existe um objeto chamado {name}.",
            "Use set_transform para mover a luz existente ou outro name.",
        )
    energy = _num(args.get("energy"), "energy", 0.001, 100000.0, LIGHT_ENERGY[kind])
    color = args.get("color", "#FFFFFF")
    if not isinstance(color, str) or not HEX_RE.match(color):
        raise ToolError("INVALID_PARAM", "color precisa ser hex sRGB #RRGGBB.")
    size_m = _num(
        args.get("size_m"),
        "size_m",
        0.0,
        50.0,
        {"sun": 0.0, "area": 1.0, "point": 0.0, "spot": 0.25}[kind],
    )
    center, size = _collection_center()
    if "location_m" in args:
        location = _vec(args["location_m"], "location_m")
    else:
        spread = max(2.0, size * 1.8)
        location = [
            round(center.x + spread, 5),
            round(center.y - spread, 5),
            round(center.z + max(1.5, size * 1.6), 5),
        ]
    rotation = (
        _vec(args["rotation_deg"], "rotation_deg")
        if args.get("rotation_deg") is not None
        else None
    )
    look_at = args.get("look_at")
    if look_at is not None and not isinstance(look_at, (str, list, tuple)):
        raise ToolError("INVALID_PARAM", "look_at precisa ser nome SN_* ou [x, y, z].")

    before = scene.snapshot_state()
    data = bpy.data.lights.new(name, LIGHT_TYPES[kind])
    data.energy = energy
    data.color = _hex_to_linear(color)[:3]
    if kind == "area":
        data.shape = "SQUARE"
        data.size = max(0.01, size_m)
    elif kind in {"point", "spot"}:
        data.shadow_soft_size = size_m
    detail = {}
    if kind == "sun":
        angle = _num(args.get("angle_deg"), "angle_deg", 0.01, 45.0, 0.526)
        data.angle = math.radians(angle)
        detail["angle_deg"] = round(angle, 3)
    elif kind == "spot":
        angle = _num(args.get("angle_deg"), "angle_deg", 1.0, 180.0, 45.0)
        blend = _num(args.get("spot_blend"), "spot_blend", 0.0, 1.0, 0.3)
        data.spot_size = math.radians(angle)
        data.spot_blend = blend
        detail.update({"angle_deg": round(angle, 1), "spot_blend": round(blend, 2)})
    obj = bpy.data.objects.new(name, data)
    scene.ensure_collection().objects.link(obj)
    obj.location = location
    target = _orient(obj, rotation, look_at, location, center)
    scene.select_only(obj)
    bpy.context.view_layer.update()
    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()
    summary = (
        f"{name} criada: luz {kind} de {_fmt(energy)} "
        f"{'W/m²' if kind == 'sun' else 'W'} em {color}, "
        f"em ({_fmt(location[0])}, {_fmt(location[1])}, {_fmt(location[2])}) m."
    )
    if target is not None:
        summary += (
            f" Mirada em ({_fmt(target.x)}, {_fmt(target.y)}, {_fmt(target.z)}) m."
        )
    return {
        "summary": summary,
        "data": {
            "name": name,
            "type": kind,
            "energy": round(energy, 3),
            "color": color.upper(),
            "size_m": round(size_m, 3),
            "location_m": _vec_round(obj.matrix_world.translation),
            "rotation_deg": [round(math.degrees(v), 2) for v in obj.rotation_euler],
            "look_at": _vec_round(target) if target is not None else None,
            **detail,
        },
        "changed": changed,
    }


def _set_engine(sc, key):
    for candidate in ENGINE_CANDIDATES[key]:
        try:
            sc.render.engine = candidate
            return candidate
        except TypeError:
            continue
    raise ToolError(
        "UNSUPPORTED",
        f"O Blender não oferece o engine {key}.",
        "Use outro engine: eevee, cycles ou workbench.",
    )


def _set_render_samples(sc, value):
    if sc.render.engine == "CYCLES":
        sc.cycles.samples = value
        return True
    if sc.render.engine == "BLENDER_WORKBENCH":
        return False
    eevee = getattr(sc, "eevee", None)
    for attr in ("taa_render_samples", "taa_samples"):
        if eevee is not None and hasattr(eevee, attr):
            setattr(eevee, attr, value)
            return True
    return False


def _world_background(world):
    if world is None or not world.use_nodes or world.node_tree is None:
        return None
    return world.node_tree.nodes.get("Background")


def tool_configure_scene(args):
    _reject_unknown(
        args,
        {
            "world_color",
            "world_strength",
            "engine",
            "resolution_px",
            "samples",
            "film_transparent",
            "fps",
            "frame_start",
            "frame_end",
        },
        "world_color é hex sRGB, engine é eevee/cycles/workbench, resolution_px é [largura, altura].",
    )
    sc = bpy.context.scene
    notes = []
    warnings = []
    if args.get("world_color") is not None:
        rgba = _hex_to_linear(args["world_color"])
        world = sc.world
        if world is None:
            world = bpy.data.worlds.new("SN_World")
            sc.world = world
        world.use_nodes = True
        background = _world_background(world)
        if background is None:
            background = world.node_tree.nodes.new("ShaderNodeBackground")
            output = world.node_tree.nodes.get("World Output")
            if output is None:
                output = world.node_tree.nodes.new("ShaderNodeOutputWorld")
            world.node_tree.links.new(background.outputs["Background"], output.inputs["Surface"])
        background.inputs["Color"].default_value = rgba
        notes.append(f"mundo {args['world_color'].upper()}")
    if args.get("world_strength") is not None:
        strength = _num(args["world_strength"], "world_strength", 0.0, 50.0)
        world = sc.world
        if world is None:
            world = bpy.data.worlds.new("SN_World")
            sc.world = world
        world.use_nodes = True
        background = _world_background(world)
        if background is None:
            raise ToolError(
                "UNSUPPORTED",
                "O mundo não tem node Background para ajustar a força.",
                "Defina world_color junto para o Meshloom criar o node.",
            )
        background.inputs["Strength"].default_value = strength
        notes.append(f"força {_fmt(strength)}")
    if args.get("engine") is not None:
        key = str(args["engine"]).lower()
        if key not in ENGINE_CANDIDATES:
            raise ToolError(
                "INVALID_PARAM",
                f"engine inválido: {args['engine']!r}.",
                'Use "eevee", "cycles" ou "workbench".',
            )
        applied = _set_engine(sc, key)
        notes.append(f"engine {applied}")
    if args.get("resolution_px") is not None:
        resolution = args["resolution_px"]
        if (
            not isinstance(resolution, (list, tuple))
            or len(resolution) != 2
            or any(
                isinstance(v, bool) or not isinstance(v, int) or not 64 <= v <= 4096
                for v in resolution
            )
        ):
            raise ToolError(
                "INVALID_PARAM",
                "resolution_px precisa ser [largura, altura] inteiros entre 64 e 4096.",
            )
        sc.render.resolution_x = int(resolution[0])
        sc.render.resolution_y = int(resolution[1])
        sc.render.resolution_percentage = 100
        notes.append(f"resolução {resolution[0]}×{resolution[1]}")
    if args.get("samples") is not None:
        samples = _int(args["samples"], "samples", 1, 4096)
        if not _set_render_samples(sc, samples):
            warnings.append("O engine atual não usa samples; ajuste ignorado.")
        else:
            notes.append(f"{samples} samples")
    if args.get("film_transparent") is not None:
        if not isinstance(args["film_transparent"], bool):
            raise ToolError("INVALID_PARAM", "film_transparent precisa ser booleano.")
        sc.render.film_transparent = args["film_transparent"]
        notes.append("fundo transparente" if args["film_transparent"] else "fundo opaco")
    if args.get("fps") is not None:
        sc.render.fps = _int(args["fps"], "fps", 1, 120)
        notes.append(f"{sc.render.fps} fps")
    if args.get("frame_start") is not None:
        sc.frame_start = _int(args["frame_start"], "frame_start", 1, 100000)
    if args.get("frame_end") is not None:
        sc.frame_end = max(
            _int(args["frame_end"], "frame_end", 1, 100000), sc.frame_start
        )
    if args.get("frame_start") is not None or args.get("frame_end") is not None:
        notes.append(f"frames {sc.frame_start}–{sc.frame_end}")
    scene.bump()
    render = scene.render_state(sc)
    world = scene.world_state(sc)
    summary = "Cena configurada" + (": " + ", ".join(notes) if notes else ".")
    return {
        "summary": summary,
        "data": {
            "engine": render["engine"],
            "samples": render["samples"],
            "resolution": render["resolution"],
            "film_transparent": render["film_transparent"],
            "world": world,
            "fps": sc.render.fps,
            "frame_range": [sc.frame_start, sc.frame_end],
        },
        "changed": {"added": [], "modified": [], "removed": []},
        "warnings": warnings,
    }


def tool_render_camera(args):
    _reject_unknown(
        args,
        {"camera", "width_px", "height_px", "samples", "label"},
        "Renderiza pela câmera ativa ou pela câmera SN_* indicada em camera.",
    )
    sc = bpy.context.scene
    camera_arg = args.get("camera")
    if camera_arg is not None:
        if not isinstance(camera_arg, str):
            raise ToolError("INVALID_PARAM", "camera precisa ser o nome SN_* de uma câmera.")
        cam_obj = _lookup(camera_arg)
        if cam_obj.type != "CAMERA":
            raise ToolError(
                "INVALID_PARAM",
                f"{camera_arg} não é uma câmera.",
                "Chame add_camera para criar uma câmera SN_* primeiro.",
            )
    else:
        cam_obj = sc.camera
        if cam_obj is None:
            raise ToolError(
                "NO_CAMERA",
                "A cena não tem câmera ativa.",
                "Chame add_camera para criar e ativar uma câmera antes de renderizar.",
            )
    width = _int(args.get("width_px"), "width_px", 64, 2048, 960)
    if args.get("height_px") is None:
        height = max(
            64,
            min(
                2048,
                round(width * sc.render.resolution_y / max(1, sc.render.resolution_x)),
            ),
        )
    else:
        height = _int(args["height_px"], "height_px", 64, 2048)
    samples = (
        _int(args["samples"], "samples", 1, 4096)
        if args.get("samples") is not None
        else None
    )
    label = args.get("label", "")
    if not isinstance(label, str) or len(label) > 80:
        raise ToolError("INVALID_PARAM", "label precisa ser string de até 80 caracteres.")

    render = sc.render
    previous = (
        render.resolution_x,
        render.resolution_y,
        render.resolution_percentage,
        render.filepath,
        render.image_settings.file_format,
    )
    previous_camera = sc.camera
    previous_samples = None
    if samples is not None:
        previous_samples = (
            getattr(sc.cycles, "samples", None)
            if render.engine == "CYCLES"
            else None
        )
    path = os.path.join(
        capture.capture_dir(), f"render_{int(time.time() * 1000)}.png"
    )
    started = 0.0
    try:
        render.resolution_x = width
        render.resolution_y = height
        render.resolution_percentage = 100
        render.image_settings.file_format = "PNG"
        render.filepath = path
        sc.camera = cam_obj
        if samples is not None:
            _set_render_samples(sc, samples)
        bpy.context.view_layer.update()
        started = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        elapsed = round((time.perf_counter() - started) * 1000.0, 1)
    except Exception as exc:
        raise ToolError(
            "RENDER_FAILED",
            f"O render falhou: {exc}",
            "Confira o engine em configure_scene (cycles ou workbench) e tente de novo.",
        )
    finally:
        (
            render.resolution_x,
            render.resolution_y,
            render.resolution_percentage,
            render.filepath,
            render.image_settings.file_format,
        ) = previous
        sc.camera = previous_camera
        if samples is not None and previous_samples is not None:
            sc.cycles.samples = previous_samples
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        raise ToolError(
            "RENDER_FAILED",
            "O render não gerou arquivo.",
            "Verifique a câmera ativa e o engine da cena.",
        )
    size = os.path.getsize(path)
    artifact_id = os.path.splitext(os.path.basename(path))[0]
    summary = (
        f"Render {width}×{height} pela câmera {cam_obj.name} em {elapsed} ms "
        f"({size} bytes)."
    )
    return {
        "summary": summary,
        "data": {
            "artifact_id": artifact_id,
            "path": path,
            "camera": cam_obj.name,
            "width": width,
            "height": height,
            "bytes": size,
            "ms": elapsed,
            "engine": render.engine,
            "label": label,
        },
        "changed": {"added": [], "modified": [], "removed": []},
    }


def _audio_strips(sc):
    editor = getattr(sc, "sequence_editor", None)
    if editor is None:
        return None, None
    strips = getattr(editor, "strips", None)
    if strips is None:
        strips = getattr(editor, "sequences", None)
    return editor, strips


def tool_add_audio(args):
    _reject_unknown(
        args,
        {"path", "name", "frame_start", "volume", "channel"},
        "path é o arquivo de voz absoluto gerado por generate_voice; frame_start define onde o som começa.",
    )
    path = args.get("path")
    if not isinstance(path, str) or not os.path.isabs(path):
        raise ToolError(
            "INVALID_PARAM",
            "path precisa ser um caminho absoluto de arquivo de áudio.",
            "Use o path devolvido por generate_voice.",
        )
    extension = os.path.splitext(path)[1].lower()
    if extension not in AUDIO_EXTENSIONS:
        raise ToolError(
            "INVALID_PARAM",
            f"Extensão de áudio não suportada: {extension or 'sem extensão'}.",
            "Use .wav, .mp3, .ogg ou .flac (generate_voice devolve .wav).",
        )
    if not os.path.isfile(path):
        raise ToolError(
            "FILE_NOT_FOUND",
            f"Arquivo de áudio não existe: {path}.",
            "Gere a voz de novo com generate_voice e use o path exato devolvido.",
        )
    if os.path.getsize(path) > MAX_AUDIO_BYTES:
        raise ToolError(
            "INVALID_PARAM",
            "Arquivo de áudio maior que 50 MB.",
            "Gere um texto mais curto em generate_voice.",
        )
    raw_name = args.get("name")
    name = "SN_Voz" if raw_name is None or raw_name == "" else _check_name(raw_name)
    frame_start = _int(args.get("frame_start"), "frame_start", 1, 100000, 1)
    volume = _num(args.get("volume"), "volume", 0.0, 1.0, 1.0)
    channel = _int(args.get("channel"), "channel", 1, 32, 1)
    sc = bpy.context.scene
    editor, strips = _audio_strips(sc)
    if strips is None:
        if editor is None:
            editor = sc.sequence_editor_create()
        strips = getattr(editor, "strips", None) or getattr(editor, "sequences", None)
    if strips is None:
        raise ToolError(
            "UNSUPPORTED",
            "O Blender não expôs a sequência de vídeo para áudio.",
            "Verifique se o addon está na versão atual e reinicie o Blender.",
        )
    for strip in strips:
        if strip.name == name:
            raise ToolError(
                "AUDIO_EXISTS",
                f"Já existe uma faixa de áudio chamada {name}.",
                "Use outro name ou delete a faixa no Blender.",
            )
    try:
        strip = strips.new_sound(
            name=name, filepath=path, channel=channel, frame_start=frame_start
        )
    except Exception as exc:
        raise ToolError(
            "AUDIO_FAILED",
            f"O áudio não pôde ser adicionado: {exc}",
            "Confirme que o arquivo é um WAV/MP3/OGG/FLAC válido.",
        )
    strip.volume = volume
    frame_end = int(round(strip.frame_final_end))
    sc.frame_end = max(sc.frame_end, frame_end)
    scene.bump()
    summary = (
        f"Faixa de áudio {name} adicionada em {path}: frames {frame_start}–{frame_end}, "
        f"volume {_fmt(volume)}, canal {channel}. Fim da cena em {sc.frame_end}."
    )
    return {
        "summary": summary,
        "data": {
            "name": name,
            "path": path,
            "frame_start": frame_start,
            "frame_end": frame_end,
            "volume": round(volume, 3),
            "channel": channel,
            "frame_range": [sc.frame_start, sc.frame_end],
        },
        "changed": {"added": [], "modified": [], "removed": []},
    }


def tool_update_plan(args):
    items = args.get("items")
    if not isinstance(items, list) or not 1 <= len(items) <= 12:
        raise ToolError("INVALID_PARAM", "items precisa ter de 1 a 12 entradas.")
    seen = set()
    active = 0
    adjusted = []
    for item in items:
        if not isinstance(item, dict):
            raise ToolError("INVALID_PARAM", "Cada item do plano precisa ser objeto.")
        if "id" not in item or "title" not in item:
            raise ToolError("INVALID_PARAM", "Cada item do plano precisa de id e title.")
        if not isinstance(item["id"], str):
            item["id"] = str(item["id"])
        if not isinstance(item["id"], str) or not item["id"] or len(item["id"]) > 24:
            raise ToolError("INVALID_PARAM", "id do plano inválido.")
        if item["id"] in seen:
            raise ToolError("INVALID_PARAM", "ids do plano precisam ser únicos.")
        seen.add(item["id"])
        if not isinstance(item["title"], str) or len(item["title"]) > 80:
            raise ToolError("INVALID_PARAM", "title do plano inválido.")
        status = item.get("status", "pending")
        if isinstance(status, str):
            status = PLAN_STATUS_ALIASES.get(status.strip().lower(), status.strip().lower())
        if status not in PLAN_STATUS:
            raise ToolError(
                "INVALID_PARAM",
                f"status inválido: {item.get('status')!r}.",
                'Use exatamente "pending", "in_progress", "done" ou "blocked", em minúsculo.',
            )
        if status != item.get("status"):
            adjusted.append(f"status {item.get('status')!r}→{status}")
        item["status"] = status
        stage = item.get("stage", "")
        if isinstance(stage, str):
            stage = stage.strip().lower()
        if stage not in STAGES:
            mapped = STAGE_ALIASES.get(stage)
            if mapped is None:
                mapped = "validate" if status == "done" else "refine"
            adjusted.append(f"stage {stage!r}→{mapped}" if stage else f"stage ausente→{mapped}")
            stage = mapped
        item["stage"] = stage
        if status == "in_progress":
            active += 1
        note = item.get("note", "")
        if not isinstance(note, str) or len(note) > 120:
            raise ToolError("INVALID_PARAM", "note do plano inválido.")
    if active != 1 and not all(item["status"] == "done" for item in items):
        raise ToolError(
            "INVALID_PARAM",
            f"O plano precisa de exatamente um item in_progress (tem {active}).",
            'Durante o trabalho mantenha exatamente um item "in_progress"; '
            'para encerrar o plano, marque todos os itens como "done".',
        )
    active_title = next(
        (item["title"] for item in items if item["status"] == "in_progress"), None
    )
    summary = (
        f"Plano atualizado: {len(items)} itens, ativo: {active_title}"
        if active_title
        else f"Plano concluído: {len(items)} itens"
    )
    if adjusted:
        summary += " (stage ajustado: " + ", ".join(adjusted) + ")"
    return {
        "summary": summary,
        "data": {"items": items},
        "changed": {"added": [], "modified": [], "removed": []},
    }


_FORBIDDEN_CALLS = {"eval", "exec", "compile", "open", "__import__", "exit", "quit"}
_ALLOWED_IMPORTS = {"math", "mathutils", "bpy", "bmesh"}


def _check_ast(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] not in _ALLOWED_IMPORTS:
                    raise ToolError(
                        "POLICY_DENIED",
                        f"Import proibido em python_exec: {alias.name}.",
                    )
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root not in _ALLOWED_IMPORTS:
                raise ToolError(
                    "POLICY_DENIED",
                    f"Import proibido em python_exec: {node.module}.",
                )
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id in _FORBIDDEN_CALLS:
                raise ToolError("POLICY_DENIED", f"Chamada proibida: {func.id}.")
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__"):
                raise ToolError("POLICY_DENIED", f"Atributo proibido: {node.attr}.")
        elif isinstance(node, ast.Name):
            if node.id.startswith("__"):
                raise ToolError("POLICY_DENIED", f"Nome proibido: {node.id}.")


def _view3d():
    _, _, space, region = scene.find_view3d()
    if space is None or region is None or space.region_3d is None:
        raise ToolError(
            "NO_VIEWPORT",
            "Nenhuma área 3D encontrada na janela do Blender.",
            "Abra o viewport 3D do Blender para usar a interação ao vivo.",
        )
    return space, region


def _num(value, label, minimum=None, maximum=None, default=None):
    if value is None:
        if default is None:
            raise ToolError("INVALID_PARAM", f"{label} é obrigatório.")
        return default
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ToolError("INVALID_PARAM", f"{label} precisa ser número.")
    value = float(value)
    if minimum is not None and value < minimum:
        raise ToolError("INVALID_PARAM", f"{label} mínimo é {minimum}.")
    if maximum is not None and value > maximum:
        raise ToolError("INVALID_PARAM", f"{label} máximo é {maximum}.")
    return value


def tool_orbit_view(args):
    from mathutils import Quaternion, Vector

    space, region = _view3d()
    r3d = space.region_3d
    azimuth = _num(args.get("azimuth_deg"), "azimuth_deg", -180, 180, 0.0)
    elevation = _num(args.get("elevation_deg"), "elevation_deg", -80, 80, 0.0)
    zoom = _num(args.get("zoom"), "zoom", 0.25, 4.0, 1.0)
    pan = args.get("pan_px") or [0.0, 0.0]
    if not isinstance(pan, (list, tuple)) or len(pan) != 2:
        raise ToolError("INVALID_PARAM", "pan_px precisa ser [dx, dy] em pixels.")
    pan_x, pan_y = float(pan[0]), float(pan[1])
    if azimuth:
        r3d.view_rotation = Quaternion((0.0, 0.0, 1.0), math.radians(azimuth)) @ r3d.view_rotation
    if elevation:
        r3d.view_rotation = r3d.view_rotation @ Quaternion(
            (1.0, 0.0, 0.0), math.radians(elevation)
        )
    if zoom != 1.0:
        r3d.view_distance = max(0.3, min(80.0, r3d.view_distance / zoom))
    if pan_x or pan_y:
        per_px = r3d.view_distance * 0.0019
        right = r3d.view_rotation @ Vector((1.0, 0.0, 0.0))
        up = r3d.view_rotation @ Vector((0.0, 1.0, 0.0))
        r3d.view_location = (
            r3d.view_location - right * pan_x * per_px + up * pan_y * per_px
        )
    bpy.context.view_layer.update()
    location = r3d.view_location
    return {
        "summary": (
            f"Vista orbitada: azimute {_fmt(azimuth)}°, elevação {_fmt(elevation)}°, "
            f"zoom {_fmt(zoom)}×, distância {_fmt(r3d.view_distance)} m."
        ),
        "data": {
            "distance_m": round(r3d.view_distance, 3),
            "location_m": [round(location[0], 3), round(location[1], 3), round(location[2], 3)],
            "perspective": r3d.view_perspective,
        },
        "changed": {"added": [], "modified": [], "removed": []},
    }


def tool_pick_object(args):
    from bpy_extras.view3d_utils import region_2d_to_origin_3d, region_2d_to_vector_3d

    space, region = _view3d()
    u = _num(args.get("u"), "u", 0.0, 1.0)
    v = _num(args.get("v"), "v", 0.0, 1.0)
    coord = (u * region.width, (1.0 - v) * region.height)
    origin = region_2d_to_origin_3d(region, space.region_3d, coord)
    direction = region_2d_to_vector_3d(region, space.region_3d, coord)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    hit, location, _normal, _index, obj, _matrix = bpy.context.scene.ray_cast(
        depsgraph, origin, direction
    )
    meshloom = {item.name for item in scene.meshloom_objects()}
    if not hit or obj is None or obj.name not in meshloom:
        return {
            "summary": "Nada da coleção Meshloom sob o clique.",
            "data": {"picked": None, "hit": obj.name if obj is not None else None},
            "changed": {"added": [], "modified": [], "removed": []},
        }
    if args.get("select", True):
        for item in bpy.context.view_layer.objects:
            if item.select_get():
                item.select_set(False)
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        scene.bump()
    mats = [slot.material.name for slot in obj.material_slots if slot.material]
    return {
        "summary": f"Selecionado {obj.name} em ({_fmt(location[0])}, {_fmt(location[1])}, {_fmt(location[2])}) m.",
        "data": {
            "picked": obj.name,
            "location_m": [round(location[0], 3), round(location[1], 3), round(location[2], 3)],
            "materials": mats,
        },
        "changed": {"added": [], "modified": [], "removed": []},
    }


ANIMATION_INTERPOLATION = {"CONSTANT", "LINEAR", "BEZIER"}
MODIFIER_TYPES = {"SUBSURF", "BEVEL", "ARRAY", "MIRROR", "SOLIDIFY"}
RIGID_TYPES = {"ACTIVE", "PASSIVE"}
RIGID_SHAPES = {
    "BOX",
    "SPHERE",
    "CAPSULE",
    "CYLINDER",
    "CONE",
    "CONVEX_HULL",
    "MESH",
}


def _int(value, label, minimum=None, maximum=None, default=None):
    if value is None:
        if default is None:
            raise ToolError("INVALID_PARAM", f"{label} é obrigatório.")
        return int(default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ToolError("INVALID_PARAM", f"{label} precisa ser inteiro.")
    if minimum is not None and value < minimum:
        raise ToolError("INVALID_PARAM", f"{label} mínimo é {minimum}.")
    if maximum is not None and value > maximum:
        raise ToolError("INVALID_PARAM", f"{label} máximo é {maximum}.")
    return value


def _action_fcurves(action):
    curves = []
    for layer in getattr(action, "layers", []):
        for strip in getattr(layer, "strips", []):
            for bag in getattr(strip, "channelbags", []):
                curves.extend(bag.fcurves)
    if curves:
        return curves
    legacy = getattr(action, "fcurves", None)
    return list(legacy) if legacy is not None else []


_DRAG = {"object": None, "right": None, "forward": None, "per_px": 1.0, "moved": 0.0}


def _drag_reset():
    _DRAG.update({"object": None, "right": None, "forward": None, "per_px": 1.0, "moved": 0.0})


def _drag_view_axes(space, region):
    r3d = space.region_3d
    right = r3d.view_rotation @ Vector((1.0, 0.0, 0.0))
    forward = r3d.view_rotation @ Vector((0.0, 0.0, -1.0))
    right = Vector((right.x, right.y, 0.0))
    forward = Vector((forward.x, forward.y, 0.0))
    if right.length < 1e-4:
        right = Vector((0.0, -1.0, 0.0))
    if forward.length < 1e-4:
        forward = Vector((1.0, 0.0, 0.0))
    right.normalize()
    forward.normalize()
    return right, forward, max(1e-4, r3d.view_distance * 0.0019)


def tool_drag_begin(args):
    from bpy_extras.view3d_utils import region_2d_to_origin_3d, region_2d_to_vector_3d

    space, region = _view3d()
    u = _num(args.get("u"), "u", 0.0, 1.0)
    v = _num(args.get("v"), "v", 0.0, 1.0)
    coord = (u * region.width, (1.0 - v) * region.height)
    origin = region_2d_to_origin_3d(region, space.region_3d, coord)
    direction = region_2d_to_vector_3d(region, space.region_3d, coord)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    hit, _location, _normal, _index, obj, _matrix = bpy.context.scene.ray_cast(
        depsgraph, origin, direction
    )
    meshloom = {item.name for item in scene.meshloom_objects()}
    if not hit or obj is None or obj.name not in meshloom:
        _drag_reset()
        return {
            "summary": "Nada da coleção Meshloom sob o cursor.",
            "data": {"dragging": None, "hit": obj.name if obj is not None else None},
            "changed": {"added": [], "modified": [], "removed": []},
        }
    scene.select_only(obj)
    right, forward, per_px = _drag_view_axes(space, region)
    _DRAG.update({"object": obj.name, "right": right, "forward": forward, "per_px": per_px})
    scene.bump()
    world = obj.matrix_world.translation
    return {
        "summary": f"Arrastando {obj.name} em ({_fmt(world.x)}, {_fmt(world.y)}, {_fmt(world.z)}) m.",
        "data": {
            "dragging": obj.name,
            "location_m": [round(world.x, 4), round(world.y, 4), round(world.z, 4)],
            "dimensions_m": [round(value, 4) for value in obj.dimensions],
        },
        "changed": {"added": [], "modified": [], "removed": []},
    }


def tool_drag_move(args):
    name = _DRAG.get("object")
    if not name:
        raise ToolError(
            "INVALID_STATE",
            "Nenhum arrasto em andamento.",
            "Chame drag_begin com u/v do ponteiro antes de drag_move.",
        )
    obj = bpy.data.objects.get(name)
    if obj is None:
        _drag_reset()
        raise ToolError("OBJECT_NOT_FOUND", f"{name} não existe mais na cena.", "Recomece o arrasto.")
    dx = _num(args.get("dx_px"), "dx_px", -6000.0, 6000.0, 0.0)
    dy = _num(args.get("dy_px"), "dy_px", -6000.0, 6000.0, 0.0)
    per_px = float(_DRAG["per_px"])
    delta = _DRAG["right"] * (dx * per_px) - _DRAG["forward"] * (dy * per_px)
    if delta.length > 0.0:
        bpy.context.view_layer.update()
        matrix = obj.matrix_world.copy()
        matrix.translation = matrix.translation + delta
        obj.matrix_world = matrix
        bpy.context.view_layer.update()
        _DRAG["moved"] = float(_DRAG.get("moved", 0.0)) + delta.length
        scene.bump()
    world = obj.matrix_world.translation
    return {
        "summary": f"{name} em ({_fmt(world.x)}, {_fmt(world.y)}, {_fmt(world.z)}) m.",
        "data": {
            "object": name,
            "location_m": [round(world.x, 4), round(world.y, 4), round(world.z, 4)],
            "delta_m": [round(delta.x, 4), round(delta.y, 4), round(delta.z, 4)],
            "moved_m": round(float(_DRAG["moved"]), 4),
        },
        "changed": {"added": [], "modified": [], "removed": []},
    }


def tool_drag_end(args):
    name = _DRAG.get("object")
    moved = float(_DRAG.get("moved", 0.0))
    _drag_reset()
    obj = bpy.data.objects.get(name) if name else None
    if obj is None:
        return {
            "summary": "Nenhum arrasto ativo.",
            "data": {"object": None},
            "changed": {"added": [], "modified": [], "removed": []},
        }
    if moved > 0.0005:
        try:
            bpy.ops.ed.undo_push(message=f"Meshloom: mover {name}")
        except Exception:
            pass
    bpy.context.view_layer.update()
    world = obj.matrix_world.translation
    return {
        "summary": f"{name} movido para ({_fmt(world.x)}, {_fmt(world.y)}, {_fmt(world.z)}) m.",
        "data": {
            "object": name,
            "location_m": [round(world.x, 4), round(world.y, 4), round(world.z, 4)],
            "moved_m": round(moved, 4),
        },
        "changed": {"added": [], "modified": [name], "removed": []},
    }


def tool_set_frame(args):
    sc = bpy.context.scene
    frame = _int(args.get("frame"), "frame", 1, 100000)
    if args.get("frame_start") is not None:
        sc.frame_start = _int(args["frame_start"], "frame_start", 1, 100000)
    if args.get("frame_end") is not None:
        sc.frame_end = max(
            _int(args["frame_end"], "frame_end", 1, 100000), sc.frame_start
        )
    if args.get("fps") is not None:
        sc.render.fps = _int(args["fps"], "fps", 1, 120)
    sc.frame_set(frame)
    bpy.context.view_layer.update()
    scene.bump()
    summary = (
        f"Frame {frame} de {sc.frame_start}–{sc.frame_end} a {sc.render.fps} fps."
    )
    return {
        "summary": summary,
        "data": {
            "frame": sc.frame_current,
            "frame_start": sc.frame_start,
            "frame_end": sc.frame_end,
            "fps": sc.render.fps,
        },
        "changed": {"added": [], "modified": [], "removed": []},
    }


def tool_keyframe_object(args):
    from mathutils import Vector

    name = args.get("object")
    if not isinstance(name, str):
        raise ToolError(
            "INVALID_PARAM",
            "object precisa ser o nome do objeto animado.",
            'Ex.: object: "SN_Bola" com keys: [{"frame":1,"location_m":[0,0,0.5]}, ...].',
        )
    keys = args.get("keys")
    if not isinstance(keys, list) or not 1 <= len(keys) <= 60:
        raise ToolError(
            "INVALID_PARAM",
            "keys precisa ser uma lista de 1 a 60 chaves.",
            'Cada chave: {"frame":1,"location_m":[0,0,0.5],"rotation_deg":[0,0,0],"scale":[1,1,1]}.',
        )
    interpolation = str(args.get("interpolation", "BEZIER")).upper()
    if interpolation not in ANIMATION_INTERPOLATION:
        raise ToolError(
            "INVALID_PARAM",
            f"interpolation precisa ser {sorted(ANIMATION_INTERPOLATION)}.",
        )
    action_name = args.get("action_name")
    if action_name is not None:
        if not isinstance(action_name, str):
            raise ToolError(
                "INVALID_PARAM",
                "action_name inválido.",
                "Use SN_ + CamelCase, ex.: SN_Bola_Quique.",
            )
        action_name = action_name.strip()
        if action_name and not action_name.startswith("SN_"):
            action_name = "SN_" + action_name
        if action_name and not NAME_RE.match(action_name):
            raise ToolError(
                "INVALID_PARAM",
                "action_name inválido.",
                "Use SN_ + CamelCase, ex.: SN_Bola_Quique.",
            )
    obj = _lookup(name)
    current = bpy.context.scene.frame_current
    before = scene.snapshot_state()

    if action_name is not None:
        taken = bpy.data.actions.get(action_name)
        current_action = (
            obj.animation_data.action if obj.animation_data is not None else None
        )
        if taken is not None and current_action is not taken:
            raise ToolError(
                "ACTION_EXISTS",
                f"Já existe uma ação chamada {action_name}.",
                "Escolha outro action_name; chaves novas no mesmo frame substituem as antigas.",
            )
    obj.rotation_mode = "XYZ"
    parent_matrix = None
    if obj.parent is not None:
        parent_matrix = obj.parent.matrix_world @ obj.matrix_parent_inverse
    channels = set()
    frames = []
    for index, item in enumerate(keys):
        if not isinstance(item, dict):
            raise ToolError("INVALID_PARAM", f"keys[{index}] precisa ser objeto.")
        frame = _int(item.get("frame"), f"keys[{index}].frame", 1, 100000)
        touched = False
        if "location_m" in item:
            location = _vec(item["location_m"], f"keys[{index}].location_m")
            target = Vector(location)
            if parent_matrix is not None:
                target = parent_matrix.inverted() @ target
            obj.location = target
            obj.keyframe_insert("location", frame=frame, group=obj.name)
            channels.add("location")
            touched = True
        if "rotation_deg" in item:
            rotation = _vec(item["rotation_deg"], f"keys[{index}].rotation_deg")
            obj.rotation_euler = Euler([math.radians(v) for v in rotation], "XYZ")
            obj.keyframe_insert("rotation_euler", frame=frame, group=obj.name)
            channels.add("rotation_euler")
            touched = True
        if "scale" in item:
            scale = _vec(item["scale"], f"keys[{index}].scale", positive=True)
            obj.scale = scale
            obj.keyframe_insert("scale", frame=frame, group=obj.name)
            channels.add("scale")
            touched = True
        if not touched:
            raise ToolError(
                "INVALID_PARAM",
                f"keys[{index}] não informa location_m, rotation_deg nem scale.",
            )
        frames.append(frame)

    bpy.context.scene.frame_start = min(bpy.context.scene.frame_start, min(frames))
    bpy.context.scene.frame_end = max(bpy.context.scene.frame_end, max(frames))
    action = obj.animation_data.action if obj.animation_data is not None else None
    if action is None:
        raise ToolError("UNSUPPORTED", "A animação não foi criada no objeto.")
    if action_name is not None and action.name != action_name:
        taken = bpy.data.actions.get(action_name)
        if taken is not None and taken != action:
            raise ToolError(
                "ACTION_EXISTS",
                f"Já existe uma ação chamada {action_name}.",
                "Escolha outro action_name; chaves novas no mesmo frame substituem as antigas.",
            )
        action.name = action_name
    curves = [fc for fc in _action_fcurves(action) if fc.data_path in channels]
    for curve in curves:
        for point in curve.keyframe_points:
            point.interpolation = interpolation
    bpy.context.scene.frame_set(current)
    bpy.context.view_layer.update()
    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()
    start, end = action.frame_range
    summary = (
        f"{name}: {len(frames)} chaves ({', '.join(sorted(channels))}) na ação "
        f"{action.name}, frames {int(start)}–{int(end)}, interpolação {interpolation}."
    )
    return {
        "summary": summary,
        "data": {
            "object": name,
            "action": action.name,
            "frames": frames,
            "channels": sorted(channels),
            "fcurves": len(curves),
            "interpolation": interpolation,
            "action_range": [round(start, 1), round(end, 1)],
            "frame_range": [bpy.context.scene.frame_start, bpy.context.scene.frame_end],
        },
        "changed": changed,
    }


def tool_add_rigid_body(args):
    _reject_unknown(
        args,
        {"object", "type", "mass", "shape", "friction", "restitution", "margin", "kinematic"},
        "Use type ACTIVE/PASSIVE, mass em kg e shape BOX/SPHERE/CONVEX_HULL.",
    )
    sc = bpy.context.scene
    name = args.get("object")
    if not isinstance(name, str):
        raise ToolError(
            "INVALID_PARAM",
            "object precisa ser o nome do objeto.",
            'Ex.: object: "SN_Bola" com type: "ACTIVE".',
        )
    raw_type = args.get("type")
    kinematic = bool(args.get("kinematic", False))
    type_inferred = False
    if raw_type is None or (isinstance(raw_type, str) and not raw_type.strip()):
        raw_mass = args.get("mass")
        mass_is_number = isinstance(raw_mass, (int, float)) and not isinstance(
            raw_mass, bool
        )
        passive = kinematic or (mass_is_number and raw_mass <= 0)
        kind = "PASSIVE" if passive else "ACTIVE"
        type_inferred = True
    elif isinstance(raw_type, str):
        kind = raw_type.strip().upper()
    else:
        raise ToolError(
            "INVALID_PARAM",
            "type precisa ser o texto ACTIVE ou PASSIVE.",
            'Use type:"PASSIVE" para piso e apoio fixo; type:"ACTIVE" para peças que caem ou tombam.',
        )
    if kind not in RIGID_TYPES:
        raise ToolError(
            "INVALID_PARAM",
            f"type precisa ser {sorted(RIGID_TYPES)}.",
            'Use "ACTIVE" para objetos que caem e "PASSIVE" para chão e apoios fixos.',
        )
    shape = str(args.get("shape", "BOX")).upper()
    if shape not in RIGID_SHAPES:
        raise ToolError(
            "INVALID_PARAM",
            f"shape precisa ser {sorted(RIGID_SHAPES)}.",
            "Use BOX para cubos e assentos, SPHERE para esferas, CONVEX_HULL para formas irregulares.",
        )
    if kind == "PASSIVE":
        mass = _num(args.get("mass"), "mass", 0.0, 1000.0, 1.0)
    else:
        try:
            mass = _num(args.get("mass"), "mass", 0.01, 1000.0, 1.0)
        except ToolError:
            raise ToolError(
                "INVALID_PARAM",
                "mass de corpo ACTIVE precisa ser pelo menos 0,01 kg.",
                'Para chão ou apoio fixo use type "PASSIVE"; a massa é ignorada em PASSIVE.',
            )
    friction = _num(args.get("friction"), "friction", 0.0, 1.0, 0.5)
    restitution = _num(args.get("restitution"), "restitution", 0.0, 1.0, 0.1)
    margin = _num(args.get("margin"), "margin", 0.0, 0.2, 0.01)
    obj = _lookup(name)
    if (
        kind == "ACTIVE"
        and obj.animation_data is not None
        and obj.animation_data.action is not None
    ):
        raise ToolError(
            "INVALID_PARAM",
            f"{name} tem animação por keyframes ({obj.animation_data.action.name}); "
            "corpo rígido ACTIVE ignora as curvas.",
            "Não adicione física a um objeto animado por keyframes. Para um objeto "
            "animado que empurra outros, use type PASSIVE com kinematic=true; para "
            "física, use um objeto sem ação.",
        )
    if kind == "ACTIVE":
        dims = obj.dimensions
        flat_floor = (
            dims[2] <= 0.3 * max(dims[0], dims[1])
            and min(dims[0], dims[1]) >= 1.2
        )
        if flat_floor:
            raise ToolError(
                "INVALID_PARAM",
                f"{name} é uma peça achatada de {_fmt(dims[0])} × {_fmt(dims[1])} × "
                f"{_fmt(dims[2])} m; um piso ACTIVE despenca e não sustenta nada.",
                "Use type PASSIVE para o piso e ACTIVE só nas peças pequenas que devem "
                "cair ou tombar.",
            )
    unparented = obj.parent is not None
    if unparented:
        world_matrix = obj.matrix_world.copy()
        obj.parent = None
        obj.matrix_world = world_matrix
    before = scene.snapshot_state()
    if sc.rigidbody_world is None:
        try:
            bpy.ops.rigidbody.world_add()
        except Exception as exc:
            raise ToolError(
                "UNSUPPORTED",
                f"Não foi possível criar o mundo de física: {exc}",
                "Verifique se o Blender está com uma cena ativa.",
            )
    world = sc.rigidbody_world
    world.enabled = True
    world.point_cache.frame_start = sc.frame_start
    world.point_cache.frame_end = sc.frame_end
    existing = obj.rigid_body is not None
    override = dict(
        active_object=obj,
        object=obj,
        selected_objects=[obj],
        selected_editable_objects=[obj],
    )
    with bpy.context.temp_override(**override):
        try:
            if existing:
                bpy.ops.rigidbody.object_remove()
            bpy.ops.rigidbody.object_add(type=kind)
        except Exception as exc:
            raise ToolError(
                "UNSUPPORTED",
                f"Corpo rígido não aplicado: {exc}",
                "O objeto precisa ser uma malha com volume.",
            )
    body = obj.rigid_body
    body.enabled = True
    body.collision_shape = shape
    body.mass = mass
    body.friction = friction
    body.restitution = restitution
    body.use_margin = True
    body.collision_margin = margin
    body.kinematic = kinematic
    bpy.context.view_layer.update()
    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()
    bodies = [item.name for item in world.collection.objects if item.rigid_body]
    summary = (
        f"{name}: corpo rígido {kind} ({shape}, {_fmt(mass)} kg, atrito "
        f"{_fmt(friction)}, restituição {_fmt(restitution)}). "
        f"Mundo com {len(bodies)} corpo(s); use bake_physics antes de tocar."
    )
    if unparented:
        summary += " Peça desvinculada do pai e mantida no lugar para simular no mundo."
    if type_inferred:
        summary += f" type inferido: {kind} (massa {_fmt(mass)} kg, kinematic={kinematic})."
    if (
        shape == "SPHERE"
        and obj.type == "MESH"
        and obj.data is not None
        and len(obj.data.vertices) <= 8
    ):
        summary += (
            f" Atenção: {name} tem malha de cubo ({len(obj.data.vertices)} vértices), não de "
            "esfera; a colisão é esférica mas o visual continua cúbico. Crie a esfera com "
            'add_primitive {"type": "sphere"} e refaça o corpo rígido.'
        )
    return {
        "summary": summary,
        "data": {
            "object": name,
            "type": kind,
            "shape": shape,
            "mass": mass,
            "friction": friction,
            "restitution": restitution,
            "margin": margin,
            "kinematic": kinematic,
            "type_inferred": type_inferred,
            "updated": existing,
            "unparented": unparented,
            "mesh_vertices": len(obj.data.vertices) if obj.type == "MESH" and obj.data else 0,
            "bodies": bodies,
            "baked": bool(world.point_cache.is_baked),
            "frame_range": [world.point_cache.frame_start, world.point_cache.frame_end],
        },
        "changed": changed,
    }


def _bake_impacts(sc, active, start, end):
    spheres = [item for item in active if item.rigid_body.collision_shape == "SPHERE"]
    boxes = [
        item
        for item in active
        if item.rigid_body.collision_shape != "SPHERE"
    ]
    if not spheres or not boxes:
        return []
    step = max(1, int(math.ceil((end - start + 1) / 240.0)))
    best = {}
    for frame in range(start, end + 1, step):
        sc.frame_set(frame)
        for sphere in spheres:
            radius = max(sphere.dimensions) / 2.0
            scenter = sphere.matrix_world.translation
            for box in boxes:
                co = box.matrix_world.inverted() @ scenter
                xs = [corner[0] for corner in box.bound_box]
                ys = [corner[1] for corner in box.bound_box]
                zs = [corner[2] for corner in box.bound_box]
                half = (
                    (max(xs) - min(xs)) / 2.0,
                    (max(ys) - min(ys)) / 2.0,
                    (max(zs) - min(zs)) / 2.0,
                )
                mid = (
                    (max(xs) + min(xs)) / 2.0,
                    (max(ys) + min(ys)) / 2.0,
                    (max(zs) + min(zs)) / 2.0,
                )
                dx = max(abs(co[0] - mid[0]) - half[0], 0.0)
                dy = max(abs(co[1] - mid[1]) - half[1], 0.0)
                dz = max(abs(co[2] - mid[2]) - half[2], 0.0)
                penetration = radius - math.sqrt(dx * dx + dy * dy + dz * dz)
                key = (sphere.name, box.name)
                if key not in best or penetration > best[key][0]:
                    best[key] = (penetration, frame)
    return [
        {
            "sphere": sphere,
            "object": box,
            "penetration_m": round(penetration, 3),
            "frame": frame,
        }
        for (sphere, box), (penetration, frame) in best.items()
    ]


def tool_bake_physics(args):
    sc = bpy.context.scene
    world = sc.rigidbody_world
    if world is None:
        raise ToolError(
            "NO_PHYSICS",
            "Não existe mundo de física na cena.",
            "Chame add_rigid_body em pelo menos um objeto antes de simular.",
        )
    bodies = [item.name for item in world.collection.objects if item.rigid_body]
    if not bodies:
        raise ToolError(
            "NO_PHYSICS",
            "O mundo de física não tem corpos.",
            "Chame add_rigid_body nos objetos antes de simular.",
        )
    start = _int(args.get("frame_start"), "frame_start", 1, 100000, sc.frame_start)
    end = _int(args.get("frame_end"), "frame_end", 1, 100000, sc.frame_end)
    if end <= start:
        raise ToolError(
            "INVALID_PARAM",
            "frame_end precisa ser maior que frame_start.",
            "Use pelo menos 24 frames para uma queda ou impacto.",
        )
    if args.get("fps") is not None:
        sc.render.fps = _int(args["fps"], "fps", 1, 120)
    before = scene.snapshot_state()
    sc.frame_start = start
    sc.frame_end = end
    cache = world.point_cache
    cache.frame_start = start
    cache.frame_end = end
    cache.frame_step = 1
    sc.frame_set(start)
    bpy.context.view_layer.update()
    active = [
        item
        for item in world.collection.objects
        if item.rigid_body and item.rigid_body.type == "ACTIVE"
    ]
    start_positions = {item.name: item.matrix_world.translation.copy() for item in active}
    if cache.is_baked:
        try:
            bpy.ops.ptcache.free_bake_all()
        except Exception:
            pass
    try:
        bpy.ops.ptcache.bake_all(bake=True)
    except Exception as exc:
        raise ToolError(
            "UNSUPPORTED",
            f"A simulação falhou: {exc}",
            "Confira se há ao menos um corpo PASSIVE servindo de chão.",
        )
    if not cache.is_baked:
        raise ToolError(
            "UNSUPPORTED",
            "O bake não concluiu.",
            "Reduza frame_end ou verifique se o Blender está responsivo.",
        )
    sc.frame_set(end)
    bpy.context.view_layer.update()
    moves = []
    for item in active:
        base = start_positions.get(item.name)
        if base is None:
            continue
        delta = (item.matrix_world.translation - base).length
        moves.append({"object": item.name, "moved_m": round(delta, 3)})
    impacts = _bake_impacts(sc, active, start, end)
    sc.frame_set(start)
    bpy.context.view_layer.update()
    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()
    summary = (
        f"Física simulada de {start} a {end} a {sc.render.fps} fps "
        f"({len(bodies)} corpos: {', '.join(sorted(bodies)[:6])}). "
        f"Use set_frame ou control_playback para ver."
    )
    if moves:
        biggest = max(moves, key=lambda item: item["moved_m"])
        summary += (
            f" Maior deslocamento no frame {end}: {biggest['object']} "
            f"{_fmt(biggest['moved_m'])} m."
        )
    touching = [item for item in impacts if item["penetration_m"] >= 0]
    if touching:
        hit = max(touching, key=lambda item: item["penetration_m"])
        summary += (
            f" A esfera tocou {hit['object']} no frame {hit['frame']} "
            f"(penetração {_fmt(hit['penetration_m'])} m)."
        )
    elif impacts:
        closest = max(impacts, key=lambda item: item["penetration_m"])
        summary += (
            f" A esfera NÃO tocou a torre: a menor distância de {closest['object']} "
            f"ficou {-closest['penetration_m']} m além do encosto."
        )
    return {
        "summary": summary,
        "data": {
            "baked": True,
            "frame_start": start,
            "frame_end": end,
            "fps": sc.render.fps,
            "bodies": sorted(bodies),
            "moves": moves,
            "impacts": impacts,
        },
        "changed": changed,
    }


def tool_add_modifier(args):
    name = args.get("object")
    if not isinstance(name, str):
        raise ToolError("INVALID_PARAM", "object precisa ser o nome do objeto.")
    params = args.get("params") or {}
    if not isinstance(params, dict):
        raise ToolError("INVALID_PARAM", "params precisa ser um objeto.")
    kind = str(args.get("type") or params.get("type") or "").upper()
    if kind not in MODIFIER_TYPES:
        raise ToolError(
            "INVALID_PARAM",
            f"type precisa ser um de {sorted(MODIFIER_TYPES)}.",
            'type fica no nível de cima, fora de params. Ex.: {"object":"SN_Base",'
            '"type":"BEVEL","params":{"width":0.02,"segments":2}}. '
            "Não existe modificador SQUASH ou DEFORM; para deformar no impacto, "
            "anime scale com keyframe_object.",
        )
    if "type" in params:
        params = {key: value for key, value in params.items() if key != "type"}
    obj = _lookup(name)
    before = scene.snapshot_state()
    modifier = obj.modifiers.new("SN_" + kind.title(), kind)
    if kind == "SUBSURF":
        modifier.levels = _int(params.get("levels"), "levels", 0, 6, 1)
        modifier.render_levels = _int(
            params.get("render_levels"), "render_levels", 0, 6, modifier.levels
        )
    elif kind == "BEVEL":
        modifier.width = _num(params.get("width"), "width", 0.0005, 1.0, 0.02)
        modifier.segments = _int(params.get("segments"), "segments", 1, 16, 2)
        method = str(params.get("limit_method", "ANGLE")).upper()
        if method not in {"ANGLE", "WEIGHT", "NONE"}:
            raise ToolError(
                "INVALID_PARAM",
                "limit_method precisa ser ANGLE, WEIGHT ou NONE.",
            )
        modifier.limit_method = method
        modifier.angle_limit = math.radians(
            _num(params.get("angle_limit_deg"), "angle_limit_deg", 0.0, 90.0, 30.0)
        )
        modifier.harden_normals = bool(params.get("harden_normals", False))
    elif kind == "ARRAY":
        modifier.count = _int(params.get("count"), "count", 1, 100, 2)
        offset = _vec(params.get("offset", [1.0, 0.0, 0.0]), "offset")
        modifier.use_relative_offset = True
        modifier.relative_offset_displace = offset
    elif kind == "MIRROR":
        axis = str(params.get("axis", "X")).upper()
        if axis not in {"X", "Y", "Z"}:
            raise ToolError("INVALID_PARAM", "axis precisa ser X, Y ou Z.")
        modifier.use_axis = (axis == "X", axis == "Y", axis == "Z")
        modifier.use_clip = bool(params.get("clip", False))
        modifier.use_mirror_merge = True
        modifier.merge_threshold = _num(
            params.get("merge_threshold"), "merge_threshold", 0.0, 0.1, 0.001
        )
    elif kind == "SOLIDIFY":
        modifier.thickness = _num(params.get("thickness"), "thickness", 0.0005, 1.0, 0.02)
        modifier.offset = _num(params.get("offset"), "offset", -1.0, 1.0, -1.0)
    if args.get("apply"):
        override = dict(
            active_object=obj,
            object=obj,
            selected_objects=[obj],
            selected_editable_objects=[obj],
        )
        with bpy.context.temp_override(**override):
            try:
                outcome = bpy.ops.object.modifier_apply(modifier=modifier.name)
            except Exception as exc:
                obj.modifiers.remove(modifier)
                raise ToolError(
                    "UNSUPPORTED",
                    f"Modificador não aplicado: {exc}",
                    "Para malhas com parentesco, aplique sem mover o objeto.",
                )
        if "FINISHED" not in outcome:
            obj.modifiers.remove(modifier)
            raise ToolError("UNSUPPORTED", "O modificador não pôde ser aplicado.")
    bpy.context.view_layer.update()
    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()
    applied = bool(args.get("apply"))
    summary = (
        f"{name}: modificador {kind} {'aplicado' if applied else 'adicionado'} "
        f"({modifier.name}); {len(after[name]['modifiers'])} modificador(es) ativo(s), "
        f"{after[name]['tris']} tris."
    )
    return {
        "summary": summary,
        "data": {
            "object": name,
            "type": kind,
            "applied": applied,
            "modifiers": after[name]["modifiers"] if name in after else [],
            "tris": after[name]["tris"] if name in after else 0,
        },
        "changed": changed,
    }


_PLAYBACK = {"armed": False, "frame_end": 0, "stop": False}


def _playback_frame_flags(scene, _depsgraph=None):
    if _PLAYBACK["armed"] and scene.frame_current >= _PLAYBACK["frame_end"]:
        _PLAYBACK["stop"] = True


def _stop_playback_watch():
    _PLAYBACK["armed"] = False
    _PLAYBACK["stop"] = False
    handlers = bpy.app.handlers.frame_change_post
    if _playback_frame_flags in handlers:
        handlers.remove(_playback_frame_flags)
    if bpy.app.timers.is_registered(_playback_tick):
        bpy.app.timers.unregister(_playback_tick)


def _playback_tick():
    screen = getattr(bpy.context, "screen", None)
    bpy_scene = bpy.context.scene
    if (
        not _PLAYBACK["armed"]
        or screen is None
        or not getattr(screen, "is_animation_playing", False)
    ):
        _stop_playback_watch()
        return None
    if _PLAYBACK["stop"] or bpy_scene.frame_current >= _PLAYBACK["frame_end"]:
        try:
            bpy.ops.screen.animation_cancel(restore_frame=False)
        except Exception:
            pass
        bpy_scene.frame_set(_PLAYBACK["frame_end"], subframe=0.0)
        scene.bump()
        _stop_playback_watch()
        return None
    return 0.03


def _arm_playback_watch(frame_end):
    _stop_playback_watch()
    _PLAYBACK.update(armed=True, frame_end=int(frame_end), stop=False)
    bpy.app.handlers.frame_change_post.append(_playback_frame_flags)
    bpy.app.timers.register(_playback_tick, first_interval=0.03, persistent=False)


def tool_control_playback(args):
    action = str(args.get("action", "play")).lower()
    if action not in {"play", "pause"}:
        raise ToolError(
            "INVALID_PARAM",
            'action precisa ser "play" ou "pause".',
        )
    if action == "play" and args.get("from_frame") is not None:
        bpy.context.scene.frame_set(_int(args["from_frame"], "from_frame", 1, 100000))
    screen = getattr(bpy.context, "screen", None)
    if screen is None:
        raise ToolError(
            "NO_SCREEN",
            "Não há janela do Blender para reproduzir a linha do tempo.",
            "Abra o Blender com a interface e tente novamente.",
        )
    playing = bool(getattr(screen, "is_animation_playing", False))
    if action == "play" and not playing:
        if bpy.context.scene.frame_current >= bpy.context.scene.frame_end:
            bpy.context.scene.frame_set(bpy.context.scene.frame_start)
        bpy.ops.screen.animation_play()
        _arm_playback_watch(bpy.context.scene.frame_end)
    elif action == "pause" and playing:
        _stop_playback_watch()
        try:
            bpy.ops.screen.animation_cancel(restore_frame=False)
        except Exception:
            bpy.ops.screen.animation_play()
    playing = bool(getattr(screen, "is_animation_playing", False))
    scene.bump()
    summary = (
        f"Reprodução {'em andamento' if playing else 'pausada'}; "
        f"frame {bpy.context.scene.frame_current} de "
        f"{bpy.context.scene.frame_start}–{bpy.context.scene.frame_end}."
    )
    return {
        "summary": summary,
        "data": {
            "playing": playing,
            "frame": bpy.context.scene.frame_current,
            "frame_start": bpy.context.scene.frame_start,
            "frame_end": bpy.context.scene.frame_end,
        },
        "changed": {"added": [], "modified": [], "removed": []},
    }


def tool_python_exec(args):
    if os.environ.get("MESHLOOM_DISABLE_PYTHON") == "1":
        raise ToolError(
            "POLICY_DENIED",
            "python_exec desligado por MESHLOOM_DISABLE_PYTHON=1.",
            "Use as tools normais ou remova a variável para reativar o acesso total ao bpy.",
        )
    code = args.get("code")
    description = args.get("description", "")
    if not isinstance(code, str) or not code.strip() or len(code) > 8000:
        raise ToolError("INVALID_PARAM", "code inválido.")
    if not isinstance(description, str) or len(description) < 10:
        raise ToolError("INVALID_PARAM", "description precisa ter ao menos 10 caracteres.")
    try:
        tree = ast.parse(code, mode="exec")
    except SyntaxError as exc:
        raise ToolError("INVALID_PARAM", f"SyntaxError: {exc.msg} na linha {exc.lineno}.")
    _check_ast(tree)
    before = scene.snapshot_state()
    namespace = {
        "bpy": bpy,
        "bmesh": bmesh,
        "math": math,
        "mathutils": mathutils,
    }
    stdout = io.StringIO()
    error = None
    try:
        with contextlib.redirect_stdout(stdout):
            exec(compile(tree, "<meshloom-python>", "exec"), namespace)
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    bpy.context.view_layer.update()
    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    if changed["added"] or changed["modified"] or changed["removed"]:
        scene.bump()
    output = stdout.getvalue()[:4096]
    declared = args.get("expected_changes") or {}
    warnings = []
    for kind in ("added", "modified", "removed"):
        declared_set = set(declared.get(kind, []))
        actual = set(changed[kind])
        if declared_set != actual:
            warnings.append(f"diff {kind} difere do declarado: real={sorted(actual)}")
    if error:
        raise ToolError(
            "UNSUPPORTED",
            f"python_exec falhou: {error}",
            "Leia o stdout e ajuste o código.",
        )
    summary = f"python_exec: {description[:120]}"
    return {
        "summary": summary,
        "data": {"stdout": output, "changed": changed, "declared": declared},
        "changed": changed,
        "warnings": warnings,
    }


HANDLERS = {
    "scene_digest": tool_scene_digest,
    "add_primitive": tool_add_primitive,
    "set_transform": tool_set_transform,
    "delete_object": tool_delete_object,
    "create_material": tool_create_material,
    "assign_material": tool_assign_material,
    "uv_unwrap": tool_uv_unwrap,
    "group_objects": tool_group_objects,
    "import_model": tool_import_model,
    "set_shading": tool_set_shading,
    "capture_viewport": tool_capture_viewport,
    "add_camera": tool_add_camera,
    "add_light": tool_add_light,
    "configure_scene": tool_configure_scene,
    "render_camera": tool_render_camera,
    "add_audio": tool_add_audio,
    "orbit_view": tool_orbit_view,
    "pick_object": tool_pick_object,
    "drag_begin": tool_drag_begin,
    "drag_move": tool_drag_move,
    "drag_end": tool_drag_end,
    "set_frame": tool_set_frame,
    "keyframe_object": tool_keyframe_object,
    "add_rigid_body": tool_add_rigid_body,
    "bake_physics": tool_bake_physics,
    "add_modifier": tool_add_modifier,
    "control_playback": tool_control_playback,
    "update_plan": tool_update_plan,
    "python_exec": tool_python_exec,
}

MUTATING = {
    "add_primitive",
    "set_transform",
    "delete_object",
    "create_material",
    "assign_material",
    "uv_unwrap",
    "group_objects",
    "import_model",
    "keyframe_object",
    "add_rigid_body",
    "add_modifier",
    "add_camera",
    "add_light",
    "configure_scene",
    "add_audio",
    "python_exec",
}

SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "scene_digest",
            "description": "Retorna o estado compacto da coleção Meshloom: rev, objetos com nome, tipo, posição, dimensões, tris, materiais, seleção. Use antes de agir quando o contexto estiver vazio ou velho.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "include": {
                        "type": "array",
                        "items": {
                            "enum": [
                                "objects",
                                "materials",
                                "actions",
                                "hierarchy",
                                "selection",
                                "camera",
                            ]
                        },
                    },
                    "max_objects": {"type": "integer", "minimum": 1, "maximum": 2000},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_primitive",
            "description": "Cria uma primitiva com dimensões de bounding box em metros, já com nome, posição, rotação e pai opcional. Use rest_on para apoiar a peça sobre outra: a tool calcula o z pelo topo do apoio e cria o parent; com rest_on, location_m define x,y (ex.: pernas nos cantos do assento). Campos omitidos usam padrões: type cube, name SN_<Tipo> único, dimensions_m 1×1×1 m (toro 1×1×0,25), location_m (0,0,altura/2) no chão.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {
                        "enum": ["cube", "cylinder", "cone", "sphere", "torus"],
                        "description": "Padrão: cube.",
                    },
                    "name": {
                        "type": "string",
                        "pattern": "^SN_[A-Za-z][A-Za-z0-9_]{1,63}$",
                        "description": "Padrão: SN_<Tipo> único.",
                    },
                    "dimensions_m": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "number", "exclusiveMinimum": 0},
                        "description": "Bounding box em metros. Esfera: [diâmetro, diâmetro, diâmetro]. Cilindro/cone: [diâmetro, diâmetro, altura]. Toro: [diâmetro externo, diâmetro externo, diâmetro do tubo]. Padrão: [1,1,1] (toro [1,1,0.25]).",
                    },
                    "location_m": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "number"},
                        "description": "Centro do bounding box no mundo, em metros, Z-up. Com rest_on, apenas x e y são usados; o z vem do topo do apoio. Padrão sem rest_on: (0, 0, altura/2), apoiado no chão.",
                    },
                    "rest_on": {
                        "type": "string",
                        "description": "Nome SN_* do objeto de apoio. Calcula z = topo do apoio + altura/2 e define o parent. Sem location_m, centraliza em x,y; com location_m, usa o x,y informado.",
                    },
                    "rotation_deg": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "number"},
                    },
                    "segments": {"type": "integer", "minimum": 8, "maximum": 128},
                    "parent": {"type": ["string", "null"]},
                    "shade_smooth": {"type": "boolean"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_transform",
            "description": "Define localização, rotação e/ou escala de um objeto SN_* da coleção Meshloom. Use rest_on para apoiar sobre outro objeto: a tool calcula x, y e z e define o parent.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["object"],
                "properties": {
                    "object": {"type": "string"},
                    "location_m": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "number"},
                        "description": "Centro do bounding box no mundo, em metros.",
                    },
                    "delta_m": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "number"},
                        "description": "Deslocamento relativo no mundo, em metros: direita +X, esquerda -X, cima +Z. Não use com location_m nem rest_on.",
                    },
                    "rest_on": {
                        "type": "string",
                        "description": "Nome SN_* do apoio. Calcula x,y centrados e z = topo do apoio + altura/2; define o parent. Não use junto com location_m.",
                    },
                    "rotation_deg": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "number"},
                    },
                    "scale": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "number", "exclusiveMinimum": 0},
                    },
                    "apply_scale": {"type": "boolean"},
                    "parent": {"type": ["string", "null"]},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "group_objects",
            "description": "Fixa as peças de um modelo em um só objeto (mode join, padrão) ou mantém as peças editáveis agrupadas sob um root (mode parent), preservando as posições no mundo. Use depois de montar qualquer modelo de várias peças: cadeira, mesa, carro e robô devem terminar como um único objeto fixo. Não una pilhas/torres que precisam desmontar, nem peças com física ou animação: fixe primeiro, anime depois.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["objects"],
                "properties": {
                    "objects": {
                        "type": "array",
                        "minItems": 2,
                        "maxItems": 64,
                        "items": {
                            "type": "string",
                            "pattern": "^SN_[A-Za-z][A-Za-z0-9_]{1,63}$",
                        },
                        "description": "Nomes SN_* exatos das peças, como no digest.",
                    },
                    "mode": {
                        "enum": ["join", "parent"],
                        "description": "join funde as malhas num único objeto; parent mantém as peças e as fixa sob o root. Padrão: join.",
                    },
                    "name": {
                        "type": "string",
                        "pattern": "^SN_[A-Za-z][A-Za-z0-9_]{1,63}$",
                        "description": "Nome do objeto final no join, ex.: SN_Cadeira. Padrão: nome da peça principal.",
                    },
                    "root": {
                        "type": "string",
                        "description": "No modo parent, o objeto raiz. Omitido, usa o primeiro de objects.",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_object",
            "description": "Remove um objeto SN_* da coleção Meshloom. Use para desfazer uma peça criada errada antes de recriar; filhos são soltos mantendo a posição no mundo. Não apaga materiais. Para começar de novo, apague e recrie com nomes novos.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["object"],
                "properties": {
                    "object": {"type": "string", "description": "Nome SN_* exato do objeto a remover."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_material",
            "description": "Cria um material PBR nomeado SN_Mat_* com Principled BSDF, presets e textura procedural (noise/wave/voronoi) ou imagem. Não atribui a nenhum objeto; use assign_material depois. Para imagem, image_path precisa ser um arquivo local fornecido pelo usuário e o objeto precisa de UV.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["name", "base_color"],
                "properties": {
                    "name": {
                        "type": "string",
                        "pattern": "^SN_Mat_[A-Za-z0-9_]{2,48}$",
                        "description": "Nome do material, ex.: SN_Mat_Madeira.",
                    },
                    "base_color": {
                        "type": "string",
                        "pattern": "^#[0-9A-Fa-f]{6}$",
                        "description": "Cor base sRGB em hex, ex.: #8B5A2B.",
                    },
                    "preset": {
                        "enum": [
                            "fabric",
                            "wood",
                            "leather",
                            "metal",
                            "glass",
                            "plastic",
                            "custom",
                        ]
                    },
                    "roughness": {"type": "number", "minimum": 0, "maximum": 1},
                    "metallic": {"type": "number", "minimum": 0, "maximum": 1},
                    "sheen": {"type": "number", "minimum": 0, "maximum": 1},
                    "transmission": {"type": "number", "minimum": 0, "maximum": 1},
                    "emission_strength": {
                        "type": "number",
                        "minimum": 0,
                        "maximum": 20,
                    },
                    "texture": {
                        "enum": ["none", "noise", "wave", "voronoi", "image"],
                        "description": "Textura do material. Omitida, usa o padrão do preset.",
                    },
                    "texture_scale": {
                        "type": "number",
                        "exclusiveMinimum": 0,
                        "description": "Escala da textura procedural.",
                    },
                    "bump_strength": {
                        "type": "number",
                        "minimum": 0,
                        "maximum": 1,
                        "description": "Força do relevo procedural.",
                    },
                    "image_path": {
                        "type": "string",
                        "description": "Caminho local da imagem, obrigatório quando texture=image.",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "assign_material",
            "description": "Atribui um material SN_Mat_* existente ao objeto inteiro ou a faces filtradas por normal/bbox em coordenadas de mundo. Sem faces, o material vira o único do objeto; com faces, adiciona um slot e pinta apenas as faces selecionadas. Não cria material.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["object", "material"],
                "properties": {
                    "object": {"type": "string"},
                    "material": {
                        "type": "string",
                        "pattern": "^SN_Mat_[A-Za-z0-9_]{2,48}$",
                    },
                    "faces": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "normal": {
                                "type": "array",
                                "minItems": 3,
                                "maxItems": 3,
                                "items": {"type": "number"},
                                "description": "Normal alvo em mundo, ex.: [0,0,1] para o topo.",
                            },
                            "tolerance_deg": {"type": "number", "minimum": 0, "maximum": 180},
                            "bbox_min": {
                                "type": "array",
                                "minItems": 3,
                                "maxItems": 3,
                                "items": {"type": "number"},
                            },
                            "bbox_max": {
                                "type": "array",
                                "minItems": 3,
                                "maxItems": 3,
                                "items": {"type": "number"},
                            },
                        },
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "uv_unwrap",
            "description": "Gera UVs de um objeto mesh por smart project (padrão) ou cube project. Use antes de textura de imagem; texturas procedurais usam coordenadas geradas e não exigem UV.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["object"],
                "properties": {
                    "object": {"type": "string"},
                    "mode": {"enum": ["smart", "cube"]},
                    "margin": {
                        "type": "number",
                        "minimum": 0,
                        "maximum": 0.2,
                        "description": "Margem entre ilhas, fração 0–0,2. Padrão 0,02.",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_shading",
            "description": "Muda o shading do viewport entre solid, material e rendered. Use material depois de atribuir materiais para ver cores, texturas e relevo no espelho.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["mode"],
                "properties": {
                    "mode": {"enum": ["solid", "material", "rendered"]},
                    "overlays": {"type": "boolean"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "capture_viewport",
            "description": "Captura o viewport do Blender como imagem e devolve métricas. Use para se ver e corrigir proporções contra a referência, em fronteiras de estágio.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "view": {
                        "enum": ["current", "front", "back", "left", "right", "top", "iso"]
                    },
                    "width_px": {"type": "integer", "minimum": 320, "maximum": 1280},
                    "overlays": {"type": "boolean"},
                    "hide_others": {"type": "boolean"},
                    "label": {"type": "string", "maxLength": 80},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "orbit_view",
            "description": "Orbita, dá zoom e desloca a vista 3D do Blender (delta em graus, fator de zoom e pan em pixels). O espelho mostra o resultado em ~80 ms.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "azimuth_deg": {"type": "number", "minimum": -180, "maximum": 180},
                    "elevation_deg": {"type": "number", "minimum": -80, "maximum": 80},
                    "zoom": {"type": "number", "minimum": 0.25, "maximum": 4},
                    "pan_px": {
                        "type": "array",
                        "minItems": 2,
                        "maxItems": 2,
                        "items": {"type": "number"},
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "pick_object",
            "description": "Seleciona o objeto Meshloom sob um ponto normalizado (u, v) da imagem do viewport: u=0 é a borda esquerda e v=0 o topo.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["u", "v"],
                "properties": {
                    "u": {"type": "number", "minimum": 0, "maximum": 1},
                    "v": {"type": "number", "minimum": 0, "maximum": 1},
                    "select": {"type": "boolean"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_frame",
            "description": "Move a linha do tempo para um frame e, opcionalmente, define a faixa de reprodução (frame_start, frame_end) e o fps. Use para inspecionar animações e física já criadas.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["frame"],
                "properties": {
                    "frame": {"type": "integer", "minimum": 1, "maximum": 100000},
                    "frame_start": {"type": "integer", "minimum": 1, "maximum": 100000},
                    "frame_end": {"type": "integer", "minimum": 1, "maximum": 100000},
                    "fps": {"type": "integer", "minimum": 1, "maximum": 120},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "keyframe_object",
            "description": "Cria keyframes de location/rotação/escala em um objeto SN_*. Cada chave é {frame, location_m, rotation_deg, scale}; location_m é o centro do bounding box no mundo (mesma convenção de set_transform) e rotation_deg é a rotação local em graus. Use um único action_name para o movimento inteiro; chamadas seguintes com o mesmo action_name somam chaves na mesma ação. Chaves existentes nos mesmos frames são substituídas. A faixa da cena é expandida para cobrir as chaves.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["object", "keys"],
                "properties": {
                    "object": {"type": "string"},
                    "keys": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 60,
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["frame"],
                            "properties": {
                                "frame": {
                                    "type": "integer",
                                    "minimum": 1,
                                    "maximum": 100000,
                                },
                                "location_m": {
                                    "type": "array",
                                    "minItems": 3,
                                    "maxItems": 3,
                                    "items": {"type": "number"},
                                },
                                "rotation_deg": {
                                    "type": "array",
                                    "minItems": 3,
                                    "maxItems": 3,
                                    "items": {"type": "number"},
                                },
                                "scale": {
                                    "type": "array",
                                    "minItems": 3,
                                    "maxItems": 3,
                                    "items": {"type": "number", "exclusiveMinimum": 0},
                                },
                            },
                        },
                    },
                    "interpolation": {
                        "enum": ["CONSTANT", "LINEAR", "BEZIER"],
                        "description": "Padrão BEZIER. LINEAR para movimento mecânico, BEZIER para orgânico.",
                    },
                    "action_name": {
                        "type": "string",
                        "pattern": "^SN_[A-Za-z][A-Za-z0-9_]{1,63}$",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_rigid_body",
            "description": "Liga a física de corpos rígidos em um objeto SN_* (cria o mundo de física se preciso). Chamar de novo no mesmo objeto atualiza massa, atrito, restituição e shape sem apagar a peça. Informe type: PASSIVE para piso e apoio fixo; ACTIVE para peças que caem ou tombam. Sem type, o addon infere pela massa: 0 kg ou kinematic → PASSIVE; massa positiva → ACTIVE. Use shape BOX para cubos, SPHERE para esferas, CONVEX_HULL para formas irregulares. Depois chame bake_physics e control_playback. Não faça keyframes de transform em corpos ACTIVE.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["object"],
                "properties": {
                    "object": {"type": "string"},
                    "type": {
                        "type": "string",
                        "enum": ["ACTIVE", "PASSIVE"],
                        "description": "ACTIVE para peças que caem ou tombam; PASSIVE para piso e apoios fixos.",
                    },
                    "shape": {
                        "type": "string",
                        "enum": [
                            "BOX",
                            "SPHERE",
                            "CAPSULE",
                            "CYLINDER",
                            "CONE",
                            "CONVEX_HULL",
                            "MESH",
                        ]
                    },
                    "mass": {"type": "number", "minimum": 0.01, "maximum": 1000},
                    "friction": {"type": "number", "minimum": 0, "maximum": 1},
                    "restitution": {"type": "number", "minimum": 0, "maximum": 1},
                    "margin": {"type": "number", "minimum": 0, "maximum": 0.2},
                    "kinematic": {"type": "boolean"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "bake_physics",
            "description": "Simula e grava a física do mundo entre frame_start e frame_end. Exige ao menos um corpo rígido. Pode levar alguns segundos; ao terminar, use set_frame ou control_playback para ver o resultado. O resultado traz moves (deslocamento de cada corpo) e impacts (se a esfera tocou nas caixas; penetração positiva).",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "frame_start": {"type": "integer", "minimum": 1, "maximum": 100000},
                    "frame_end": {"type": "integer", "minimum": 1, "maximum": 100000},
                    "fps": {"type": "integer", "minimum": 1, "maximum": 120},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_modifier",
            "description": "Adiciona um modificador não destrutivo ao objeto: SUBSURF (suaviza), BEVEL (chanfro nas arestas), ARRAY (repetição), MIRROR (simetria) ou SOLIDIFY (espessura). apply=true aplica na malha e remove o modificador. Use BEVEL para acabamento de móveis e SUBSURF em superfícies orgânicas.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["object", "type"],
                "properties": {
                    "object": {"type": "string"},
                    "type": {"enum": ["SUBSURF", "BEVEL", "ARRAY", "MIRROR", "SOLIDIFY"]},
                    "apply": {"type": "boolean"},
                    "params": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "levels": {"type": "integer", "minimum": 0, "maximum": 6},
                            "render_levels": {
                                "type": "integer",
                                "minimum": 0,
                                "maximum": 6,
                            },
                            "width": {
                                "type": "number",
                                "minimum": 0.0005,
                                "maximum": 1,
                            },
                            "segments": {"type": "integer", "minimum": 1, "maximum": 16},
                            "limit_method": {"enum": ["ANGLE", "WEIGHT", "NONE"]},
                            "angle_limit_deg": {
                                "type": "number",
                                "minimum": 0,
                                "maximum": 90,
                            },
                            "harden_normals": {"type": "boolean"},
                            "count": {"type": "integer", "minimum": 1, "maximum": 100},
                            "offset": {
                                "type": "array",
                                "minItems": 3,
                                "maxItems": 3,
                                "items": {"type": "number"},
                            },
                            "axis": {"enum": ["X", "Y", "Z"]},
                            "clip": {"type": "boolean"},
                            "merge_threshold": {
                                "type": "number",
                                "minimum": 0,
                                "maximum": 0.1,
                            },
                            "thickness": {
                                "type": "number",
                                "minimum": 0.0005,
                                "maximum": 1,
                            },
                        },
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "control_playback",
            "description": "Reproduz ou pausa a linha do tempo do Blender. O espelho mostra a animação ou a física ao vivo durante o play. Pause antes de encerrar o turno.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["action"],
                "properties": {
                    "action": {"enum": ["play", "pause"]},
                    "from_frame": {"type": "integer", "minimum": 1, "maximum": 100000},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_plan",
            "description": "Substitui o plano visível na UI. Exatamente um item in_progress. Use no início e quando o estágio mudar.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["items"],
                "properties": {
                    "items": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 12,
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["id", "title", "status", "stage"],
                            "properties": {
                                "id": {"type": "string", "maxLength": 24},
                                "title": {"type": "string", "maxLength": 80},
                                "status": {
                                    "enum": ["pending", "in_progress", "done", "blocked"]
                                },
                                "stage": {
                                    "enum": [
                                        "prep",
                                        "blockout",
                                        "refine",
                                        "materials",
                                        "animation",
                                        "validate",
                                        "export",
                                    ]
                                },
                                "note": {"type": "string", "maxLength": 120},
                            },
                        },
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "python_exec",
            "description": "Acesso total ao bpy (bpy.ops, dados, nodes, compositor, sequencer) com imports e chamadas perigosas bloqueados. Use quando nenhuma tool específica cobrir a operação; exige descrição e mudanças esperadas.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["code", "description"],
                "properties": {
                    "code": {"type": "string", "minLength": 1, "maxLength": 8000},
                    "description": {"type": "string", "minLength": 10, "maxLength": 200},
                    "expected_changes": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "added": {"type": "array", "items": {"type": "string"}},
                            "modified": {"type": "array", "items": {"type": "string"}},
                            "removed": {"type": "array", "items": {"type": "string"}},
                        },
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "import_model",
            "description": "Importa um .gltf/.glb baixado por download_model como UM objeto fixo SN_* na coleção Meshloom: une as malhas, aplica escala/rotação, posiciona pelo centro do bounding box e renomeia os materiais para SN_Mat_*. Use location_m com z = altura/2 para apoiar no chão.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["path", "name"],
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Caminho absoluto devolvido por download_model (nunca invente).",
                    },
                    "name": {
                        "type": "string",
                        "pattern": "^SN_[A-Za-z][A-Za-z0-9_]{1,63}$",
                        "description": "Nome final do objeto, ex.: SN_Cadeira.",
                    },
                    "location_m": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "number"},
                        "description": "Centro do bounding box no mundo. Padrão: base no chão em (0,0).",
                    },
                    "rotation_deg": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "number"},
                    },
                    "scale": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "number", "exclusiveMinimum": 0},
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_camera",
            "description": "Cria uma câmera SN_* na coleção Meshloom e a torna a câmera ativa da cena. look_at aceita o nome SN_* de um objeto (mira no centro do bbox) ou um ponto [x,y,z] em metros; omissão mira no centro da coleção. lens_mm 8–300 para perspectiva; type ortho usa ortho_scale_m.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "name": {
                        "type": "string",
                        "pattern": "^SN_[A-Za-z][A-Za-z0-9_]{1,63}$",
                        "description": "Padrão: SN_Camera único.",
                    },
                    "location_m": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "number"},
                        "description": "Posição da câmera em metros. Padrão: vista 3/4 automática em frente à coleção.",
                    },
                    "look_at": {
                        "type": ["string", "array"],
                        "description": "Nome SN_* de objeto ou ponto [x,y,z] para onde a câmera olha. Padrão: centro da coleção.",
                    },
                    "rotation_deg": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "number"},
                        "description": "Rotação XYZ em graus; alternativa a look_at.",
                    },
                    "lens_mm": {
                        "type": "number",
                        "minimum": 8,
                        "maximum": 300,
                        "description": "Distância focal. Padrão: 50.",
                    },
                    "type": {"enum": ["persp", "ortho"], "description": "Padrão: persp."},
                    "ortho_scale_m": {
                        "type": "number",
                        "minimum": 0.1,
                        "maximum": 500,
                        "description": "Largura visível em metros para câmera ortográfica.",
                    },
                    "activate": {
                        "type": "boolean",
                        "description": "Define como scene.camera. Padrão: true.",
                    },
                    "look_through": {
                        "type": "boolean",
                        "description": "Coloca o viewport em visão da câmera. Padrão: false.",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_light",
            "description": "Cria uma luz SN_* na coleção Meshloom. type sun (direcional), area (softbox), point (lâmpada) ou spot (holofote). energy em watts (sun em W/m²); color hex sRGB; look_at mira no objeto/ponto. Use 2–3 luzes para iluminar cena ou personagem.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "name": {
                        "type": "string",
                        "pattern": "^SN_[A-Za-z][A-Za-z0-9_]{1,63}$",
                        "description": "Padrão: SN_Luz único.",
                    },
                    "type": {"enum": ["sun", "area", "point", "spot"]},
                    "location_m": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "number"},
                    },
                    "look_at": {
                        "type": ["string", "array"],
                        "description": "Nome SN_* de objeto ou ponto [x,y,z] para onde a luz aponta.",
                    },
                    "rotation_deg": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "number"},
                    },
                    "energy": {
                        "type": "number",
                        "minimum": 0.001,
                        "maximum": 100000,
                        "description": "Padrão: sun 3 W/m², area 150 W, point 100 W, spot 200 W.",
                    },
                    "color": {"type": "string", "pattern": "^#[0-9A-Fa-f]{6}$"},
                    "size_m": {
                        "type": "number",
                        "minimum": 0,
                        "maximum": 50,
                        "description": "Tamanho da área ou raio suave de point/spot. Padrão: area 1 m, spot 0.25 m.",
                    },
                    "angle_deg": {
                        "type": "number",
                        "minimum": 0.01,
                        "maximum": 180,
                        "description": "Ângulo do sol (padrão 0.526°) ou abertura do spot (padrão 45°).",
                    },
                    "spot_blend": {
                        "type": "number",
                        "minimum": 0,
                        "maximum": 1,
                        "description": "Suavidade da borda do spot. Padrão: 0.3.",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "configure_scene",
            "description": "Configura mundo, engine, resolução, samples, transparência e linha do tempo: world_color hex, world_strength, engine eevee/cycles/workbench, resolution_px [largura, altura], samples, film_transparent, fps, frame_start/frame_end. Tudo é opcional; só o que for enviado muda.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "world_color": {"type": "string", "pattern": "^#[0-9A-Fa-f]{6}$"},
                    "world_strength": {"type": "number", "minimum": 0, "maximum": 50},
                    "engine": {"enum": ["eevee", "cycles", "workbench"]},
                    "resolution_px": {
                        "type": "array",
                        "minItems": 2,
                        "maxItems": 2,
                        "items": {"type": "integer", "minimum": 64, "maximum": 4096},
                    },
                    "samples": {"type": "integer", "minimum": 1, "maximum": 4096},
                    "film_transparent": {"type": "boolean"},
                    "fps": {"type": "integer", "minimum": 1, "maximum": 120},
                    "frame_start": {"type": "integer", "minimum": 1, "maximum": 100000},
                    "frame_end": {"type": "integer", "minimum": 1, "maximum": 100000},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "render_camera",
            "description": "Renderiza um quadro pela câmera ativa (ou pela câmera SN_* indicada), grava PNG em <state>/captures e devolve o path e o artifact para revisão visual. Respeita engine, mundo e samples de configure_scene; é mais lento que capture_viewport.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "camera": {
                        "type": "string",
                        "description": "Nome SN_* da câmera. Padrão: câmera ativa da cena.",
                    },
                    "width_px": {"type": "integer", "minimum": 64, "maximum": 2048},
                    "height_px": {"type": "integer", "minimum": 64, "maximum": 2048},
                    "samples": {"type": "integer", "minimum": 1, "maximum": 4096},
                    "label": {"type": "string", "maxLength": 80},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_audio",
            "description": "Adiciona um arquivo de áudio (voz gerada por generate_voice) como faixa sonora da cena, começando em frame_start, e estende o fim da cena para caber o som. Use para dar voz a personagem ou narração.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["path"],
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Caminho absoluto do áudio devolvido por generate_voice (nunca invente).",
                    },
                    "name": {
                        "type": "string",
                        "pattern": "^SN_[A-Za-z][A-Za-z0-9_]{1,63}$",
                        "description": "Padrão: SN_Voz.",
                    },
                    "frame_start": {"type": "integer", "minimum": 1, "maximum": 100000},
                    "volume": {"type": "number", "minimum": 0, "maximum": 1},
                    "channel": {"type": "integer", "minimum": 1, "maximum": 32},
                },
            },
        },
    },
]


def tool_names():
    return [schema["function"]["name"] for schema in SCHEMAS]
