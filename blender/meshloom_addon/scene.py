import math
import os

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
    space.shading.color_type = "MATERIAL"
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
    if os.environ.get("MESHLOOM_FRESH") != "1":
        return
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
    _state["rev"] = 1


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
    action = obj.animation_data.action if obj.animation_data is not None else None
    if action is not None:
        frame_range = action.frame_range
        state["action"] = action.name
        state["action_range"] = [round(frame_range[0], 1), round(frame_range[1], 1)]
    if obj.rigid_body is not None:
        state["rigid_body"] = obj.rigid_body.type
        state["mass_kg"] = round(obj.rigid_body.mass, 3)
        state["collision_shape"] = obj.rigid_body.collision_shape
    return state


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


def snapshot_state():
    return {obj.name: object_state(obj) for obj in meshloom_objects()}


def diff_state(before, after):
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    modified = sorted(
        name for name in set(before) & set(after) if before[name] != after[name]
    )
    return {"added": added, "modified": modified, "removed": removed}


def digest(include=None, max_objects=300):
    include = include or ["objects", "materials", "actions", "hierarchy", "selection"]
    coll = bpy.data.collections.get(COLLECTION_NAME)
    objects = []
    if coll is not None and "objects" in include:
        for obj in sorted(coll.all_objects, key=lambda o: o.name)[: max(1, max_objects)]:
            item = object_state(obj)
            if "hierarchy" not in include:
                item.pop("parent", None)
            objects.append(item)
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
    scene = bpy.context.scene
    total_tris = sum(o["tris"] for o in objects)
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
        "rev": _state["rev"],
        "scene": scene.name,
        "units": "METERS",
        "frame": scene.frame_current,
        "frame_range": [scene.frame_start, scene.frame_end],
        "fps": scene.render.fps,
        "object_count": len(coll.all_objects) if coll else 0,
        "total_tris": total_tris,
        "objects": objects,
        "materials": materials,
        "material_details": material_details,
        "actions": actions,
        "action_details": action_details,
        "physics": physics,
        "selection": selection,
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
