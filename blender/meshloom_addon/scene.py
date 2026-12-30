import math
import os
import time

import bpy
from mathutils import Euler, Matrix, Vector

COLLECTION_NAME = "Meshloom"
NAME_PREFIX = "SN_"

_state = {"rev": 1, "dirty": False}


def rev():
    return _state["rev"]


def bump():
    _state["rev"] += 1
    return _state["rev"]


def ensure_collection():
    coll = bpy.data.collections.get(COLLECTION_NAME)
    if coll is None:
        coll = bpy.data.collections.new(COLLECTION_NAME)
        bpy.context.scene.collection.children.link(coll)
    scene = bpy.context.scene
    if scene.unit_settings.system != "METRIC":
        scene.unit_settings.system = "METRIC"
    if abs(scene.unit_settings.scale_length - 1.0) > 1e-6:
        scene.unit_settings.scale_length = 1.0
    return coll


def find_view3d():
    wm = bpy.context.window_manager
    for win in wm.windows:
        if win.screen is None:
            continue
        for area in win.screen.areas:
            if area.type != "VIEW_3D":
                continue
            space = area.spaces.active
            region = next((r for r in area.regions if r.type == "WINDOW"), None)
            if space is not None and region is not None:
                return win, area, space, region
    return None, None, None, None


def setup_viewport():
    _, _, space, _ = find_view3d()
    if space is None:
        return
    space.shading.type = "SOLID"
    space.shading.light = "STUDIO"
    # Textura na cor sólida: pele, roupa e pelagem aparecem; material sem imagem mostra a cor dele.
    space.shading.color_type = "TEXTURE"
    # Sem janela ninguém clica em osso, e os palitos pretos cobriam a pessoa no espelho.
    space.overlay.show_bones = not bpy.app.background
    space.shading.show_shadows = True
    space.shading.show_cavity = True
    space.shading.cavity_type = "BOTH"
    space.overlay.show_floor = True
    space.overlay.show_axis_x = True
    space.overlay.show_axis_y = True
    space.overlay.show_cursor = False
    space.overlay.show_relationship_lines = False
    space.show_region_toolbar = True
    space.show_region_ui = True
    region_3d = space.region_3d
    if region_3d is not None:
        region_3d.view_perspective = "PERSP"
        region_3d.view_location = (0.0, 0.0, 0.28)
        region_3d.view_distance = 2.6
        region_3d.view_rotation = Euler(
            (math.radians(65.0), 0.0, math.radians(32.0)), "XYZ"
        ).to_quaternion()


def start_fresh_session():
    if os.environ.get("MESHLOOM_FRESH") == "1":
        clear_scene()
        _state["rev"] = 1


def clear_scene():
    """Cena vazia com os padrões do Meshloom."""
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for coll in list(bpy.data.collections):
        if coll.name != COLLECTION_NAME:
            bpy.data.collections.remove(coll)
    scene = bpy.context.scene
    scene.render.fps = 30
    scene.frame_start = 1
    scene.frame_end = 96
    ensure_collection()
    setup_viewport()
    _state["follow"] = True


def frame_session():
    """Cena reaberta: a vista não vem no arquivo, então enquadra as peças."""
    setup_viewport()
    bpy.context.view_layer.update()
    _, _, space, _ = find_view3d()
    bounds = [box for box in map(world_bounds, meshloom_objects()) if box]
    if space is None or not bounds:
        return
    for obj in meshloom_objects():
        obj.select_set(False)
    low = Vector([min(box[0][i] for box in bounds) for i in range(3)])
    high = Vector([max(box[1][i] for box in bounds) for i in range(3)])
    center, view = (low + high) / 2, space.region_3d
    view.view_location = center
    view.view_distance = max(0.6, (high - low).length * 1.7)
    camera = bpy.context.scene.camera
    if camera is None:
        return
    # Com câmera montada, volta pelo olho dela: piso e parede grandes afastariam a vista.
    eye, rotation, _ = camera.matrix_world.decompose()
    forward = rotation @ Vector((0.0, 0.0, -1.0))
    depth = (center - eye).dot(forward)
    if depth > 0.2:
        view.view_rotation = rotation
        view.view_distance = depth
        view.view_location = eye + forward * depth


