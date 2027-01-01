import ast
import contextlib
import io
import json
import math
import os
import re
import time

import bmesh
import bpy
import mathutils
from mathutils import Euler, Matrix, Vector

try:  # o Blender 5.2 oficial traz numpy 2.3.4 (keysig_perf.log); um build customizado pode não
    import numpy as _np
except ImportError:  # pragma: no cover - caminho lento, mesma grandeza
    _np = None

from . import capture, card, scene

# O que a trava protege é o prefixo SN_ e a ausência de espaço/slash, não o ASCII:
# um produto em pt-BR escreve "SN_Voz_Narração" e o Blender aceita o nome.
NAME_PATTERN = r"^SN_[A-Za-z]\w{1,63}$"
MAT_NAME_PATTERN = r"^SN_Mat_\w{2,48}$"
NAME_RE = re.compile(NAME_PATTERN)
MAT_NAME_RE = re.compile(MAT_NAME_PATTERN)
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
MATERIAL_PRESETS = {
    "fabric",
    "wood",
    "leather",
    "metal",
    "glass",
    "plastic",
    "skin",
    "hair",
    "custom",
}
TEXTURE_KINDS = {"none", "noise", "wave", "voronoi", "image"}
SHADING_MODES = {"solid": "SOLID", "material": "MATERIAL", "rendered": "RENDERED"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp", ".exr"}
MODEL_EXTENSIONS = {".gltf", ".glb"}
MAX_MODEL_BYTES = 64 * 1024 * 1024
MAX_MODEL_TRIS = 300000
CAMERA_TYPES = {"persp": "PERSP", "ortho": "ORTHO"}
LIGHT_TYPES = {"sun": "SUN", "area": "AREA", "point": "POINT", "spot": "SPOT"}
LIGHT_ENERGY = {"sun": 3.0, "area": 150.0, "point": 100.0, "spot": 200.0}
# Slots de três pontos usados quando location_m é omitido: (nome, azimute em torno
# do assunto, multiplicador de altura, multiplicador de distância). O key fica na
# posição que iluminou o retrato medido; sem isso as três luzes do agente caíam
# todas no mesmo (2,-2,1,75) e o rosto saía chato.
#
# Os rótulos são nomes SN_* de propósito: medido ao vivo em 2026-11-05, o agente copiava
# o papel que o resumo e o schema mostravam ("key", "fill", "rim") para dentro de name e
# levava três INVALID_PARAM antes de adivinhar SN_Key. Quem vê o papel já vê um nome válido.
LIGHT_RIG = (
    ("SN_Key", 45.0, 1.0, 1.0),
    ("SN_Fill", -40.0, 0.55, 1.25),
    ("SN_Rim", 170.0, 0.85, 1.1),
)
ENGINE_CANDIDATES = {
    "eevee": ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"),
    "cycles": ("CYCLES",),
    "workbench": ("BLENDER_WORKBENCH",),
}
AUDIO_EXTENSIONS = {".wav", ".mp3", ".ogg", ".flac"}
# Luminância (0..1, espaço de exibição) da média dos 10% pixels mais claros de um
# render abaixo da qual o quadro conta como escuro. A média do quadro inteiro não
# serve: um retrato aceso sobre fundo cinza escuro mede 0,243 e um mundo forte sem
# luz mede 0,342 — o segundo é o quadro lavado e o primeiro é o bom.
DARK_RENDER_HIGHLIGHT = 0.45
# Base da key sugerida: 300 W a 2,4 m iluminou o retrato; luz pontual cai com d².
SUGGESTED_KEY_DISTANCE_M = 2.4
SUGGESTED_KEY_ENERGY_W = 300.0
MAX_AUDIO_BYTES = 50 * 1024 * 1024

PRESET_DEFAULTS = {
    "fabric": {"roughness": 0.9, "metallic": 0.0, "sheen": 0.3, "texture": "noise", "scale": 80.0, "bump": 0.12},
    "wood": {"roughness": 0.45, "metallic": 0.0, "sheen": 0.0, "texture": "wave", "scale": 4.0, "bump": 0.18},
    "leather": {"roughness": 0.55, "metallic": 0.0, "sheen": 0.1, "texture": "voronoi", "scale": 35.0, "bump": 0.22},
    "metal": {"roughness": 0.3, "metallic": 1.0, "sheen": 0.0, "texture": "none", "scale": 6.0, "bump": 0.0},
    "glass": {"roughness": 0.06, "metallic": 0.0, "sheen": 0.0, "texture": "none", "scale": 6.0, "bump": 0.0},
    "plastic": {"roughness": 0.35, "metallic": 0.0, "sheen": 0.0, "texture": "none", "scale": 6.0, "bump": 0.0},
    # Pele: o raio de subsurface vem em metros (0,014 m de vermelho, 0,005 verde,
    # 0,003 azul) e a escala fica em 1 — foi o que fez a pele do add_face funcionar.
    # Sem isso a pele vira plástico na cor #F5DEB4, que é o que estava acontecendo.
    "skin": {
        "roughness": 0.42,
        "metallic": 0.0,
        "sheen": 0.0,
        "texture": "none",
        "scale": 180.0,
        "bump": 0.05,
        "subsurface": 0.28,
        "specular": 0.42,
        "coat": 0.06,
    },
    # Cabelo mecha por mecha: fios em wave + anisotropia + coat brilhante. Um cube
    # 1x1x1 m preto nunca pareceu cabelo, e é o que o agente usava até aqui.
    "hair": {
        "roughness": 0.28,
        "metallic": 0.0,
        "sheen": 0.45,
        "texture": "none",
        "scale": 60.0,
        "bump": 0.2,
        "subsurface": 0.05,
        "specular": 0.6,
        "coat": 0.35,
        "anisotropic": 0.6,
    },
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
    if label == "rotation_deg" and isinstance(values, (int, float)) and not isinstance(values, bool):
        values = [0, 0, values]  # um número só é giro em Z, como nas peças modulares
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


def _mark_modified(changed, names):
    """scene.snapshot_state só guarda transform, malha e material, então diff_state fica
    vazio quando a tool mexe em shape key ou canal de animação. Quem fez a mudança declara."""
    for name in sorted({names} if isinstance(names, str) else set(names)):
        if name not in changed["modified"]:
            changed["modified"].append(name)
    changed["modified"] = sorted(changed["modified"])
    return changed


def _pose_moved(arm, basis_before):
    return any(
        pbone.matrix_basis != basis_before.get(pbone.name) for pbone in arm.pose.bones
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
        f"frame {data['frame']}"
        + (" (reprodução em andamento)" if data["playing"] else "")
    )
    summary += (
        f", {data['lights']} luz(es)."
        if data["lights"]
        else " e nenhuma luz: render_camera sairia escuro."
    )
    if "objects" not in include:
        # O total de tris agora é da cena toda; falta avisar que a lista de nomes é que
        # não veio, senão o modelo lê "5 objeto(s)" sem nada em data.objects e acha que
        # a cena está vazia — foi assim no turno ao vivo de 2026-11-05.
        summary += (
            f" {len(data['objects'])} objeto(s) listados neste include"
            " — os nomes vêm com include [\"objects\"]."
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
    moved = name in changed["modified"]
    summary = (
        f"{name} em ({_fmt(loc.x)}, {_fmt(loc.y)}, {_fmt(loc.z)}) m, "
        f"dims {_fmt(dims.x)} × {_fmt(dims.y)} × {_fmt(dims.z)} m."
    )
    if rest_on is not None:
        summary += f" Apoiado em {rest_on}."
    if not moved:
        # Medido ao vivo em 2026-11-05: 14 dos 17 set_transform do turno "ok" não mudaram
        # nada, porque o modelo mandou energy junto com location_m, levou INVALID_PARAM,
        # derrubou a energy e reemitiu a posição que já estava lá. Um ok sem diff é lido
        # como progresso, e foi isso que realimentou o laço até o limite de iterações.
        summary += f" Nada mudou: {name} já estava exatamente aí."
        if obj.type == "LIGHT":
            summary += " Brilho e cor de uma luz são set_light."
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
    from . import animals, people

    if "meshloom_animal" in obj:
        gone = animals.remove_animal(obj)
        bpy.context.view_layer.update()
        changed = scene.diff_state(before, scene.snapshot_state())
        scene.bump()
        return {"summary": f"{name} removido inteiro.", "data": {"removed": gone}, "changed": changed}
    rig = people.person_rig(obj)
    if rig is not None and (obj == rig or "meshloom_human" in obj):
        # Pessoa sai inteira: cabelo, roupa e física não servem sem ela.
        actions = scene.actions_of([rig, *rig.children_recursive])
        gone = people.remove_person(rig)
        scene.purge_actions(actions)
        bpy.context.view_layer.update()
        changed = scene.diff_state(before, scene.snapshot_state())
        scene.bump()
        return {"summary": f"{name} removido com {len(gone) - 1} partes (roupa, cabelo, esqueleto).", "data": {"removed": gone}, "changed": changed}
    if "meshloom_vehicle" in obj:  # veículo sai inteiro, com as peças e o som dele
        gone = vehicles.remove_vehicle(obj)
        bpy.context.view_layer.update()
        changed = scene.diff_state(before, scene.snapshot_state())
        scene.bump()
        return {"summary": f"{name} removido com {len(gone) - 1} peças.", "data": {"removed": gone}, "changed": changed}
    if assembly.TAG in obj:  # prédio ou monstro sai inteiro
        tree = [obj, *obj.children_recursive]
        gone, actions = [o.name for o in tree], scene.actions_of(tree)
        assembly.remove(obj)
        scene.purge_actions(actions)
        bpy.context.view_layer.update()
        changed = scene.diff_state(before, scene.snapshot_state())
        scene.bump()
        return {"summary": f"{name} removido com {len(gone) - 1} peças.", "data": {"removed": gone}, "changed": changed}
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
        for child_name in children:
            recipe = _hair_recipe(bpy.data.objects[child_name])
            if recipe is None:
                continue
            # Medido ao vivo em 2026-11-05: o redo do HEAD_EXISTS passou por
            # delete_object no corpo e o resumo disse só "Filhos soltos: SN_Cabelo" — sem
            # receita não havia como refazer, e o turno inteiro chegou ao limite com o
            # cabelo boiando fora da cabeça.
            summary += (
                f" {child_name} é cabelo do add_hair e está sem cabeça: refaça com "
                f"add_hair "
                f'{json.dumps(_hair_args(recipe, "<cabeça nova>"), ensure_ascii=False)} '
                f"apontando o alvo para o corpo ou busto que assumir a cabeça, depois de "
                f'delete_object {{"object":"{child_name}"}} para liberar o nome.'
            )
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


def _tinted(image, image_path, base_color):
    """A textura baixada na cor pedida, ou None quando a cor é a da própria imagem.

    Só vale para o que o app baixou: foto, logotipo e desenho do usuário nunca mudam de cor.
    Os pixels saem prontos, e não por um node, porque a vista sólida e o GLB ignoram o node.
    """
    state = os.environ.get("MESHLOOM_STATE_DIR") or os.path.join(os.path.expanduser("~"), ".meshloom")
    same = lambda p: os.path.normcase(os.path.realpath(p))
    if _np is None or same(os.path.dirname(image_path)) != same(os.path.join(state, "textures")) or min(base_color[:3]) > 0.9:
        return None
    stem = os.path.splitext(os.path.basename(image_path))[0]
    label = f"{stem}_{_linear_to_hex(base_color)[1:]}"
    made = bpy.data.images.get(label)
    if made is not None:
        return made
    copy = image.copy()
    try:
        width, height = copy.size
        big = max(width, height)
        if big > 2048:
            width, height = max(1, width * 2048 // big), max(1, height * 2048 // big)
            copy.scale(width, height)
        pixels = _np.empty(width * height * 4, _np.float32)
        copy.pixels.foreach_get(pixels)
        is_float = copy.is_float
    finally:
        bpy.data.images.remove(copy)
    pixels = pixels.reshape(-1, 4)
    rgb = pixels[:, :3]
    if not is_float:  # imagem de 8 bits chega em sRGB
        rgb = _np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    rgb = _np.clip(rgb * _np.clip(_np.array(base_color[:3]) / _np.maximum(rgb.mean(0), 1e-3), 0.05, 6.0), 0.0, 1.0)
    pixels[:, :3] = _np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * rgb ** (1 / 2.4) - 0.055)
    made = bpy.data.images.new(label, width, height)
    made.pixels.foreach_set(pixels.ravel())
    made.update()
    made.pack()
    return made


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
        texture.image = _tinted(image, image_path, base_color) or image
        texture.extension = "REPEAT"
        links.new(texture.outputs["Color"], bsdf.inputs["Base Color"])
        if scale != 1.0:
            where, grow = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeMapping")
            grow.inputs["Scale"].default_value = (scale, scale, scale)
            links.new(where.outputs["UV"], grow.inputs["Vector"])
            links.new(grow.outputs["Vector"], texture.inputs["Vector"])
        if bump_strength > 0:
            bump = nodes.new("ShaderNodeBump")
            bump.inputs["Strength"].default_value = bump_strength
            bump.inputs["Distance"].default_value = 0.002  # trama e veio, não calombo
            links.new(texture.outputs["Color"], bump.inputs["Height"])
            links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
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


def _apply_skin_detail(node_tree, bsdf, base_color, scale, bump_strength):
    """Variação de cor, rugosidade e poros para pele procedural.

    O catálogo (Poly Haven) não tem textura de pele humana, então a pele precisa
    nascer da própria malha: manchas largas de tom, poros em escala de milímetro
    e rugosidade que muda de ponto a ponto — sem isso é um plástico cor de pele.
    """
    nodes = node_tree.nodes
    links = node_tree.links
    base = base_color[:3]
    warm = (
        min(1.0, base[0] * 1.14 + 0.015),
        max(0.0, base[1] * 0.9),
        max(0.0, base[2] * 0.82),
    )
    blotch = nodes.new("ShaderNodeTexNoise")
    blotch.inputs["Scale"].default_value = max(1.5, float(scale) / 24.0)
    blotch.inputs["Detail"].default_value = 2.0
    blotch.inputs["Roughness"].default_value = 0.5
    pores = nodes.new("ShaderNodeTexNoise")
    pores.inputs["Scale"].default_value = max(40.0, float(scale))
    pores.inputs["Detail"].default_value = 6.0
    pores.inputs["Roughness"].default_value = 0.72

    strength = nodes.new("ShaderNodeMapRange")
    strength.inputs["From Min"].default_value = 0.0
    strength.inputs["From Max"].default_value = 1.0
    strength.inputs["To Min"].default_value = 0.0
    strength.inputs["To Max"].default_value = 0.32
    links.new(blotch.outputs["Fac"], strength.inputs["Value"])

    mix = nodes.new("ShaderNodeMixRGB")
    mix.blend_type = "MIX"
    mix.inputs["Color1"].default_value = (*base, 1.0)
    mix.inputs["Color2"].default_value = (*warm, 1.0)
    links.new(strength.outputs["Result"], mix.inputs["Fac"])
    links.new(mix.outputs["Color"], bsdf.inputs["Base Color"])

    rough = nodes.new("ShaderNodeMapRange")
    rough.inputs["From Min"].default_value = 0.0
    rough.inputs["From Max"].default_value = 1.0
    rough.inputs["To Min"].default_value = 0.32
    rough.inputs["To Max"].default_value = 0.56
    links.new(pores.outputs["Fac"], rough.inputs["Value"])
    links.new(rough.outputs["Result"], bsdf.inputs["Roughness"])

    if bump_strength > 0:
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = min(bump_strength, 0.12)
        # Poros são de milímetro, não de centímetro: a distância padrão do bump
        # genérico (0,02 m) levanta a pele inteira como se fosse ondulação.
        bump.inputs["Distance"].default_value = 0.0012
        links.new(pores.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return {
        "manchas": round(max(1.5, float(scale) / 24.0), 2),
        "poros": round(max(40.0, float(scale)), 1),
    }


def _apply_hair_detail(node_tree, bsdf, base_color, scale, bump_strength):
    """Fios procedurais: mechas em wave, reflexo alongado e coat de brilho."""
    nodes = node_tree.nodes
    links = node_tree.links
    base = base_color[:3]
    strands = nodes.new("ShaderNodeTexWave")
    strands.wave_type = "BANDS"
    strands.bands_direction = "Y"
    strands.inputs["Scale"].default_value = max(20.0, float(scale))
    strands.inputs["Distortion"].default_value = 6.0
    strands.inputs["Detail"].default_value = 3.0
    strands.inputs["Detail Scale"].default_value = 1.2

    shine = nodes.new("ShaderNodeMapRange")
    shine.inputs["From Min"].default_value = 0.0
    shine.inputs["From Max"].default_value = 1.0
    shine.inputs["To Min"].default_value = 0.0
    shine.inputs["To Max"].default_value = 0.45
    links.new(strands.outputs["Fac"], shine.inputs["Value"])

    mix = nodes.new("ShaderNodeMixRGB")
    mix.blend_type = "MIX"
    mix.inputs["Color1"].default_value = (*base, 1.0)
    mix.inputs["Color2"].default_value = (
        min(1.0, base[0] * 1.6 + 0.02),
        min(1.0, base[1] * 1.6 + 0.02),
        min(1.0, base[2] * 1.6 + 0.02),
        1.0,
    )
    links.new(shine.outputs["Result"], mix.inputs["Fac"])
    links.new(mix.outputs["Color"], bsdf.inputs["Base Color"])

    rough = nodes.new("ShaderNodeMapRange")
    rough.inputs["From Min"].default_value = 0.0
    rough.inputs["From Max"].default_value = 1.0
    rough.inputs["To Min"].default_value = 0.2
    rough.inputs["To Max"].default_value = 0.45
    links.new(strands.outputs["Fac"], rough.inputs["Value"])
    links.new(rough.outputs["Result"], bsdf.inputs["Roughness"])

    if bump_strength > 0:
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = min(bump_strength, 0.3)
        bump.inputs["Distance"].default_value = 0.0008
        links.new(strands.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return {"fios": round(max(20.0, float(scale)), 1)}


def tool_create_material(args):
    name = _check_material_name(args.get("name"))
    preset = args.get("preset", "custom")
    if preset not in MATERIAL_PRESETS:
        raise ToolError(
            "INVALID_PARAM",
            f"preset inválido: {preset!r}.",
            'Use "fabric", "wood", "leather", "metal", "glass", "plastic", "skin" '
            '(pele com subsurface e poros), "hair" (cabelo mecha a mecha) ou "custom".',
        )
    base_hex = args.get("base_color", "#B8B8B8")
    base_color = _hex_to_linear(base_hex)
    defaults = PRESET_DEFAULTS[preset]
    roughness = _float_arg(args, "roughness", defaults["roughness"])
    metallic = _float_arg(args, "metallic", defaults["metallic"])
    sheen = _float_arg(args, "sheen", defaults["sheen"])
    subsurface = _float_arg(args, "subsurface", defaults.get("subsurface", 0.0))
    specular = _float_arg(args, "specular", defaults.get("specular", 0.5))
    coat = _float_arg(args, "coat", defaults.get("coat", 0.0))
    anisotropic = _float_arg(args, "anisotropic", defaults.get("anisotropic", 0.0))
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
    if texture_kind == "image":  # a escala do preset é a do desenho procedural
        scale = min(20.0, scale) if args.get("texture_scale") is not None else 1.0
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
    mat = bpy.data.materials.get(name)
    if mat is not None and "meshloom_preset" not in mat:
        raise ToolError(
            "MATERIAL_EXISTS",
            f"Já existe um material chamado {name}.",
            "Use assign_material para aplicar o existente ou escolha outro nome.",
        )
    wearing = [] if mat is None else [o.name for o in scene.meshloom_objects() if o.type == "MESH" and mat.name in o.data.materials]
    remade = mat is not None
    if remade:
        for key in [k for k in mat.keys() if k.startswith("meshloom_")]:
            del mat[key]
    else:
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
    if preset != "hair":  # o brilho branco de fábrica desbotava tecido de cor
        _set_node_input(bsdf, ("Sheen Tint",), sheen_tint(base_color))
    _set_node_input(bsdf, ("Specular IOR Level", "Specular"), specular)
    _set_node_input(bsdf, ("Transmission Weight", "Transmission"), transmission)
    if subsurface > 0.0:
        _set_node_input(bsdf, ("Subsurface Weight", "Subsurface"), subsurface)
        _set_node_input(
            bsdf, ("Subsurface Radius",), (0.014, 0.005, 0.003)
            if preset == "skin"
            else (0.008, 0.005, 0.003)
        )
        _set_node_input(bsdf, ("Subsurface Scale",), 1.0)
    if coat > 0.0:
        _set_node_input(bsdf, ("Coat Weight",), coat)
        _set_node_input(bsdf, ("Coat Roughness",), 0.05 if preset == "hair" else 0.03)
    if anisotropic > 0.0:
        _set_node_input(bsdf, ("Anisotropic",), anisotropic)
    _set_node_input(bsdf, ("Emission Color",), base_color)
    _set_node_input(bsdf, ("Emission Strength",), emission_strength)
    if preset == "glass":
        _set_node_input(bsdf, ("IOR",), 1.45)
    texture_used = _build_texture_nodes(
        node_tree, bsdf, base_color, texture_kind, float(scale), bump_strength, image_path
    )
    detail = {}
    if texture_used != "image":
        if preset == "skin":
            detail = _apply_skin_detail(
                node_tree, bsdf, base_color, float(scale), bump_strength
            )
        elif preset == "hair":
            detail = _apply_hair_detail(
                node_tree, bsdf, base_color, float(scale), bump_strength
            )

    mat.diffuse_color = base_color
    mat.roughness = roughness
    mat.metallic = metallic
    mat["meshloom_preset"] = preset
    mat["meshloom_texture"] = texture_used
    mat["meshloom_base_color"] = _linear_to_hex(base_color)
    mat["meshloom_roughness"] = round(roughness, 3)
    mat["meshloom_metallic"] = round(metallic, 3)
    mat["meshloom_subsurface"] = round(subsurface, 3)
    mat["meshloom_coat"] = round(coat, 3)
    mat["meshloom_anisotropic"] = round(anisotropic, 3)
    if texture_used == "image":
        mat["meshloom_image"] = os.path.basename(image_path)
    scene.bump()
    if texture_used == "image":
        used = next(n.image for n in node_tree.nodes if n.type == "TEX_IMAGE")
        texture_text = f"imagem {os.path.basename(image_path)} " + ("já na cor pedida" if used.packed_file and not used.filepath else "com a cor dela mesma, não a de base_color")
    elif texture_used == "noise":
        texture_text = f"ruído procedimental (escala {_fmt(float(scale))})"
    elif texture_used == "wave":
        texture_text = f"veios procedimentais (escala {_fmt(float(scale))})"
    elif texture_used == "voronoi":
        texture_text = f"voronoi procedimental (escala {_fmt(float(scale))})"
    else:
        texture_text = "sem textura"
    if detail and preset == "skin":
        texture_text = (
            f"pele procedural (manchas escala {_fmt(detail['manchas'])}, poros "
            f"escala {_fmt(detail['poros'])}, subsurface {_fmt(subsurface)})"
        )
    elif detail and preset == "hair":
        texture_text = (
            f"cabelo procedural (mechas escala {_fmt(detail['fios'])}, anisotropia "
            f"{_fmt(anisotropic)}, coat {_fmt(coat)})"
        )
    summary = (
        f"Material {name} {'refeito' if remade else 'criado'}: {_linear_to_hex(base_color)}, preset {preset}, "
        f"roughness {_fmt(roughness)}, metallic {_fmt(metallic)}, {texture_text}."
    )
    if wearing:
        summary += f" {len(wearing)} peça(s) com ele já mudaram."
    data = scene.material_state(mat)
    data["nodes"] = len(node_tree.nodes)
    return {
        "summary": summary,
        "data": data,
        "changed": {"added": [], "modified": wearing, "removed": []},
    }


def sheen_tint(color):
    """A penugem do tecido na cor dele, só mais clara."""
    return (*(max(0.0, c) ** 0.5 for c in color[:3]), 1.0)


def names_in(value):
    """O modelo às vezes manda a lista como texto: '["SN_A", "SN_B"]'."""
    if isinstance(value, str) and value.lstrip().startswith("["):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def _each_object(tool):
    """Deixa object ser uma lista: a mesma ação em várias peças, numa chamada só."""

    def run(args):
        names = names_in(args.get("object"))
        if not isinstance(names, list):
            return tool(args)
        names = list(dict.fromkeys(names)) if all(isinstance(n, str) for n in names) else []
        if not 1 <= len(names) <= 64:
            raise ToolError("INVALID_PARAM", "object é um nome SN_* ou uma lista de 1 a 64 nomes.")
        for name in names:  # confere todas antes de mexer na primeira
            if _lookup(_check_name(name)).type != "MESH":
                raise ToolError("INVALID_PARAM", f"{name} não é um mesh.", "Nada mudou. Tire esse nome da lista.")
        results = [tool({**args, "object": name}) for name in names]
        if len(results) == 1:
            return results[0]
        changed = {key: list(dict.fromkeys(n for r in results for n in r["changed"][key])) for key in ("added", "modified", "removed")}
        return {
            "summary": f"{len(names)} peças: " + results[0]["summary"] + f" O mesmo em {', '.join(names[1:])}.",
            "data": {**results[0]["data"], "object": names[0], "objects": names},
            "changed": changed,
        }

    return run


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
        "changed": {"added": [], "modified": [obj.name], "removed": []},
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


def _light_count():
    return sum(
        1 for obj in scene.meshloom_objects() if obj.type == "LIGHT"
    )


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


def _json_point(vector):
    """Ponto no formato que o agente cola dentro do JSON: ponto decimal, sem espaços
    sobrando. `_fmt` é prosa brasileira (0,05) e um hint é texto de chamada."""
    return "[" + ", ".join(f"{float(value):.3f}" for value in vector) + "]"


def _world_box(obj):
    """AABB mundial da malha, dos cantos de bound_box transformados."""
    bpy.context.view_layer.update()
    corners = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    lo = Vector(
        (
            min(point.x for point in corners),
            min(point.y for point in corners),
            min(point.z for point in corners),
        )
    )
    hi = Vector(
        (
            max(point.x for point in corners),
            max(point.y for point in corners),
            max(point.z for point in corners),
        )
    )
    return lo, hi


def _box_contains(point, lo, hi):
    return all(lo[index] <= point[index] <= hi[index] for index in range(3))


def _framing_distance(height, lens):
    """Distância que fecha `height` no quadro com a lente pedida: sensor de 36 mm, com o
    vão vertical quando o render é mais largo que alto (é o enquadramento que vale)."""
    render = bpy.context.scene.render
    aspect = render.resolution_x / max(1, render.resolution_y)
    sensor = 36.0
    vertical = sensor / aspect if aspect >= 1 else sensor
    fov = 2.0 * math.atan(vertical / (2.0 * max(1.0, lens)))
    return max(0.4, (height * 1.3) / max(1e-4, 2.0 * math.tan(fov / 2.0)))


def _front_dir(obj):
    """Frente da malha no mundo: -Y local, a convenção do Blender para rosto e personagem."""
    front = obj.matrix_world.to_quaternion() @ Vector((0.0, -1.0, 0.0))
    if front.length < 1e-6:
        front = Vector((0.0, -1.0, 0.0))
    front.normalize()
    return front


def _fit_shot(obj, lens):
    """(posição, distância) que enquadra a caixa inteira de `obj` pela frente com a lente
    pedida. É o número que devolve uma câmera selada dentro do objeto para fora dele,
    medido na caixa — não um conselho genérico."""
    lo, hi = _world_box(obj)
    center = (lo + hi) / 2.0
    height = max(1e-3, hi.z - lo.z)
    distance = _framing_distance(height, lens)
    return center + _front_dir(obj) * distance + Vector((0.0, 0.0, height * 0.04)), distance


def _portrait_pose(subject, lens):
    lo, hi = _world_box(subject)
    height = max(1e-3, hi.z - lo.z)
    center = (lo + hi) / 2.0
    target = Vector((center.x, center.y, lo.z + height * 0.56))
    distance = _framing_distance(height, lens)
    location = target + _front_dir(subject) * distance + Vector((0.0, 0.0, height * 0.04))
    return location, target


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
            "portrait_of",
            "activate",
            "look_through",
        },
        "look_at aceita nome SN_* de objeto ou [x, y, z]; portrait_of enquadra um rosto em retrato.",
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
    portrait_name = args.get("portrait_of")
    if portrait_name is not None and not isinstance(portrait_name, str):
        raise ToolError(
            "INVALID_PARAM",
            "portrait_of precisa ser o nome SN_* do rosto.",
            'Use portrait_of: "SN_Face" para enquadrar o busto em retrato.',
        )
    lens = _num(
        args.get("lens_mm"),
        "lens_mm",
        8.0,
        300.0,
        100.0 if portrait_name else 50.0,
    )
    ortho_scale = (
        _num(args.get("ortho_scale_m"), "ortho_scale_m", 0.1, 500.0)
        if args.get("ortho_scale_m") is not None
        else None
    )
    center, size = _collection_center()
    selada = None
    if portrait_name is not None:
        if (
            "location_m" in args
            or args.get("rotation_deg") is not None
            or args.get("look_at") is not None
        ):
            raise ToolError(
                "INVALID_PARAM",
                "portrait_of posiciona e mira a câmera sozinho.",
                "Use portrait_of ou location_m/look_at/rotation_deg, nunca os dois.",
            )
        if camera_type != "persp":
            raise ToolError(
                "INVALID_PARAM",
                "Retrato usa câmera perspectiva.",
                'Use type "persp" com lens_mm entre 85 e 135.',
            )
        subject = bpy.data.objects.get(portrait_name)
        if subject is None:
            raise ToolError(
                "OBJECT_NOT_FOUND",
                f"Objeto {portrait_name} não existe.",
                "Crie o rosto com add_face antes do retrato.",
            )
        if subject.type != "MESH":
            raise ToolError(
                "INVALID_PARAM",
                f"{portrait_name} não é uma malha.",
                'portrait_of aponta para o rosto/busto, por exemplo "SN_Face".',
            )
        location, target_point = _portrait_pose(subject, lens)
        rotation = None
        look_at = _vec_round(target_point)
    else:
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
        if rotation is not None and look_at is not None:
            raise ToolError(
                "INVALID_PARAM",
                "Use rotation_deg ou look_at, nunca os dois.",
                "look_at aponta para um ponto ou objeto; rotation_deg define os eixos manualmente.",
            )
        if look_at is not None:
            point = _scene_point(look_at, "look_at")
            if (point - Vector(location)).length < 1e-6:
                raise ToolError(
                    "INVALID_PARAM",
                    "look_at coincide com location_m.",
                    "Afaste a câmera do alvo ou omita look_at.",
                )
            if isinstance(look_at, str):
                alvo = bpy.data.objects.get(look_at)
                if alvo is not None and alvo.type == "MESH":
                    caixa_lo, caixa_hi = _world_box(alvo)
                    if _box_contains(Vector(location), caixa_lo, caixa_hi):
                        selada = (alvo, _fit_shot(alvo, lens))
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
    kind_text = (
        "perspectiva " + _fmt(lens) + " mm"
        if camera_type == "persp"
        else "ortográfica " + _fmt(obj.data.ortho_scale) + " m"
    )
    if portrait_name is not None:
        kind_text = f"retrato de {subject.name}, {kind_text}"
    summary = (
        f"{name} criada: {kind_text}, "
        f"em ({_fmt(location[0])}, {_fmt(location[1])}, {_fmt(location[2])}) m"
    )
    if target is not None:
        summary += (
            f", mirada em ({_fmt(target.x)}, {_fmt(target.y)}, {_fmt(target.z)}) m"
        )
    if activate:
        summary += "; câmera ativa da cena"
    summary += "."
    if selada is not None:
        alvo, (shot, fit) = selada
        summary += (
            f" Cuidado: {name} está DENTRO da caixa de {alvo.name} e o render vai ver o "
            f"avesso da malha, que nenhuma luz de fora alcança — o quadro sai escuro sem "
            f"ser problema de luz, e mexer em energy não muda nada. Enquadre de fora com "
            f"location_m {_json_point(shot)} "
            f"({_fmt(fit)} m é a distância que fecha {alvo.name} inteiro na lente de "
            f"{_fmt(lens)} mm), ou omita location_m e look_at e use "
            f'portrait_of "{alvo.name}".'
        )
    if look_through:
        summary += " Viewport em visão da câmera."
    return {
        "summary": summary,
        "data": {
            "name": name,
            "type": camera_type,
            "lens_mm": round(lens, 1),
            "ortho_scale_m": round(float(obj.data.ortho_scale), 3),
            "portrait_of": subject.name if portrait_name is not None else None,
            "inside_subject": selada[0].name if selada is not None else None,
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
            "A luz já está na cena: use set_light para mudar energy ou color dela e "
            "set_transform para movê-la; só troque o name se quiser uma segunda luz.",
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
    auto_role = None
    if "location_m" in args:
        location = _vec(args["location_m"], "location_m")
    else:
        spread = max(2.0, size * 1.8)
        index = _light_count()
        auto_role, azimuth, elev, dist = LIGHT_RIG[index % len(LIGHT_RIG)]
        elev += 0.35 * (index // len(LIGHT_RIG))
        # O key continua na posição que iluminou o retrato medido (+spread, -spread);
        # fill e rim saem do mesmo ponto, porque três luzes no mesmo lugar são uma só.
        radius = spread * 1.4142136 * dist
        location = [
            round(center.x + radius * math.sin(math.radians(azimuth)), 5),
            round(center.y - radius * math.cos(math.radians(azimuth)), 5),
            round(center.z + max(1.5, size * 1.6) * elev, 5),
        ]
    rotation = (
        _vec(args["rotation_deg"], "rotation_deg")
        if args.get("rotation_deg") is not None
        else None
    )
    look_at = args.get("look_at")
    if look_at is not None and not isinstance(look_at, (str, list, tuple)):
        raise ToolError("INVALID_PARAM", "look_at precisa ser nome SN_* ou [x, y, z].")
    if rotation is not None and look_at is not None:
        raise ToolError(
            "INVALID_PARAM",
            "Use rotation_deg ou look_at, nunca os dois.",
            "look_at aponta para um ponto ou objeto; rotation_deg define os eixos manualmente.",
        )
    if look_at is not None:
        point = _scene_point(look_at, "look_at")
        if (point - Vector(location)).length < 1e-6:
            raise ToolError(
                "INVALID_PARAM",
                "look_at coincide com location_m.",
                "Afaste a luz do alvo ou omita look_at.",
            )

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
    if auto_role is not None:
        summary += (
            f" Posição automática de 3-pontos (papel {auto_role} da luz {kind}); "
            "passe location_m para escolher você mesmo."
        )
    return {
        "summary": summary,
        "data": {
            "name": name,
            "type": kind,
            "energy": round(energy, 3),
            "color": color.upper(),
            "size_m": round(size_m, 3),
            "auto_rig": auto_role,
            "location_m": _vec_round(obj.matrix_world.translation),
            "rotation_deg": [round(math.degrees(v), 2) for v in obj.rotation_euler],
            "look_at": _vec_round(target) if target is not None else None,
            **detail,
        },
        "changed": changed,
    }


def _light_size(data, kind):
    """O mesmo tamanho que add_light escreve, lido pelo atributo certo de cada tipo: o
    softbox guarda em size, a lâmpada e o holofote em shadow_soft_size, o sol não tem
    tamanho de mancha — o dele é angle_deg."""
    if kind == "area":
        return float(data.size)
    if kind in {"point", "spot"}:
        return float(data.shadow_soft_size)
    return 0.0


def _set_light_size(data, kind, value):
    if kind == "area":
        data.size = value
    elif kind in {"point", "spot"}:
        data.shadow_soft_size = value


def tool_set_light(args):
    """Mexe na lâmpada de uma luz que já existe: energy, color, tamanho e ângulo. Existe
    porque o resumo de quadro escuro manda "suba energy" e não havia como subir:
    set_transform só toca em transform e add_light recusa nome repetido. Medido ao vivo em
    2026-11-05 o agente tentou energy no set_transform seis vezes, recriou as três luzes do
    rig, levou OBJECT_EXISTS e o render fechou em realce 0,373 sem caminho de conserto."""
    _reject_unknown(
        args,
        {"object", "energy", "color", "size_m", "angle_deg", "spot_blend"},
        "Para mover ou mirar a luz use set_transform; para criar outra, add_light.",
    )
    name = args.get("object")
    if not isinstance(name, str):
        raise ToolError(
            "INVALID_PARAM",
            "object precisa ser o nome SN_* de uma luz.",
            'Ex.: {"object":"SN_Key","energy":600}.',
        )
    obj = _lookup(name)
    if obj.type != "LIGHT":
        raise ToolError(
            "NOT_A_LIGHT",
            f"{obj.name} é {obj.type.lower()}, não luz.",
            "set_light ajusta a lâmpada de um objeto LIGHT criado por add_light; "
            "posição, rotação e escala de qualquer objeto são set_transform.",
        )
    kind = obj.data.type.lower()
    if not any(key in args for key in ("energy", "color", "size_m", "angle_deg", "spot_blend")):
        raise ToolError(
            "INVALID_PARAM",
            f"{obj.name}: nada para mudar.",
            "Passe energy (watts, W/m² no sun), color #RRGGBB, size_m, angle_deg "
            "(sun e spot) ou spot_blend (spot).",
        )
    if kind == "sun" and "size_m" in args:
        raise ToolError(
            "INVALID_PARAM",
            "sun não tem size_m: o sol é direcional e o tamanho dele no quadro é angle_deg.",
            "Use angle_deg (0,01–45°) para o disco do sol; size_m vale para area, point e spot.",
        )
    if kind != "spot" and "spot_blend" in args:
        raise ToolError(
            "INVALID_PARAM",
            f"spot_blend só existe em spot, e {obj.name} é {kind}.",
            "Use spot_blend entre 0 e 1 para suavizar a borda do holofote.",
        )

    before = scene.snapshot_state()
    changes = {}
    if "energy" in args:
        value = _num(args["energy"], "energy", 0.001, 100000.0, obj.data.energy)
        changes["energy"] = (round(float(obj.data.energy), 3), value)
        obj.data.energy = value
    if "color" in args:
        color = args["color"]
        if not isinstance(color, str) or not HEX_RE.match(color):
            raise ToolError("INVALID_PARAM", "color precisa ser hex sRGB #RRGGBB.")
        changes["color"] = (
            _linear_to_hex(obj.data.color),
            color.upper(),
        )
        obj.data.color = _hex_to_linear(color)[:3]
    if "size_m" in args:
        previous = _light_size(obj.data, kind)
        value = _num(args["size_m"], "size_m", 0.0, 50.0, previous)
        changes["size_m"] = (round(previous, 3), value)
        _set_light_size(obj.data, kind, value)
    if "angle_deg" in args:
        if kind not in {"sun", "spot"}:
            raise ToolError(
                "INVALID_PARAM",
                f"angle_deg existe em sun e spot, e {obj.name} é {kind}.",
                "Para o tamanho da mancha de area ou point use size_m.",
            )
        minimum, maximum = (0.01, 45.0) if kind == "sun" else (1.0, 180.0)
        value = _num(args["angle_deg"], "angle_deg", minimum, maximum)
        previous = math.degrees(float(obj.data.angle if kind == "sun" else obj.data.spot_size))
        changes["angle_deg"] = (round(previous, 3), round(value, 3))
        if kind == "sun":
            obj.data.angle = math.radians(value)
        else:
            obj.data.spot_size = math.radians(value)
    if "spot_blend" in args:
        value = _num(args["spot_blend"], "spot_blend", 0.0, 1.0, obj.data.spot_blend)
        changes["spot_blend"] = (round(float(obj.data.spot_blend), 3), value)
        obj.data.spot_blend = value

    bpy.context.view_layer.update()
    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()
    unidades = "W/m²" if kind == "sun" else "W"
    texto = {
        "energy": lambda par: f"energy {par[0]} → {par[1]} {unidades}",
        "color": lambda par: f"color {par[0]} → {par[1]}",
        "size_m": lambda par: f"size_m {par[0]} → {par[1]} m",
        "angle_deg": lambda par: f"angle_deg {par[0]} → {par[1]}°",
        "spot_blend": lambda par: f"spot_blend {par[0]} → {par[1]}",
    }
    location = _vec_round(obj.matrix_world.translation)
    summary = (
        f"{obj.name} ajustada ({kind}): "
        + ", ".join(texto[key](pair) for key, pair in changes.items())
        + f". Está em ({_fmt(location[0])}, {_fmt(location[1])}, {_fmt(location[2])}) m. "
        "Renderize de novo para medir o realce."
    )
    return {
        "summary": summary,
        "data": {
            "name": obj.name,
            "type": kind,
            "changes": {
                key: {"before": pair[0], "after": pair[1]} for key, pair in changes.items()
            },
            "energy": round(float(obj.data.energy), 3),
            "size_m": round(_light_size(obj.data, kind), 3),
            "location_m": location,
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


def _render_exposure(path, sample_width=64, region=None):
    """(média, realce do quadro, realce da região) medidos sobre o PNG salvo.

    O realce é a média dos 10% pixels mais claros: só a média do quadro não diz se o
    assunto está aceso, porque um fundo grande e escuro a derruba e um mundo forte sem
    luz a sobe sem criar nenhuma área iluminada.

    A região — o retângulo normalizado do assunto no quadro — é o que decide o veredito:
    sem ela um fundo lavado pelo mundo aprova um rosto no escuro.

    Com filme transparente o fundo sai RGB preto e alfa 0; somar esses pixels
    como se fossem tinta faria um retrato aceso parecer um quadro escuro.
    """
    image = None
    try:
        image = bpy.data.images.load(path, check_existing=False)
        width = max(1, int(image.size[0]))
        height = max(1, int(image.size[1]))
        image.scale(sample_width, max(1, round(sample_width * height / width)))
        pixels = image.pixels[:]
        columns = max(1, int(image.size[0]))
    except Exception:
        return None, None, None
    finally:
        if image is not None:
            bpy.data.images.remove(image)
    count = len(pixels) // 4
    if not count:
        return None, None, None

    def realce(amostras):
        if not amostras:
            return None
        ordered = sorted(amostras, key=lambda item: item[1])
        topo = ordered[len(ordered) - max(1, len(ordered) // 10):]
        peso = sum(alpha for alpha, _ in topo)
        if peso <= 0.0:
            return None
        return round(sum(alpha * luma for alpha, luma in topo) / peso, 3)

    seen = []
    dentro = []
    for index in range(count):
        offset = index * 4
        alpha = pixels[offset + 3]
        if alpha <= 0.0:
            continue
        luma = (
            0.2126 * pixels[offset]
            + 0.7152 * pixels[offset + 1]
            + 0.0722 * pixels[offset + 2]
        )
        amostra = (alpha, luma)
        seen.append(amostra)
        if region is not None:
            x0, y0, x1, y1 = region
            # pixels[0] é o canto inferior esquerdo, como o uv de world_to_camera_view.
            x = (index % columns + 0.5) / columns
            y = (index // columns + 0.5) / max(1, count // columns)
            if x0 <= x <= x1 and y0 <= y <= y1:
                dentro.append(amostra)
    if not seen:
        # Nada visível no quadro: um PNG todo transparente não é um render claro.
        return 0.0, 0.0, None
    mean = sum(alpha * luma for alpha, luma in seen) / sum(alpha for alpha, _ in seen)
    area = realce(dentro) if len(dentro) >= 2 else None
    return round(mean, 3), realce(seen), area


def _frame_subject(cam_obj):
    """O mesh da coleção SN_* mais alinhado ao eixo da câmera: o assunto do quadro."""
    coll = bpy.data.collections.get(scene.COLLECTION_NAME)
    axis = cam_obj.matrix_world.to_quaternion() @ Vector((0.0, 0.0, -1.0))
    origin = cam_obj.matrix_world.translation
    best = None
    best_score = None
    if coll is not None:
        for obj in coll.all_objects:
            if obj.type != "MESH" or obj.hide_render:
                continue
            center = sum(
                (obj.matrix_world @ Vector(corner) for corner in obj.bound_box),
                Vector((0.0, 0.0, 0.0)),
            ) / 8.0
            along = (center - origin).dot(axis)
            if along <= 0.0:
                continue
            score = (center - origin - axis * along).length / along
            if best_score is None or score < best_score:
                best_score = score
                best = obj
    return best


def _subject_region(cam_obj, obj):
    """Retângulo normalizado (x0, y0, x1, y1) da caixa do assunto no quadro, ou None."""
    from bpy_extras.object_utils import world_to_camera_view

    bpy.context.view_layer.update()
    points = []
    for corner in obj.bound_box:
        uvw = world_to_camera_view(
            bpy.context.scene, cam_obj, obj.matrix_world @ Vector(corner)
        )
        if float(uvw.z) > 0.0:
            points.append(uvw)
    if len(points) < 2:
        return None
    x0 = max(0.0, min(float(point.x) for point in points))
    x1 = min(1.0, max(float(point.x) for point in points))
    y0 = max(0.0, min(float(point.y) for point in points))
    y1 = min(1.0, max(float(point.y) for point in points))
    if x1 <= x0 or y1 <= y0:
        return None
    return (round(x0, 4), round(y0, 4), round(x1, 4), round(y1, 4))


def _light_suggestion(cam_obj, subject=None):
    """Um add_light pronto: key a 45° do eixo da câmera, mirada no assunto do quadro."""
    if subject is None:
        subject = _frame_subject(cam_obj)
    origin = cam_obj.matrix_world.translation
    axis = cam_obj.matrix_world.to_quaternion() @ Vector((0.0, 0.0, -1.0))
    if subject is not None:
        target_center = sum(
            (subject.matrix_world @ Vector(corner) for corner in subject.bound_box),
            Vector((0.0, 0.0, 0.0)),
        ) / 8.0
    else:
        target_center = origin + axis * 2.0
    distance = max(0.5, float((target_center - origin).dot(axis)))
    # Câmera olha por -Z e +Y é o topo do quadro: 62% à frente do assunto, elevado
    # e para o lado. Collinear com a câmera seria flash, não key light.
    local = Vector((distance * 0.45, distance * 0.42, -distance * 0.62))
    offset = cam_obj.matrix_world @ local
    look_at = (
        f'"{subject.name}"'
        if subject is not None
        else (
            f"[{round(float(target_center.x), 2)}, "
            f"{round(float(target_center.y), 2)}, "
            f"{round(float(target_center.z), 2)}]"
        )
    )
    energy = SUGGESTED_KEY_ENERGY_W * (distance / SUGGESTED_KEY_DISTANCE_M) ** 2
    energy = max(100.0, min(5000.0, energy))
    return (
        f'{{"name":"{_unique_name("SN_Key_Light")}","type":"area",'
        f'"location_m":[{round(float(offset.x), 2)}, {round(float(offset.y), 2)}, {round(float(offset.z), 2)}],'
        f'"look_at":{look_at},"energy":{int(round(energy, -1))},"size_m":1.5}}'
    )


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
        device = card.render()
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
    lights = scene.light_count(sc)
    subject = _frame_subject(cam_obj)
    region = _subject_region(cam_obj, subject) if subject is not None else None
    brightness, frame_highlight, area_highlight = _render_exposure(path, region=region)
    highlight = area_highlight if area_highlight is not None else frame_highlight
    dark = highlight is not None and highlight < DARK_RENDER_HIGHLIGHT
    escopo = f"do assunto {subject.name}" if area_highlight is not None else "do quadro"
    # Antes de culpar a luz: uma câmera dentro da caixa do assunto vê o avesso da
    # malha, e essa face não recebe luz de fora. Medido no turno de 2026-11-05: energia
    # 400 → 600 → 800 W moveu o realce de 0,0410 para 0,0412; recuar a câmera moveu o
    # quadro inteiro (0,041 → 0,119) e aí 400 W e 5 000 W deram o mesmo número.
    selada = None
    if dark and subject is not None:
        camera_lo, camera_hi = _world_box(subject)
        if _box_contains(cam_obj.matrix_world.translation, camera_lo, camera_hi):
            selada = _fit_shot(subject, cam_obj.data.lens)
    dark_cause = None if not dark else ("camera" if selada is not None else "lights")
    summary = (
        f"Render {width}×{height} pela câmera {cam_obj.name} no frame {sc.frame_current} "
        f"em {elapsed} ms ({size} bytes)."
    )
    if device:
        summary += f" Calculado por: {device}."
    if selada is not None:
        shot, fit = selada
        summary += (
            f" O quadro está escuro (realce {highlight} {escopo}, brilho médio "
            f"{brightness}) e o motivo não é a luz: a câmera está DENTRO da caixa de "
            f"{subject.name} e vê só o avesso da malha, que nenhuma luz de fora alcança "
            f"— por isso energy maior não mudou nada. Recue para set_transform "
            f'{{"object":"{cam_obj.name}","location_m":{_json_point(shot)}}} '
            f"({_fmt(fit)} m fecham {subject.name} inteiro na lente de "
            f"{_fmt(cam_obj.data.lens)} mm) e renderize de novo; para o rosto emoldurado, "
            f'add_camera {{"portrait_of":"{subject.name}"}} resolve o enquadramento.'
        )
    elif dark and lights == 0:
        summary += (
            f" O quadro está escuro (realce {highlight} {escopo}, brilho médio "
            f"{brightness}) e a cena não tem luz nenhuma, só o mundo: ilumine com "
            f"add_light {_light_suggestion(cam_obj, subject)} e renderize de novo."
        )
    elif dark:
        fundo = ""
        if (
            area_highlight is not None
            and frame_highlight is not None
            and frame_highlight >= DARK_RENDER_HIGHLIGHT
        ):
            fundo = (
                f" O fundo está claro (realce do quadro {frame_highlight}) e não ilumina "
                f"o assunto: "
            )
        summary += (
            f" O quadro está escuro (realce {highlight} {escopo}, brilho médio "
            f"{brightness}): as {lights} luz(es) não iluminaram o assunto. {fundo}Aproxime "
            f"a luz principal com set_transform e aponte-a com look_at, ou suba a energy dela "
            f"com set_light {{\"object\":\"<nome da luz>\",\"energy\":<maior>}}; subir "
            f"world_strength em configure_scene lava o fundo mas não ilumina — o realce do "
            f"assunto continua baixo. Renderize de novo."
        )
    return {
        "summary": summary,
        "data": {
            "artifact_id": artifact_id,
            "path": path,
            "camera": cam_obj.name,
            "frame": sc.frame_current,
            "width": width,
            "height": height,
            "bytes": size,
            "ms": elapsed,
            "engine": render.engine,
            "device": device,
            "lights": lights,
            "brightness": brightness,
            "highlight": highlight,
            "frame_highlight": frame_highlight,
            "highlight_scope": "subject" if area_highlight is not None else "frame",
            "subject": subject.name if subject is not None else None,
            "dark": dark,
            "dark_cause": dark_cause,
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
            sc.sequence_editor_create()
        editor, strips = _audio_strips(sc)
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
    scene._state["follow"] = False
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
    if args.get("object") is not None:  # escolhido pelo nome, na lista do app
        obj = _lookup(args["object"])
        scene.select_only(obj)
        scene.bump()
        return {"summary": f"Selecionado {obj.name}.", "data": {"picked": obj.name}, "changed": {"added": [], "modified": [], "removed": []}}
    space, region = _view3d()
    u = _num(args.get("u"), "u", 0.0, 1.0)
    v = _num(args.get("v"), "v", 0.0, 1.0)
    origin, direction = capture.view_ray(space, region, u, v)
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
    space, region = _view3d()
    u = _num(args.get("u"), "u", 0.0, 1.0)
    v = _num(args.get("v"), "v", 0.0, 1.0)
    origin, direction = capture.view_ray(space, region, u, v)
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
        history.record(f"mover {name}")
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


def _animated_span(sc):
    frames = []
    for obj in scene.meshloom_objects():
        actions = []
        if obj.animation_data is not None and obj.animation_data.action is not None:
            actions.append(obj.animation_data.action)
        shape_keys = getattr(getattr(obj, "data", None), "shape_keys", None)
        if (
            shape_keys is not None
            and shape_keys.animation_data is not None
            and shape_keys.animation_data.action is not None
        ):
            actions.append(shape_keys.animation_data.action)
        for action in actions:
            start, end = action.frame_range
            if end > start:
                frames.append(int(round(start)))
                frames.append(int(round(end)))
    for strip in scene.audio_state(sc):
        frames.append(strip["frame_start"])
        frames.append(strip["frame_end"])
    if not frames:
        return None
    return (min(frames), max(frames))


def tool_set_frame(args):
    sc = bpy.context.scene
    frame = _int(args.get("frame"), "frame", 1, 100000)
    start_arg = args.get("frame_start")
    end_arg = args.get("frame_end")
    new_start = (
        _int(start_arg, "frame_start", 1, 100000)
        if start_arg is not None
        else sc.frame_start
    )
    new_end = (
        max(_int(end_arg, "frame_end", 1, 100000), new_start)
        if end_arg is not None
        else sc.frame_end
    )
    if (new_start, new_end) != (sc.frame_start, sc.frame_end):
        span = _animated_span(sc)
        if span is not None:
            if new_start == new_end:
                raise ToolError(
                    "INVALID_PARAM",
                    f"Uma faixa de um frame apaga a animação {span[0]}–{span[1]} da cena.",
                    f'Para ir a um frame use só {{"frame":{frame}}}; para encurtar o playback mantenha mais de um frame na faixa.',
                )
            if new_end < span[0] or new_start > span[1]:
                raise ToolError(
                    "INVALID_PARAM",
                    f"A faixa {new_start}–{new_end} deixaria a animação {span[0]}–{span[1]} fora do playback.",
                    "Cubra parte da animação ou omita frame_start/frame_end.",
                )
    fps = None
    if args.get("fps") is not None:
        fps = _int(args["fps"], "fps", 1, 120)
    if new_end != sc.frame_end:
        sc.frame_end = new_end
    if new_start != sc.frame_start:
        sc.frame_start = new_start
    if fps is not None:
        sc.render.fps = fps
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
    if frames:
        _mark_modified(changed, name)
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


FACE_ASSET_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "assets", "face", "head_realistic.blend"
)
# Landmarks of the bundled CC0 head; the lip and jaw weights are tuned to them.
FACE_LANDMARK_X = 1.4626
FACE_VISEMES = ("A", "B", "C", "D", "E", "F", "G", "H", "X")
FACE_VISEME_KEYS = tuple(f"viseme_{letter}" for letter in FACE_VISEMES)
FACE_BLINK_KEY = "blink"
FACE_COLOR_LAYER = "ml_face_color"
FACE_EYE_COLORS = {
    "brown": "#4E301B",
    "hazel": "#6A5232",
    "green": "#4B6B4F",
    "blue": "#3F647E",
    "gray": "#6C7175",
}
# jaw_deg, upper_lift, corner_out, corner_fwd, lower_up, lower_back, corner_lift
FACE_VISEME_PARAMS = {
    "X": (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
    "A": (0.0, -0.0003, 0.0011, 0.0, 0.0014, 0.0005, 0.0007),
    "B": (2.6, 0.0010, 0.0005, 0.0, 0.0, 0.0, 0.0),
    "C": (5.6, 0.0022, 0.0008, 0.0004, 0.0, 0.0, 0.0),
    "D": (9.2, 0.0032, 0.0015, 0.0006, 0.0, 0.0, 0.0),
    "E": (4.6, 0.0018, -0.0022, 0.0018, 0.0, 0.0, 0.0004),
    "F": (1.4, 0.0007, -0.0034, 0.0028, 0.0006, 0.0, 0.0006),
    "G": (2.0, 0.0009, 0.0003, 0.0, 0.0020, 0.0024, 0.0),
    "H": (6.8, 0.0020, 0.0012, 0.0004, 0.0, 0.0, 0.0),
}


def _face_step(edge0, edge1, value):
    span = edge1 - edge0
    t = 0.0 if abs(span) < 1e-12 else (value - edge0) / span
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _face_bell(value, center, sigma):
    distance = (value - center) / sigma
    return math.exp(-0.5 * distance * distance)


def _face_hex(value, default, label):
    if value is None:
        return _hex_to_linear(default)
    if not isinstance(value, str) or not HEX_RE.match(value):
        raise ToolError(
            "INVALID_PARAM",
            f"{label} precisa ser hex sRGB no formato #RRGGBB.",
            'Ex.: "#C08A6E".',
        )
    return _hex_to_linear(value)


def _face_material(
    base,
    color,
    roughness,
    specular=0.5,
    subsurface=0.0,
    subsurface_radius=(0.012, 0.0045, 0.0025),
    coat=0.0,
):
    name = base
    index = 2
    while bpy.data.materials.get(name) is not None:
        name = f"{base}_{index}"
        index += 1
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    bsdf = material.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        _set_node_input(bsdf, ("Specular IOR Level", "Specular"), specular)
        if subsurface > 0.0:
            # O raio já vem em metros e a escala fica em 1: sem isso o default
            # 0,05 derruba a difusão para meio milímetro e a pele não muda de cor.
            _set_node_input(bsdf, ("Subsurface Weight", "Subsurface"), subsurface)
            _set_node_input(bsdf, ("Subsurface Radius",), subsurface_radius)
            _set_node_input(bsdf, ("Subsurface Scale",), 1.0)
        if coat > 0.0:
            _set_node_input(bsdf, ("Coat Weight",), coat)
            _set_node_input(bsdf, ("Coat Roughness",), 0.03)
    material.diffuse_color = (*color, 1.0)
    material.roughness = roughness
    return material, bsdf


def _face_unique_action(base):
    name = base
    index = 2
    while bpy.data.actions.get(name) is not None:
        name = f"{base}_{index}"
        index += 1
    return name


def _face_part_name(head_name, suffix):
    candidate = f"{head_name}_{suffix}"
    if not NAME_RE.match(candidate):
        candidate = f"SN_Face_{suffix}"
    return _unique_name(candidate)


def _face_head(name):
    obj = _lookup(name)
    if obj.type != "MESH" or obj.data is None:
        raise ToolError(
            "INVALID_PARAM",
            f"{name} é {obj.type}, não uma malha.",
            "Informe o objeto do rosto criado por add_face.",
        )
    blocks = getattr(obj.data.shape_keys, "key_blocks", None)
    if blocks is None:
        raise ToolError(
            "NOT_FACE",
            f"{name} não tem shape keys faciais.",
            "Crie o rosto com add_face antes de posar ou sincronizar a boca.",
        )
    missing = [
        key for key in FACE_VISEME_KEYS + (FACE_BLINK_KEY,) if blocks.get(key) is None
    ]
    if missing:
        raise ToolError(
            "NOT_FACE",
            f"{name} não tem os shape keys faciais ({', '.join(missing)}).",
            "Use add_face para criar um rosto com visemes A–H, X e blink.",
        )
    return obj


def _face_pose_values(raw):
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ToolError(
            "INVALID_PARAM",
            "visemes precisa ser um objeto {letra: peso}.",
            'Ex.: visemes: {"D": 1.0, "X": 0.0}.',
        )
    values = {}
    for name, weight in raw.items():
        letter = str(name).strip().upper()
        if letter.startswith("VISEME_"):
            letter = letter[len("VISEME_") :]
        if letter not in FACE_VISEMES:
            raise ToolError(
                "INVALID_PARAM",
                f"Viseme {name!r} não existe.",
                f"Use letras {', '.join(FACE_VISEMES)} (X = boca fechada).",
            )
        if isinstance(weight, bool) or not isinstance(weight, (int, float)):
            raise ToolError(
                "INVALID_PARAM",
                f"Peso do viseme {letter} precisa ser número entre 0 e 1.",
            )
        weight = float(weight)
        if not 0.0 <= weight <= 1.0:
            raise ToolError(
                "INVALID_PARAM",
                f"Peso do viseme {letter} precisa ficar entre 0 e 1.",
            )
        values[f"viseme_{letter}"] = weight
    return values


def _face_action_conflict(head, requested):
    if requested is None:
        return
    keys = head.data.shape_keys
    current = keys.animation_data.action if keys.animation_data is not None else None
    taken = bpy.data.actions.get(requested)
    if taken is not None and taken is not current:
        raise ToolError(
            "ACTION_EXISTS",
            f"Já existe uma ação chamada {requested}.",
            "Escolha outro action_name; chaves novas no mesmo frame substituem as antigas.",
        )


def _face_finish_action(head, requested, interpolation, default_suffix="Talk"):
    keys = head.data.shape_keys
    action = keys.animation_data.action if keys.animation_data is not None else None
    if action is None:
        raise ToolError(
            "UNSUPPORTED",
            "As chaves faciais não criaram uma ação.",
            "Reenvie o frame da pose; se persistir, recrie o rosto com add_face.",
        )
    if requested is not None:
        if action.name != requested:
            action.name = requested
    elif not action.name.startswith("SN_"):
        fallback = f"{head.name}_{default_suffix}"
        if not NAME_RE.match(fallback):
            fallback = f"SN_Face_{default_suffix}"
        action.name = _face_unique_action(fallback)
    for curve in _action_fcurves(action):
        for point in curve.keyframe_points:
            point.interpolation = interpolation
    start, end = action.frame_range
    sc = bpy.context.scene
    sc.frame_start = min(sc.frame_start, int(round(start)))
    sc.frame_end = max(sc.frame_end, int(round(end)))
    return action, float(start), float(end)


def _face_apply_transforms(objects):
    bpy.context.view_layer.update()
    for obj in objects:
        if obj.type != "MESH" or obj.data is None:
            continue
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        obj.data.transform(obj.matrix_world)
        obj.parent = None
        obj.matrix_world = Matrix.Identity(4)


def _face_subdivide(head):
    modifier = head.modifiers.new("MLFaceSubdiv", "SUBSURF")
    modifier.levels = 1
    modifier.render_levels = 1
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = head.evaluated_get(depsgraph)
    mesh = bpy.data.meshes.new_from_object(
        evaluated, preserve_all_data_layers=True, depsgraph=depsgraph
    )
    old = head.data
    head.modifiers.remove(modifier)
    head.data = mesh
    if old.users == 0:
        bpy.data.meshes.remove(old)
    return mesh


def _face_flatten_smooth(mesh):
    for polygon in mesh.polygons:
        polygon.use_smooth = True


def _face_cut_mouth(head):
    cx = FACE_LANDMARK_X

    def region(face):
        center = face.calc_center_median()
        return (
            abs(center.x - cx) < 0.030
            and center.y < -0.140
            and 0.690 < center.z < 0.700
        )

    bm = bmesh.new()
    bm.from_mesh(head.data)
    for plane_z in (0.69445, 0.69495):
        faces = [face for face in bm.faces if region(face)]
        geometry = set(faces)
        for face in faces:
            geometry.update(face.verts)
            geometry.update(face.edges)
        bmesh.ops.bisect_plane(
            bm,
            geom=list(geometry),
            dist=0.00001,
            plane_co=Vector((0.0, 0.0, plane_z)),
            plane_no=Vector((0.0, 0.0, 1.0)),
            clear_inner=False,
            clear_outer=False,
        )
    doomed = []
    for face in bm.faces:
        center = face.calc_center_median()
        if (
            abs(center.x - cx) < 0.0227
            and center.y < -0.1460
            and 0.69445 < center.z < 0.69495
        ):
            doomed.append(face)
    bmesh.ops.delete(bm, geom=doomed, context="FACES")
    snapped = 0
    for vert in bm.verts:
        if not vert.is_boundary:
            continue
        if (
            abs(vert.co.x - cx) < 0.0245
            and vert.co.y < -0.1455
            and 0.6935 < vert.co.z < 0.6962
        ):
            vert.co.z = 0.69495 if vert.co.z > 0.6947 else 0.69445
            snapped += 1
    bm.to_mesh(head.data)
    bm.free()
    head.data.update()
    return len(doomed), snapped


def _face_lip_colors(head, skin, lip):
    cx = FACE_LANDMARK_X
    inner = (0.024, 0.007, 0.006)
    layer = head.data.color_attributes.new(
        name=FACE_COLOR_LAYER, type="FLOAT_COLOR", domain="POINT"
    )
    for index, vert in enumerate(head.data.vertices):
        x, y, z = vert.co
        ax = abs(x - cx)
        corner = 1.0 - _face_step(0.0215, 0.0265, ax)
        cupid = _face_bell(ax, 0.0088, 0.0040)
        top = (
            0.7008
            + 0.0007 * cupid
            - 0.0005 * _face_bell(x, cx, 0.0026)
            - 0.0010 * (1.0 - corner)
        )
        bottom = (
            0.6828
            - 0.0005 * _face_bell(x, cx, 0.0070)
            + 0.0012 * (1.0 - corner)
        )
        vertical = _face_step(bottom, bottom + 0.0012, z) * (
            1.0 - _face_step(top - 0.0012, top, z)
        )
        depth = _face_step(-0.1380, -0.1475, y)
        mask = vertical * corner * depth
        color = [
            skin[channel] + (lip[channel] - skin[channel]) * mask
            for channel in range(3)
        ]
        seam = (
            (1.0 - _face_step(0.00035, 0.00075, abs(z - 0.69470)))
            * (1.0 - _face_step(0.0215, 0.0245, ax))
            * 0.9
        )
        mucosa = (
            _face_step(-0.1475, -0.1450, y)
            * (1.0 - _face_step(0.0190, 0.0220, ax))
            * _face_step(0.6895, 0.6925, z)
            * (1.0 - _face_step(0.6975, 0.7000, z))
            * 0.85
        )
        dark = max(seam, mucosa)
        if dark > 0.0:
            color = [
                color[channel] + (inner[channel] - color[channel]) * dark
                for channel in range(3)
            ]
        layer.data[index].color = (color[0], color[1], color[2], 1.0)


def _face_eye_pair(objects, kind):
    found = [obj for obj in objects if kind in obj.name.lower()]
    if len(found) != 2:
        raise ToolError(
            "ASSET_INVALID",
            f"O rosto embutido não tem dois {kind}.",
            "Reinstale o addon completo, incluindo assets/face/head_realistic.blend.",
        )
    return sorted(found, key=lambda obj: obj.name)


def _face_make_pupil(name, iris, material, coll):
    ys = [vert.co.y for vert in iris.data.vertices]
    xs = [vert.co.x for vert in iris.data.vertices]
    zs = [vert.co.z for vert in iris.data.vertices]
    ex = (min(xs) + max(xs)) / 2.0
    ez = (min(zs) + max(zs)) / 2.0
    front = min(ys)
    radius = 0.00255
    segments = 20
    verts = []
    for index in range(segments):
        angle = 2.0 * math.pi * index / segments
        verts.append(
            (
                ex + math.cos(angle) * radius,
                front - 0.0006,
                ez + math.sin(angle) * radius,
            )
        )
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], [tuple(range(segments))])
    mesh.update()
    mesh.materials.append(material)
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    coll.objects.link(obj)
    return obj


def _face_make_brows(head, material, coll, name):
    cx = FACE_LANDMARK_X
    verts = []
    faces = []
    for side in (-1.0, 1.0):
        points = []
        count = 13
        for index in range(count):
            t = index / (count - 1)
            x = cx + side * (0.014 + (0.046 - 0.014) * t)
            z = 0.7975 + math.sin(math.pi * t) * 0.0040 - t * 0.0045
            hit, location, _normal, _index = head.ray_cast(
                Vector((x, -0.30, z)), Vector((0.0, 1.0, 0.0))
            )
            if not hit:
                continue
            width = 0.0020 * (0.45 + 0.55 * math.sin(math.pi * (0.12 + 0.76 * t)))
            points.append((x, location.y - 0.0008, z, width))
        base = len(verts)
        for x, y, z, width in points:
            verts.append((x, y, z + width))
            verts.append((x, y, z - width))
        for index in range(len(points) - 1):
            start = base + index * 2
            faces.append((start, start + 2, start + 3, start + 1))
    if not verts:
        return None
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(material)
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    coll.objects.link(obj)
    return obj


def _face_weights(head):
    cx = FACE_LANDMARK_X
    half_width = 0.026
    table = []
    for index, vert in enumerate(head.data.vertices):
        x, y, z = vert.co
        jaw = 0.0
        soft = _face_step(0.7210, 0.6700, z)
        if soft > 0.0:
            sharp = _face_step(0.69480, 0.69440, z)
            mix = _face_step(0.0300, 0.0240, abs(x - cx))
            wz = (mix * sharp + (1.0 - mix) * soft) * _face_step(0.626, 0.650, z)
            if wz > 0.0:
                wy = _face_step(0.03, -0.06, y)
                ax = abs(x - cx)
                wx = _face_step(0.060, 0.028, ax) * (
                    1.0 - 0.45 * _face_step(0.005, 0.022, ax)
                )
                u = min(1.0, ax / half_width)
                jaw = wz * wy * wx * (1.0 - 0.30 * u * u)
        upper = (
            _face_bell(z, 0.6980, 0.0042)
            * _face_step(0.034, 0.020, abs(x - cx))
            * _face_step(-0.140, -0.150, y)
        )
        if upper < 0.001:
            upper = 0.0
        lower = (
            _face_bell(z, 0.6862, 0.0040)
            * _face_step(0.030, 0.018, abs(x - cx))
            * _face_step(-0.140, -0.150, y)
        )
        if lower < 0.001:
            lower = 0.0
        corners = []
        for side in (-1.0, 1.0):
            corner = (
                _face_bell(x, cx + side * (half_width - 0.001), 0.0075)
                * _face_bell(z, 0.6935, 0.0060)
                * _face_step(-0.135, -0.148, y)
            )
            corners.append(corner if corner >= 0.02 else 0.0)
        if jaw or upper or lower or corners[0] or corners[1]:
            table.append((index, x, y, z, jaw, upper, lower, corners[0], corners[1]))
    return table


def _face_add_viseme_keys(head):
    cx = FACE_LANDMARK_X
    half_width = 0.026
    pivot_y, pivot_z = -0.035, 0.752
    weights = _face_weights(head)
    basis = head.shape_key_add(name="Basis", from_mix=False)
    created = []
    for letter, params in FACE_VISEME_PARAMS.items():
        (
            jaw_deg,
            upper_lift,
            corner_out,
            corner_fwd,
            lower_up,
            lower_back,
            corner_lift,
        ) = params
        theta = math.radians(jaw_deg)
        cos_t, sin_t = math.cos(theta), math.sin(theta)
        key = head.shape_key_add(name=f"viseme_{letter}", from_mix=False)
        for index, x, y, z, jaw, upper, lower, left, right in weights:
            dx = dy = dz = 0.0
            if jaw:
                ry = (y - pivot_y) * cos_t - (z - pivot_z) * sin_t
                rz = (y - pivot_y) * sin_t + (z - pivot_z) * cos_t
                dy += (pivot_y + ry - y) * jaw
                dz += (pivot_z + rz - z) * jaw
            if upper:
                dz += upper_lift * upper
            if lower:
                dz += lower_up * lower
                dy += lower_back * lower
            if left:
                dx -= corner_out * left
                dz += corner_lift * left
                dy -= corner_fwd * left
            if right:
                dx += corner_out * right
                dz += corner_lift * right
                dy -= corner_fwd * right
            if dx or dy or dz:
                key.data[index].co = basis.data[index].co + Vector((dx, dy, dz))
        key.value = 0.0
        key.slider_min = 0.0
        key.slider_max = 1.0
        created.append(key.name)
    return created


def _face_add_blink_key(head, eye_centers):
    basis = head.data.shape_keys.key_blocks["Basis"]
    key = head.shape_key_add(name=FACE_BLINK_KEY, from_mix=False)
    moved = 0
    for index, vert in enumerate(head.data.vertices):
        x, y, z = vert.co
        dx = dy = dz = 0.0
        for ex, _ey, ez in eye_centers:
            weight = (
                _face_bell(x, ex, 0.0140)
                * _face_bell(z, ez + 0.005, 0.0105)
                * _face_step(-0.118, -0.132, y)
            )
            if weight < 0.03:
                continue
            dx += (ex - x) * 0.12 * weight
            dz -= 0.0205 * weight
            dy += 0.0030 * weight
        if dx or dy or dz:
            key.data[index].co = basis.data[index].co + Vector((dx, dy, dz))
            moved += 1
    key.value = 0.0
    key.slider_min = 0.0
    key.slider_max = 1.0
    return moved


def tool_add_face(args):
    _reject_unknown(
        args,
        {
            "name",
            "target",
            "location_m",
            "rotation_deg",
            "scale",
            "skin_color",
            "lip_color",
            "eye_color",
            "brows",
        },
        "add_face aceita name, target, location_m, rotation_deg, scale, skin_color, "
        "lip_color, eye_color e brows.",
    )
    if not os.path.isfile(FACE_ASSET_PATH):
        raise ToolError(
            "ASSET_MISSING",
            "O rosto CC0 embutido não foi encontrado.",
            "Reinstale o addon completo, incluindo assets/face/head_realistic.blend.",
        )
    name = args.get("name")
    if name is None:
        name = _unique_name("SN_Face")
    else:
        name = _check_name(name)
    if bpy.data.objects.get(name) is not None:
        raise ToolError(
            "OBJECT_EXISTS",
            f"Já existe um objeto chamado {name}.",
            "Escolha outro name ou apague o rosto existente antes de criar outro.",
        )
    location = Vector(_vec(args.get("location_m", [0.0, 0.0, 0.0]), "location_m"))
    rotation = _vec(args.get("rotation_deg", [0.0, 0.0, 0.0]), "rotation_deg")
    scale = _num(args.get("scale"), "scale", 0.2, 5.0, 1.0)
    skin = _face_hex(args.get("skin_color"), "#C08A6E", "skin_color")
    lip = _face_hex(args.get("lip_color"), "#A9574F", "lip_color")
    eye_color = args.get("eye_color", "brown")
    if not isinstance(eye_color, str):
        raise ToolError(
            "INVALID_PARAM",
            "eye_color precisa ser um nome de cor ou hex sRGB.",
            f"Use {', '.join(sorted(FACE_EYE_COLORS))} ou #RRGGBB.",
        )
    eye_key = eye_color.strip().lower()
    if eye_key in FACE_EYE_COLORS:
        iris = _hex_to_linear(FACE_EYE_COLORS[eye_key])
    elif HEX_RE.match(eye_color.strip()):
        iris = _hex_to_linear(eye_color.strip())
    else:
        raise ToolError(
            "INVALID_PARAM",
            f"eye_color {eye_color!r} não existe.",
            f"Use {', '.join(sorted(FACE_EYE_COLORS))} ou #RRGGBB.",
        )
    with_brows = args.get("brows", True)
    if not isinstance(with_brows, bool):
        raise ToolError("INVALID_PARAM", "brows precisa ser true ou false.")

    raw_target = args.get("target")
    free_standing = isinstance(raw_target, str) and raw_target.strip().lower() == "none"
    fit = None
    outvoted = False
    if raw_target is not None and not free_standing:
        if not isinstance(raw_target, str) or not raw_target.strip():
            raise ToolError(
                "INVALID_PARAM",
                "target precisa do nome de um objeto.",
                'Ex.: {"target":"SN_Corpo"} para encaixar no pescoço dele, ou {"target":"none"} '
                "para o busto solto no location_m pedido.",
            )
        target = _lookup(raw_target.strip())
        if target.type != "MESH":
            raise ToolError(
                "UNSUPPORTED",
                f"{target.name} é {target.type}, não uma malha; não há pescoço para encaixar o busto.",
                "Aponte target para o corpo criado por add_body com head:false.",
            )
        fit = _fit_face_to_body(target)
        outvoted = args.get("location_m") is not None or args.get("scale") is not None
    elif not free_standing:
        candidates = _headless_bodies()
        if len(candidates) == 1:
            fit = candidates[0]
            outvoted = args.get("location_m") is not None or args.get("scale") is not None
        elif len(candidates) > 1:
            matched = [item for item in candidates if _face_fits(item, location, scale)]
            if len(matched) == 1:
                fit = matched[0]
            else:
                fits = " ou ".join(
                    'add_face {"target":"%s"}' % item["target"] for item in candidates
                )
                raise ToolError(
                    "FACE_NOT_FITTED",
                    f"Há {len(candidates)} corpo(s) sem cabeça na cena e a base pedida "
                    f"({_fmt(location[0])}, {_fmt(location[1])}, {_fmt(location[2])}) com "
                    f"scale {scale} não encaixa em nenhum deles.",
                    f"Diga em qual: {fits}. Para o busto solto, passe target:\"none\".",
                )
    if fit is not None:
        location = Vector(fit["location_m"])
        scale = fit["scale"]
        if args.get("rotation_deg") is None:
            rotation = fit["rotation_deg"]

    coll = scene.ensure_collection()
    before = scene.snapshot_state()
    created_objects = []
    created_materials = []
    asset_objects = []
    head = None

    def cleanup():
        for obj in created_objects:
            data = obj.data if obj.type == "MESH" else None
            if obj.name in bpy.data.objects:
                bpy.data.objects.remove(obj, do_unlink=True)
            if data is not None and data.users == 0:
                bpy.data.meshes.remove(data)
        for material in created_materials:
            if material.users == 0:
                bpy.data.materials.remove(material)

    try:
        with bpy.data.libraries.load(FACE_ASSET_PATH, link=False) as (source, target):
            target.objects = list(source.objects)
        asset_objects = [obj for obj in target.objects if obj is not None]
        if not asset_objects:
            raise ToolError(
                "ASSET_INVALID",
                "O rosto embutido não contém objetos.",
                "Reinstale o addon completo, incluindo assets/face/head_realistic.blend.",
            )
        created_objects.extend(asset_objects)
        for obj in asset_objects:
            coll.objects.link(obj)
        head = next(
            (obj for obj in asset_objects if obj.name == "GEO-head_animation_realistic"),
            None,
        )
        if head is None or head.type != "MESH":
            raise ToolError(
                "ASSET_INVALID",
                "O rosto embutido não tem a malha principal.",
                "Reinstale o addon completo, incluindo assets/face/head_realistic.blend.",
            )
        eye_meshes = _face_eye_pair(asset_objects, "sclera") + _face_eye_pair(
            asset_objects, "iris"
        )
        if len(asset_objects) != 5:
            raise ToolError(
                "ASSET_INVALID",
                "O rosto embutido tem objetos inesperados.",
                "Reinstale o addon completo, incluindo assets/face/head_realistic.blend.",
            )
        _face_apply_transforms(asset_objects)
        head.name = name
        head.data.name = name
        _face_subdivide(head)
        _face_flatten_smooth(head.data)

        cut_faces, snapped = _face_cut_mouth(head)
        if cut_faces == 0:
            raise ToolError(
                "ASSET_INVALID",
                "Não foi possível abrir a boca no rosto embutido.",
                "Reinstale o addon completo; o asset do rosto está diferente do esperado.",
            )

        materials = {}
        materials["skin"], skin_bsdf = _face_material(
            "SN_Mat_Face_Skin", skin[:3], 0.48, 0.35, subsurface=0.3
        )
        created_materials.append(materials["skin"])
        materials["mouth"], _ = _face_material(
            "SN_Mat_Face_Mouth", (0.022, 0.007, 0.006), 1.0, 0.0
        )
        created_materials.append(materials["mouth"])
        materials["sclera"], _ = _face_material(
            "SN_Mat_Face_Sclera", (0.80, 0.78, 0.73), 0.12, 0.5, coat=1.0
        )
        created_materials.append(materials["sclera"])
        materials["iris"], _ = _face_material(
            "SN_Mat_Face_Iris", iris[:3], 0.28, 0.5, coat=1.0
        )
        created_materials.append(materials["iris"])
        materials["pupil"], _ = _face_material(
            "SN_Mat_Face_Pupil", (0.006, 0.006, 0.008), 0.12, 0.5, coat=1.0
        )
        created_materials.append(materials["pupil"])
        materials["brow"], _ = _face_material(
            "SN_Mat_Face_Brow", (0.035, 0.020, 0.013), 0.85, 0.1
        )
        created_materials.append(materials["brow"])

        head.data.materials.clear()
        head.data.materials.append(materials["skin"])
        head.data.materials.append(materials["mouth"])
        _face_lip_colors(head, skin[:3], lip[:3])
        for polygon in head.data.polygons:
            center = polygon.center
            inner = (
                abs(center.x - FACE_LANDMARK_X) < 0.0195
                and -0.1455 < center.y < -0.080
                and 0.6860 < center.z < 0.6975
            )
            # Paredes do corte ficam escondidas com a boca fechada e escuras ao abrir;
            # a normal em Z separa a parede do corte da pele visível no canto.
            seam_wall = (
                abs(center.x - FACE_LANDMARK_X) < 0.0300
                and -0.1500 < center.y < -0.0800
                and 0.6930 < center.z < 0.6965
                and abs(polygon.normal.z) > 0.6
            )
            if inner or seam_wall:
                polygon.material_index = 1
        node = materials["skin"].node_tree.nodes.new("ShaderNodeVertexColor")
        node.layer_name = FACE_COLOR_LAYER
        materials["skin"].node_tree.links.new(
            node.outputs["Color"], skin_bsdf.inputs["Base Color"]
        )

        for obj in eye_meshes:
            is_sclera = "sclera" in obj.name.lower()
            side = "L" if obj.name.lower().endswith(".l") else "R"
            obj.data.materials.clear()
            obj.data.materials.append(
                materials["sclera"] if is_sclera else materials["iris"]
            )
            obj.name = _face_part_name(name, f"{'Sclera' if is_sclera else 'Iris'}_{side}")
            obj.data.name = obj.name
            if is_sclera:
                ys = [vert.co.y for vert in obj.data.vertices]
                center_y = (min(ys) + max(ys)) / 2.0
                for vert in obj.data.vertices:
                    vert.co.y = center_y + (vert.co.y - center_y) * 0.82
                obj.data.update()
            else:
                pupil = _face_make_pupil(
                    _face_part_name(name, f"Pupil_{side}"),
                    obj,
                    materials["pupil"],
                    coll,
                )
                created_objects.append(pupil)

        cavity_name = _face_part_name(name, "MouthCavity")
        cavity_mesh = bpy.data.meshes.new(cavity_name)
        cavity_bm = bmesh.new()
        bmesh.ops.create_uvsphere(
            cavity_bm, u_segments=32, v_segments=16, radius=1.0
        )
        for vert in cavity_bm.verts:
            vert.co = Vector(
                (
                    vert.co.x * 0.032 + FACE_LANDMARK_X,
                    vert.co.y * 0.030 - 0.116,
                    vert.co.z * 0.030 + 0.6937,
                )
            )
        cavity_bm.to_mesh(cavity_mesh)
        cavity_bm.free()
        cavity_mesh.materials.append(materials["mouth"])
        for polygon in cavity_mesh.polygons:
            polygon.use_smooth = True
        cavity = bpy.data.objects.new(cavity_name, cavity_mesh)
        coll.objects.link(cavity)
        created_objects.append(cavity)

        brows = None
        if with_brows:
            brows = _face_make_brows(
                head, materials["brow"], coll, _face_part_name(name, "Brows")
            )
            if brows is not None:
                created_objects.append(brows)

        visemes = _face_add_viseme_keys(head)
        eye_centers = []
        for obj in eye_meshes:
            if "sclera" not in obj.name.lower():
                continue
            coords = [vert.co for vert in obj.data.vertices]
            eye_centers.append(
                (
                    sum(co.x for co in coords) / len(coords),
                    sum(co.y for co in coords) / len(coords),
                    sum(co.z for co in coords) / len(coords),
                )
            )
        blink_vertices = _face_add_blink_key(head, eye_centers)

        ys = [vert.co.y for vert in head.data.vertices]
        zs = [vert.co.z for vert in head.data.vertices]
        pivot = Vector((FACE_LANDMARK_X, (min(ys) + max(ys)) / 2.0, min(zs)))
        offset = Matrix.Translation(-pivot)
        head.data.transform(offset, shape_keys=True)
        parts = [obj for obj in created_objects if obj is not head]
        for obj in parts:
            if obj.type == "MESH":
                obj.data.transform(offset)
        for obj in parts:
            obj.parent = head
            obj.matrix_parent_inverse = Matrix.Identity(4)
        head.location = location
        head.rotation_euler = Euler([math.radians(value) for value in rotation], "XYZ")
        head.scale = (scale, scale, scale)
        for obj in asset_objects:
            if obj.type == "MESH":
                _face_flatten_smooth(obj.data)
        _face_flatten_smooth(cavity_mesh)
        if brows is not None:
            _face_flatten_smooth(brows.data)
        scene.select_only(head)
        bpy.context.view_layer.update()
    except Exception:
        cleanup()
        raise

    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()
    bpy.context.view_layer.update()
    dims = head.dimensions
    bounds = scene.world_bounds(head)
    crown_m = bounds[1][2] if bounds else round(location[2] + BODY_FACE_HEIGHT * scale, 4)
    summary = (
        f"Rosto {name} criado com {len(head.data.vertices)} vértices, "
        f"{len(visemes) + 1} shape keys (visemes A–H, X e blink) e "
        f"{len(parts)} peças (olhos, pupilas, sobrancelhas e boca)."
    )
    if fit is not None:
        summary += (
            f" Encaixado no pescoço medido de {fit['target']}: base em "
            f"{_fmt(round(location[2], 4))} m, abertura do pescoço em "
            f"{_fmt(fit['neck_open_m'])} m, ombro da malha em {_fmt(fit['shoulder_m'])} m e "
            f"crânio no topo em {_fmt(round(crown_m, 4))} m — "
            f"o corpo promete {_fmt(fit['height_m'])} m."
        )
        if outvoted:
            summary += (
                " O location_m/scale do pedido não foram usados: quem manda no encaixe é a "
                "malha do corpo."
            )
    else:
        summary += (
            f" Busto solto: base em {_fmt(round(location[2], 4))} m e topo do crânio em "
            f"{_fmt(round(crown_m, 4))} m."
        )
    return {
        "summary": summary,
        "data": {
            "name": name,
            "parts": sorted(obj.name for obj in parts),
            "shape_keys": list(visemes) + [FACE_BLINK_KEY],
            "visemes": list(FACE_VISEMES),
            "vertices": len(head.data.vertices),
            "tris": scene.triangles(head),
            "dimensions_m": [round(value, 3) for value in dims],
            "location_m": [round(value, 4) for value in head.location],
            "scale": round(scale, 3),
            "crown_m": round(crown_m, 4),
            "fit": fit,
            "mouth": {"cut_faces": cut_faces, "snapped_vertices": snapped},
            "blink_vertices": blink_vertices,
        },
        "changed": changed,
    }


def tool_set_face_pose(args):
    _reject_unknown(
        args,
        {"object", "visemes", "blink", "reset", "frame", "interpolation", "action_name"},
        'Use object com visemes {"A".."H","X": 0..1}, blink 0..1 e frame opcional para gravar chaves.',
    )
    name = args.get("object")
    if not isinstance(name, str):
        raise ToolError(
            "INVALID_PARAM",
            "object precisa ser o nome do rosto criado por add_face.",
        )
    head = _face_head(name)
    values = _face_pose_values(args.get("visemes"))
    blink = args.get("blink")
    if blink is not None:
        if isinstance(blink, bool) or not isinstance(blink, (int, float)):
            raise ToolError("INVALID_PARAM", "blink precisa ser número entre 0 e 1.")
        blink = float(blink)
        if not 0.0 <= blink <= 1.0:
            raise ToolError("INVALID_PARAM", "blink precisa ficar entre 0 e 1.")
    reset = args.get("reset", False)
    if not isinstance(reset, bool):
        raise ToolError("INVALID_PARAM", "reset precisa ser true ou false.")
    if not reset and not values and blink is None:
        raise ToolError(
            "INVALID_PARAM",
            "A pose não informa nenhum viseme nem blink.",
            'Ex.: visemes: {"D": 1.0} para boca aberta; reset: true para fechar.',
        )
    frame = None
    if args.get("frame") is not None:
        frame = _int(args.get("frame"), "frame", 1, 100000)
    interpolation = str(args.get("interpolation", "LINEAR")).upper()
    if interpolation not in ANIMATION_INTERPOLATION:
        raise ToolError(
            "INVALID_PARAM",
            f"interpolation precisa ser {sorted(ANIMATION_INTERPOLATION)}.",
        )
    action_name = _check_action_name(args.get("action_name"))
    if frame is None and action_name is not None:
        raise ToolError(
            "INVALID_PARAM",
            "action_name só faz sentido ao gravar um frame.",
            "Informe frame com action_name ou remova action_name para posar sem animar.",
        )
    if frame is not None:
        _face_action_conflict(head, action_name)
    blocks = head.data.shape_keys.key_blocks
    before = scene.snapshot_state()
    previous = {key: blocks[key].value for key in FACE_VISEME_KEYS + (FACE_BLINK_KEY,)}
    if reset:
        for key_name in FACE_VISEME_KEYS:
            blocks[key_name].value = 0.0
        blocks[FACE_BLINK_KEY].value = 0.0
    for key_name, weight in values.items():
        blocks[key_name].value = weight
    if blink is not None:
        blocks[FACE_BLINK_KEY].value = blink
    action = None
    action_range = None
    if frame is not None:
        for key_name in FACE_VISEME_KEYS + (FACE_BLINK_KEY,):
            blocks[key_name].keyframe_insert("value", frame=frame, group=head.name)
        action, start, end = _face_finish_action(
            head, action_name, interpolation, "Pose"
        )
        action_range = [round(start, 1), round(end, 1)]
        bpy.context.scene.frame_set(frame)
    bpy.context.view_layer.update()
    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()
    if frame is not None or any(
        abs(blocks[key].value - previous[key]) > 1e-6 for key in previous
    ):
        _mark_modified(changed, head.name)
    posed = {
        key: round(blocks[key].value, 3)
        for key in FACE_VISEME_KEYS + (FACE_BLINK_KEY,)
        if blocks[key].value > 0.0005
    }
    pose_text = ", ".join(f"{key}={value:g}" for key, value in posed.items()) or "neutra"
    summary = f"Rosto {name}: pose {pose_text}"
    summary += (
        f", chave no frame {frame} ({action.name}, {interpolation})."
        if action is not None
        else "."
    )
    return {
        "summary": summary,
        "data": {
            "object": name,
            "pose": posed,
            "frame": frame,
            "action": action.name if action is not None else None,
            "action_range": action_range,
            "interpolation": interpolation if frame is not None else None,
        },
        "changed": changed,
    }


def tool_lip_sync_face(args):
    _reject_unknown(
        args,
        {
            "object",
            "cues",
            "frame_start",
            "fps",
            "interpolation",
            "action_name",
            "blink",
            "blink_every_s",
        },
        "cues: [{start_s, end_s, viseme, weight?}] com viseme A–H ou X.",
    )
    name = args.get("object")
    if not isinstance(name, str):
        raise ToolError("INVALID_PARAM", "object precisa ser o nome do rosto.")
    head = _face_head(name)
    cues = args.get("cues")
    if not isinstance(cues, list) or not 1 <= len(cues) <= 2000:
        raise ToolError(
            "INVALID_PARAM",
            "cues precisa ser uma lista de 1 a 2000 bocas.",
            'Cada cue: {"start_s":0.0,"end_s":0.2,"viseme":"D","weight":1.0}.',
        )
    frame_start = _int(args.get("frame_start"), "frame_start", 1, 100000, 1)
    fps = _int(
        args.get("fps"),
        "fps",
        1,
        120,
        bpy.context.scene.render.fps,
    )
    interpolation = str(args.get("interpolation", "LINEAR")).upper()
    if interpolation not in ANIMATION_INTERPOLATION:
        raise ToolError(
            "INVALID_PARAM",
            f"interpolation precisa ser {sorted(ANIMATION_INTERPOLATION)}.",
        )
    action_name = _check_action_name(args.get("action_name"))
    _face_action_conflict(head, action_name)
    blink = args.get("blink")
    if blink is None:
        blink = True
    elif not isinstance(blink, bool):
        raise ToolError("INVALID_PARAM", "blink precisa ser true ou false.")
    blink_every_s = _num(args.get("blink_every_s"), "blink_every_s", 1.0, 10.0, 3.0)
    parsed = []
    best = None
    for index, cue in enumerate(cues):
        if not isinstance(cue, dict):
            raise ToolError("INVALID_PARAM", f"cues[{index}] precisa ser objeto.")
        _reject_unknown(
            cue,
            {"start_s", "end_s", "viseme", "weight"},
            "Cada cue aceita start_s, end_s, viseme e weight.",
        )
        start_s = _num(cue.get("start_s"), f"cues[{index}].start_s", 0.0, 3600.0)
        end_s = _num(cue.get("end_s"), f"cues[{index}].end_s", 0.0, 3600.0)
        if end_s <= start_s:
            raise ToolError(
                "INVALID_PARAM",
                f"cues[{index}] termina antes de começar.",
                "O fim de cada boca precisa ser maior que o início.",
            )
        letter = cue.get("viseme")
        if not isinstance(letter, str) or letter.strip().upper() not in FACE_VISEMES:
            raise ToolError(
                "INVALID_PARAM",
                f"cues[{index}].viseme inválido: {letter!r}.",
                f"Use uma letra {', '.join(FACE_VISEMES)} (X = boca fechada).",
            )
        letter = letter.strip().upper()
        weight = _num(cue.get("weight"), f"cues[{index}].weight", 0.0, 1.0, 1.0)
        start_frame = frame_start + int(round(start_s * fps))
        end_frame = frame_start + int(round(end_s * fps))
        if end_frame <= start_frame:
            raise ToolError(
                "INVALID_PARAM",
                f"cues[{index}] dura menos de um frame a {fps} fps.",
                "Junte cues vizinhas ou use um fps maior.",
            )
        parsed.append((start_frame, end_frame, f"viseme_{letter}", weight))
        jaw = FACE_VISEME_PARAMS[letter][0] * weight
        if best is None or jaw > best[0] + 1e-9 or (
            abs(jaw - best[0]) <= 1e-9 and end_frame - start_frame > best[2] - best[1]
        ):
            best = (jaw, start_frame, end_frame, letter)
    parsed.sort(key=lambda item: item[0])
    suggested_frame = None
    suggested_viseme = None
    if best is not None:
        hold_last = max(best[1], best[2] - 1)
        suggested_frame = int(best[1] + (hold_last - best[1]) // 2)
        suggested_viseme = best[3]
    previous_end = None
    for start_frame, end_frame, _key, _weight in parsed:
        if previous_end is not None and start_frame < previous_end:
            raise ToolError(
                "INVALID_PARAM",
                f"Bocas sobrepostas no frame {start_frame}.",
                "Os cues de lip sync devem ser sequenciais, sem sobreposição.",
            )
        previous_end = end_frame
    blocks = head.data.shape_keys.key_blocks
    keys = head.data.shape_keys
    animation = keys.animation_data_create()
    existing = animation.action
    if action_name is not None:
        action = existing if existing is not None and existing.name == action_name else None
        if action is None:
            action = bpy.data.actions.new(action_name)
    else:
        fallback = f"{name}_Talk"
        if not NAME_RE.match(fallback):
            fallback = "SN_Face_Talk"
        action = bpy.data.actions.new(_face_unique_action(fallback))
    animation.action = action
    current = bpy.context.scene.frame_current
    before = scene.snapshot_state()
    def insert_visemes(frame, key_name, value):
        for viseme_key in FACE_VISEME_KEYS:
            block = blocks[viseme_key]
            block.value = value if viseme_key == key_name else 0.0
            block.keyframe_insert("value", frame=frame, group=head.name)

    previous_end = None
    for start_frame, end_frame, active, weight in parsed:
        if start_frame > frame_start and (
            previous_end is None or start_frame - 1 > previous_end
        ):
            # Zero antes da próxima boca: sem isso a curva do viseme seguinte
            # interpola desde a última vez que apareceu e mistura bocas nos cues alheios.
            insert_visemes(frame_start if previous_end is None else start_frame - 1, None, 0.0)
        insert_visemes(start_frame, active, weight)
        if end_frame - 1 > start_frame:
            insert_visemes(end_frame - 1, active, weight)
        insert_visemes(end_frame, None, 0.0)
        previous_end = end_frame
    blink_block = blocks.get(FACE_BLINK_KEY)
    blink_frames = []
    close_frames = max(1, int(round(0.06 * fps)))
    open_frames = max(1, int(round(0.07 * fps)))
    if blink and blink_block is not None:
        step = max(close_frames + open_frames + 1, int(round(blink_every_s * fps)))
        frame = parsed[0][0] + step
        while frame + close_frames + open_frames <= parsed[-1][1]:
            if suggested_frame is not None and (
                abs(frame + close_frames - suggested_frame) <= 1
            ):
                # A piscada cai fora do frame herói do render: o olho fechado no
                # frame sugerido faria o retrato parecer morto.
                frame += close_frames + open_frames
                continue
            blink_frames.append(frame)
            frame += step
        for frame in blink_frames:
            blink_block.value = 0.0
            blink_block.keyframe_insert("value", frame=frame, group=head.name)
            blink_block.value = 1.0
            blink_block.keyframe_insert(
                "value", frame=frame + close_frames, group=head.name
            )
            blink_block.value = 0.0
            blink_block.keyframe_insert(
                "value", frame=frame + close_frames + open_frames, group=head.name
            )
        blink_block.value = 0.0
    action, start, end = _face_finish_action(head, action_name, interpolation)
    bpy.context.scene.frame_set(current)
    bpy.context.view_layer.update()
    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()
    if parsed:
        _mark_modified(changed, head.name)
    summary = (
        f"Rosto {name}: {len(parsed)} bocas sincronizadas em {fps} fps, frames "
        f"{int(round(start))}–{int(round(end))} ({action.name}, {interpolation})"
        + (
            f" e {len(blink_frames)} piscada{'s' if len(blink_frames) != 1 else ''}."
            if blink_frames
            else "."
        )
    )
    if suggested_frame is not None:
        if best[0] > 0.5:
            summary += f" Renderize o frame {suggested_frame} para pegar a boca aberta."
        else:
            summary += f" Frame sugerido da fala: {suggested_frame}."
    return {
        "summary": summary,
        "data": {
            "object": name,
            "cues": len(parsed),
            "fps": fps,
            "action": action.name,
            "action_range": [round(start, 1), round(end, 1)],
            "frames": [parsed[0][0], parsed[-1][1]],
            "interpolation": interpolation,
            "suggested_frame": suggested_frame,
            "suggested_viseme": suggested_viseme,
            "blink_frames": blink_frames,
        },
        "changed": changed,
    }


def _camera_framing(head, cam):
    from bpy_extras.object_utils import world_to_camera_view

    bpy.context.view_layer.update()
    corners = [head.matrix_world @ Vector(corner) for corner in head.bound_box]
    mins = Vector(
        (
            min(point.x for point in corners),
            min(point.y for point in corners),
            min(point.z for point in corners),
        )
    )
    maxs = Vector(
        (
            max(point.x for point in corners),
            max(point.y for point in corners),
            max(point.z for point in corners),
        )
    )
    height = max(1e-3, maxs.z - mins.z)
    center = (mins + maxs) / 2.0
    mouth = Vector((center.x, center.y, mins.z + height * 0.56))
    scene_view = bpy.context.scene
    uv = world_to_camera_view(scene_view, cam, mouth)
    top = world_to_camera_view(
        scene_view, cam, Vector((center.x, center.y, maxs.z))
    )
    bottom = world_to_camera_view(
        scene_view, cam, Vector((center.x, center.y, mins.z))
    )
    distance = (cam.matrix_world.translation - mouth).length
    front = head.matrix_world.to_quaternion() @ Vector((0.0, -1.0, 0.0))
    to_camera = cam.matrix_world.translation - mouth
    facing = 0.0
    if front.length > 1e-6 and to_camera.length > 1e-6:
        facing = round(float(front.normalized().dot(to_camera.normalized())), 3)
    return {
        "camera": cam.name,
        "distance_m": round(float(distance), 3),
        "mouth_uv": [round(float(uv.x), 3), round(float(uv.y), 3)],
        "mouth_in_frame": bool(
            0.0 <= uv.x <= 1.0
            and 0.0 <= uv.y <= 1.0
            and float(cam.data.clip_start) <= float(uv.z) <= float(cam.data.clip_end)
        ),
        "face_height_fraction": round(abs(float(top.y - bottom.y)), 3),
        "facing": facing,
        "frontal": bool(facing > 0.4),
    }


def tool_inspect_face(args):
    _reject_unknown(args, {"object"}, "inspect_face aceita apenas object.")
    name = args.get("object")
    if not isinstance(name, str):
        raise ToolError("INVALID_PARAM", "object precisa ser o nome do rosto.")
    head = _face_head(name)
    blocks = head.data.shape_keys.key_blocks
    keys = []
    for key in blocks:
        keys.append({"name": key.name, "value": round(float(key.value), 3)})
    action = (
        head.data.shape_keys.animation_data.action
        if head.data.shape_keys.animation_data is not None
        else None
    )
    data = {
        "object": name,
        "shape_keys": keys,
        "visemes": [
            key for key in FACE_VISEME_KEYS if blocks.get(key) is not None
        ],
        "blink": blocks.get(FACE_BLINK_KEY) is not None,
        "vertices": len(head.data.vertices),
        "tris": scene.triangles(head),
        "parts": sorted(
            obj.name for obj in scene.meshloom_objects() if obj.parent is head
        ),
        "action": None,
        "action_range": None,
    }
    if action is not None:
        start, end = action.frame_range
        data["action"] = action.name
        data["action_range"] = [round(start, 1), round(end, 1)]
    posed = {
        key: round(float(blocks[key].value), 3)
        for key in FACE_VISEME_KEYS + (FACE_BLINK_KEY,)
        if float(blocks[key].value) > 0.0005
    }
    pose_text = ", ".join(f"{key}={value:g}" for key, value in posed.items()) or "neutra"
    active_camera = bpy.context.scene.camera
    framing = (
        _camera_framing(head, active_camera)
        if active_camera is not None and active_camera.type == "CAMERA"
        else None
    )
    if framing is not None:
        data["framing"] = framing
    summary = (
        f"Rosto {name}: {len(head.data.vertices)} vértices, pose {pose_text}"
        + (f", ação {action.name}." if action is not None else ".")
    )
    portrait_hint = (
        'recrie com add_camera {"name":"SN_Retrato","portrait_of":"'
        + name
        + '","lens_mm":100} sem location_m, look_at nem rotation_deg'
    )
    if framing is None:
        summary += f" Sem câmera ativa: {portrait_hint}."
    elif not framing["mouth_in_frame"] or not framing["frontal"]:
        problem = (
            "a boca está fora do quadro"
            if not framing["mouth_in_frame"]
            else f"a câmera vê o rosto de topo/costas (facing {framing['facing']})"
        )
        summary += (
            f" A câmera {framing['camera']} não mostra o rosto de frente: {problem} "
            f"(uv {framing['mouth_uv'][0]}/{framing['mouth_uv'][1]}, "
            f"{framing['distance_m']} m): {portrait_hint}."
        )
    elif framing["face_height_fraction"] < 0.25:
        summary += (
            f" Câmera {framing['camera']} mostra a boca, mas o rosto ocupa "
            f"{round(framing['face_height_fraction'] * 100)}% da altura do quadro: "
            f"{portrait_hint}."
        )
    else:
        summary += (
            f" Câmera {framing['camera']} enquadrando a boca, rosto com "
            f"{round(framing['face_height_fraction'] * 100)}% da altura."
        )
    return {
        "summary": summary,
        "data": data,
        "changed": {"added": [], "modified": [], "removed": []},
    }


HUMANOID_BONES = [
    "root",
    "hips",
    "spine",
    "chest",
    "neck",
    "head",
    "shoulder.L",
    "upper_arm.L",
    "forearm.L",
    "hand.L",
    "shoulder.R",
    "upper_arm.R",
    "forearm.R",
    "hand.R",
    "thigh.L",
    "shin.L",
    "foot.L",
    "thigh.R",
    "shin.R",
    "foot.R",
]


def _humanoid_bone_specs(bounds):
    x0, y0, z0 = bounds["min"]
    x1, y1, z1 = bounds["max"]
    span = z1 - z0
    if span < 0.2:
        raise ToolError(
            "INVALID_PARAM",
            f"A malha tem só {span:.2f} m de altura; insuficiente para um esqueleto humanóide.",
            "Modele o personagem com altura de 0,2 a 10 m ou informe height_m.",
        )
    cx = (x0 + x1) / 2
    cy = (y0 + y1) / 2
    width = max(0.08, x1 - x0)
    depth = max(0.08, y1 - y0)
    arm_x = min(width * 0.42, span * 0.24)
    arm_x = max(0.06 * span, arm_x)
    leg_x = max(0.035 * span, min(width * 0.18, span * 0.08))
    z = lambda frac: z0 + span * frac

    def spec(name, head, tail, parent=None, connect=False):
        return {
            "name": name,
            "head": list(head),
            "tail": list(tail),
            "parent": parent,
            "connect": bool(connect),
        }

    specs = [
        spec("root", (cx, cy, z0), (cx, cy, z(0.06))),
        spec("hips", (cx, cy, z(0.50)), (cx, cy, z(0.62)), "root"),
        spec("spine", (cx, cy, z(0.62)), (cx, cy, z(0.76)), "hips", True),
        spec("chest", (cx, cy, z(0.76)), (cx, cy, z(0.82)), "spine", True),
        spec("neck", (cx, cy, z(0.82)), (cx, cy, z(0.86)), "chest", True),
        spec("head", (cx, cy, z(0.86)), (cx, cy, z(0.98)), "neck", True),
    ]
    for side, sign in (("L", 1.0), ("R", -1.0)):
        ax = cx + sign * arm_x
        specs.extend(
            [
                spec(f"shoulder.{side}", (cx, cy, z(0.78)), (ax, cy, z(0.78)), "chest"),
                spec(f"upper_arm.{side}", (ax, cy, z(0.78)), (ax, cy, z(0.66)), f"shoulder.{side}", True),
                spec(f"forearm.{side}", (ax, cy, z(0.66)), (ax, cy, z(0.54)), f"upper_arm.{side}", True),
                spec(f"hand.{side}", (ax, cy, z(0.54)), (ax, cy, z(0.47)), f"forearm.{side}", True),
            ]
        )
    toe_y = y0 + depth * 0.12
    for side, sign in (("L", 1.0), ("R", -1.0)):
        lx = cx + sign * leg_x
        specs.extend(
            [
                spec(f"thigh.{side}", (lx, cy, z(0.50)), (lx, cy, z(0.29)), "hips"),
                spec(f"shin.{side}", (lx, cy, z(0.29)), (lx, cy, z(0.06)), f"thigh.{side}", True),
                spec(f"foot.{side}", (lx, cy, z(0.06)), (lx, toe_y, z(0.02)), f"shin.{side}", True),
            ]
        )
    return specs


def _custom_bone_specs(raw):
    if not isinstance(raw, list) or not 1 <= len(raw) <= 64:
        raise ToolError(
            "INVALID_PARAM",
            "bones precisa ser uma lista de 1 a 64 ossos.",
            'Cada osso: {"name":"spine","head_m":[0,0,0.9],"tail_m":[0,0,1.2],"parent":null}.',
        )
    specs = []
    seen = set()
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ToolError("INVALID_PARAM", f"bones[{index}] precisa ser um objeto.")
        name = item.get("name")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 64:
            raise ToolError("INVALID_PARAM", f"bones[{index}].name inválido.")
        name = name.strip()
        if name in seen:
            raise ToolError("INVALID_PARAM", f"Osso duplicado: {name}.")
        seen.add(name)
        head = _vec(item.get("head_m"), f"bones[{index}].head_m")
        tail = _vec(item.get("tail_m"), f"bones[{index}].tail_m")
        if max(abs(head[i] - tail[i]) for i in range(3)) < 1e-4:
            raise ToolError(
                "INVALID_PARAM",
                f"bones[{index}] tem head_m igual a tail_m.",
                "Cada osso precisa de comprimento maior que zero.",
            )
        parent = item.get("parent")
        if parent is not None:
            if not isinstance(parent, str) or not parent.strip():
                raise ToolError("INVALID_PARAM", f"bones[{index}].parent inválido.")
            parent = parent.strip()
            if parent not in seen:
                raise ToolError(
                    "INVALID_PARAM",
                    f"bones[{index}].parent {parent} não existe antes deste osso.",
                    "Liste o pai antes do filho.",
                )
        specs.append(
            {
                "name": name,
                "head": head,
                "tail": tail,
                "parent": parent,
                "connect": bool(item.get("connect", False)),
            }
        )
    return specs


BODY_MIN_HEIGHT = 0.30
BODY_MAX_HEIGHT = 2.60
BODY_DEFAULT_HEIGHT = 1.75
BODY_DEFAULT_SKIN = "#E0B8A8"
BODY_SKIN_MATERIAL = "SN_Mat_Pele"
# subdivision 1 deixava o corpo com face de 45 mm e diedro mediano de 27,5° ao lado de um
# rosto de 2,3 mm e 2,9° medidos em .probe/mesh-quality/join.txt: o corpo parecia boneco de
# baixa polígonos colado numa cabeça fotográfica. 2 traz o lado para 21 mm e o diedro para 14,5°.
BODY_DEFAULT_SUBDIVISION = 2
BODY_MAX_SUBDIVISION = 3
# Frações anatômicas do corpo. O busto de add_face mede 0,370 m na escala 1, nasce apoiado
# pela base em location_m e tem o ponto mais largo — a gola dos ombros, 0,272 m de lado a
# lado — em 20% da própria altura; o pescoço, o mais estreito (0,114 m), em 40%. 0,7725 é
# a fração da altura do corpo que pousa essa gola na linha dos ombros, e a escala fecha o
# crânio em height_m.
BODY_NECK_FRACTION = 0.860
BODY_FACE_FRACTION = 0.7725
BODY_FACE_HEIGHT = 0.37
BODY_FACE_FLARE_FRACTION = 0.20
BODY_FACE_SCALE = (1.0 - BODY_FACE_FRACTION) / BODY_FACE_HEIGHT
# Altura relativa do corpo onde a gola do busto (seu ponto mais largo) vai pousar: a base em
# 0,7725 mais 0,20·0,37 da própria altura do busto, na escala que add_face usa.
BODY_FACE_COLLAR_FRACTION = (
    BODY_FACE_FRACTION + BODY_FACE_FLARE_FRACTION * BODY_FACE_HEIGHT * BODY_FACE_SCALE
)
# Eixo da garganta do busto, no frame local do próprio busto, medido em
# .probe/mesh-quality/face_rim.py: na altura da gola o sólido do busto está centrado 48 mm
# ATRÁS da origem dele, porque o corte desce nas costas e sobe na garganta. O encaixe desconta
# isso; sem descontar, o corpo recua o busto pelo centro do pescoço e a gola inteira atravessa
# as costas — foi o funil do render de 2026-11-05.
BODY_FACE_CUT_Y = 0.048
# Tolerância com que um location_m/scale explícito ainda conta como "o encaixe deste corpo".
FACE_FIT_TOLERANCE_M = 0.02
FACE_FIT_TOLERANCE_SCALE = 0.03


def _face_fit_error(detail, target_name):
    return ToolError(
        "NECK_NOT_FOUND",
        f"Não medi um pescoço aberto em {target_name}: {detail}.",
        "O target do add_face é um corpo sem cabeça (add_body com head:false), que deixa o "
        "toco de pescoço onde o busto encaixa. Uma caixa, um cilindro ou um busto inteiro "
        "não têm o que encaixar.",
    )


def _measure_neck(obj):
    """Mede na malha LOCAL do alvo o toco de pescoço que add_body head:false deixa: a
    abertura (topo da silhueta), a linha dos ombros onde a gola do busto pousa, o centro do
    pescoço e o pé da malha. Local, como em _measure_skull, então escala e rotação do objeto
    já entram na conta. Num corpo sem cabeça a silhueta começa fina no topo e alarga no
    ombro — é o percurso inverso do crânio que o cabelo casa."""
    coords = [vertex.co for vertex in obj.data.vertices]
    if len(coords) < 64:
        raise _face_fit_error(f"a malha tem {len(coords)} vértices", obj.name)
    zs = [coord.z for coord in coords]
    z_floor, z_open = min(zs), max(zs)
    span = z_open - z_floor
    if span < 0.05:
        raise _face_fit_error(f"a malha mede {_fmt(span)} m de altura", obj.name)

    bands = 64
    edges = [z_floor + span * (index + 1) / bands for index in range(bands)]
    counts = [0] * bands
    lo_x = [math.inf] * bands
    hi_x = [-math.inf] * bands
    lo_y = [math.inf] * bands
    hi_y = [-math.inf] * bands
    for coord in coords:
        index = min(bands - 1, max(0, int((coord.z - z_floor) / span * bands)))
        counts[index] += 1
        lo_x[index] = min(lo_x[index], coord.x)
        hi_x[index] = max(hi_x[index], coord.x)
        lo_y[index] = min(lo_y[index], coord.y)
        hi_y[index] = max(hi_y[index], coord.y)
    half_x = [(hi_x[i] - lo_x[i]) / 2.0 for i in range(bands)]
    half_y = [(hi_y[i] - lo_y[i]) / 2.0 for i in range(bands)]
    width = [half_x[i] + half_y[i] for i in range(bands)]
    live = [i for i in range(bands) if counts[i] >= 4]
    if not live:
        raise _face_fit_error("a malha não tem bandas com geometria", obj.name)
    top = live[-1]
    neck_width = width[top]
    if neck_width <= 0.0:
        raise _face_fit_error("a abertura no topo não tem largura", obj.name)

    def jump(value):
        return max(0.004, 0.035 * value)

    shoulder, widest = None, neck_width
    for index in reversed(range(top)):
        if counts[index] < 4:
            continue
        value = width[index]
        if value > widest:
            widest, shoulder = value, index
        elif shoulder is not None and value < widest - jump(widest):
            break
    if shoulder is None:
        raise _face_fit_error(
            f"da abertura de {_fmt(neck_width)} m para baixo a silhueta não alarga em ombro",
            obj.name,
        )
    if widest < 1.25 * neck_width:
        raise _face_fit_error(
            f"a abertura mede {_fmt(neck_width)} m e o ombro {_fmt(widest)} m: "
            "não há pescoço mais estreito que o ombro",
            obj.name,
        )
    neck_len = z_open - (edges[shoulder - 1] + edges[shoulder]) / 2.0
    if neck_len > 0.30 * span:
        raise _face_fit_error(
            f"o ombro está a {_fmt(neck_len)} m abaixo da abertura de um corpo de "
            f"{_fmt(span)} m: isso é uma bola, não um pescoço",
            obj.name,
        )
    if z_open - z_floor < 0.25:
        raise _face_fit_error(
            f"o corpo mede {_fmt(z_open - z_floor)} m do pé ao pescoço, abaixo dos 0,25 m "
            "de um bípede",
            obj.name,
        )
    neck_bands = [i for i in range(top, bands) if counts[i] > 0]
    total = sum(counts[i] for i in neck_bands)
    cx = sum((lo_x[i] + hi_x[i]) / 2.0 * counts[i] for i in neck_bands) / total
    cy = sum((lo_y[i] + hi_y[i]) / 2.0 * counts[i] for i in neck_bands) / total
    return {
        "z_floor": z_floor,
        "z_open": z_open,
        "z_shoulder": (edges[shoulder - 1] + edges[shoulder]) / 2.0,
        "neck_width": neck_width,
        "shoulder_width": widest,
        "center": [cx, cy],
        "axis": [
            [
                z_floor + span * (index + 0.5) / bands,
                (lo_x[index] + hi_x[index]) / 2.0,
                (lo_y[index] + hi_y[index]) / 2.0,
            ]
            for index in live
        ],
    }


def _neck_axis_at(neck, z):
    """Centro da secção do corpo na altura pedida, interpolado entre as bandas medidas por
    _measure_neck. É o eixo do tronco onde a gola do busto pousa — não o centro do toco de
    pescoço, que fica 40 mm mais atrás e empurraria o busto para fora das costas."""
    axis = neck["axis"]
    if not axis:
        return [0.0, 0.0]
    if z <= axis[0][0]:
        return [axis[0][1], axis[0][2]]
    if z >= axis[-1][0]:
        return [axis[-1][1], axis[-1][2]]
    for index in range(1, len(axis)):
        if axis[index][0] >= z:
            z0, x0, y0 = axis[index - 1]
            z1, x1, y1 = axis[index]
            weight = (z - z0) / (z1 - z0) if z1 > z0 else 0.0
            return [x0 + (x1 - x0) * weight, y0 + (y1 - y0) * weight]
    return [axis[-1][1], axis[-1][2]]


def _hair_recipe(obj):
    """A receita do add_hair que montou este objeto, guardada nos custom properties do
    próprio cabelo. Sem ela não há como refazer um cabelo perdido: length_m, coverage,
    volume, curl, strands, part e color não se leem de volta de uma casca já solidificada.
    Medido ao vivo em 2026-11-05: o redo do HEAD_EXISTS trocou o corpo, SN_Cabelo ficou
    solto sem cabeça e o turno chegou ao limite de iterações sem conseguir montá-lo de novo."""
    if obj.type != "MESH":
        return None
    raw = obj.get("meshloom_hair")
    if raw is None:
        return None
    try:
        return {
            "target": str(raw["target"]),
            "length_m": float(raw["length_m"]),
            "coverage": float(raw["coverage"]),
            "volume": float(raw["volume"]),
            "curl": float(raw["curl"]),
            "strands": int(raw["strands"]),
            "part": str(raw["part"]),
            "color": str(raw["color"]),
        }
    except (KeyError, TypeError, ValueError):
        return None


def _hair_args(recipe, target=None):
    args = {key: value for key, value in recipe.items() if key != "target"}
    return {"target": target if target is not None else recipe["target"], **args}


def _hairs_of(obj):
    """Cabelos deste corpo. A receita guarda o alvo porque a filiação sozinha não conta a
    história: com rig, o add_hair filia a mecha à armatura, não ao corpo."""
    coll = bpy.data.collections.get(scene.COLLECTION_NAME)
    if coll is None:
        return []
    found = []
    for item in coll.all_objects:
        recipe = _hair_recipe(item)
        if recipe is None:
            continue
        parent_name = item.parent.name if item.parent else None
        if recipe["target"] == obj.name or parent_name == obj.name:
            found.append((item.name, recipe))
    return found


def _head_exists_error(obj, skull):
    """Corpo que já tem calota não recebe um segundo rosto — é a cabeça na virilha, o pior
    resultado possível, e por isso a recusa vem antes de criar qualquer objeto. Medido ao
    vivo em 2026-11-05 o agente levou duas recusas seguidas antes de refazer o corpo, então
    a recusa devolve o add_body pronto: a altura, a posição e a rotação medidas no corpo que
    já está na cena, só com head:false, e o add_face apontando para o nome novo. Quando o
    corpo recusado tem cabelo, a corrente continua até o add_hair: trocar o corpo sem dizer
    o que fazer da mecha é o que deixou SN_Cabelo órfão naquele turno."""
    height = float(obj.dimensions.z)
    hairs = _hairs_of(obj)
    base = (
        {
            "name": _unique_name(f"{obj.name}_2"),
            "head": False,
            "height_m": round(height, 3),
        }
        if BODY_MIN_HEIGHT <= height <= BODY_MAX_HEIGHT
        else None
    )
    if base is None:
        hint = (
            "Um personagem tem uma cabeça só. Para rosto realista refaça o corpo com "
            "add_body head:false (pescoço aberto) e encaixe o busto nele; para personagem "
            "estilizado anime o crânio liso que já está aí, sem add_face."
        )
    else:
        world = obj.matrix_world.translation
        body_args = {
            **base,
            "location_m": [round(float(value), 3) for value in world],
            "rotation_deg": [
                round(math.degrees(value), 1) for value in obj.rotation_euler
            ],
        }
        face_name = _unique_name("SN_Face")
        hint = (
            "Um personagem tem uma cabeça só, então o corpo é que foi criado errado: refaça "
            f"com add_body {json.dumps(body_args, ensure_ascii=False)} e depois encaixe o "
            f'busto no corpo novo com add_face {{"target":"{base["name"]}","name":"{face_name}"}}. '
            "A altura, a posição e a rotação saem do corpo medido; não mova nada à mão."
        )
        if hairs:
            nomes = " e ".join(name for name, _ in hairs)
            redo_cabelo = "; ".join(
                f'delete_object {{"object":"{name}"}} e add_hair '
                f"{json.dumps(_hair_args(recipe, face_name), ensure_ascii=False)}"
                for name, recipe in hairs
            )
            hint += (
                f" O cabelo montado sobre este crânio ({nomes}) fica solto, sem cabeça, "
                f"quando o corpo sai: refaça-o na cabeça nova com {redo_cabelo}."
            )
        hint += (
            " Se o crânio liso era o que você queria (personagem estilizado), "
            "não chame add_face."
        )
    return ToolError(
        "HEAD_EXISTS",
        f"{obj.name} já tem crânio até {_fmt(skull['z_top'])} m: add_face por cima "
        "cria uma segunda cabeça no mesmo pescoço.",
        hint,
    )


def _fit_face_to_body(obj):
    """Traduz o pescoço medido no corpo em base e escala do busto. height = abertura / 0,860
    é a altura que add_body prometeu ao normalizar a malha; base = 0,7725·height pousa a gola
    na linha dos ombros e scale = 0,6149·height fecha o crânio exatamente em height. São as
    mesmas frações que add_body devolve em landmarks_m — a diferença é que aqui elas saem da
    malha do corpo, e não do que quem chamou add_face chutou. Também recusa o caso que virou
    retrato na virilha: corpo que já tem crânio não recebe um segundo."""
    try:
        skull = _measure_skull(obj)
    except ToolError:
        skull = None
    if skull is not None:
        raise _head_exists_error(obj, skull)
    neck = _measure_neck(obj)
    world_scale = obj.matrix_world.to_scale()
    scale_z = float(world_scale[2]) if abs(world_scale[2]) > 1e-6 else 1.0
    height = (neck["z_open"] - neck["z_floor"]) / BODY_NECK_FRACTION
    base_z = neck["z_floor"] + BODY_FACE_FRACTION * height
    collar = _neck_axis_at(neck, neck["z_floor"] + BODY_FACE_COLLAR_FRACTION * height)
    face_scale = height * scale_z * BODY_FACE_SCALE
    center = Vector((collar[0], collar[1] - BODY_FACE_CUT_Y * face_scale, base_z))
    return {
        "target": obj.name,
        "location_m": [round(value, 4) for value in (obj.matrix_world @ center)],
        "scale": round(face_scale, 3),
        "height_m": round(height * scale_z, 4),
        "crown_m": round(
            (obj.matrix_world @ Vector((center.x, center.y, neck["z_floor"] + height)))[2], 4
        ),
        "neck_open_m": round(
            (obj.matrix_world @ Vector((center.x, center.y, neck["z_open"])))[2], 4
        ),
        "shoulder_m": round(
            (obj.matrix_world @ Vector((center.x, center.y, neck["z_shoulder"])))[2], 4
        ),
        "rotation_deg": [round(math.degrees(value), 2) for value in obj.rotation_euler],
    }


def _face_fits(fit, location, scale):
    """Um location_m/scale explícito conta como o encaixe deste corpo se bater com o que a
    malha mede — é assim que add_face escolhe entre vários corpos sem cabeça na cena."""
    if abs(location[2] - fit["location_m"][2]) > FACE_FIT_TOLERANCE_M:
        return False
    if abs(location[0] - fit["location_m"][0]) > FACE_FIT_TOLERANCE_M:
        return False
    if abs(location[1] - fit["location_m"][1]) > FACE_FIT_TOLERANCE_M:
        return False
    return abs(scale - fit["scale"]) <= FACE_FIT_TOLERANCE_SCALE * max(fit["scale"], 0.2)


def _headless_bodies():
    found = []
    for obj in scene.meshloom_objects():
        if obj.type != "MESH":
            continue
        try:
            fit = _fit_face_to_body(obj)
        except ToolError:
            continue
        found.append(fit)
    return found


def _body_joint_specs(with_head):
    """Juntas em fração da altura total (chão ao topo da cabeça), na mesma escala de
    _humanoid_bone_specs, para a armadura cair dentro da malha. Frente é -Y, como em add_face.
    Os raios são semi-eixos em fração da altura: 0,09 H de quadril é 0,16 m em 1,75 m."""
    joints = [
        {"key": "hips", "pos": (0.0, 0.0, 0.500), "radius": (0.092, 0.062), "parent": None},
        {"key": "spine", "pos": (0.0, 0.0, 0.620), "radius": (0.072, 0.058), "parent": "hips"},
        {"key": "chest", "pos": (0.0, 0.0, 0.760), "radius": (0.082, 0.068), "parent": "spine"},
        {"key": "neck", "pos": (0.0, 0.011, 0.845), "radius": (0.030, 0.030), "parent": "chest"},
        {"key": "neck_top", "pos": (0.0, 0.006, 0.860), "radius": (0.030, 0.026), "parent": "neck"},
    ]
    if with_head:
        joints.extend(
            [
                {"key": "skull", "pos": (0.0, 0.012, 0.925), "radius": (0.048, 0.058), "parent": "neck_top"},
                {"key": "crown", "pos": (0.0, 0.014, 0.972), "radius": (0.030, 0.036), "parent": "skull"},
            ]
        )
    for side, sign in (("L", 1.0), ("R", -1.0)):
        joints.extend(
            [
                {"key": f"shoulder.{side}", "pos": (sign * 0.092, 0.0, 0.786), "radius": (0.038, 0.040), "parent": "chest"},
                {"key": f"elbow.{side}", "pos": (sign * 0.104, -0.012, 0.660), "radius": (0.026, 0.026), "parent": f"shoulder.{side}"},
                {"key": f"wrist.{side}", "pos": (sign * 0.112, -0.030, 0.545), "radius": (0.019, 0.017), "parent": f"elbow.{side}"},
                {"key": f"hand.{side}", "pos": (sign * 0.114, -0.050, 0.475), "radius": (0.016, 0.032), "parent": f"wrist.{side}"},
                {"key": f"hip.{side}", "pos": (sign * 0.052, 0.0, 0.500), "radius": (0.048, 0.048), "parent": "hips"},
                {"key": f"knee.{side}", "pos": (sign * 0.050, 0.006, 0.290), "radius": (0.036, 0.036), "parent": f"hip.{side}"},
                {"key": f"ankle.{side}", "pos": (sign * 0.049, 0.004, 0.045), "radius": (0.021, 0.024), "parent": f"knee.{side}"},
                # Tornozelo bifurca: sem a sola horizontal o pé sai em ponta de bailarina.
                {"key": f"heel.{side}", "pos": (sign * 0.049, 0.026, 0.020), "radius": (0.020, 0.016), "parent": f"ankle.{side}"},
                {"key": f"toe.{side}", "pos": (sign * 0.050, -0.085, 0.022), "radius": (0.021, 0.013), "parent": f"ankle.{side}"},
            ]
        )
    return joints


# Estações de perfil ao longo de cada osso: (t, (semi-eixo X, semi-eixo Y), (deslocamento X,
# Y)) em fração da altura. Sem elas duas juntas ligam por uma caixa lisa e a silhueta sai em
# degrau. Para um osso quase deitado (chest→shoulder) o SKIN aplica o raio no plano
# perpendicular ao osso: o primeiro número é PROFUNDIDADE e o segundo é ALTURA.
# As estações de chest→neck são o trapézio e valem pelo busto CC0 que precisam esconder: o
# busto é um sólido fechado (a única borda aberta dele é a boca) cuja gola — o ponto mais
# largo, 0,272 m de lado a lado — pousa em 1,442 m, a linha que test_body cobra. Medido faixa
# a faixa em .probe/mesh-quality/fit_profile.txt, o corte do busto chega a 146 mm de lado e
# 166 mm de costas em 1,40–1,43 m, onde o corpo parava em 104/122: a gola ficava de fora e
# saía no render como um funil em volta do pescoço. Acima da gola o corpo estreita para ficar
# DENTRO do pescoço do busto, que é a superfície visível do pescoço até o queixo. O eixo recua
# 10–12 mm porque a gola do busto é assimétrica: o corte desce nas costas e sobe na garganta.
# Abaixo da gola, porém, a estação NÃO é a elipse do busto + margem — é o busto MENOS a laje.
# Medido em .probe/mesh-quality/seam_t7b.log: com ry 0,062/0,066 no t0,12/t0,32 a casca da frente
# ficava a 95,7/81,9 mm do eixo com o corte do busto a 59,6 — o corpo por CIMA do peito esculpido
# (+22,3 mm em 1,362, +35,4 em 1,407) e no render o busto sumia. O osso do peito é uma junção de
# 4 conexões (spine entra; neck e os dois ombros saem) e o SKIN não lhe dá anel próprio: o
# tamanho da junção vem dos anéis dos filhos. A prova é o raio da junta do peito — 0,068 → 0,0575
# → 0,0300 não muda UMA coordenada do corpo assado (t6_fingerprint.log: hash 1b5f33c3b27a nos
# três, 4328 vértices nas três) enquanto qualquer mexida em pos muda hash e contagem. Então as
# alavancas são os filhos: ry 0,0300/0,0230 no t0,12/t0,32 (52,5/40,2 mm) E profundidade do ombro
# 0,056/0,044 → 0,026/0,020. Medido nesta revisão (seam_t7finalb.log + poke_t7finalb_map.log,
# CONTRÔLE "t7 adotado == BODY_PROFILE_STATIONS da produção: ok", corpo 4464 faces · 1007 vértices
# · Y 0,246): o passo na borda do corte em x=0 cai de +21,8 mm (a0) e +14,0 (t4, o antes das duas
# alavancas) para −2,2 mm em 1,355, com o corte do busto medido a 63,5; a folga da costura por
# coluna de +53/+49/+44/+33/—/+5 mm para —/—/+5/+8/—/+5; e o corpo deixa de cobrir o busto na gola
# (frente, 274 amostras: 63% · pior tampo 35,2 mm → 4% · 13,9 mm). Só o pescoço sem o ombro não
# fecha (t7n = o ombro de volta à junta funda): sobra +8,4/+8,0/+8,5/+9,3 mm de corpo por fora do
# busto em x=+75 de 1,365 a 1,380, a folga volta para +27/+24/+18 mm e as duas métricas do veredito
# pioram — costas 20/51 · pior 90,1 mm e topo 10/111 · pior 14,1 mm contra 10/55 · 76,6 e 0/188 ·
# 0,0 do adotado. As duas alavancas são precisas, não redundantes. O rx fica onde estava —
# estreitá-lo LEVANTOU a frente (+4,8 mm, ablação em seam_profile.log).
# O ry do t0,74 (0,0314 = 55 mm) é o número que o gate do crânio quase deitou abaixo, e a correção
# ficou na REGRA do gate, não aqui. _measure_skull desce a silhueta (half_x + half_y) da calota
# para achar o vale do pescoço e exigia afinar 3,5% POR BANDA para continuar descendo: nesta
# altura são 3,78 mm, e o pescoço fino afina 1,3 mm (104,5 mm contra 103,2 mm do pescoço grosso na
# MESMA faixa — .probe/mesh-quality/skull_profile.log, com o crânio idêntico de 1,559 para cima nas
# três cadeias). O passeio parava em 1,586, a "primeira faixa acima do vale" virava a bochecha
# (0,125 m) e a razão caía de 1,39 para 1,1992, embaixo do limiar de 1,2×: "tubo, não calota",
# test_hair abortava e test_face perdia o HEAD_EXISTS. Cheguei a pagar o gate com geometria — o ry
# de volta a 0,050 no t0,74 — e a conta mediu o preço (poke_t7finalb_map.log, gola na frente, 274
# amostras): busto escondido pelo corpo 29% das amostras · pior tampo 15,6 mm, contra os 4% ·
# 13,9 mm desta cadeia (o a0 está em 63% · 35,2 mm). Com a descida monotônica a malha fica aqui e
# o crânio mede o mesmo das duas formas (skull_walk.log: vale 1,559 · base 108,2 · larga 150,4 ·
# razão 1,39 · rz 0,096) — e o que a guarda precisa recusar continua recusando pelos mesmos
# números nas duas regras: corpo sem cabeça 316,9/328,5 mm (a0) e 282,5/301,3 (afinado) pelo gate
# de 0,85, busto CC0 encaixado aceita 1,48 nas duas, caixa de 8 vértices nem entra no passeio.
# A ablação do lado da malha está em .probe/mesh-quality/skull_gate.log: devolver o rx das duas
# linhas altas (0,080/0,060) continua recusando; o que passava era só o ry do t0,74.
# O platô tinha rx 0,106·H = 185 mm, mais largo que a junta do ombro (0,092·H = 161 mm): a laje
# saía por fora do deltoide e o topo do torso era uma tampa chata com borda viva, com vão escuro
# entre a borda e o braço (.probe/mesh-quality/shoulder_slope.log: casca de 1,42–1,46 mede 339 mm
# de lado a lado). Com rx 0,088·H = 154 mm a casca na mesma faixa cai para 269 mm e a gola continua
# coberta — o trapézio para dentro do ombro e o busto ainda some embaixo dele.
# A barra no esterno vinha do declive 0,68→0,97, não dos raios: dentro de um taper curto a
# casca REAL não segue o raio pedido. Medido em .probe/mesh-quality/collar_step.log, a frente
# recuava 14,80 mm por mm de altura (em 1,404) e as costas 13,04 (em 1,452) — o Catmull-Clark
# só suaviza a borda de um degrau, não o apaga. Espalhando as mesmas estações por t 0,62→0,98
# os dois caem para 3,91 e 1,81, o corte do busto por baixo melhora (cobre 6,2 → 7,8, folga do
# pescoço 7,8 → 11,9 mm) e a gola continua coberta (cruza 1,45/1,435/1,45). O lado fica em
# 15,07 de propósito: esse é o declive do trapézio sobre o ombro, que a cadeia abaixo desenha.
BODY_PROFILE_STATIONS = {
    ("hips", "spine"): ((0.60, (0.072, 0.058)),),
    ("spine", "chest"): ((0.35, (0.078, 0.063)), (0.70, (0.086, 0.062))),
    (
        "chest",
        "neck",
    ): (
        (0.12, (0.086, 0.0300), (0.0, 0.0032)),
        (0.32, (0.0857, 0.0230), (0.0, 0.0103)),
        (0.42, (0.0880, 0.0414), (0.0, 0.0120)),
        (0.50, (0.0940, 0.0368), (0.0, 0.0137)),
        (0.56, (0.0900, 0.0348), (0.0, 0.0140)),
        (0.62, (0.0900, 0.0385), (0.0, 0.0137)),
        (0.74, (0.0657, 0.0314), (0.0, 0.0120)),
        (0.84, (0.0560, 0.0360), (0.0, 0.0070)),
        (0.92, (0.048, 0.030), (0.0, 0.005)),
        (0.98, (0.040, 0.027), (0.0, 0.004)),
    ),
    # O ombro é um osso deitado, então o que desenha o declive é o SEGUNDO número (altura), e
    # ele tem de cair mais rápido do que o osso sobe: sem esta cadeia o tubo do braço nasce em
    # 1,330+0,119 = 1,449 e mal desce até a junta (1,376+0,070 = 1,446) — prateleira. Com ela o
    # topo do torso desce 1,449 → 1,428 → 1,404 por faixa de |x| (19°, o declive do trapézio) e
    # o braço sai do peito em filete contínuo. Duas estações bastam: quatro (t 0,20–0,88) e três
    # deixam no esterno um talude de ~33° que o Catmull-Clark não esconde, e o perfil mede o
    # mesmo nas três (.probe/mesh-quality/escada_tune.log, vista_e1/e2/e3_*.png).
    # O PRIMEIRO número (profundidade) caiu 0,056/0,044 → 0,026/0,020 junto com o ry do
    # pescoço: é um dos dois anéis que dimensionam a junção de 4 conexões do peito, e sem ele
    # sobra em x=±75 uma parede de +23/+22/+20 mm sobre o peito esculpido (t7n, seam_t7b.log).
    # O segundo (altura, o declive do trapézio) não foi tocado.
    ("chest", "shoulder"): ((0.40, (0.026, 0.048)), (0.75, (0.020, 0.032))),
    ("neck", "neck_top"): ((0.50, (0.032, 0.028), (0.0, 0.004)),),
    ("shoulder", "elbow"): ((0.18, (0.036, 0.038)), (0.60, (0.029, 0.030))),
    ("elbow", "wrist"): ((0.22, (0.027, 0.027)), (0.60, (0.023, 0.022))),
    ("wrist", "hand"): ((0.35, (0.020, 0.026)),),
    ("hip", "knee"): ((0.30, (0.043, 0.046)), (0.65, (0.038, 0.041))),
    # 0,42 do joelho ao tornozelo é 0,187·H: a panturrilha, que a caixa reta não tem.
    (
        "knee",
        "ankle",
    ): (
        (0.15, (0.034, 0.036)),
        (0.42, (0.033, 0.038)),
        (0.75, (0.026, 0.028)),
    ),
}

# Com crânio próprio não há busto CC0 para esconder: o peito cavado acima viraria um degrau à
# vista. Aqui o peito é cheio e o trapézio desce do pescoço ao ombro numa curva só.
BODY_HEAD_STATIONS = {
    ("chest", "neck"): (
        (0.12, (0.086, 0.060), (0.0, 0.002)),
        (0.34, (0.084, 0.056), (0.0, 0.004)),
        (0.54, (0.072, 0.049), (0.0, 0.006)),
        (0.72, (0.052, 0.040), (0.0, 0.006)),
        (0.88, (0.037, 0.034), (0.0, 0.004)),
    ),
    ("chest", "shoulder"): ((0.40, (0.056, 0.044)), (0.75, (0.044, 0.034))),
}


def _body_cage(with_head):
    """Juntas + estações de perfil na ordem que o modificador SKIN pede: pai antes do filho.
    Só a geometria usa esta lista; os landmarks e a armadura continuam nas juntas."""
    joints = {joint["key"]: joint for joint in _body_joint_specs(with_head)}
    stations = {**BODY_PROFILE_STATIONS, **(BODY_HEAD_STATIONS if with_head else {})}
    children = {}
    for joint in joints.values():
        if joint["parent"] is not None:
            children.setdefault(joint["parent"], []).append(joint["key"])
    cage = []

    def side_of(key):
        return key.split(".", 1)[0]

    def emit(key, parent_index):
        joint = joints[key]
        index = len(cage)
        cage.append(
            {"key": key, "pos": joint["pos"], "radius": joint["radius"], "parent": parent_index}
        )
        for child in children.get(key, ()):
            previous = index
            start = joint["pos"]
            end = joints[child]["pos"]
            for station_spec in stations.get((side_of(key), side_of(child)), ()):
                fraction, radius = station_spec[0], station_spec[1]
                offset = station_spec[2] if len(station_spec) > 2 else (0.0, 0.0)
                station = len(cage)
                cage.append(
                    {
                        "key": f"{key}>{child}@{fraction}",
                        "pos": tuple(
                            start[axis]
                            + fraction * (end[axis] - start[axis])
                            + (offset[axis] if axis < 2 else 0.0)
                            for axis in range(3)
                        ),
                        "radius": radius,
                        "parent": previous,
                    }
                )
                previous = station
            emit(child, previous)

    emit("hips", None)
    return cage


def _bake_modifier_stack(obj):
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    baked = bpy.data.meshes.new_from_object(
        evaluated, preserve_all_data_layers=True, depsgraph=depsgraph
    )
    for modifier in list(obj.modifiers):
        obj.modifiers.remove(modifier)
    return baked


def tool_add_body(args):
    _reject_unknown(
        args,
        {
            "name",
            "height_m",
            "location_m",
            "rotation_deg",
            "head",
            "skin_color",
            "subdivision",
            "parent",
        },
        "add_body aceita name, height_m, location_m, rotation_deg, head, skin_color, "
        "subdivision e parent.",
    )
    raw_name = args.get("name")
    name = _unique_name("SN_Corpo") if raw_name is None else _check_name(raw_name)
    if bpy.data.objects.get(name) is not None:
        raise ToolError(
            "OBJECT_EXISTS",
            f"Já existe um objeto chamado {name}.",
            "Não repita esta criação. Use set_transform no corpo existente, ou delete_object "
            "e crie de novo com outro name.",
        )
    height = _num(
        args.get("height_m", BODY_DEFAULT_HEIGHT),
        "height_m",
        BODY_MIN_HEIGHT,
        BODY_MAX_HEIGHT,
    )
    with_head = args.get("head", True)
    if not isinstance(with_head, bool):
        raise ToolError("INVALID_PARAM", "head precisa ser true ou false.")
    location = _vec(args.get("location_m", [0.0, 0.0, 0.0]), "location_m")
    rotation = _vec(args.get("rotation_deg", [0.0, 0.0, 0.0]), "rotation_deg")
    subdivision = _int(
        args.get("subdivision"),
        "subdivision",
        0,
        BODY_MAX_SUBDIVISION,
        BODY_DEFAULT_SUBDIVISION,
    )
    skin_hex = str(args.get("skin_color") or BODY_DEFAULT_SKIN).strip()
    if not HEX_RE.match(skin_hex):
        raise ToolError(
            "INVALID_PARAM",
            "skin_color precisa ser hex sRGB no formato #RRGGBB.",
            f'Ex.: "{BODY_DEFAULT_SKIN}" (clara) ou "#8D5B3B" (escura).',
        )
    parent_name = args.get("parent")
    if parent_name is not None:
        _lookup(parent_name)

    coll = scene.ensure_collection()
    before = scene.snapshot_state()
    joints = _body_joint_specs(with_head)
    cage = _body_cage(with_head)
    order = {entry["key"]: index for index, entry in enumerate(cage)}
    obj = None
    created_material = None
    try:
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(
            [
                (
                    entry["pos"][0] * height,
                    entry["pos"][1] * height,
                    entry["pos"][2] * height,
                )
                for entry in cage
            ],
            [
                (entry["parent"], index)
                for index, entry in enumerate(cage)
                if entry["parent"] is not None
            ],
            [],
        )
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        coll.objects.link(obj)
        obj.location = location
        obj.rotation_euler = Euler([math.radians(value) for value in rotation], "XYZ")
        skin = obj.modifiers.new("MLBodySkin", "SKIN")
        skin.use_smooth_shade = True
        layer = mesh.skin_vertices[0].data
        for index, entry in enumerate(cage):
            layer[index].radius = (
                max(0.001, entry["radius"][0] * height),
                max(0.001, entry["radius"][1] * height),
            )
        layer[order["hips"]].use_root = True
        if subdivision > 0:
            subdiv = obj.modifiers.new("MLBodySubdiv", "SUBSURF")
            subdiv.levels = subdivision
            subdiv.render_levels = subdivision
            # Sem isso o Catmull-Clark encolhe o corpo — medido: 1,75 m pedido, 1,697 m
            # gerado com os pés 2 cm acima do chão — e o personagem sai nanico.
            subdiv.use_limit_surface = False
        baked = _bake_modifier_stack(obj)
        if len(baked.polygons) == 0:
            bpy.data.meshes.remove(baked)
            raise ToolError(
                "UNSUPPORTED",
                "O modificador de pele não gerou faces para o corpo.",
                "Tente subdivision 0, ou ajuste height_m dentro de "
                f"{BODY_MIN_HEIGHT}–{BODY_MAX_HEIGHT} m.",
            )
        # A casca gerada não termina exatamente na junta da última ponta: normaliza o Z para
        # height_m ser a altura real e a sola do pé ficar no chão (z local 0).
        zs = [vertex.co.z for vertex in baked.vertices]
        z_floor = min(zs)
        span = max(zs) - z_floor
        target_span = height * (1.0 if with_head else BODY_NECK_FRACTION)
        if span < 1e-6:
            bpy.data.meshes.remove(baked)
            raise ToolError(
                "UNSUPPORTED",
                "O corpo gerado não tem altura; as juntas colapsaram.",
                "Ajuste height_m ou subdivision e tente de novo.",
            )
        scale_z = target_span / span
        for vertex in baked.vertices:
            vertex.co.z = (vertex.co.z - z_floor) * scale_z
        old_mesh = obj.data
        obj.data = baked
        if old_mesh.users == 0:
            bpy.data.meshes.remove(old_mesh)
        bm = bmesh.new()
        bm.from_mesh(baked)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(baked)
        bm.free()
        for polygon in baked.polygons:
            polygon.use_smooth = True
        baked.update()

        material = bpy.data.materials.get(BODY_SKIN_MATERIAL)
        if material is None:
            tool_create_material(
                {
                    "name": BODY_SKIN_MATERIAL,
                    "base_color": skin_hex,
                    "preset": "skin",
                }
            )
            created_material = material = bpy.data.materials.get(BODY_SKIN_MATERIAL)
        baked.materials.append(material)
        if parent_name is not None:
            _parent(obj, parent_name)
        scene.select_only(obj)
        bpy.context.view_layer.update()
    except Exception:
        if obj is not None and obj.name in bpy.data.objects:
            data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            if data is not None and data.users == 0:
                bpy.data.meshes.remove(data)
        if created_material is not None and created_material.users == 0:
            bpy.data.materials.remove(created_material)
        raise

    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()

    def world_point(fraction_z, fraction_x=0.0, fraction_y=0.0):
        local = Vector(
            (
                fraction_x * height,
                fraction_y * height,
                (fraction_z * height - z_floor) * scale_z,
            )
        )
        point = obj.matrix_world @ local
        return [round(value, 4) for value in point]

    def final_point(local_z, local_x=0.0, local_y=0.0):
        point = obj.matrix_world @ Vector((local_x, local_y, local_z))
        return [round(value, 4) for value in point]

    face_scale = round(height * BODY_FACE_SCALE, 3)
    by_key = {joint["key"]: joint for joint in joints}

    def joint_point(key):
        pos = by_key[key]["pos"]
        return world_point(pos[2], pos[0], pos[1])

    landmarks = {
        "hips_m": world_point(0.500),
        "chest_m": world_point(0.760),
        "neck_top_m": world_point(BODY_NECK_FRACTION),
        "top_m": final_point(target_span),
        # O encaixe do rosto é o único landmark que vira posição de outro objeto, então é
        # medido na malha já normalizada: base + 0,37·scale fecha exatamente no topo.
        "face_base_m": final_point(BODY_FACE_FRACTION * height),
        "wrist_L_m": joint_point("wrist.L"),
        "wrist_R_m": joint_point("wrist.R"),
    }
    tris = scene.triangles(obj)
    summary = (
        f"Corpo {name} criado: {_fmt(obj.dimensions[2])} m de altura, {len(baked.polygons)} faces, "
        f"{tris} tris, pele {material.name} (subsurface), {len(joints)} juntas e "
        f"{len(cage) - len(joints)} estações de perfil (trapézio, pescoço, panturrilha)."
    )
    if with_head:
        summary += (
            " O crânio é um volume liso (personagem estilizado): para rosto realista "
            "crie o corpo com head:false e use add_face — nunca deixe duas cabeças na cena."
        )
    else:
        face_args = '{"target":"%s"}' % name
        rig_args = '{"object":"%s","height_m":%s}' % (name, round(height, 3))
        summary += (
            f' Sem cabeça: o pescoço termina em {_fmt(landmarks["top_m"][2])} m e o busto de '
            f"add_face encaixa nele (add_face {face_args}); a base e a escala saem da malha, "
            f"hoje {_fmt(landmarks['face_base_m'][2])} m e scale {face_scale}. "
            f"Rigue com add_armature {rig_args}."
        )
    return {
        "summary": summary,
        "data": {
            "name": name,
            "height_m": round(height, 4),
            "dimensions_m": [round(value, 3) for value in obj.dimensions],
            "head": with_head,
            "face_scale": face_scale,
            "joints": [joint["key"] for joint in joints],
            "vertices": len(baked.vertices),
            "polygons": len(baked.polygons),
            "tris": tris,
            "material": material.name,
            "material_created": created_material is not None,
            "subdivision": subdivision,
            "landmarks_m": landmarks,
            "location_m": [round(value, 4) for value in obj.location],
            "rotation_deg": [round(value, 2) for value in rotation],
        },
        "changed": changed,
    }


HAIR_DEFAULT_LENGTH = 0.30
HAIR_MIN_LENGTH = 0.0
HAIR_MAX_LENGTH = 1.60
HAIR_DEFAULT_COLOR = "#2A2118"
HAIR_MATERIAL = "SN_Mat_Cabelo"
HAIR_PARTS = {"center": 0.0, "left": 0.40, "right": -0.40}
# Leque ao redor do centro da testa (radianos de azimute) onde a mecha não cai: é o que
# mantém a cara livre quando length_m passa do ombro.
HAIR_FRONT_SWEEP = 0.95
HAIR_HEAD_BONES = ("head", "skull", "crown", "cabeca", "cabeça")


def _head_not_found(detail, target_name):
    return ToolError(
        "HEAD_NOT_FOUND",
        f"Não medi um crânio em {target_name}: {detail}.",
        "Use como target o corpo do add_body (head:true) ou o busto do add_face. "
        "Uma caixa, uma esfera isolada ou um pescoço sem cabeça não têm crânio para casar.",
    )


def _measure_skull(obj):
    """Mede a cabeça na malha LOCAL do alvo. A cabeça é o que fica acima do pescoço, e o
    pescoço é o vale da silhueta descendo da calota até o ombro alargar de novo — assim o
    cabelo casa na cabeça que existe (escala e rotação do objeto incluídas) em vez de uma
    altura chutada. Frente é -Y, como em add_body e add_face."""
    coords = [vertex.co for vertex in obj.data.vertices]
    if len(coords) < 64:
        raise _head_not_found(f"a malha tem {len(coords)} vértices", obj.name)
    zs = [coord.z for coord in coords]
    zmin, zmax = min(zs), max(zs)
    span = zmax - zmin
    if span < 0.05:
        raise _head_not_found(f"a malha mede {_fmt(span)} m de altura", obj.name)

    bands = 64
    edges = [zmin + span * (index + 1) / bands for index in range(bands)]
    counts = [0] * bands
    lo_x = [math.inf] * bands
    hi_x = [-math.inf] * bands
    lo_y = [math.inf] * bands
    hi_y = [-math.inf] * bands
    for coord in coords:
        index = min(bands - 1, max(0, int((coord.z - zmin) / span * bands)))
        counts[index] += 1
        lo_x[index] = min(lo_x[index], coord.x)
        hi_x[index] = max(hi_x[index], coord.x)
        lo_y[index] = min(lo_y[index], coord.y)
        hi_y[index] = max(hi_y[index], coord.y)

    half_x = [(hi_x[i] - lo_x[i]) / 2.0 for i in range(bands)]
    half_y = [(hi_y[i] - lo_y[i]) / 2.0 for i in range(bands)]
    width = [half_x[i] + half_y[i] for i in range(bands)]
    live = [i for i in range(bands) if counts[i] >= 4]
    if not live:
        raise _head_not_found("a malha não tem bandas com geometria", obj.name)
    # Da calota para baixo a silhueta conta a história: a cabeça alarga até a bochecha, afina
    # no pescoço e volta a alargar no ombro. O vale desse percurso é a base da cabeça. O ponto
    # mais estreito do busto inteiro seria a cintura, e o mínimo acima do ombro seria a calota,
    # que é mais fina que o pescoço.
    # Descendo do vale a regra é "ainda está afinando", não "afina 3,5% por banda": o vale é o
    # MÍNIMO da descida e uma faixa 1 mm mais estreita já é o pescoço continuando. Exigir o passo
    # proporcional prendia o passeio onde a silhueta ainda descia — medido em
    # .probe/mesh-quality/skull_profile.log, o pescoço do corpo afinado (ry 0,0314 no t0,74) tem
    # 104,5 mm contra 103,2 mm do corpo grosso na MESMA faixa, 1,3 mm, e o passo pedido ali é
    # max(0,004; 0,035·0,108) = 3,78 mm: o passeio parava em 1,586, a "primeira faixa acima do
    # vale" virava a bochecha (125,4 mm) e a razão caía de 1,39 para 1,1992, embaixo do limiar de
    # 1,2 da guarda seguinte — o corpo passava a ser "tubo, não calota" (test_hair abortava e
    # test_face perdia o HEAD_EXISTS). O limiar de 1,2× continua intacto; o que mudou é só o
    # passo da descida. Medido em .probe/mesh-quality/skull_walk.py, com o pescoço afinado o
    # passeio monotônico acha o mesmo crânio do pescoço grosso, célula por célula (vale 1,559 ·
    # base 108,2 · larga 150,4 · razão 1,39 · rz 0,096), e nada do que a guarda precisa recusar
    # muda de veredito: o corpo sem cabeça recusa idêntico nas duas regras ("não há pescoço
    # estreito", 316,9/328,5 mm no a0 e 282,5/301,3 no afinado), o busto CC0 encaixado aceita 1,48
    # nas duas e a caixa de 8 vértices nem chega ao passeio.
    def jump(value):
        return max(0.004, 0.035 * value)

    order = sorted(live, reverse=True)
    neck, floor = None, width[order[0]]
    head_widest = width[order[0]]
    for index in order[1:]:
        value = width[index]
        if neck is None:
            if value < head_widest - jump(head_widest):
                neck, floor = index, value
            else:
                head_widest = max(head_widest, value)
        elif value < floor - 0.0005:
            neck, floor = index, value
        elif value > floor + jump(floor):
            break
    if neck is None:
        raise _head_not_found("a silhueta não afina em pescoço abaixo do topo", obj.name)
    if floor > 0.85 * head_widest:
        raise _head_not_found("não há pescoço estreito abaixo da cabeça", obj.name)

    head_bands = [i for i in range(neck + 1, bands) if counts[i] > 0]
    if not head_bands:
        raise _head_not_found("não sobra cabeça acima do pescoço", obj.name)
    # Calota é cúpula, corte de pescoço é tubo: subindo do vale a cabeça ainda alarga antes de
    # fechar, e um toco de pescoço já nasce no máximo. Medido em .probe/mesh-quality/
    # skull_shape.log, a faixa mais larga sobre a primeira acima do vale: 1,39 no corpo
    # head:true (0,108 → 0,150) e 1,48 no busto CC0, encaixado ou sozinho (0,127 → 0,188); no
    # corpo sem cabeça o vale escapa para a cintura (0,266) e a "cabeça" vira o torso inteiro,
    # 0,320 → 0,332 = razão 1,04. A prova de proporção abaixo não barra esse caso porque o torso
    # é alto o bastante para parecer cabeça. A prova antiga — banda do topo < 0,5 da mais larga
    # — foi calibrada só no corpo e barrava o busto CC0: numa malha de 0,37 m a banda do topo tem
    # 5,8 mm, a calota ali é lasca (0,064 contra 0,188 = 0,34) e o número é o mesmo do corte.
    head_base = width[min(head_bands)]
    head_widest = max(width[i] for i in head_bands)
    if head_widest < 1.2 * head_base:
        raise _head_not_found(
            f"a região acima do pescoço não alarga: {_fmt(head_base)} m na primeira faixa "
            f"contra {_fmt(head_widest)} m na mais larga é tubo, não calota",
            obj.name,
        )
    z_bottom = edges[neck]
    rz = (zmax - z_bottom) / 2.0
    rx = max(half_x[i] for i in head_bands)
    ry = max(half_y[i] for i in head_bands)
    total = sum(counts[i] for i in head_bands)
    cx = sum((lo_x[i] + hi_x[i]) / 2.0 * counts[i] for i in head_bands) / total
    cy = sum((lo_y[i] + hi_y[i]) / 2.0 * counts[i] for i in head_bands) / total
    if not 0.02 <= rz <= 0.45 or rx < 0.005 or ry < 0.005:
        raise _head_not_found(
            f"a região acima do pescoço mede {_fmt(rz)} m de altura", obj.name
        )
    # Crânio é mais alto que largo. Um toco de pescoço sem cabeça forma um vale falso entre
    # o ombro e o corte de cima: a região acima do vale é larga e baixa, e aqui isso aparece.
    if rz < 0.8 * max(rx, ry):
        raise _head_not_found(
            f"a região acima do pescoço mede {_fmt(2 * rz)} m de altura contra "
            f"{_fmt(2 * max(rx, ry))} m de largura: é ombro, não crânio",
            obj.name,
        )
    return {
        "center": [cx, cy, (zmax + z_bottom) / 2.0],
        "rx": rx,
        "ry": ry,
        "rz": rz,
        "z_top": zmax,
        "z_neck": z_bottom,
    }


def _hair_hairline(coverage):
    """Ângulos da linha do cabelo, contados da calota (0 = topo da cabeça, π/2 = orelha,
    π = nuca): alta no meio da testa, descendo pela orelha e bem abaixo na nuca."""
    return (
        0.46 + 0.34 * coverage,
        1.05 + 0.62 * coverage,
        1.30 + 0.72 * coverage,
    )


def _polyline_at(points, cumulative, distance):
    segment = 0
    while segment + 2 < len(cumulative) and cumulative[segment + 1] < distance:
        segment += 1
    span = cumulative[segment + 1] - cumulative[segment]
    if span <= 1e-9:
        return points[segment + 1]
    return points[segment].lerp(points[segment + 1], (distance - cumulative[segment]) / span)


def _build_hair_geometry(head, opts):
    """Casca de cabelo: elipsóide inflado sobre o crânio medido até a linha do cabelo de
    cada azimute e, daí para baixo, as mechas caem. Ondas por azimute (mechas), risca da
    partição no topo, pontas irregulares e afinadas. Retorna vértices relativos ao centro
    da cabeça e faces em anel fechados — sem furos, para o Solidify criar espessura."""
    rx = head["rx"] + head["lift"]
    ry = head["ry"] + head["lift"]
    rz = head["rz"] + head["lift"]
    columns = opts["columns"]
    rows = opts["rows"]
    front, side, back = opts["hairline"]
    down = Vector((0.0, 0.0, -1.0))
    curl = opts["curl"]
    locks = opts["strands"]
    part = opts["part"]
    groove = opts["groove"]
    hang_local = opts["length_local"]

    def boundary(from_front):
        if from_front <= 0.5:
            t = from_front * 2.0
            return front + (side - front) * t * t * (3.0 - 2.0 * t)
        t = (from_front - 0.5) * 2.0
        return side + (back - side) * t * t * (3.0 - 2.0 * t)

    def sweep(from_front):
        # Cabelo comprido na frente da orelha cairia reto sobre a cara. A mecha só cresce
        # fora deste leque frontal, então ela passa ao lado do rosto e por trás do ombro.
        angle = from_front * math.pi
        if angle <= HAIR_FRONT_SWEEP:
            return 0.0
        t = min(1.0, (angle - HAIR_FRONT_SWEEP) / HAIR_FRONT_SWEEP)
        return t * t * (3.0 - 2.0 * t)

    plans = []
    steps = 48
    for column in range(columns):
        phi = 2.0 * math.pi * column / columns
        from_front = abs(((phi + math.pi) % (2.0 * math.pi)) - math.pi) / math.pi
        theta = min(boundary(from_front), math.pi * 0.92)
        ux, uy = math.sin(phi), -math.cos(phi)
        points = []
        cumulative = [0.0]
        for step in range(steps + 1):
            angle = theta * step / steps
            point = Vector(
                (
                    rx * math.sin(angle) * ux,
                    ry * math.sin(angle) * uy,
                    rz * math.cos(angle),
                )
            )
            if step:
                cumulative.append(cumulative[-1] + (point - points[-1]).length)
            points.append(point)
        # Ninguém tem mechas do mesmo tamanho: 10% de variação ao redor da cabeça.
        uneven = 1.0 + 0.10 * math.sin(3.0 * phi + 1.7) + 0.05 * math.sin(7.0 * phi)
        # length_m é contado do topo da cabeça, não da linha do cabelo: é assim que se descreve
        # um comprimento ("até o ombro", "na cintura") e é o que o agente pode conferir no render.
        target_arc = hang_local * max(0.7, uneven)
        plans.append(
            {
                "phi": phi,
                "points": points,
                "cumulative": cumulative,
                "cap": cumulative[-1],
                "arc": cumulative[-1] + max(0.0, target_arc - cumulative[-1]) * sweep(from_front),
                "edge": points[-1],
                "tangent": (points[-1] - points[-2]).normalized()
                if len(points) > 1
                else down,
            }
        )

    verts = [Vector((0.0, 0.0, rz))]
    rings = []
    for row in range(1, rows):
        fraction = row / (rows - 1.0)
        ring = []
        for plan in plans:
            distance = fraction * plan["arc"]
            if distance <= plan["cap"]:
                pos = _polyline_at(plan["points"], plan["cumulative"], distance)
            else:
                extra = distance - plan["cap"]
                blend = min(1.0, extra / max(0.004, rz * 0.30))
                pos = plan["edge"] + plan["tangent"].lerp(down, blend).normalized() * extra
            along = distance / plan["arc"]
            ripple = (
                1.0
                + curl * 0.085 * (0.35 + 0.65 * along) * math.sin(locks * plan["phi"] + 6.0 * along)
            )
            taper = 1.0
            if along > 0.80:
                taper = 1.0 - 0.20 * ((along - 0.80) / 0.20) ** 2
            factor = ripple * taper
            pos = Vector((pos.x * factor, pos.y * factor, pos.z))
            dip = math.exp(-((math.sin(plan["phi"] - part) / 0.17) ** 2))
            dip *= max(0.0, 1.0 - distance / max(1e-6, 0.55 * plan["cap"]))
            if dip > 0.001:
                planar = Vector((pos.x, pos.y, 0.0))
                if planar.length > 1e-7:
                    pos = pos - planar.normalized() * (dip * groove)
            ring.append(len(verts))
            verts.append(pos)
        rings.append(ring)

    faces = []
    first = rings[0]
    for column in range(columns):
        faces.append((0, first[column], first[(column + 1) % columns]))
    for inner, outer in zip(rings, rings[1:]):
        for column in range(columns):
            nxt = (column + 1) % columns
            faces.append((inner[column], inner[nxt], outer[nxt], outer[column]))
    return verts, faces


def _hair_head_bone(obj):
    """Osso da cabeça, se a malha já estiver ligada a uma armadura: o cabelo rígido que não
    acompanha o osso desliza na testa quando o personagem gira a cabeça."""
    for modifier in obj.modifiers:
        if modifier.type != "ARMATURE" or modifier.object is None:
            continue
        armature = modifier.object
        if armature.type != "ARMATURE":
            continue
        for bone in armature.data.bones:
            root = bone.name.split(".")[0].lower()
            if root in HAIR_HEAD_BONES:
                return armature, bone.name
    return None


def _retint_hair_material(material, hex_color):
    """Trocar a cor do cabelo sem apagar o material: o preset hair liga o Base Color por um
    MixRGB (mecha clara/mecha escura), então mexer só no BSDF deixaria a cor antiga."""
    linear = _hex_to_linear(hex_color)
    tree = material.node_tree
    if tree is None:
        raise ToolError(
            "UNSUPPORTED",
            f"{material.name} não tem nós de shader; não dá para recolore-lo.",
            "Crie outro material com create_material e aplique com assign_material.",
        )
    bsdf = next((node for node in tree.nodes if node.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        raise ToolError(
            "UNSUPPORTED",
            f"{material.name} não tem Principled BSDF; não dá para recolore-lo.",
            "Crie outro material com create_material e aplique com assign_material.",
        )
    socket = _node_input(bsdf, "Base Color")
    source = socket.links[0].from_node if socket is not None and socket.links else None
    if source is not None and source.type == "MIX_RGB":
        base = linear[:3]
        _set_node_input(source, ("Color1",), linear)
        _set_node_input(
            source,
            ("Color2",),
            tuple(min(1.0, channel * 1.6 + 0.02) for channel in base) + (1.0,),
        )
    else:
        _set_node_input(bsdf, ("Base Color",), linear)
    material["meshloom_base_color"] = _linear_to_hex(linear)
    return _linear_to_hex(linear)


def tool_add_hair(args):
    _reject_unknown(
        args,
        {
            "name",
            "target",
            "length_m",
            "coverage",
            "volume",
            "curl",
            "strands",
            "part",
            "color",
        },
        "add_hair aceita name, target, length_m, coverage, volume, curl, strands, part e color.",
    )
    raw_target = args.get("target")
    if not isinstance(raw_target, str) or not raw_target.strip():
        raise ToolError(
            "INVALID_PARAM",
            "add_hair precisa de target: o objeto que tem a cabeça.",
            'Ex.: {"target":"SN_Corpo"} (add_body com cabeça) ou {"target":"SN_Face"} (add_face).',
        )
    target = _lookup(raw_target.strip())
    if target.type != "MESH":
        raise ToolError(
            "UNSUPPORTED",
            f"{target.name} é {target.type}, não uma malha; não há crânio para casar o cabelo.",
            "Aponte target para o corpo do add_body ou para o busto do add_face.",
        )
    raw_name = args.get("name")
    name = _unique_name("SN_Cabelo") if raw_name is None else _check_name(raw_name)
    if bpy.data.objects.get(name) is not None:
        raise ToolError(
            "OBJECT_EXISTS",
            f"Já existe um objeto chamado {name}.",
            "Não repita esta criação. Use delete_object no cabelo existente e crie de novo, "
            "ou escolha outro name.",
        )
    length = _num(
        args.get("length_m", HAIR_DEFAULT_LENGTH),
        "length_m",
        HAIR_MIN_LENGTH,
        HAIR_MAX_LENGTH,
    )
    coverage = _float_arg(args, "coverage", 0.85, 0.35, 1.0)
    volume = _float_arg(args, "volume", 0.15, 0.0, 1.0)
    curl = _float_arg(args, "curl", 0.25, 0.0, 1.0)
    strands = _int(args.get("strands"), "strands", 6, 60, 26)
    part = args.get("part", "center")
    if part not in HAIR_PARTS:
        raise ToolError(
            "INVALID_PARAM",
            f"part inválido: {part!r}.",
            'Use "center", "left" ou "right".',
        )
    color = str(args.get("color") or HAIR_DEFAULT_COLOR).strip()
    if not HEX_RE.match(color):
        raise ToolError(
            "INVALID_PARAM",
            "color precisa ser hex sRGB no formato #RRGGBB.",
            f'Ex.: "{HAIR_DEFAULT_COLOR}" (castanho escuro), "#1A1A1A" (preto) ou "#B87A3A" (ruivo).',
        )

    bpy.context.view_layer.update()
    head = _measure_skull(target)
    world_scale = target.matrix_world.to_scale()
    scale_z = float(world_scale[2]) if abs(world_scale[2]) > 1e-6 else 1.0
    rz = head["rz"]
    lift = rz * (0.05 + 0.55 * volume)
    head["lift"] = lift
    opts = {
        "columns": min(96, max(32, 4 * strands)),
        "rows": 40 if length > 0.05 else 30,
        "hairline": _hair_hairline(coverage),
        "length_local": length / scale_z,
        "curl": curl,
        "strands": strands,
        "part": HAIR_PARTS[part],
        "groove": max(0.012 * rz, min(0.55 * lift, 0.10 * rz)),
    }
    verts, faces = _build_hair_geometry(head, opts)

    coll = scene.ensure_collection()
    before = scene.snapshot_state()
    obj = None
    created_material = None
    retint = None
    try:
        material = bpy.data.materials.get(HAIR_MATERIAL)
        if material is None:
            tool_create_material(
                {"name": HAIR_MATERIAL, "base_color": color, "preset": "hair"}
            )
            created_material = material = bpy.data.materials.get(HAIR_MATERIAL)
        elif str(material.get("meshloom_base_color") or "").upper() != color.upper():
            retint = _retint_hair_material(material, color)

        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([tuple(vertex) for vertex in verts], [], faces)
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        coll.objects.link(obj)
        obj.location = head["center"]
        obj.parent = target
        obj.matrix_parent_inverse = Matrix.Identity(4)
        thickness = obj.modifiers.new("MLHairThickness", "SOLIDIFY")
        thickness.thickness = max(0.0012, min(0.45 * lift, 0.10 * rz))
        thickness.offset = -1.0
        thickness.use_rim = True
        baked = _bake_modifier_stack(obj)
        if len(baked.polygons) == 0:
            bpy.data.meshes.remove(baked)
            raise ToolError(
                "UNSUPPORTED",
                "O cabelo não gerou faces.",
                "Aumente coverage (0,85 é o padrão) ou reduza volume.",
            )
        old_mesh = obj.data
        obj.data = baked
        if old_mesh.users == 0:
            bpy.data.meshes.remove(old_mesh)
        bm = bmesh.new()
        bm.from_mesh(baked)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(baked)
        bm.free()
        for polygon in baked.polygons:
            polygon.use_smooth = True
        baked.materials.append(material)
        baked.update()
        obj["meshloom_hair"] = {
            "target": target.name,
            "length_m": round(length, 4),
            "coverage": round(coverage, 3),
            "volume": round(volume, 3),
            "curl": round(curl, 3),
            "strands": strands,
            "part": part,
            "color": _linear_to_hex(_hex_to_linear(color)),
        }

        followed = _hair_head_bone(target)
        bone_name = None
        if followed is not None:
            armature, bone_name = followed
            group = obj.vertex_groups.new(name=bone_name)
            group.add(range(len(baked.vertices)), 1.0, "REPLACE")
            _parent(obj, armature.name)
            rig = obj.modifiers.new("MLHairRig", "ARMATURE")
            rig.object = armature
        scene.select_only(obj)
        bpy.context.view_layer.update()
    except Exception:
        if obj is not None and obj.name in bpy.data.objects:
            data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            if data is not None and data.users == 0:
                bpy.data.meshes.remove(data)
        if created_material is not None and created_material.users == 0:
            bpy.data.materials.remove(created_material)
        raise

    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()

    def world_point(local):
        point = obj.matrix_world @ Vector(local)
        return [round(value, 4) for value in point]

    box = _bbox_world(obj)
    top_point = None
    tip_point = None
    front_m = None
    for vertex in baked.vertices:
        point = obj.matrix_world @ vertex.co
        if top_point is None or point.z > top_point.z:
            top_point = point
        if tip_point is None or point.z < tip_point.z:
            tip_point = point
        local = vertex.co
        if (
            local.y < -0.4 * head["ry"]
            and abs(local.x) < 0.3 * head["rx"]
            and (front_m is None or point.z < front_m)
        ):
            front_m = point.z
    tris = scene.triangles(obj)
    summary = (
        f"Cabelo {name} criado sobre {target.name}: {_fmt(length)} m do topo da cabeça até a "
        f"ponta, {strands} mechas, coverage {round(coverage, 2)}, casca de {tris} tris com "
        f"{len(baked.polygons)} faces, material {material.name} (anisotrópico, mecha a mecha). "
        f"Crânio medido na malha: topo {_fmt(head['z_top'])} m, nuca {_fmt(head['z_neck'])} m; "
        f"o cabelo vai de {_fmt(top_point.z)} m a {_fmt(tip_point.z)} m."
    )
    if front_m is not None:
        summary += (
            f" Na frente ele termina em {_fmt(front_m)} m, acima da sobrancelha: "
            "o rosto continua descoberto e o comprimento cai ao lado da cara e por trás do ombro."
        )
    if bone_name is not None:
        summary += f" Ele acompanha o osso {bone_name} de {target.name}: pose da cabeça leva o cabelo junto."
    else:
        summary += f" Está filiado a {target.name}: mexer no alvo mexe no cabelo."
    if retint is not None:
        summary += f" Mudei a cor de {material.name} para {retint}."
    summary += (
        " Para outro estilo, delete_object "
        f'{{"object":"{name}"}} e chame add_hair de novo — não repita a criação com o mesmo name.'
    )
    return {
        "summary": summary,
        "data": {
            "name": name,
            "target": target.name,
            "length_m": round(length, 4),
            "coverage": round(coverage, 3),
            "volume": round(volume, 3),
            "curl": round(curl, 3),
            "strands": strands,
            "part": part,
            "color": _linear_to_hex(_hex_to_linear(color)),
            "material": material.name,
            "material_created": created_material is not None,
            "material_retint": retint,
            "bone": bone_name,
            "vertices": len(baked.vertices),
            "polygons": len(baked.polygons),
            "tris": tris,
            "skull_m": {
                "center_local": [round(value, 4) for value in head["center"]],
                "radius_m": [round(head[key], 4) for key in ("rx", "ry", "rz")],
                "top_m": round(head["z_top"], 4),
                "neck_m": round(head["z_neck"], 4),
            },
            "landmarks_m": {
                "hair_top_m": [round(value, 4) for value in top_point],
                "hair_tip_m": [round(value, 4) for value in tip_point],
                "head_center_m": world_point(head["center"]),
            },
            "bounds_m": {"min": box["min"], "max": box["max"]},
        },
        "changed": changed,
    }


def tool_add_armature(args):
    _reject_unknown(
        args,
        {"name", "type", "object", "height_m", "bones"},
        "Armadura humanóide: object/height_m. Armadura custom: bones com head_m/tail_m.",
    )
    kind = str(args.get("type", "humanoid")).lower()
    if kind not in {"humanoid", "custom"}:
        raise ToolError(
            "INVALID_PARAM",
            'type precisa ser "humanoid" ou "custom".',
            'Use type "humanoid" para personagem bípede; "custom" para bones explícitos.',
        )
    target = None
    target_name = args.get("object")
    if target_name is not None:
        if not isinstance(target_name, str):
            raise ToolError("INVALID_PARAM", "object precisa ser o nome de uma malha SN_*.")
        target = _lookup(target_name)
        if target.type != "MESH":
            raise ToolError(
                "INVALID_PARAM",
                f"{target_name} é {target.type}, não uma malha.",
                "A armadura se ajusta a uma malha; selecione o objeto do personagem.",
            )
    if kind == "custom":
        if args.get("bones") is None:
            raise ToolError(
                "INVALID_PARAM",
                "type custom exige bones.",
                'Ex.: {"type":"custom","bones":[{"name":"root","head_m":[0,0,0],"tail_m":[0,0,0.5]}]}.',
            )
        specs = _custom_bone_specs(args.get("bones"))
        height = None
    else:
        if target is not None:
            bpy.context.view_layer.update()
            bounds = _bbox_world(target)
            height_override = args.get("height_m")
            if height_override is not None:
                height = _num(height_override, "height_m", 0.2, 10.0)
                # O chão do objeto é fixo: height_m é a altura anatômica total, do chão ao
                # topo da cabeça — inclusive quando a cabeça é outro objeto, como em
                # add_body head:false + add_face, cujo bbox para no pescoço.
                bounds = {
                    "min": list(bounds["min"]),
                    "max": [bounds["max"][0], bounds["max"][1], bounds["min"][2] + height],
                }
            height = bounds["max"][2] - bounds["min"][2]
        else:
            height = _num(args.get("height_m", 1.8), "height_m", 0.2, 10.0)
            bounds = {
                "min": [-0.25, -0.15, 0.0],
                "max": [0.25, 0.15, height],
            }
        specs = _humanoid_bone_specs(bounds)
    name = args.get("name")
    if name is None:
        base = "SN_Rig"
        if target is not None and target.name.startswith("SN_"):
            stem = target.name
            candidate = stem if stem.endswith("_Rig") else stem + "_Rig"
            if NAME_RE.match(candidate):
                base = candidate
        name = _unique_name(base)
    else:
        name = _check_name(name)
    if bpy.data.objects.get(name) is not None:
        raise ToolError(
            "OBJECT_EXISTS",
            f"Já existe um objeto chamado {name}.",
            "Escolha outro name ou use scene_digest para ver o nome da armadura atual.",
        )
    coll = scene.ensure_collection()
    before = scene.snapshot_state()
    data = bpy.data.armatures.new(name)
    arm = bpy.data.objects.new(name, data)
    coll.objects.link(arm)
    scene.select_only(arm)
    bpy.context.view_layer.objects.active = arm
    try:
        bpy.ops.object.mode_set(mode="EDIT")
        edit_bones = data.edit_bones
        for item in specs:
            bone = edit_bones.new(item["name"])
            bone.head = Vector(item["head"])
            bone.tail = Vector(item["tail"])
            parent = item.get("parent")
            if parent:
                parent_bone = edit_bones.get(parent)
                if parent_bone is None:
                    raise ToolError(
                        "INVALID_PARAM",
                        f"Osso pai {parent} não existe.",
                        "Liste o pai antes do filho em bones.",
                    )
                bone.parent = parent_bone
                bone.use_connect = bool(item.get("connect"))
    except Exception:
        if bpy.context.object is not None and bpy.context.object.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        bpy.data.objects.remove(arm, do_unlink=True)
        bpy.data.armatures.remove(data)
        raise
    if bpy.context.object is not None and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    arm.show_in_front = True
    if hasattr(data, "display_type"):
        data.display_type = "OCTAHEDRAL"
    bpy.context.view_layer.update()
    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()
    summary = (
        f"Armadura {name} ({kind}) criada com {len(specs)} ossos"
        + (f", altura {_fmt(height)} m" if height is not None else "")
        + (f", ajustada a {target.name}" if target is not None else "")
        + "."
    )
    return {
        "summary": summary,
        "data": {
            "name": name,
            "type": kind,
            "object": target.name if target is not None else None,
            "bones": [item["name"] for item in specs],
            "bone_count": len(specs),
            "height_m": round(height, 3) if height is not None else None,
        },
        "changed": changed,
    }


def _bind_manual(obj, arm, envelope):
    world = obj.matrix_world.copy()
    obj.parent = arm
    obj.matrix_parent_inverse = arm.matrix_world.inverted()
    obj.matrix_world = world
    modifier = obj.modifiers.new("Meshloom_Armature", "ARMATURE")
    modifier.object = arm
    modifier.use_vertex_groups = not envelope
    modifier.use_bone_envelopes = bool(envelope)
    return modifier


def _strip_armature_bindings(obj):
    for modifier in list(obj.modifiers):
        if modifier.type == "ARMATURE":
            obj.modifiers.remove(modifier)
    if obj.parent is not None and obj.parent.type == "ARMATURE":
        world = obj.matrix_world.copy()
        obj.parent = None
        obj.matrix_world = world


def _nearest_bone(obj, arm):
    """O osso que passa mais perto do meio da peça."""
    box = _world_box(obj)
    middle = (Vector(box[0]) + Vector(box[1])) / 2

    def away(bone):
        head, tail = arm.matrix_world @ bone.head_local, arm.matrix_world @ bone.tail_local
        along = tail - head
        t = max(0.0, min(1.0, (middle - head).dot(along) / max(along.length_squared, 1e-12)))
        return (middle - head - along * t).length

    return min((b for b in arm.data.bones if b.use_deform), key=away).name


def _rigid_parts(raw, names, arm):
    """{peça: osso}: o que veio em parts vale; o resto vai para o osso mais perto."""
    if raw is not None and (not isinstance(raw, dict) or not all(isinstance(v, list) for v in raw.values())):
        raise ToolError("INVALID_PARAM", "parts é {osso: [peças]}.", 'Ex.: {"cabeca":["SN_Cabeca","SN_Visor"]}.')
    chosen = {}
    for bone, pieces in (raw or {}).items():
        if arm.data.bones.get(bone) is None:
            raise ToolError("INVALID_PARAM", f"{arm.name} não tem o osso {bone!r}.", f"Ossos: {', '.join(b.name for b in arm.data.bones)}.")
        for piece in pieces:
            if piece not in names:
                raise ToolError("INVALID_PARAM", f"{piece} está em parts, mas não em objects.")
            chosen[piece] = bone
    return {name: chosen.get(name) or _nearest_bone(_lookup(name), arm) for name in names}


def tool_bind_armature(args):
    _reject_unknown(
        args,
        {"armature", "objects", "object", "mode", "parts"},
        'Ex.: {"armature":"SN_Rig","objects":["SN_Personagem"],"mode":"auto"}.',
    )
    arm_name = args.get("armature")
    if not isinstance(arm_name, str):
        raise ToolError(
            "INVALID_PARAM",
            "armature precisa ser o nome SN_* da armadura.",
            "Crie a armadura com add_armature antes de ligar a malha.",
        )
    arm = _lookup(arm_name)
    if arm.type != "ARMATURE":
        raise ToolError(
            "INVALID_PARAM",
            f"{arm_name} é {arm.type}, não uma armadura.",
            'Use o nome devolvido por add_armature.',
        )
    raw_objects = args.get("objects", args.get("object"))
    if isinstance(raw_objects, str):
        names = [raw_objects]
    elif isinstance(raw_objects, list) and all(isinstance(name, str) for name in raw_objects):
        names = raw_objects
    else:
        meshes = sorted(
            obj.name
            for obj in scene.meshloom_objects()
            if obj.type == "MESH" and not obj.name.startswith("SN_Camera")
        )
        raise ToolError(
            "INVALID_PARAM",
            "objects precisa ser uma lista de malhas SN_*.",
            f"Malhas na cena: {', '.join(meshes[:12]) or 'nenhuma'}.",
        )
    if not 1 <= len(names) <= 64:
        raise ToolError("INVALID_PARAM", "objects precisa ter de 1 a 64 malhas.")
    mode = str(args.get("mode", "auto")).lower()
    if args.get("parts") is not None:
        mode = "rigid"
    if mode not in {"auto", "envelope", "empty", "rigid"}:
        raise ToolError(
            "INVALID_PARAM",
            'mode precisa ser "auto", "rigid", "envelope" ou "empty".',
            'Use "auto" para pele e roupa; "rigid" para robô e peça dura, um osso por peça; "envelope" quando a malha for irregular; "empty" para pintar pesos com python_exec.',
        )
    targets = []
    for name in names:
        obj = _lookup(name)
        if obj is arm:
            raise ToolError("INVALID_PARAM", "A armadura não pode ser ligada a si mesma.")
        if obj.type != "MESH":
            raise ToolError(
                "INVALID_PARAM",
                f"{name} é {obj.type}, não uma malha.",
                "Ligue apenas malhas (MESH) à armadura.",
            )
        targets.append(obj)
    follows = _rigid_parts(args.get("parts"), [o.name for o in targets], arm) if mode == "rigid" else {}
    before = scene.snapshot_state()
    bound = []
    fallbacks = 0
    for obj in targets:
        name = obj.name
        _strip_armature_bindings(obj)
        used = mode
        warning = ""
        if mode in {"auto", "envelope"}:
            try:
                bpy.ops.object.mode_set(mode="OBJECT")
            except RuntimeError:
                pass
            scene.select_only(obj)
            obj.select_set(True)
            arm.select_set(True)
            bpy.context.view_layer.objects.active = arm
            operator = "ARMATURE_AUTO" if mode == "auto" else "ARMATURE_ENVELOPE"
            try:
                bpy.ops.object.parent_set(type=operator)
            except RuntimeError as error:
                warning = str(error)
            if mode == "auto" and (warning or len(obj.vertex_groups) == 0):
                _strip_armature_bindings(obj)
                _bind_manual(obj, arm, envelope=True)
                used = "envelope"
                fallbacks += 1
                warning = warning or "os pesos automáticos não geraram grupos"
            elif not warning and len(obj.vertex_groups) == 0 and mode == "envelope":
                warning = "envelope sem grupos de vértices"
        else:
            if mode == "rigid":
                obj.vertex_groups.clear()
                obj.vertex_groups.new(name=follows[name]).add(range(len(obj.data.vertices)), 1.0, "REPLACE")
            _bind_manual(obj, arm, envelope=False)
        has_modifier = any(
            modifier.type == "ARMATURE" and modifier.object is arm
            for modifier in obj.modifiers
        )
        if not has_modifier:
            raise ToolError(
                "UNSUPPORTED",
                f"A malha {name} não recebeu a armadura.",
                "Verifique se a malha tem geometria e tente mode envelope.",
            )
        bound.append(
            {
                "object": name,
                "mode": used,
                "vertex_groups": len(obj.vertex_groups),
                "fallback": used != mode,
                "bone": follows.get(name),
                "warning": warning,
            }
        )
        scene.select_only(arm)
    bpy.context.view_layer.update()
    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()
    if follows:
        by_bone = {}
        for piece, bone in follows.items():
            by_bone.setdefault(bone, []).append(piece)
        groups = "; ".join(f"{bone} move {', '.join(pieces)}" for bone, pieces in by_bone.items())
    else:
        groups = ", ".join(f"{item['object']}: {item['vertex_groups']} grupos" for item in bound)
    summary = (
        f"{arm_name} ligada a {len(bound)} malha(s) no modo {mode}"
        + (f"; {fallbacks} caiu para envelope" if fallbacks else "")
        + f" ({groups})."
    )
    return {
        "summary": summary,
        "data": {
            "armature": arm_name,
            "mode": mode,
            "objects": bound,
            "fallback_count": fallbacks,
            "bones": [bone.name for bone in arm.data.bones],
        },
        "changed": changed,
    }


def _check_action_name(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ToolError(
            "INVALID_PARAM",
            "action_name inválido.",
            "Use SN_ + CamelCase, ex.: SN_Caminhada.",
        )
    action_name = value.strip()
    if action_name and not action_name.startswith("SN_"):
        action_name = "SN_" + action_name
    if action_name and not NAME_RE.match(action_name):
        raise ToolError(
            "INVALID_PARAM",
            "action_name inválido.",
            "Use SN_ + CamelCase, ex.: SN_Caminhada.",
        )
    return action_name or None


def _set_pose_channel(pbone, item, index):
    touched = []
    if item.get("rotation_deg") is not None:
        rotation = _vec(item["rotation_deg"], f"poses[{index}].rotation_deg")
        pbone.rotation_mode = "XYZ"
        pbone.rotation_euler = Euler([math.radians(value) for value in rotation], "XYZ")
        touched.append("rotation_euler")
    if item.get("location_m") is not None:
        pbone.location = Vector(_vec(item["location_m"], f"poses[{index}].location_m"))
        touched.append("location")
    if item.get("scale") is not None:
        pbone.scale = _vec(item["scale"], f"poses[{index}].scale", positive=True)
        touched.append("scale")
    return touched


def tool_pose_bone(args):
    _reject_unknown(
        args,
        {
            "armature",
            "bone",
            "poses",
            "rotation_deg",
            "location_m",
            "scale",
            "frame",
            "keyframe",
            "interpolation",
            "action_name",
            "clear",
        },
        'Ex.: {"armature":"SN_Rig","poses":[{"bone":"thigh.L","frame":1,"rotation_deg":[-25,0,0]}]}.',
    )
    arm_name = args.get("armature")
    if not isinstance(arm_name, str):
        raise ToolError("INVALID_PARAM", "armature precisa ser o nome SN_* da armadura.")
    arm = _lookup(arm_name)
    if arm.type != "ARMATURE":
        raise ToolError(
            "INVALID_PARAM",
            f"{arm_name} é {arm.type}, não uma armadura.",
            "Use o nome devolvido por add_armature.",
        )
    before = scene.snapshot_state()
    basis_before = {pbone.name: pbone.matrix_basis.copy() for pbone in arm.pose.bones}
    current = bpy.context.scene.frame_current
    if args.get("clear"):
        for pbone in arm.pose.bones:
            pbone.location = (0.0, 0.0, 0.0)
            pbone.rotation_mode = "XYZ"
            pbone.rotation_euler = (0.0, 0.0, 0.0)
            pbone.scale = (1.0, 1.0, 1.0)
        bpy.context.view_layer.update()
        after = scene.snapshot_state()
        changed = scene.diff_state(before, after)
        scene.bump()
        if _pose_moved(arm, basis_before):
            _mark_modified(changed, arm_name)
        return {
            "summary": f"{arm_name}: pose zerada em {len(arm.pose.bones)} ossos.",
            "data": {"armature": arm_name, "cleared": len(arm.pose.bones)},
            "changed": changed,
        }
    raw_poses = args.get("poses")
    if raw_poses is not None:
        if not isinstance(raw_poses, list) or not 1 <= len(raw_poses) <= 120:
            raise ToolError("INVALID_PARAM", "poses precisa ser uma lista de 1 a 120 poses.")
        items = raw_poses
    else:
        items = [
            {
                "bone": args.get("bone"),
                "frame": args.get("frame"),
                "rotation_deg": args.get("rotation_deg"),
                "location_m": args.get("location_m"),
                "scale": args.get("scale"),
                "keyframe": args.get("keyframe"),
            }
        ]
    interpolation = str(args.get("interpolation", "BEZIER")).upper()
    if interpolation not in ANIMATION_INTERPOLATION:
        raise ToolError(
            "INVALID_PARAM",
            f"interpolation precisa ser {sorted(ANIMATION_INTERPOLATION)}.",
        )
    action_name = _check_action_name(args.get("action_name"))
    if action_name is not None:
        taken = bpy.data.actions.get(action_name)
        current_action = arm.animation_data.action if arm.animation_data is not None else None
        if taken is not None and current_action is not taken:
            raise ToolError(
                "ACTION_EXISTS",
                f"Já existe uma ação chamada {action_name}.",
                "Escolha outro action_name; chaves no mesmo frame substituem as antigas.",
            )
    bone_names = [pbone.name for pbone in arm.pose.bones]
    parsed = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise ToolError("INVALID_PARAM", f"poses[{index}] precisa ser um objeto.")
        bone_name = item.get("bone")
        if not isinstance(bone_name, str):
            raise ToolError(
                "INVALID_PARAM",
                f"poses[{index}].bone precisa ser o nome de um osso.",
                f"Ossos: {', '.join(bone_names[:24])}.",
            )
        pbone = arm.pose.bones.get(bone_name)
        if pbone is None:
            raise ToolError(
                "BONE_NOT_FOUND",
                f"Osso {bone_name} não existe em {arm_name}.",
                f"Ossos: {', '.join(bone_names[:24])}.",
            )
        if not any(item.get(key) is not None for key in ("rotation_deg", "location_m", "scale")):
            raise ToolError(
                "INVALID_PARAM",
                f"poses[{index}] não informa rotation_deg, location_m nem scale.",
            )
        if item.get("rotation_deg") is not None:
            _vec(item["rotation_deg"], f"poses[{index}].rotation_deg")
        if item.get("location_m") is not None:
            _vec(item["location_m"], f"poses[{index}].location_m")
        if item.get("scale") is not None:
            _vec(item["scale"], f"poses[{index}].scale", positive=True)
        frame_raw = item.get("frame", args.get("frame"))
        frame = None
        if frame_raw is not None:
            frame = _int(frame_raw, f"poses[{index}].frame", 1, 100000)
        keyframe = item.get("keyframe")
        if keyframe is None:
            keyframe = args.get("keyframe", True)
        keyframe = bool(keyframe)
        if keyframe and frame is None:
            raise ToolError(
                "INVALID_PARAM",
                f"poses[{index}] tem keyframe mas não informa frame.",
                "Informe frame ou use keyframe:false para só posar sem gravar chave.",
            )
        parsed.append((pbone, item, frame, keyframe))
    touched_bones = []
    frames = []
    channels = set()
    keyed_bones = set()
    for index, (pbone, item, frame, keyframe) in enumerate(parsed):
        item_channels = _set_pose_channel(pbone, item, index)
        channels.update(item_channels)
        touched_bones.append(pbone.name)
        if keyframe:
            for channel in item_channels:
                pbone.keyframe_insert(data_path=channel, frame=frame, group=pbone.name)
            frames.append(frame)
            keyed_bones.add(pbone.name)
    action = arm.animation_data.action if arm.animation_data is not None else None
    if action_name is not None:
        if action is None:
            raise ToolError("UNSUPPORTED", "A animação não foi criada na armadura.")
        if action.name != action_name:
            taken = bpy.data.actions.get(action_name)
            if taken is not None and taken != action:
                raise ToolError(
                    "ACTION_EXISTS",
                    f"Já existe uma ação chamada {action_name}.",
                    "Escolha outro action_name.",
                )
            action.name = action_name
    if frames:
        bpy.context.scene.frame_start = min(bpy.context.scene.frame_start, min(frames))
        bpy.context.scene.frame_end = max(bpy.context.scene.frame_end, max(frames))
    if action is not None:
        for curve in _action_fcurves(action):
            if not any(f'"{name}"' in curve.data_path for name in keyed_bones):
                continue
            for point in curve.keyframe_points:
                point.interpolation = interpolation
    bpy.context.scene.frame_set(current)
    bpy.context.view_layer.update()
    after = scene.snapshot_state()
    changed = scene.diff_state(before, after)
    scene.bump()
    if _pose_moved(arm, basis_before):
        _mark_modified(changed, arm_name)
    action_info = ""
    if action is not None:
        start, end = action.frame_range
        action_info = f", ação {action.name} frames {int(start)}–{int(end)}"
    summary = (
        f"{arm_name}: {len(items)} pose(s) em {len(set(touched_bones))} osso(s)"
        + (f", {len(frames)} chave(s) {interpolation}" if frames else ", sem keyframe")
        + action_info
        + "."
    )
    return {
        "summary": summary,
        "data": {
            "armature": arm_name,
            "bones": sorted(set(touched_bones)),
            "frames": frames,
            "channels": sorted(channels),
            "interpolation": interpolation,
            "action": action.name if action is not None else None,
            "action_range": [round(action.frame_range[0], 1), round(action.frame_range[1], 1)]
            if action is not None
            else None,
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
    _mark_modified(changed, [item["object"] for item in moves if item["moved_m"] > 0.0])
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


def _headless_playback(action, loop):
    # Sem janela não há editor para tocar; quem avança o quadro é o laço do servidor.
    sc = bpy.context.scene
    if action == "play" and not scene.is_playing() and sc.frame_current >= sc.frame_end:
        sc.frame_set(sc.frame_start)
    scene.set_headless_playback(action == "play", loop)
    scene.bump()
    playing = scene.is_playing()
    return {
        "summary": (
            f"Reprodução {'em andamento' if playing else 'pausada'}; "
            f"frame {sc.frame_current} de {sc.frame_start}–{sc.frame_end}."
        ),
        "data": {
            "playing": playing,
            "loop": loop,
            "frame": sc.frame_current,
            "frame_start": sc.frame_start,
            "frame_end": sc.frame_end,
        },
        "changed": {"added": [], "modified": [], "removed": []},
    }


def tool_control_playback(args):
    action = str(args.get("action", "play")).lower()
    if action not in {"play", "pause"}:
        raise ToolError(
            "INVALID_PARAM",
            'action precisa ser "play" ou "pause".',
        )
    loop = args.get("loop", False)
    if not isinstance(loop, bool):
        raise ToolError("INVALID_PARAM", "loop precisa ser true ou false.")
    if action == "play" and args.get("from_frame") is not None:
        bpy.context.scene.frame_set(_int(args["from_frame"], "from_frame", 1, 100000))
    if bpy.app.background:
        return _headless_playback(action, loop)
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
        # O editor repete sozinho; o watch é o que corta a reprodução no último frame.
        if not loop:
            _arm_playback_watch(bpy.context.scene.frame_end)
    elif action == "play":
        # Alternar loop com a linha do tempo já rodando, sem blip visual.
        if loop:
            _stop_playback_watch()
        else:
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
            "loop": loop,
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


# ---------------------------------------------------------------- higiene de malha
#
# analyze_mesh e refine_mesh existem porque o personagem era declarado pronto com a malha
# suja. Medido em .probe/mesh-quality/defect_cal.log e defect_where.log: SN_Corpo_rosto sai
# do add_face com 189 arestas abertas, UMA ILHA ÓRFÃ DE 8 VÉRTICES, 8 faces menores que a
# distância de merge e 24 vértices duplicados a 0,052 mm (17 a 0,042 mm), e nada na cena dizia
# isso ao agente. Os limiares abaixo saem dessas contagens.
#
# A literatura de bpy (Meshy/Blender-3D-Print-Toolbox e os recipes que circulam) não vale
# literal no 5.2, e cada desvio aqui é medido, não presumido:
#   - bmesh.ops.* pede o BMesh POSICIONAL (bm= levou TypeError — shapekey_ops.log)
#   - bmesh.ops.delete não tem mais "VERT_UNLINKED" (só VERTS/EDGES/FACES/… — shapekey_ops.log)
#   - bpy.ops.mesh.dissolve_degenerate usa threshold=, não dist= (ops_api.log)
#   - bpy.ops.mesh.tri_to_quad não existe; o nome é tris_convert_to_quads (ops_api.log)
#   - Vector.distance_to também sumiu do 5.2 (refine_verify.log)
#   - remove_doubles/dissolve_degenerate/fill_holes trabalham sobre a SELEÇÃO: chamados com a
#     malha deselecionada eles respondem "Removed 0 vertices" sem erro (refine_verify.log)
#   - KeyBlock.data aceita foreach_get (keysig_perf.log), então a assinatura dos shape keys é
#     exata sobre os 52 mil vértices; amostrar de 8 em 8 mentia 20× mais desvio que a soma
#     cheia no mesmo refine (8,28% vs 0,41%, sigsample_proof.log)
# A 8e-5 (0,042 mm no busto de 0,52 m) vem da varredura de merge_sweep.log: a 0,052 mm o merge
# tirava os 24 duplicados mas CRIAVA 1 aresta não-manifold (keysig_perf.log: multi 0→1);
# a 0,042 mm tira 17 e deixa multi 0. Os 7 restantes estão mais longe que a régua, então o
# analyze_mesh depois do merge fecha com 0 duplicados.
MESH_MERGE_FACTOR = 8e-5
# Teto em fração da diagonal: a 0,5% de 0,52 m já são 2,6 mm, e colar 2,6 mm no rosto fecha o
# lábio (defect_cal: 3721 duplicados a 0,1% da diagonal no busto).
MESH_MERGE_MAX_FACTOR = 5e-3
# O corpo procedural tem 3 cascas (1834, 1834 e 802 vértices) e elas são intencionais; a regra
# só condena ilha pequena, por isso o piso é em vértices e não "tudo menos a maior".
MESH_ISLAND_VERTS = 16
# 40° é o default que o próprio operador declara no 5.2 (face_threshold e shape_threshold =
# 0,6981316804885864 rad — tri2quad.log). Não é o ângulo que decide se a op serve: a grade de
# triângulos coplanares converte inteira de 5° para cima, e a cara do addon não converte nenhum
# dos 136 triângulos nem a 89° (são leque de polo e borda de costura, não par coplanar).
MESH_QUAD_ANGLE = 40.0
# A ordem é a de .probe/mesh-quality/keysig_perf.log: merge → ilha → degenerada. Passar
# dissolve_degenerate antes do drop_islands muda quantas faces do respingo sobram e, com elas,
# os números que a régua licenceia.
MESH_REFINE_DEFAULT = ("merge_doubles", "drop_islands", "dissolve_degenerate")
MESH_REFINE_OPS = MESH_REFINE_DEFAULT + (
    "delete_loose",
    "recalc_normals",
    "tris_to_quads",
    "fill_holes",
    "auto_smooth",
    "smooth",
)


def _mesh_diag(bm):
    if not bm.verts:
        return 0.0
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    for vert in bm.verts:
        for axis in range(3):
            value = vert.co[axis]
            if value < lo[axis]:
                lo[axis] = value
            if value > hi[axis]:
                hi[axis] = value
    return sum((hi[axis] - lo[axis]) ** 2 for axis in range(3)) ** 0.5


def _mesh_islands(bm, max_verts):
    """Componentes conectados por DFS. Devolve os tamanhos e os índices de vértice das ilhas
    menores que a maior — ilha grande não é defeito, é casca que o agente pediu."""
    seen = set()
    groups = []
    for start in bm.verts:
        if start.index in seen:
            continue
        stack = [start]
        group = []
        while stack:
            cur = stack.pop()
            if cur.index in seen:
                continue
            seen.add(cur.index)
            group.append(cur.index)
            for edge in cur.link_edges:
                other = edge.other_vert(cur)
                if other.index not in seen:
                    stack.append(other)
        groups.append(group)
    sizes = sorted((len(group) for group in groups), reverse=True)
    doomed = []
    if len(groups) > 1:
        groups.sort(key=len, reverse=True)
        doomed = [
            index
            for group in groups[1:]
            if len(group) <= max_verts
            for index in group
        ]
    return sizes, doomed


def _mesh_health(obj, dist, max_verts=MESH_ISLAND_VERTS):
    """A régua. Conta no mesh-BASE: é nele que refine_mesh mexe, e nenhum objeto da coleção
    hoje tem modificador (medido: corpo, rosto, cabelo e caixa fecham com modifiers 0)."""
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    size = _mesh_diag(bm)
    open_edges = sum(1 for edge in bm.edges if edge.is_boundary)
    free_edges = sum(1 for edge in bm.edges if not edge.link_faces)
    multi_edges = sum(1 for edge in bm.edges if len(edge.link_faces) > 2)
    degenerate = sum(1 for face in bm.faces if face.calc_area() <= dist * dist)
    tris = sum(1 for face in bm.faces if len(face.verts) == 3)
    ngons = sum(1 for face in bm.faces if len(face.verts) > 4)
    loose_verts = sum(1 for vert in bm.verts if not vert.link_faces)
    sizes, doomed = _mesh_islands(bm, max_verts)
    doomed_islands = sum(1 for group in sizes[1:] if group <= max_verts)
    volume = bm.calc_volume(signed=True) if bm.faces else 0.0
    probe = bmesh.new()
    probe.from_mesh(me)
    before = len(probe.verts)
    bmesh.ops.remove_doubles(probe, verts=probe.verts[:], dist=dist)
    duplicates = before - len(probe.verts)
    probe.free()
    bm.free()
    keys = len(me.shape_keys.key_blocks) if me.shape_keys else 0
    return {
        "verts": len(me.vertices),
        "faces": len(me.polygons),
        "diag_m": round(size, 5),
        "dist_m": round(dist, 7),
        "tris": tris,
        "ngons": ngons,
        "open_edges": open_edges,
        "free_edges": free_edges,
        "multi_edges": multi_edges,
        "degenerate_faces": degenerate,
        "duplicates": duplicates,
        "loose_verts": loose_verts,
        # cascas contadas, não fundidas: as 3 do corpo procedural (1834, 1834, 802) são intencionais
        "islands": len(sizes),
        "island_sizes": sizes,
        "doomed_islands": doomed_islands,
        "doomed_island_verts": len(doomed),
        "volume_m3": round(volume, 6),
        "inside_out": bool(open_edges == 0 and free_edges == 0 and volume < 0),
        "uv_layers": len(me.uv_layers),
        "shape_keys": keys,
        "vertex_groups": len(obj.vertex_groups),
        "modifiers": len(obj.modifiers),
    }


def _tri_count(me):
    """Quantos triângulos a malha tem, sem passar por bmesh: é a conta que o refine devolve
    para o agente ver se tris_to_quads de fato converteu (o operador não diz)."""
    return sum(1 for poly in me.polygons if len(poly.vertices) == 3)


def _p(count, one, many):
    """"1 face degenerada" / "8 faces degeneradas" — o adjetivo concorda com a contagem,
    então os dois gêneros vêm escritos junto do substantivo."""
    return "%d %s" % (count, one if count == 1 else many)


def _mesh_issues(health):
    """O que é defeito e o que é escolha de projeto — as 189 bordas do rosto são a boca que
    _face_cut_mouth abre, não um buraco: por isso só contam quando a malha não tem shape
    keys (malha com visema tem costura de lábio e narina de propósito)."""
    out = []
    if health["multi_edges"]:
        out.append(_p(health["multi_edges"], "aresta", "arestas") + " não-manifold")
    if health["free_edges"]:
        out.append(_p(health["free_edges"], "aresta solta", "arestas soltas"))
    if health["degenerate_faces"]:
        out.append(
            _p(health["degenerate_faces"], "face degenerada", "faces degeneradas")
            + " (< %.4f mm de lado)" % (health["dist_m"] * 1000.0)
        )
    if health["duplicates"]:
        out.append(
            _p(health["duplicates"], "vértice duplicado", "vértices duplicados")
            + " a %.3f mm" % (health["dist_m"] * 1000.0)
        )
    if health["doomed_island_verts"]:
        out.append(
            _p(health["doomed_islands"], "ilha órfã", "ilhas órfãs")
            + " (" + _p(health["doomed_island_verts"], "vértice", "vértices") + ")"
        )
    if health["loose_verts"]:
        out.append(_p(health["loose_verts"], "vértice sem face", "vértices sem face"))
    if health["inside_out"]:
        out.append("fechado mas com volume negativo — normais para dentro")
    if health["open_edges"] and not health["shape_keys"]:
        out.append(
            _p(health["open_edges"], "borda aberta", "bordas abertas")
            + " (buraco, não costura)"
        )
    if not health["uv_layers"]:
        out.append("sem mapa UV")
    return out


def _mesh_redo(health):
    ops = []
    if health["duplicates"]:
        ops.append("merge_doubles")
    if health["loose_verts"] or health["free_edges"]:
        ops.append("delete_loose")
    if health["doomed_island_verts"]:
        ops.append("drop_islands")
    if health["degenerate_faces"]:
        ops.append("dissolve_degenerate")
    if health["inside_out"]:
        ops.append("recalc_normals")
    # Medido em tri2quad.log: a grade 100% tri perde todos os 32 triângulos a 40°, mas a esfera
    # (64 de 512 faces) e a cara do addon (136 de 51887) não convertem nenhum par nem a 89° —
    # triângulo de polo e de borda de costura não é par coplanar. Prometer a op fora da malha
    # majoritariamente tri é apontar o agente para um operador que volta {'FINISHED'} sem nada.
    if health["faces"] and health["tris"] * 2 >= health["faces"]:
        ops.append("tris_to_quads")
    return ops


def _mesh_dist(obj, factor):
    """A distância de merge que a régua usa: fração da diagonal da caixa, com teto. O teto é
    o ponto — a 0,5% de 0,52 m já são 2,6 mm, e colar 2,6 mm no rosto fecha o lábio."""
    me = obj.data
    if not me.vertices:
        return factor
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    for vert in me.vertices:
        for axis in range(3):
            value = vert.co[axis]
            if value < lo[axis]:
                lo[axis] = value
            if value > hi[axis]:
                hi[axis] = value
    size = sum((hi[axis] - lo[axis]) ** 2 for axis in range(3)) ** 0.5
    return max(1e-6, min(size * factor, size * MESH_MERGE_MAX_FACTOR))


def tool_analyze_mesh(args):
    name = _check_name(args.get("object"))
    obj = _lookup(name)
    if obj.type != "MESH" or obj.data is None or not obj.data.polygons:
        raise ToolError("INVALID_PARAM", f"{name} não é um mesh com faces.")
    factor = args.get("merge_factor", MESH_MERGE_FACTOR)
    if isinstance(factor, bool) or not isinstance(factor, (int, float)) or not (
        1e-6 <= factor <= 1e-2
    ):
        raise ToolError(
            "INVALID_PARAM",
            "merge_factor precisa ser número entre 0,000001 e 0,01.",
            "Padrão 0,00008: é a fração da diagonal que pega os duplicados sem colar traço.",
        )
    max_verts = args.get("max_island_verts", MESH_ISLAND_VERTS)
    if isinstance(max_verts, bool) or not isinstance(max_verts, int) or not (
        1 <= max_verts <= 4096
    ):
        raise ToolError("INVALID_PARAM", "max_island_verts precisa ser inteiro entre 1 e 4096.")
    health = _mesh_health(obj, _mesh_dist(obj, factor), max_verts)
    issues = _mesh_issues(health)
    redo = _mesh_redo(health)
    summary = "%s: %d faces · %s · %s" % (
        name,
        health["faces"],
        "malha limpa" if not issues else " | ".join(issues),
        ('refine_mesh {"object": "%s", "ops": %s}' % (name, json.dumps(redo)))
        if redo
        else "nada a refinar",
    )
    return {
        "summary": summary,
        "data": {"object": name, "issues": issues, "redo": redo, **health},
        "changed": {"added": [], "modified": [], "removed": []},
        "warnings": [] if not issues else [
            "analyze_mesh achou defeitos; refine_mesh limpa antes de exportar"
        ],
    }


def _key_signature(me):
    """A assinatura de cada shape key: (soma, pico) do deslocamento |chave − base| sobre
    TODOS os vértices. Amostrar "de 8 em 8" — a primeira versão — não vale: remove_doubles
    reordena a malha, a amostra cai em outros vértices e o desvio medido era ~20× o real
    (no refine do rosto de produção: 8,28% na chave mais sensível contra 0,41% da soma
    cheia, sigsample_proof.log). Somando o conjunto todo o resultado não depende da ordem
    dos índices, e o foreach_get fecha as 11 chaves do busto em 0,15 s (keysig_perf.log)."""
    out = {}
    count = len(me.vertices)
    if not me.shape_keys or not count:
        return out
    blocks = me.shape_keys.key_blocks
    if _np is not None:
        flat = _np.empty(count * 3, dtype=_np.float64)
        me.vertices.foreach_get("co", flat)
        base = flat.reshape(count, 3)
        for block in blocks:
            if len(block.data) != count:
                out[block.name] = None
                continue
            data = _np.empty(count * 3, dtype=_np.float64)
            block.data.foreach_get("co", data)
            delta = _np.linalg.norm(data.reshape(count, 3) - base, axis=1)
            out[block.name] = (round(float(delta.sum()), 6), round(float(delta.max()), 7))
        return out
    verts = [vert.co[:] for vert in me.vertices]
    for block in blocks:
        if len(block.data) != count:
            out[block.name] = None
            continue
        total = 0.0
        peak = 0.0
        for index in range(count):
            key = block.data[index].co
            dx = key[0] - verts[index][0]
            dy = key[1] - verts[index][1]
            dz = key[2] - verts[index][2]
            delta = (dx * dx + dy * dy + dz * dz) ** 0.5
            total += delta
            if delta > peak:
                peak = delta
        out[block.name] = (round(total, 6), round(peak, 7))
    return out


def _edit_apply(obj, runner, select):
    """Uma sessão de edit mode com a seleção que o operador espera. Os três ops de topologia
    do 5.2 trabalham SOBRE a seleção — com a malha deselecionada eles respondem "Removed 0
    vertices" e voltam ok (refine_verify.log), então o no-op silencioso é o defeito a evitar.
    Quem apaga ilha quer mesa vazia: seleção herda da sessão anterior e o delete come o busto
    inteiro (medido em refine_verify1.log — 51965 vértices viraram 0)."""
    if obj.name not in bpy.context.view_layer.objects:
        raise ToolError("CONTEXT_LOST", f"{obj.name} não está no view layer atual.")
    scene.select_only(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        bpy.ops.mesh.select_all(action="SELECT" if select else "DESELECT")
        runner()
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    obj.data.update()


def tool_refine_mesh(args):
    name = _check_name(args.get("object"))
    obj = _lookup(name)
    if obj.type != "MESH" or obj.data is None or not obj.data.polygons:
        raise ToolError("INVALID_PARAM", f"{name} não é um mesh com faces.")
    ops = args.get("ops")
    if ops is None:
        ops = list(MESH_REFINE_DEFAULT)
    if not isinstance(ops, (list, tuple)) or not ops:
        raise ToolError(
            "INVALID_PARAM",
            "ops precisa de uma lista de operações.",
            "Opções: " + ", ".join(MESH_REFINE_OPS) + ".",
        )
    for op in ops:
        if op not in MESH_REFINE_OPS:
            raise ToolError(
                "INVALID_PARAM",
                f"op inválida: {op!r}.",
                "Opções: " + ", ".join(MESH_REFINE_OPS) + ".",
            )
    factor = args.get("merge_factor", MESH_MERGE_FACTOR)
    if isinstance(factor, bool) or not isinstance(factor, (int, float)) or not (
        1e-6 <= factor <= 1e-2
    ):
        raise ToolError("INVALID_PARAM", "merge_factor precisa ser número entre 0,000001 e 0,01.")
    max_verts = args.get("max_island_verts", MESH_ISLAND_VERTS)
    if isinstance(max_verts, bool) or not isinstance(max_verts, int) or not (
        1 <= max_verts <= 4096
    ):
        raise ToolError("INVALID_PARAM", "max_island_verts precisa ser inteiro entre 1 e 4096.")
    quad_angle = args.get("quad_angle_deg", MESH_QUAD_ANGLE)
    if isinstance(quad_angle, bool) or not isinstance(quad_angle, (int, float)) or not (
        1 <= quad_angle <= 89
    ):
        raise ToolError("INVALID_PARAM", "quad_angle_deg precisa ser número entre 1 e 89.")
    smooth_angle = args.get("smooth_angle_deg", 30.0)
    if isinstance(smooth_angle, bool) or not isinstance(smooth_angle, (int, float)) or not (
        1 <= smooth_angle <= 179
    ):
        raise ToolError("INVALID_PARAM", "smooth_angle_deg precisa ser número entre 1 e 179.")
    sides = args.get("max_hole_sides", 8)
    if isinstance(sides, bool) or not isinstance(sides, int) or not (0 <= sides <= 32):
        raise ToolError("INVALID_PARAM", "max_hole_sides precisa ser inteiro entre 0 e 32.")
    me = obj.data
    keys = len(me.shape_keys.key_blocks) if me.shape_keys else 0
    if "fill_holes" in ops and keys:
        raise ToolError(
            "UNSUPPORTED",
            f"{name} tem {keys} shape keys: as bordas abertas dele são a boca que "
            "_face_cut_mouth abre (medido no rosto: 189 arestas, todas no plano do lábio). "
            "fill_holes cola o lábio e mata o lip-sync.",
            "Omita fill_holes — refine_mesh com merge_doubles, dissolve_degenerate e "
            "drop_islands limpa o rosto sem fechar nada.",
        )
    if "smooth" in ops and keys:
        raise ToolError(
            "UNSUPPORTED",
            f"{name} tem {keys} shape keys: mover a base desloca o encaixe da gola medido "
            "na #112 junto com todos os visemas.",
            "Use auto_smooth (só sombra) ou refine num mesh sem chaves.",
        )
    dist = _mesh_dist(obj, factor)
    before = _mesh_health(obj, dist, max_verts)
    signature = _key_signature(me)
    # Cada op de topologia só roda se a régua da ENTRADA acha o defeito dele. Recontar entre
    # ops custaria ~0,45 s por chamada e não mudaria a decisão; sem o gate o
    # dissolve_degenerate come uma face a cada chamada mesmo na malha limpa (medido em
    # nogate_proof.log: 51860→51859→51858 na malha que o próprio default acabou de limpar)
    # e o agente entraria em laço chamando refine_mesh num mesh que já está pronto.
    gates = {
        "merge_doubles": before["duplicates"],
        "dissolve_degenerate": before["degenerate_faces"],
        "delete_loose": before["loose_verts"] or before["free_edges"],
        "drop_islands": before["doomed_island_verts"],
    }
    applied = []
    for op in ops:
        if not gates.get(op, True):
            applied.append("%s: nada a fazer" % op)
            continue
        note = ""
        if op == "merge_doubles":
            _edit_apply(obj, lambda: bpy.ops.mesh.remove_doubles(threshold=dist), True)
        elif op == "dissolve_degenerate":
            _edit_apply(obj, lambda: bpy.ops.mesh.dissolve_degenerate(threshold=dist), True)
        elif op == "delete_loose":
            _edit_apply(
                obj,
                lambda: bpy.ops.mesh.delete_loose(use_verts=True, use_edges=True, use_faces=False),
                True,
            )
        elif op == "drop_islands":
            # Recondena a cada chamada de op: remove_doubles mexe nos índices de vértice, e
            # uma lista pega antes do merge apontaria para outros vértices.
            indices = _island_indices(obj, max_verts)
            if not indices:
                applied.append("drop_islands: nenhuma ilha pequena")
                continue

            def drop(indices=indices):
                bm = bmesh.from_edit_mesh(me)
                bm.verts.ensure_lookup_table()
                for index in indices:
                    bm.verts[index].select = True
                bmesh.update_edit_mesh(me)
                bpy.ops.mesh.delete(type="VERT")
                bm.free()

            _edit_apply(obj, drop, False)
            note = ": %d vértices" % len(indices)
        elif op == "recalc_normals":
            _edit_apply(obj, lambda: bpy.ops.mesh.normals_make_consistent(inside=False), True)
        elif op == "tris_to_quads":
            tri_before = _tri_count(me)
            _edit_apply(
                obj,
                lambda: bpy.ops.mesh.tris_convert_to_quads(
                    face_threshold=math.radians(quad_angle),
                    shape_threshold=math.radians(quad_angle),
                ),
                True,
            )
            tri_after = _tri_count(me)
            # O operador responde {'FINISHED'} também quando não junta nada (tri2quad.log),
            # então o que vai no resultado é a contagem, não a expectativa.
            note = (": %d triângulos intactos a %.0f°" % (tri_after, quad_angle)
                    if tri_after == tri_before
                    else ": %d → %d triângulos" % (tri_before, tri_after))
        elif op == "fill_holes":
            _edit_apply(obj, lambda: bpy.ops.mesh.fill_holes(sides=sides), True)
        elif op == "auto_smooth":
            _edit_apply(
                obj,
                lambda: bpy.ops.mesh.set_sharpness_by_angle(
                    angle=math.radians(smooth_angle), extend=False
                ),
                True,
            )
        elif op == "smooth":
            _edit_apply(
                obj,
                lambda: bpy.ops.mesh.vertices_smooth_laplacian(
                    repeat=2, lambda_factor=0.5, preserve_volume=True
                ),
                True,
            )
        applied.append(op + note)
    after = _mesh_health(obj, dist, max_verts)
    drift = _key_signature(me)
    worst_pct = 0.0
    worst_mm = 0.0
    lost = []
    for key_name, value in signature.items():
        now = drift.get(key_name)
        if value is None or now is None:
            lost.append(key_name)
            continue
        if value[0] > 1e-6:
            worst_pct = max(worst_pct, abs(now[0] - value[0]) / value[0])
        # o pico é a grandeza física: quantos milímetros um vértice do viseme saiu de lugar.
        # Basis tem soma zero, então só o pico responde por ele.
        worst_mm = max(worst_mm, abs(now[1] - value[1]) * 1000.0)
    scene.bump()
    counts = ("multi_edges", "free_edges", "degenerate_faces", "duplicates",
              "loose_verts", "doomed_island_verts")
    closed = [key for key in counts if after[key] < before[key]]
    created = [key for key in counts if after[key] > before[key]]
    notes = []
    if closed:
        notes.append("limpo " + ", ".join(closed))
    if before["inside_out"] and not after["inside_out"]:
        notes.append("normais viradas para fora")
    # fill_holes fecha buraco sem limpar defeito nenhum: os vértices são os mesmos e a face
    # nova não entra em nenhuma das seis contagens de `counts`. Medido na caixa furada
    # (prod_tools.log): 4 bordas abertas → 0 e 5 → 6 faces, e o resumo dizia "nada mudou" —
    # a mesma classe de silêncio que o tris_to_quads respondia {'FINISHED'} sem contar.
    if after["open_edges"] < before["open_edges"]:
        notes.append("bordas abertas %d→%d" % (before["open_edges"], after["open_edges"]))
    if not notes:
        if applied and all("nada a fazer" in entry for entry in applied):
            notes.append("nada havia a fazer")
        elif any(entry.startswith("auto_smooth") for entry in applied):
            # auto_smooth escreve em aresta viva, não em malha: medido no rosto, 51940→51940
            # vértices, 51860→51860 faces e 0,000 mm no pior vértice de viseme.
            notes.append("arestas vivas por ângulo, malha intacta")
        elif any(entry.split(":")[0] == "smooth" for entry in applied):
            # smooth move posições e nenhuma contagem; dizer "nada mudou" seria negar o
            # próprio efeito que pediram.
            notes.append("posições suavizadas, contagem intacta")
        else:
            notes.append("nada mudou")
    summary = (
        f"{name} refinado ({', '.join(ops)}): {before['verts']}→{after['verts']} vértices, "
        f"{before['faces']}→{after['faces']} faces, "
        + ", ".join(notes)
        + (
            f"; visemas desviaram no máximo {worst_mm:.3f} mm"
            if keys
            else ""
        )
        + f". Restam: {' | '.join(_mesh_issues(after)) or 'malha limpa'}."
    )
    warnings = []
    if keys:
        warnings.append(
            "shape keys preservados: %d chaves, pico de deslocamento %.3f mm "
            "(soma das chaves variou %.2f%%)" % (keys, worst_mm, worst_pct * 100)
        )
    if lost:
        warnings.append(
            "%d shape keys perderam a correspondência com a malha: %s"
            % (len(lost), ", ".join(lost))
        )
    if created:
        warnings.append(
            "os ops AUMENTARAM %s — refaça analyze_mesh antes de exportar"
            % ", ".join("%s %d→%d" % (key, before[key], after[key]) for key in created)
        )
    if after["open_edges"] and not keys:
        warnings.append(
            "%d bordas abertas continuam — fill_holes fecharia, mas é escolha de forma"
            % after["open_edges"]
        )
    return {
        "summary": summary,
        "data": {
            "object": name,
            "ops": list(ops),
            "dist_mm": round(dist * 1000.0, 4),
            "before": before,
            "after": after,
            "closed": closed,
            "created": created,
            "shape_keys": keys,
            "key_peak_delta_mm": round(worst_mm, 4),
            "key_sum_drift_pct": round(worst_pct * 100.0, 4),
            "keys_lost": lost,
            "applied": applied,
        },
        "changed": {"added": [], "modified": [obj.name], "removed": []},
        "warnings": warnings,
    }


def _island_indices(obj, max_verts):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    indices = _mesh_islands(bm, max_verts)[1]
    bm.free()
    return indices


HANDLERS = {
    "scene_digest": tool_scene_digest,
    "add_primitive": tool_add_primitive,
    "set_transform": tool_set_transform,
    "delete_object": tool_delete_object,
    "create_material": tool_create_material,
    "assign_material": _each_object(tool_assign_material),
    "uv_unwrap": _each_object(tool_uv_unwrap),
    "group_objects": tool_group_objects,
    "import_model": tool_import_model,
    "set_shading": tool_set_shading,
    "capture_viewport": tool_capture_viewport,
    "add_camera": tool_add_camera,
    "add_light": tool_add_light,
    "set_light": tool_set_light,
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
    "add_body": tool_add_body,
    "add_hair": tool_add_hair,
    "add_armature": tool_add_armature,
    "bind_armature": tool_bind_armature,
    "pose_bone": tool_pose_bone,
    "add_rigid_body": tool_add_rigid_body,
    "bake_physics": tool_bake_physics,
    "add_modifier": tool_add_modifier,
    "add_face": tool_add_face,
    "set_face_pose": tool_set_face_pose,
    "lip_sync_face": tool_lip_sync_face,
    "inspect_face": tool_inspect_face,
    "analyze_mesh": tool_analyze_mesh,
    "refine_mesh": tool_refine_mesh,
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
    "add_body",
    "add_hair",
    "add_armature",
    "bind_armature",
    "pose_bone",
    "add_rigid_body",
    "add_modifier",
    "bake_physics",
    "add_face",
    "set_face_pose",
    "lip_sync_face",
    "refine_mesh",
    "add_camera",
    "add_light",
    "set_light",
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
                        "pattern": NAME_PATTERN,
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
                            "pattern": NAME_PATTERN,
                        },
                        "description": "Nomes SN_* exatos das peças, como no digest.",
                    },
                    "mode": {
                        "enum": ["join", "parent"],
                        "description": "join funde as malhas num único objeto; parent mantém as peças e as fixa sob o root. Padrão: join.",
                    },
                    "name": {
                        "type": "string",
                        "pattern": NAME_PATTERN,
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
                        "pattern": MAT_NAME_PATTERN,
                        "description": "Nome do material, ex.: SN_Mat_Madeira.",
                    },
                    "base_color": {
                        "type": "string",
                        "pattern": "^#[0-9A-Fa-f]{6}$",
                        "description": "Cor em hex, ex.: #8B5A2B. Tinge textura baixada; #FFFFFF não.",
                    },
                    "preset": {
                        "enum": [
                            "fabric",
                            "wood",
                            "leather",
                            "metal",
                            "glass",
                            "plastic",
                            "skin",
                            "hair",
                            "custom",
                        ],
                        "description": (
                            'skin = pele humana (subsurface + poros + rugosidade que '
                            'varia; é o único preset de pele, o catálogo não tem '
                            'textura de pele). hair = cabelo mecha a mecha (anisotropia '
                            '+ coat). Nenhum outro preset serve para gente.'
                        ),
                    },
                    "roughness": {"type": "number", "minimum": 0, "maximum": 1},
                    "metallic": {"type": "number", "minimum": 0, "maximum": 1},
                    "sheen": {"type": "number", "minimum": 0, "maximum": 1},
                    "subsurface": {
                        "type": "number",
                        "minimum": 0,
                        "maximum": 1,
                        "description": "Peso de subsurface. Pele: 0,2 a 0,35.",
                    },
                    "specular": {
                        "type": "number",
                        "minimum": 0,
                        "maximum": 1,
                        "description": "Nível especular (IOR). Pele 0,42, cabelo 0,6.",
                    },
                    "coat": {
                        "type": "number",
                        "minimum": 0,
                        "maximum": 1,
                        "description": "Camada de verniz. Cabelo brilhante 0,3 a 0,5.",
                    },
                    "anisotropic": {
                        "type": "number",
                        "minimum": 0,
                        "maximum": 1,
                        "description": "Alongamento do reflexo (fio de cabelo).",
                    },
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
                    "object": {"type": ["string", "array"], "description": "Nome SN_* ou lista de nomes."},
                    "material": {
                        "type": "string",
                        "pattern": MAT_NAME_PATTERN,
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
                    "object": {"type": ["string", "array"], "description": "Nome SN_* ou lista de nomes."},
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
            "description": "Move a linha do tempo para frame e, opcionalmente, define o fps e a faixa de reprodução. Para conferir um frame (boca aberta, pose, assentamento) use só frame; frame_start/frame_end servem para ajustar a timeline e não podem colapsar a faixa nem deixar a animação inteira fora dela.",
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
                        "pattern": NAME_PATTERN,
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_body",
            "description": (
                "Cria um corpo humano bípede CONTÍNUO numa única malha proporcional (tronco, "
                "bacia, braços, mãos, pernas, pés e pescoço), já com material de pele de "
                "subsurface. É a tool de gente: nunca empixe cubos e esferas para formar um "
                "personagem. height_m é a altura total, do chão ao topo da cabeça (padrão 1,75). "
                "head true (padrão) traz um crânio liso, para personagem estilizado; "
                "head false deixa o pescoço aberto para receber add_face, que é o caminho do "
                "rosto realista — nunca deixe duas cabeças na cena. Devolve landmarks_m "
                "(hips, chest, neck_top, top, face_base, punhos) e face_scale: com head false "
                "chame add_face {\"target\":\"<este corpo>\"} — a base e a escala do busto "
                "saem da medida do pescoço nesta malha, e é assim que o topo da cabeça fecha "
                "em height_m. Passe o mesmo height_m ao add_armature. Depois rigue: "
                "add_armature com object, bind_armature, pose_bone."
            ),
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "name": {
                        "type": "string",
                        "pattern": NAME_PATTERN,
                        "description": "Padrão: SN_Corpo único.",
                    },
                    "height_m": {
                        "type": "number",
                        "minimum": BODY_MIN_HEIGHT,
                        "maximum": BODY_MAX_HEIGHT,
                        "description": "Altura total do personagem em metros, chão ao topo da cabeça. Padrão: 1,75.",
                    },
                    "location_m": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "number"},
                        "description": "Ponto no chão onde o corpo fica em pé (a sola dos pés). Padrão: (0, 0, 0).",
                    },
                    "rotation_deg": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "number"},
                        "description": "Rotação em graus. O corpo nasce olhando para -Y; girar com isto, não com set_transform.",
                    },
                    "head": {
                        "type": "boolean",
                        "description": "true (padrão) inclui crânio liso; false para completar com add_face.",
                    },
                    "skin_color": {
                        "type": "string",
                        "pattern": "^#[0-9A-Fa-f]{6}$",
                        "description": "Hex sRGB da pele, ex.: #E0B8A8 ou #8D5B3B. Ignorado se SN_Mat_Pele já existir.",
                    },
                    "subdivision": {
                        "type": "integer",
                        "minimum": 0,
                        "maximum": BODY_MAX_SUBDIVISION,
                        "description": (
                            "Níveis de subdivisão aplicados ao corpo. Padrão: "
                            f"{BODY_DEFAULT_SUBDIVISION}; use 3 em close-up do corpo."
                        ),
                    },
                    "parent": {"type": ["string", "null"]},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_hair",
            "description": (
                "Única tool de cabelo. Cria SN_Cabelo como uma casca contínua sobre o crânio "
                "MEDIDO na malha do target (topo da cabeça, nuca e orelhas saem da geometria "
                "real, não de uma altura chutada), já com o material anisotrópico de mecha a "
                "mecha. É o que usar para cabelo: add_face e add_body não criam fio nenhum, e "
                "esfera achatada ou caixa em cima da cabeça não é cabelo. length_m é contado do topo da cabeça "
                "até a ponta da mecha (0,45 = no ombro, 1,2 = cintura); coverage é a linha do "
                "cabelo (1 = cabeça cheia, 0,35 = entrada capilar/reduzida) e nunca cobre a "
                "testa abaixo da sobrancelha; volume é o quanto o cabelo sai do crânio (0 liso, "
                "1 afro); curl é a onda da mecha; strands são as mechas ao redor da cabeça; "
                "part é a risca da partição. A mecha não cai na frente da orelha: o rosto fica "
                "livre e o comprimento passa ao lado da cara e por trás do ombro. O cabelo fica "
                "filiado ao target — e ao osso da cabeça, se a malha já estiver ligada a uma "
                "armadura — então girar a cabeça leva o cabelo junto. Se já existir "
                "SN_Mat_Cabelo, a cor pedida é aplicada nele em vez de criar material duplicado. "
                "Para mudar o estilo, delete_object no cabelo e chame de novo; não repita a "
                "criação com o mesmo name."
            ),
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["target"],
                "properties": {
                    "name": {
                        "type": "string",
                        "pattern": NAME_PATTERN,
                        "description": "Padrão: SN_Cabelo único.",
                    },
                    "target": {
                        "type": "string",
                        "description": "Objeto que tem a cabeça: o corpo do add_body (head:true) ou o busto do add_face.",
                    },
                    "length_m": {
                        "type": "number",
                        "minimum": HAIR_MIN_LENGTH,
                        "maximum": HAIR_MAX_LENGTH,
                        "description": (
                            "Distância do topo da cabeça até a ponta da mecha, em metros: "
                            "0,25 = curto, 0,45 = no ombro, 0,8 = nas costas, 1,2 = cintura. "
                            "Padrão: 0,30 (na altura do queixo)."
                        ),
                    },
                    "coverage": {
                        "type": "number",
                        "minimum": 0.35,
                        "maximum": 1.0,
                        "description": "Quanto do couro cabeludo a casca cobre. 1 = cabeça cheia, 0,35 = cabelo ralo/recedido. Padrão: 0,85.",
                    },
                    "volume": {
                        "type": "number",
                        "minimum": 0.0,
                        "maximum": 1.0,
                        "description": "Distância do cabelo ao crânio. 0 = rente/liso, 0,5 = cacheado, 1 = afro. Padrão: 0,15.",
                    },
                    "curl": {
                        "type": "number",
                        "minimum": 0.0,
                        "maximum": 1.0,
                        "description": "Onda da mecha (largura das madeixas onduladas). 0 = liso. Padrão: 0,25.",
                    },
                    "strands": {
                        "type": "integer",
                        "minimum": 6,
                        "maximum": 60,
                        "description": "Mechas ao redor da cabeça. Padrão: 26.",
                    },
                    "part": {
                        "enum": ["center", "left", "right"],
                        "description": "Risca da partição no topo. Padrão: center.",
                    },
                    "color": {
                        "type": "string",
                        "pattern": "^#[0-9A-Fa-f]{6}$",
                        "description": "Hex sRGB do cabelo, ex.: #1A1A1A preto, #2A2118 castanho, #B87A3A ruivo. Padrão: #2A2118.",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_armature",
            "description": "Cria uma armadura (esqueleto) SN_* para animar um personagem articulado. type humanoid (padrão) monta 20 ossos bípedes — root, hips, spine, chest, neck, head, shoulder/upper_arm/forearm/hand L/R e thigh/shin/foot L/R — ajustados ao bounding box de object ou a height_m; use o personagem já fixado com group_objects. type custom cria ossos explícitos em coordenadas do mundo (head_m/tail_m). Depois chame bind_armature para ligar a malha e pose_bone para posar/anima. Não use keyframe_object no personagem ligado: a animação articulada é feita nos ossos.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {
                        "enum": ["humanoid", "custom"],
                        "description": "Padrão: humanoid.",
                    },
                    "object": {
                        "type": "string",
                        "description": "Nome SN_* da malha do personagem; a armadura humanóide se ajusta ao bounding box dela.",
                    },
                    "name": {
                        "type": "string",
                        "pattern": NAME_PATTERN,
                        "description": "Padrão: <object>_Rig ou SN_Rig.",
                    },
                    "height_m": {
                        "type": "number",
                        "minimum": 0.2,
                        "maximum": 10,
                        "description": "Altura anatômica total, do chão ao topo da cabeça. Sem object, define o tamanho do esqueleto (padrão 1,8 m); com object, use o height_m do personagem mesmo quando a malha termina no pescoço (add_body head:false).",
                    },
                    "bones": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 64,
                        "description": "Apenas type custom: ossos em ordem pai→filho.",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["name", "head_m", "tail_m"],
                            "properties": {
                                "name": {"type": "string", "minLength": 1, "maxLength": 64},
                                "head_m": {
                                    "type": "array",
                                    "minItems": 3,
                                    "maxItems": 3,
                                    "items": {"type": "number"},
                                    "description": "Início do osso no mundo, em metros.",
                                },
                                "tail_m": {
                                    "type": "array",
                                    "minItems": 3,
                                    "maxItems": 3,
                                    "items": {"type": "number"},
                                    "description": "Fim do osso no mundo, em metros.",
                                },
                                "parent": {"type": ["string", "null"]},
                                "connect": {"type": "boolean"},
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
            "name": "bind_armature",
            "description": "Liga malhas SN_* a uma armadura criada com add_armature: cria o modifier de armadura, o vínculo de parent e os pesos. mode auto (padrão) usa pesos automáticos e cai para envelope quando o cálculo falha; rigid é para robô e peça dura: cada peça segue um osso só, o mais perto ou o que parts disser; envelope usa envelopes ósseos; empty cria só o vínculo sem pesos. Ligue apenas depois de fixar as peças do personagem com group_objects. Chamar de novo no mesmo objeto substitui o vínculo anterior.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["armature", "objects"],
                "properties": {
                    "armature": {
                        "type": "string",
                        "pattern": NAME_PATTERN,
                        "description": "Nome SN_* da armadura devolvido por add_armature.",
                    },
                    "objects": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 64,
                        "items": {"type": "string"},
                        "description": "Malhas SN_* a ligar, ex.: [\"SN_Personagem\"].",
                    },
                    "mode": {
                        "enum": ["auto", "rigid", "envelope", "empty"],
                        "description": "Padrão: auto.",
                    },
                    "parts": {"type": "object", "additionalProperties": {"type": "array", "items": {"type": "string"}}, "description": "Só no rigid: {\"osso\":[\"SN_Peca\"]}."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "pose_bone",
            "description": "Posa e anima os ossos de uma armadura. rotation_deg é a rotação local do osso em graus (XYZ); location_m desloca o osso em metros locais; com frame + keyframe (padrão true) grava chaves. poses aceita várias entradas {bone, frame, rotation_deg, location_m, scale, keyframe} numa chamada. Use um action_name por movimento; chamadas seguintes com o mesmo action_name somam chaves na mesma ação. clear zera a pose de todos os ossos. Para levantar um braço ou perna gire o osso pai (upper_arm, thigh), não apenas o filho.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["armature"],
                "properties": {
                    "armature": {
                        "type": "string",
                        "pattern": NAME_PATTERN,
                    },
                    "bone": {
                        "type": "string",
                        "description": "Osso único; use poses para vários ossos.",
                    },
                    "poses": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 120,
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["bone"],
                            "properties": {
                                "bone": {"type": "string"},
                                "frame": {
                                    "type": "integer",
                                    "minimum": 1,
                                    "maximum": 100000,
                                },
                                "rotation_deg": {
                                    "type": "array",
                                    "minItems": 3,
                                    "maxItems": 3,
                                    "items": {"type": "number"},
                                },
                                "location_m": {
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
                                "keyframe": {"type": "boolean"},
                            },
                        },
                    },
                    "rotation_deg": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "number"},
                    },
                    "location_m": {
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
                    "frame": {"type": "integer", "minimum": 1, "maximum": 100000},
                    "keyframe": {
                        "type": "boolean",
                        "description": "Padrão true quando frame é informado.",
                    },
                    "interpolation": {
                        "enum": ["CONSTANT", "LINEAR", "BEZIER"],
                        "description": "Padrão BEZIER.",
                    },
                    "action_name": {
                        "type": "string",
                        "pattern": NAME_PATTERN,
                    },
                    "clear": {"type": "boolean"},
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
                    "loop": {"type": "boolean", "description": "true repete sem parar: use quando o usuário pedir para deixar tocando ou em loop. Sem ele, toca uma vez e para no fim."},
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
                        "pattern": NAME_PATTERN,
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
            "description": "Cria uma câmera SN_* na coleção Meshloom e a torna a câmera ativa da cena. Para rosto em primeiro plano use portrait_of com o nome SN_* do busto (ex. SN_Face): a câmera se posiciona sozinha na frente do rosto, com lens_mm padrão 100, e mira a boca — não combine com location_m, look_at nem rotation_deg. Sem portrait_of: look_at aceita nome SN_* (mira o centro do bbox) ou ponto [x,y,z], padrão centro da coleção; lens_mm 8–300 para perspectiva; type ortho usa ortho_scale_m.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "name": {
                        "type": "string",
                        "pattern": NAME_PATTERN,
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
                    "portrait_of": {
                        "type": "string",
                        "pattern": NAME_PATTERN,
                        "description": "Nome SN_* do rosto/busto a enquadrar em retrato. Sozinho; não combine com location_m, look_at ou rotation_deg.",
                    },
                    "lens_mm": {
                        "type": "number",
                        "minimum": 8,
                        "maximum": 300,
                        "description": "Distância focal. Padrão: 50 (100 com portrait_of).",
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
            "description": "Cria uma luz SN_* na coleção Meshloom. type sun (direcional), area (softbox), point (lâmpada) ou spot (holofote). energy em watts (sun em W/m²); color hex sRGB; look_at mira no objeto/ponto (nunca com rotation_deg). Sem location_m, cada luz ocupa o próximo slot de 3-pontos (SN_Key, SN_Fill, SN_Rim) em torno do assunto — criar SN_Key, SN_Fill e SN_Rim sem location_m já as distribui; com location_m as três coincidem se você repetir o mesmo ponto. Para mudar energy ou color de uma luz que já existe use set_light, não set_transform.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "name": {
                        "type": "string",
                        "pattern": NAME_PATTERN,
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
            "name": "set_light",
            "description": "Ajusta uma luz SN_* que já existe, sem criar outra: energy em watts (W/m² no sun), color hex sRGB, size_m (mancha de area/point/spot), angle_deg (sun e spot) e spot_blend (spot). É a tool de \"suba a energy\" do aviso de quadro escuro: recriar a luz dá OBJECT_EXISTS e set_transform não mexe na lâmpada. Só o que for enviado muda; posição e mira continuam sendo set_transform.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "object": {
                        "type": "string",
                        "pattern": NAME_PATTERN,
                        "description": "Nome SN_* da luz criada por add_light.",
                    },
                    "energy": {
                        "type": "number",
                        "minimum": 0.001,
                        "maximum": 100000,
                        "description": "Watts (area/point/spot) ou W/m² (sun).",
                    },
                    "color": {
                        "type": "string",
                        "pattern": "^#[0-9A-Fa-f]{6}$",
                        "description": "Hex sRGB #RRGGBB.",
                    },
                    "size_m": {
                        "type": "number",
                        "minimum": 0,
                        "maximum": 50,
                        "description": "Tamanho da mancha de area, point ou spot. O sol usa angle_deg.",
                    },
                    "angle_deg": {
                        "type": "number",
                        "minimum": 0.01,
                        "maximum": 180,
                        "description": "Disco do sol ou abertura do spot.",
                    },
                    "spot_blend": {
                        "type": "number",
                        "minimum": 0,
                        "maximum": 1,
                        "description": "Suavidade da borda do spot.",
                    },
                },
                "required": ["object"],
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
            "description": "Renderiza um quadro da cena no frame atual pela câmera ativa (ou pela câmera SN_* indicada), grava PNG em <state>/captures e devolve o path, o artifact e o frame renderizado para revisão visual. Mede o PNG: brilho médio do quadro e realce — a média dos 10% pixels mais claros dentro da caixa do assunto em cena, ou do quadro inteiro se não há assunto. Realce abaixo de 0,45 é quadro escuro: o resumo traz o add_light pronto para usar e você precisa iluminar e renderizar de novo antes de encerrar. Fundo lavado por world_strength sobe o realce do quadro sem subir o do assunto. Respeita engine, mundo e samples de configure_scene; é mais lento que capture_viewport.",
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
                        "pattern": NAME_PATTERN,
                        "description": "Padrão: SN_Voz.",
                    },
                    "frame_start": {"type": "integer", "minimum": 1, "maximum": 100000},
                    "volume": {"type": "number", "minimum": 0, "maximum": 1},
                    "channel": {"type": "integer", "minimum": 1, "maximum": 32},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_face",
            "description": "Adiciona um busto humano realista CC0 com olhos, pupilas, sobrancelhas, boca escura e shape keys de visemes A–H, X e blink. O rosto nasce olhando para -Y; é cabeça com pescoço, não um rosto flutuando. Sobre um corpo passe target com o nome do add_body feito com head:false: a tool mede o pescoço na malha dele e calcula a base e a escala do busto, com a gola dos ombros pousando na linha dos ombros e o topo do crânio fechando na altura pedida. Sem target, e havendo exatamente um corpo sem cabeça na cena, o busto encaixa nesse corpo; target \"none\" deixa o busto solto em location_m. Não chute altura: encaixar sobre um corpo que já tem crânio é recusado (HEAD_EXISTS), porque duas cabeças no mesmo pescoço é o pior resultado possível. Na escala 1 o busto mede 0,37 m. Use antes de animar fala; depois aplique poses com set_face_pose ou sincronize cues com lip_sync_face.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "name": {
                        "type": "string",
                        "pattern": NAME_PATTERN,
                        "description": "Padrão: SN_Face único.",
                    },
                    "target": {
                        "type": "string",
                        "description": "Corpo sem cabeça (add_body head:false) cujo pescoço é medido para calcular base e escala do busto. Use \"none\" para o busto solto em location_m.",
                    },
                    "location_m": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "number"},
                        "description": "Base do busto no mundo, em metros. Só vale sem encaixe (target \"none\" ou cena sem corpo sem cabeça). Padrão: (0,0,0).",
                    },
                    "rotation_deg": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "number"},
                        "description": "Rotação do busto. Sem target, herda a rotação do corpo em que encaixou.",
                    },
                    "scale": {
                        "type": "number",
                        "minimum": 0.2,
                        "maximum": 5,
                        "description": "Escala uniforme do busto. Só vale sem encaixe; encaixado, a escala sai da medida do pescoço. Padrão: 1.",
                    },
                    "skin_color": {
                        "type": "string",
                        "pattern": "^#[0-9A-Fa-f]{6}$",
                        "description": "Cor sRGB da pele. Padrão: #C08A6E.",
                    },
                    "lip_color": {
                        "type": "string",
                        "pattern": "^#[0-9A-Fa-f]{6}$",
                        "description": "Cor sRGB dos lábios. Padrão: #A9574F.",
                    },
                    "eye_color": {
                        "enum": ["brown", "hazel", "green", "blue", "gray"],
                        "description": "Cor da íris. Padrão: brown.",
                    },
                    "brows": {
                        "type": "boolean",
                        "description": "Cria sobrancelhas. Padrão: true.",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_face_pose",
            "description": "Posiciona os shape keys faciais de um rosto criado por add_face: visemes A–H/X com peso 0–1, blink e reset. Com frame, grava a pose como chaves de animação (action_name e interpolation opcionais). Use para expressões e bocas isoladas; para fala, prefira lip_sync_face.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["object"],
                "properties": {
                    "object": {"type": "string"},
                    "visemes": {
                        "type": "object",
                        "additionalProperties": {
                            "type": "number",
                            "minimum": 0,
                            "maximum": 1,
                        },
                        "description": 'Mapa {letra: peso}, ex.: {"D": 1.0} ou {"X": 1.0}. Letras A–H e X.',
                    },
                    "blink": {
                        "type": "number",
                        "minimum": 0,
                        "maximum": 1,
                        "description": "Peso do piscar (0 aberto, 1 fechado).",
                    },
                    "reset": {
                        "type": "boolean",
                        "description": "Zera todos os visemes e o blink antes de aplicar a pose.",
                    },
                    "frame": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 100000,
                        "description": "Grava a pose como chave neste frame.",
                    },
                    "interpolation": {"enum": ["CONSTANT", "LINEAR", "BEZIER"]},
                    "action_name": {
                        "type": "string",
                        "description": "Nome SN_* da ação ao gravar chaves.",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "lip_sync_face",
            "description": "Converte cues de sincronia labial (Rhubarb: start_s/end_s/viseme A–H/X) em keyframes dos visemes do rosto. Cada cue abre a boca no início e fecha no fim; a ação é LINEAR por padrão. Use depois de add_face com a fala já gerada e forneça um fps coerente com o da cena. Devolve suggested_frame, o frame em que a boca abre mais, para renderizar a fala, e piscadas automáticas (blink=false desliga) distribuídas pela fala sem tocar no frame sugerido.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["object", "cues"],
                "properties": {
                    "object": {"type": "string"},
                    "cues": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 2000,
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["start_s", "end_s", "viseme"],
                            "properties": {
                                "start_s": {"type": "number", "minimum": 0, "maximum": 3600},
                                "end_s": {"type": "number", "minimum": 0, "maximum": 3600},
                                "viseme": {
                                    "enum": ["A", "B", "C", "D", "E", "F", "G", "H", "X"],
                                },
                                "weight": {
                                    "type": "number",
                                    "minimum": 0,
                                    "maximum": 1,
                                },
                            },
                        },
                    },
                    "frame_start": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 100000,
                        "description": "Frame correspondente ao tempo 0. Padrão: 1.",
                    },
                    "fps": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 120,
                        "description": "FPS usado para converter segundos em frames. Padrão: fps da cena.",
                    },
                    "interpolation": {"enum": ["CONSTANT", "LINEAR", "BEZIER"]},
                    "action_name": {"type": "string"},
                    "blink": {
                        "type": "boolean",
                        "description": "Piscar automático durante a fala. Padrão: true.",
                    },
                    "blink_every_s": {
                        "type": "number",
                        "minimum": 1,
                        "maximum": 10,
                        "description": "Intervalo entre piscadas em segundos. Padrão: 3.",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "inspect_face",
            "description": "Inspeciona um rosto: shape keys e valores atuais, visemes presentes, blink, vértices, tris, peças filhas, ação de fala com faixa de frames e o enquadramento da câmera ativa (boca dentro do quadro, se a câmera vê o rosto de frente, uv, distância e fração da altura do rosto no quadro). Use antes de ajustar poses, depois de lip_sync_face para conferir a animação e antes de render_camera para confirmar que a câmera mostra a boca.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["object"],
                "properties": {"object": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_mesh",
            "description": "Régua de higiene de uma malha SN_*: vértices, faces, tris, ngons, bordas abertas, arestas soltas/não-manifold, faces degeneradas, vértices duplicados, ilhas (quantidade e tamanho), volume assinado, uv, shape keys e o veredito issues + redo. Read-only — não muda a cena. Use antes de declarar um personagem pronto e antes de exportar: o SN_Corpo_rosto medido saía do add_face com 17 vértices duplicados a 0,042 mm, uma ilha órfã de 8 vértices e 6 faces degeneradas abaixo da régua, e nada na cena dizia isso. Bordas abertas SÓ contam como defeito quando a malha não tem shape keys — num rosto com visemas as 189 arestas são a boca, não um buraco. O campo redo traz a lista de ops que refine_mesh aceita.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["object"],
                "properties": {
                    "object": {"type": "string"},
                    "merge_factor": {
                        "type": "number",
                        "minimum": 0.000001,
                        "maximum": 0.01,
                        "description": "Fração da diagonal da caixa usada como distância de duplicado. Padrão 0,00008 (0,042 mm no busto de 0,52 m): tira os 17 duplicados do rosto sem criar aresta não-manifold. A 0,052 mm tirava 24 e criava 1 não-manifold (merge_sweep.log).",
                    },
                    "max_island_verts": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 4096,
                        "description": "Ilha com até este número de vértices (fora a maior) é órfã. Padrão 16: condena o respingo de 8 do rosto e preserva as cascas do corpo (1834, 1834, 802).",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "refine_mesh",
            "description": "Limpa uma malha SN_* e devolve a régua antes/depois, com o pico de deslocamento dos shape keys. Default ops = merge_doubles + drop_islands + dissolve_degenerate, medido no SN_Corpo_rosto (prod_tools.log): 51965→51940 vértices, 51887→51860 faces, 189→183 bordas abertas, a ilha de 8 vértices fora, 0 duplicados e nenhuma não-manifold criada, 11 shape keys intactos com o pior vértice de viseme movido 0,020 mm. Idempotente: na segunda chamada cada op responde \"nada a fazer\". fill_holes e smooth são recusados (UNSUPPORTED) em malha com shape keys: o primeiro cola o lábio que _face_cut_mouth abre e mata o lip-sync, o segundo move a base e desloca o encaixe da gola junto com todos os visemas. Prefira isto a python_exec.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["object"],
                "properties": {
                    "object": {"type": "string"},
                    "ops": {
                        "type": "array",
                        "minItems": 1,
                        "items": {
                            "enum": [
                                "merge_doubles",
                                "dissolve_degenerate",
                                "drop_islands",
                                "delete_loose",
                                "recalc_normals",
                                "tris_to_quads",
                                "fill_holes",
                                "auto_smooth",
                                "smooth",
                            ]
                        },
                        "description": "Padrão [merge_doubles, drop_islands, dissolve_degenerate]. fill_holes e smooth só em malha sem shape keys. auto_smooth é sombra dura por ângulo: medido no rosto, 51940→51940 vértices e 0,000 mm de visema.",
                    },
                    "merge_factor": {
                        "type": "number",
                        "minimum": 0.000001,
                        "maximum": 0.01,
                        "description": "Igual ao de analyze_mesh; padrão 0,00008, com teto de 0,005 da diagonal.",
                    },
                    "max_island_verts": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 4096,
                        "description": "Padrão 16. drop_islands só apaga ilhas menores que a maior, nunca a casca principal.",
                    },
                    "quad_angle_deg": {
                        "type": "number",
                        "minimum": 1,
                        "maximum": 89,
                        "description": "Ângulo (de face e de forma) do tris_to_quads. Padrão 40 = o default que o próprio operador declara no 5.2. Medido em tri2quad.log: converte 32/32 triângulos coplanares de uma grade, 0 dos 64 triângulos do polo de uma esfera e 0 dos 136 do rosto do addon (a 89° ainda só 4) — a op serve na malha importada que veio triangulada, não na que o Meshloom gera. O resumo da op diz quantos triângulos sobraram.",
                    },
                    "smooth_angle_deg": {
                        "type": "number",
                        "minimum": 1,
                        "maximum": 179,
                        "description": "Ângulo de aresta viva para auto_smooth. Padrão 30.",
                    },
                    "max_hole_sides": {
                        "type": "integer",
                        "minimum": 0,
                        "maximum": 32,
                        "description": "fill_holes: lados máximos do buraco (0 = ilimitado). Padrão 8.",
                    },
                },
            },
        },
    },
]


# Fica no fim porque modeling usa os helpers daqui (_lookup, _vec, ToolError...).
from . import animals, assembly, buildings, history, houses, modeling, modules, monsters, parts, people, sounds, stage, vehicles, wear  # noqa: E402

for _module in (modeling, people, animals, modules, parts, buildings, houses, monsters, wear, vehicles, sounds, stage, history):
    HANDLERS.update(_module.HANDLERS)
    MUTATING.update(_module.MUTATING)
    SCHEMAS.extend(getattr(_module, "SCHEMAS", []))  # os de parts vêm no arquivo de modules


def tool_names():
    return [schema["function"]["name"] for schema in SCHEMAS]