def subject_objects():
    """Malhas do assunto: piso, parede e fundo infinito não contam, senão a peça some."""
    boxes = [(obj, box) for obj, box in ((o, world_bounds(o)) for o in meshloom_objects()) if box]
    boxes.sort(key=lambda item: max(item[1][1][i] - item[1][0][i] for i in range(3)))
    low = high = None
    kept = []
    for obj, box in boxes:
        size = max(box[1][i] - box[0][i] for i in range(3))
        if len(kept) >= 2:
            now = max(high - low)
            if size > 6 * now:
                break
            # Chão, calçada e gramado: finos, largos e por baixo de todo o resto.
            flat = box[1][2] - box[0][2] < 0.05 * size
            if flat and size > 2.5 * now and box[1][2] <= low[2] + 0.05 * now:
                continue
        low = Vector(box[0]) if low is None else Vector(map(min, low, box[0]))
        high = Vector(box[1]) if high is None else Vector(map(max, high, box[1]))
        kept.append(obj)
    return kept, low, high


def _subject_bounds():
    return subject_objects()[1:]


def show_color_textures():
    """O modo sólido desenha o nó de imagem ativo: garante que seja o da cor, não o do relevo."""
    for obj in meshloom_objects():
        for slot in obj.material_slots:
            tree = slot.material.node_tree if slot.material else None
            bsdf = next((n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if tree else None
            if bsdf is None:
                continue
            todo, seen, image = [bsdf.inputs["Base Color"]], set(), None
            while todo and image is None:
                for link in todo.pop(0).links:
                    node = link.from_node
                    if node.type == "TEX_IMAGE":
                        image = node
                    elif node.name not in seen:
                        seen.add(node.name)
                        todo.extend(node.inputs)
            if image is not None and tree.nodes.active != image:
                tree.nodes.active = image


def follow_work():
    """Sem janela, a vista acompanha a peça que cresce, até o usuário girar o espelho."""
    show_color_textures()
    if not bpy.app.background or not _state.get("follow", True):
        return
    _, _, space, _ = find_view3d()
    bpy.context.view_layer.update()
    low, high = _subject_bounds()
    if space is None or low is None:
        return
    view = space.region_3d
    center, wanted = (low + high) / 2, max(0.35, (high - low).length * 1.9)
    now = view.view_distance
    # Folga dos dois lados: reenquadrar a cada parafuso deixaria o espelho tremendo.
    if 0.55 * now < wanted < 1.1 * now and (center - view.view_location).length < 0.12 * now:
        return
    view.view_location = center
    view.view_distance = wanted


def meshloom_objects():
    coll = bpy.data.collections.get(COLLECTION_NAME)
    if coll is None:
        return []
    return list(coll.all_objects)


def get_object(name, coll=None):
    coll = coll or bpy.data.collections.get(COLLECTION_NAME)
    if coll is None:
        return None
    obj = coll.all_objects.get(name)
    return obj


def triangles(obj):
    if obj.type != "MESH" or obj.data is None:
        return 0
    return sum(max(1, len(poly.vertices) - 2) for poly in obj.data.polygons)


def world_bounds(obj):
    if obj.type != "MESH" or not obj.bound_box:
        return None
    points = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    return [
        [round(min(p[i] for p in points), 5) for i in range(3)],
        [round(max(p[i] for p in points), 5) for i in range(3)],
    ]


def object_state(obj):
    mat = obj.matrix_world
    loc = mat.translation
    dims = obj.dimensions
    state = {
        "name": obj.name,
        "type": obj.type,
        "parent": obj.parent.name if obj.parent else None,
        "location_m": [round(loc.x, 5), round(loc.y, 5), round(loc.z, 5)],
        "rotation_deg": [round(math.degrees(a), 3) for a in obj.rotation_euler],
        "dimensions_m": [round(dims.x, 5), round(dims.y, 5), round(dims.z, 5)],
        "tris": triangles(obj),
        "materials": [slot.material.name for slot in obj.material_slots if slot.material],
        "modifiers": [m.name for m in obj.modifiers],
        "uv_layers": [layer.name for layer in obj.data.uv_layers]
        if obj.type == "MESH" and obj.data is not None
        else [],
    }
    bounds = world_bounds(obj)
    if bounds is not None:
        state["bounds_m"] = bounds
    if obj.type == "MESH":
        armature = next(
            (
                modifier.object.name
                for modifier in obj.modifiers
                if modifier.type == "ARMATURE" and modifier.object is not None
            ),
            None,
        )
        if armature:
            state["armature"] = armature
        if obj.vertex_groups:
            state["vertex_groups"] = len(obj.vertex_groups)
        shape_keys = getattr(obj.data, "shape_keys", None)
        if shape_keys is not None:
            state["shape_keys"] = max(0, len(shape_keys.key_blocks) - 1)
            key_action = (
                shape_keys.animation_data.action
                if shape_keys.animation_data is not None
                else None
            )
            if key_action is not None:
                key_range = key_action.frame_range
                state["shape_key_action"] = key_action.name
                state["shape_key_action_range"] = [
                    round(key_range[0], 1),
                    round(key_range[1], 1),
                ]
    if obj.type == "LIGHT" and obj.data is not None:
        data = obj.data
        kind = data.type.lower()
        lamp = {
            "kind": kind,
            "energy": round(float(data.energy), 3),
            "color": _hex_from_linear(tuple(data.color)),
        }
        if kind == "area":
            lamp["size_m"] = round(float(data.size), 3)
        elif kind in {"point", "spot"}:
            lamp["size_m"] = round(float(data.shadow_soft_size), 3)
        if kind == "sun":
            lamp["angle_deg"] = round(math.degrees(float(data.angle)), 3)
        elif kind == "spot":
            lamp["angle_deg"] = round(math.degrees(float(data.spot_size)), 3)
            lamp["spot_blend"] = round(float(data.spot_blend), 3)
        state["light"] = lamp
    action = obj.animation_data.action if obj.animation_data is not None else None
    if action is not None:
        frame_range = action.frame_range
        state["action"] = action.name
        state["action_range"] = [round(frame_range[0], 1), round(frame_range[1], 1)]
    if obj.get("meshloom_module"):
        state["module"] = obj["meshloom_module"]
    if obj.rigid_body is not None:
        state["rigid_body"] = obj.rigid_body.type
        state["mass_kg"] = round(obj.rigid_body.mass, 3)
        state["collision_shape"] = obj.rigid_body.collision_shape
    return state


def armature_state(obj):
    data = obj.data
    bones = []
    for bone in data.bones:
        head = obj.matrix_world @ bone.head_local
        tail = obj.matrix_world @ bone.tail_local
        bones.append(
            {
                "name": bone.name,
                "parent": bone.parent.name if bone.parent else None,
                "head_m": [round(head[i], 4) for i in range(3)],
                "tail_m": [round(tail[i], 4) for i in range(3)],
            }
        )
    pose = []
    for pbone in obj.pose.bones:
        if pbone.rotation_mode == "QUATERNION":
            rotation = [
                round(math.degrees(value), 2)
                for value in pbone.rotation_quaternion.to_euler("XYZ")
            ]
        else:
            rotation = [round(math.degrees(value), 2) for value in pbone.rotation_euler]
        location = [round(value, 4) for value in pbone.location]
        scale = [round(value, 4) for value in pbone.scale]
        if (
            any(abs(value) > 1e-3 for value in rotation)
            or any(abs(value) > 1e-4 for value in location)
            or any(abs(value - 1.0) > 1e-4 for value in scale)
        ):
            pose.append(
                {
                    "bone": pbone.name,
                    "rotation_deg": rotation,
                    "location_m": location,
                    "scale": scale,
                }
            )
    info = {
        "name": obj.name,
        "bone_count": len(bones),
        "bones": bones,
        "pose": pose,
    }
    action = obj.animation_data.action if obj.animation_data is not None else None
    if action is not None:
        frame_range = action.frame_range
        info["action"] = action.name
        info["action_range"] = [round(frame_range[0], 1), round(frame_range[1], 1)]
    return info


def material_state(mat):
    info = {
        "name": mat.name,
        "users": mat.users,
        "preset": mat.get("meshloom_preset", "custom"),
        "texture": mat.get("meshloom_texture", "none"),
        "base_color": mat.get("meshloom_base_color", "#B8B8B8"),
        "roughness": round(float(mat.get("meshloom_roughness", 0.5)), 3),
        "metallic": round(float(mat.get("meshloom_metallic", 0.0)), 3),
    }
    image = mat.get("meshloom_image")
    if image:
        info["image"] = image
    for key, label in (
        ("meshloom_subsurface", "subsurface"),
        ("meshloom_coat", "coat"),
        ("meshloom_anisotropic", "anisotropic"),
    ):
        value = mat.get(key)
        if value is not None and float(value) > 0.0:
            info[label] = round(float(value), 3)
    return info


def _render_samples(sc):
    if sc.render.engine == "CYCLES":
        return int(getattr(sc.cycles, "samples", 0) or 0)
    eevee = getattr(sc, "eevee", None)
    for attr in ("taa_render_samples", "taa_samples"):
        if eevee is not None and hasattr(eevee, attr):
            return int(getattr(eevee, attr) or 0)
    return None


def render_state(sc=None):
    sc = sc or bpy.context.scene
    return {
        "engine": sc.render.engine,
        "resolution": [sc.render.resolution_x, sc.render.resolution_y],
        "percentage": sc.render.resolution_percentage,
        "samples": _render_samples(sc),
        "film_transparent": bool(sc.render.film_transparent),
    }


def light_count(sc=None):
    """Luzes que de fato iluminam o render, dentro e fora da coleção Meshloom."""
    sc = sc or bpy.context.scene
    return sum(
        1
        for obj in sc.objects
        if obj.type == "LIGHT" and not obj.hide_render
    )


def _hex_from_linear(rgba):
    def srgb(channel):
        channel = max(0.0, min(1.0, channel))
        if channel <= 0.0031308:
            return channel * 12.92
        return 1.055 * (channel ** (1.0 / 2.4)) - 0.055

    return "#" + "".join(f"{round(srgb(channel) * 255):02X}" for channel in rgba[:3])


def world_state(sc=None):
    sc = sc or bpy.context.scene
    world = sc.world
    if world is None:
        return {"name": None, "color": None, "strength": None}
    color = None
    strength = None
    if world.use_nodes and world.node_tree is not None:
        node = world.node_tree.nodes.get("Background")
        if node is not None:
            color = _hex_from_linear(tuple(node.inputs["Color"].default_value))
            strength = round(float(node.inputs["Strength"].default_value), 3)
    return {"name": world.name, "color": color, "strength": strength}


def camera_state(sc=None):
    sc = sc or bpy.context.scene
    camera = sc.camera
    if camera is None or camera.data is None:
        return None
    data = camera.data
    return {
        "name": camera.name,
        "type": "persp" if data.type == "PERSP" else "ortho",
        "lens_mm": round(float(data.lens), 1),
        "ortho_scale_m": round(float(data.ortho_scale), 3),
    }


def audio_state(sc=None):
    sc = sc or bpy.context.scene
    editor = getattr(sc, "sequence_editor", None)
    if editor is None:
        return []
    strips = getattr(editor, "strips", None)
    if strips is None:
        strips = getattr(editor, "sequences", None)
    if strips is None:
        return []
    sounds = []
    for strip in strips:
        if getattr(strip, "type", "") != "SOUND":
            continue
        sounds.append(
            {
                "name": strip.name,
                "frame_start": int(round(strip.frame_start)),
                "frame_end": int(round(strip.frame_final_end)),
                "volume": round(float(strip.volume), 3),
            }
        )
    return sounds


def actions_of(objects):
    """Ações presas aos objetos e às formas deles, soltas ou em faixas da NLA."""
    found = set()
    for obj in objects:
        keys = getattr(obj.data, "shape_keys", None)
        for owner in (obj, keys):
            anim = owner.animation_data if owner else None
            if anim:
                found |= {anim.action} | {s.action for t in anim.nla_tracks for s in t.strips}
    return found - {None}


def purge_actions(actions):
    """Apaga as que ficaram sem dono: o exportador de GLB leva toda ação que sobra no arquivo."""
    for action in actions:
        if action.users - action.use_fake_user <= 0:
            bpy.data.actions.remove(action)


def snapshot_state():
    return {obj.name: object_state(obj) for obj in [obj for obj in meshloom_objects() if "meshloom_part" not in obj]}


def empty_changes():
    return {"added": [], "modified": [], "removed": []}


def diff_state(before, after):
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    modified = sorted(
        name for name in set(before) & set(after) if before[name] != after[name]
    )
    return {"added": added, "modified": modified, "removed": removed}


_headless = {"playing": False, "loop": False, "due": 0.0}


def set_headless_playback(playing, loop=False):
    _headless.update(playing=bool(playing), loop=bool(loop), due=time.perf_counter())


def step_headless_playback():
    """Avança a linha do tempo pelo relógio; pula quadro se a cena pesar, como o editor."""
    if not _headless["playing"]:
        return
    sc = bpy.context.scene
    step = sc.render.fps_base / max(1, sc.render.fps)
    late = int((time.perf_counter() - _headless["due"]) / step)
    if late < 1:
        return
    _headless["due"] += late * step
    frame = sc.frame_current + late
    if frame >= sc.frame_end:
        if _headless["loop"]:
            frame = sc.frame_start
        else:
            frame = sc.frame_end
            _headless["playing"] = False
            bump()
    sc.frame_set(frame)


def is_playing():
    if bpy.app.background:
        return _headless["playing"]
    screen = getattr(bpy.context, "screen", None)
    return bool(getattr(screen, "is_animation_playing", False))


def playback_state():
    """Playhead as the editor sees it, so the app can drive and follow playback."""
    sc = bpy.context.scene
    return {
        "playing": is_playing(),
        "frame": int(sc.frame_current),
        "frame_start": int(sc.frame_start),
        "frame_end": int(sc.frame_end),
        "fps": int(sc.render.fps),
        "rev": _state["rev"],
    }


def digest(include=None, max_objects=300):
    include = include or ["objects", "materials", "actions", "hierarchy", "selection"]
    coll = bpy.data.collections.get(COLLECTION_NAME)
    all_objects = sorted(coll.all_objects, key=lambda o: o.name) if coll is not None else []
    objects = []
    # tris é da cena inteira, não do recorte do include: medido ao vivo em 2026-11-05,
    # scene_digest {"include":["camera"]} devolveu "5 objeto(s), 0 tris" numa cena com
    # 16 476 tris, porque o total somava só a lista detalhada — que o próprio include
    # esvaziou. O objeto e a luz dessa frase já são contados fora do include; o triângulo
    # não podia ser a exceção que ensina ao modelo que a cena está vazia.
    total_tris = 0
    for obj in all_objects:
        if "meshloom_part" in obj:  # peça interna de um animal: conta no total, não na lista
            total_tris += triangles(obj) if obj.type == "MESH" else 0
        elif "objects" in include and len(objects) < max(1, max_objects):
            item = object_state(obj)
            if "hierarchy" not in include:
                item.pop("parent", None)
            objects.append(item)
            total_tris += item["tris"]
        elif obj.type == "MESH":
            total_tris += triangles(obj)
    materials = []
    material_details = []
    actions = []
    action_details = []
    if "materials" in include:
        for mat in sorted(bpy.data.materials, key=lambda m: m.name):
            if not mat.name.startswith(NAME_PREFIX + "Mat_"):
                continue
            materials.append(mat.name)
            material_details.append(material_state(mat))
    if "actions" in include:
        for action in sorted(bpy.data.actions, key=lambda a: a.name):
            if not action.name.startswith(NAME_PREFIX):
                continue
            actions.append(action.name)
            frame_range = action.frame_range
            action_details.append(
                {
                    "name": action.name,
                    "frame_range": [round(frame_range[0], 1), round(frame_range[1], 1)],
                }
            )
    selection = []
    if "selection" in include:
        selection = [o.name for o in bpy.context.selected_objects if o.name.startswith(NAME_PREFIX)]
    armatures = [
        armature_state(obj)
        for obj in all_objects
        if obj.type == "ARMATURE" and obj.name.startswith(NAME_PREFIX)
    ]
    scene = bpy.context.scene
    playback = playback_state()
    physics = None
    world = scene.rigidbody_world
    if world is not None:
        bodies = [
            item.name for item in world.collection.objects if item.rigid_body is not None
        ]
        physics = {
            "bodies": sorted(bodies),
            "baked": bool(world.point_cache.is_baked),
            "enabled": bool(world.enabled),
            "frame_start": world.point_cache.frame_start,
            "frame_end": world.point_cache.frame_end,
        }
    return {
        "rev": playback["rev"],
        "scene": scene.name,
        "units": "METERS",
        "frame": playback["frame"],
        "frame_range": [playback["frame_start"], playback["frame_end"]],
        "fps": playback["fps"],
        "playing": playback["playing"],
        "object_count": len(all_objects),
        "total_tris": total_tris,
        "objects": objects,
        "materials": materials,
        "material_details": material_details,
        "actions": actions,
        "action_details": action_details,
        "armatures": armatures,
        "physics": physics,
        "selection": selection,
        "lights": light_count(scene),
        "render": render_state(scene),
        "world": world_state(scene),
        "camera": camera_state(scene),
        "audio": audio_state(scene),
    }


def compact_digest():
    data = digest()
    parts = []
    for obj in data["objects"]:
        dims = " × ".join(f"{v:.3f}".rstrip("0").rstrip(".") for v in obj["dimensions_m"])
        loc = ", ".join(f"{v:.3f}".rstrip("0").rstrip(".") for v in obj["location_m"])
        parts.append(f'{obj["name"]} ({obj["type"]}) {dims} m @ ({loc})')
    lines = [
        f"rev {data['rev']} · {data['object_count']} objetos · {data['total_tris']} tris",
        "objetos: " + ("; ".join(parts) if parts else "nenhum"),
    ]
    if data["materials"]:
        lines.append("materiais: " + ", ".join(data["materials"]))
    return "\n".join(lines)


def apply_scale(obj):
    sx, sy, sz = obj.scale
    if abs(sx - 1) < 1e-9 and abs(sy - 1) < 1e-9 and abs(sz - 1) < 1e-9:
        return
    if obj.type == "MESH" and obj.data is not None:
        obj.data.transform(Matrix.Diagonal(Vector((sx, sy, sz, 1.0))))
        obj.data.update()
        obj.scale = (1.0, 1.0, 1.0)


def deselect_all():
    for obj in bpy.context.selected_objects:
        obj.select_set(False)


def select_only(obj):
    deselect_all()
    if obj.name in bpy.context.view_layer.objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def reset_index():
    _state["rev"] = 1
