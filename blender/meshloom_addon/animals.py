"""Animais realistas do acervo (CC0 e CC-BY, já normalizados) e modelos vivos do próprio usuário."""

import json
import math
import os
import re
import unicodedata

import bpy
from mathutils import Matrix, Vector

from . import scene, tools
from .people import library_path

_cache = {}


def _error(message, hint="", code="INVALID_PARAM"):
    return tools.ToolError(code, message, hint)


def catalog():
    if "catalog" not in _cache:
        with open(library_path("bichos", "bichos.json"), encoding="utf-8") as fh:
            _cache["catalog"] = json.load(fh)
    return _cache["catalog"]


def _plain(text):
    text = unicodedata.normalize("NFD", str(text).lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in text if not unicodedata.combining(c))).strip()


def find(species):
    """Slug do animal pedido, aceitando nome em português, inglês e plural simples."""
    want = _plain(species)
    cat = catalog()
    if want.replace(" ", "_") in cat:
        return want.replace(" ", "_")
    for loose in (False, True):
        for slug, row in cat.items():
            words = [_plain(row["nome"]), slug.replace("_", " "), *(_plain(w) for w in row["termos"].split())]
            if want in words or want.rstrip("s") in words:
                return slug
            if loose and any(len(w) > 3 and re.search(rf"\b{re.escape(w)}\b", want) for w in words):
                return slug
    raise _error(
        f"O acervo não tem {species!r}.",
        f"Tem: {', '.join(cat)}. Fora da lista, ofereça ao usuário o parecido mais próximo ou peça um arquivo .glb dele e use path. "
        "Não monte bicho realista com primitivas.",
        "SPECIES_NOT_FOUND",
    )


def _bounds(objects):
    points = [o.matrix_world @ Vector(c) for o in objects for c in o.evaluated_get(bpy.context.evaluated_depsgraph_get()).bound_box]
    return Vector([min(p[i] for p in points) for i in range(3)]), Vector([max(p[i] for p in points) for i in range(3)])


def _owners(objects):
    for obj in objects:
        if obj.animation_data:
            yield obj
        keys = getattr(obj.data, "shape_keys", None) if obj.type == "MESH" else None
        if keys and keys.animation_data:
            yield keys


def _clips(objects):
    return sorted({t.name for o in _owners(objects) for t in o.animation_data.nla_tracks})


LIBRARY_FPS = 24


def _play(objects, clip, start, end, speed):
    """Repete o clipe do quadro start ao end; os outros clipes ficam mudos."""
    for owner in _owners(objects):
        data = owner.animation_data
        data.action = None
        for track in data.nla_tracks:
            track.mute = track.name != clip
            if track.mute:
                continue
            strip = track.strips[0]
            strip.frame_start_ui = start
            strip.scale = 1.0 / speed
            length = max(1.0, (strip.action_frame_end - strip.action_frame_start) / speed)
            strip.repeat = max(1.0, (end - start) / length)
            strip.extrapolation = "HOLD"


def _seconds(objects, clip, fps):
    return max(
        ((t.strips[0].action_frame_end - t.strips[0].action_frame_start) / fps for o in _owners(objects) for t in o.animation_data.nla_tracks if t.name == clip),
        default=0.0,
    )


def _wash(objects, color):
    """Tinge a pelagem: mistura multiplicativa na cor base, sem tocar na textura."""
    for mat in {s.material for o in objects for s in o.material_slots if s.material and s.material.node_tree}:
        tree = mat.node_tree
        for bsdf in [n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"]:
            socket = bsdf.inputs["Base Color"]
            mix = tree.nodes.new("ShaderNodeMix")
            mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
            mix.inputs[0].default_value = 1.0
            mix.inputs[7].default_value = tools._hex_to_linear(color)
            if socket.is_linked:
                tree.links.new(socket.links[0].from_socket, mix.inputs[6])
            else:
                mix.inputs[6].default_value = socket.default_value
            tree.links.new(mix.outputs[2], socket)


def _motion(args, clips, objects, root, default):
    sc = bpy.context.scene
    clip = args.get("animation", default)
    if clip is not None and clip != "nenhuma" and clip not in clips:
        raise _error(f"animation não tem {clip!r}.", f"Clipes: {', '.join(clips) or 'nenhum, este animal é parado'}.")
    speed = tools._num(args.get("speed", 1.0), "speed", 0.1, 5.0)
    start = sc.frame_start
    travel = args.get("travel_m")
    if travel is not None:
        travel = tools._num(travel, "travel_m", -500, 500)
    if args.get("duration_s") is not None:
        sc.frame_end = start + round(tools._num(args["duration_s"], "duration_s", 0.2, 120) * sc.render.fps)
    pace = json.loads(root.get("meshloom_pace", "{}")).get(clip)
    if travel and pace and args.get("speed") is None:
        # Sem speed, o passo acompanha o percurso para o pé não patinar.
        speed = min(3.0, max(0.4, abs(travel) / ((sc.frame_end - start) / sc.render.fps) / pace))
    root["meshloom_speed"] = speed
    # Cada clipe foi gravado numa altura: sobe ou desce o conjunto para a sola ficar no chão.
    lift = -json.loads(root.get("meshloom_ground", "{}")).get(clip, 0.0)
    for obj in root.children:
        obj.matrix_parent_inverse = Matrix.Translation((0, 0, lift - root.get("meshloom_lift", 0.0))) @ obj.matrix_parent_inverse
    root["meshloom_lift"] = lift
    for obj in objects:
        pose = obj.get("meshloom_pose")
        if obj.type == "ARMATURE" and pose and len(pose) == 16 * len(obj.pose.bones):
            # Clipe que não grava um osso herdaria a pose do clipe anterior.
            for i, bone in enumerate(obj.pose.bones):
                bone.matrix_basis = Matrix([pose[16 * i + 4 * j : 16 * i + 4 * j + 4] for j in range(4)])
    if clip and clip != "nenhuma":
        _play(objects, clip, start, sc.frame_end, speed * root["meshloom_fps"] / sc.render.fps)
    else:
        clip = None
        for owner in _owners(objects):
            for track in owner.animation_data.nla_tracks:
                track.mute = True
    if travel is not None:
        # Anda na direção do focinho (-Y local), em linha reta e velocidade constante.
        here = root.location.copy()
        there = here + root.rotation_euler.to_matrix() @ Vector((0, -travel, 0))
        for frame, place in ((start, here), (sc.frame_end, there)):
            root.location = place
            root.keyframe_insert("location", frame=frame)
        action = root.animation_data.action
        curves = action.fcurves if hasattr(action, "fcurves") else [c for l in action.layers for s in l.strips for b in s.channelbags for c in b.fcurves]
        for curve in curves:
            for key in curve.keyframe_points:
                key.interpolation = "LINEAR"
        root.location = here
    sc.frame_set(start)
    return clip


def _pace_text(root, clip, travel):
    pace = json.loads(root.get("meshloom_pace", "{}")).get(clip)
    if not pace:
        return ""
    sc = bpy.context.scene
    seconds = (sc.frame_end - sc.frame_start) / sc.render.fps
    if not travel:
        return f"Está andando no lugar: o passo natural é {pace:.2g} m/s, então travel_m {pace * seconds:.2g} cobre os {seconds:.3g} s da cena. "
    needed = abs(travel) / seconds / pace
    if needed > 3.0:
        return f"O percurso pede {needed:.1f}× o passo natural ({pace:.2g} m/s) e o pé vai patinar: aumente duration_s ou encurte travel_m. "
    faster = {c: v for c, v in json.loads(root["meshloom_pace"]).items() if v > pace * 1.3}
    if needed > 1.7 and faster:
        return f"Passo em {root['meshloom_speed']:.2g}×, apressado: nesse percurso use animation {min(faster, key=faster.get)!r}. "
    return f"Passo em {root['meshloom_speed']:.2g}× para acompanhar o percurso. "


def tool_add_animal(args):
    tools._reject_unknown(
        args, {"name", "species", "path", "size_m", "animation", "speed", "duration_s", "travel_m", "color", "location_m", "rotation_deg"},
        'Ex.: {"name":"SN_Rex","species":"cachorro","animation":"sentado"}.',
    )
    name = tools._check_name(args.get("name"))
    if len(name) > 40:
        raise _error("name longo demais para nomear as peças.", "Use até 40 caracteres.")
    if bool(args.get("species")) == bool(args.get("path")):
        raise _error("Passe species ou path, um dos dois.", "species vem do acervo; path é um .glb do usuário.")
    row, slug = None, None
    if args.get("species"):
        slug = find(args["species"])
        row = catalog()[slug]
        path = library_path("bichos", row["arquivo"])
    else:
        path = os.path.expanduser(str(args["path"]))
        if not path.lower().endswith((".glb", ".gltf")) or not os.path.isfile(path):
            raise _error(f"Não achei um .glb ou .gltf em {path}.", "Peça ao usuário o caminho completo do arquivo.", "FILE_NOT_FOUND")
    size = args.get("size_m")
    if size is not None:
        size = tools._num(size, "size_m", 0.002, 60)
    color = args.get("color")
    if color is not None and not re.match(r"^#[0-9A-Fa-f]{6}$", str(color)):
        raise _error("color precisa ser hex #RRGGBB.")
    location = tools._vec(args.get("location_m", [0.0, 0.0, 0.0]), "location_m")
    rotation = tools._vec(args.get("rotation_deg", [0.0, 0.0, 0.0]), "rotation_deg")
    if bpy.data.objects.get(name) is not None:
        raise _error(f"Já existe {name}.", "Escolha outro name ou delete_object antes.", "OBJECT_EXISTS")
    before = scene.snapshot_state()
    coll = scene.ensure_collection()
    known = set(bpy.data.objects)
    frames = (bpy.context.scene.frame_start, bpy.context.scene.frame_end, bpy.context.scene.frame_current)
    try:
        if row:
            with bpy.data.libraries.load(path) as (source, target):
                target.collections = list(source.collections)
            for loaded in target.collections:
                for obj in loaded.objects:
                    coll.objects.link(obj)
                bpy.data.collections.remove(loaded)
        else:
            bpy.ops.import_scene.gltf(filepath=path)
        fresh = [o for o in bpy.data.objects if o not in known]
        for obj in fresh:
            if obj.type == "ARMATURE":  # antes de qualquer clipe mexer
                obj["meshloom_pose"] = [x for b in obj.pose.bones for row_ in b.matrix_basis for x in row_]
        meshes = [o for o in fresh if o.type == "MESH" and not o.name.startswith("Icosphere")]
        if not meshes:
            raise _error("O arquivo não tem malha.", "Confira o .glb com o usuário.")
        for obj in [o for o in fresh if o.type in {"CAMERA", "LIGHT"} or o.name.startswith("Icosphere")]:
            fresh.remove(obj)
            bpy.data.objects.remove(obj, do_unlink=True)
        clips = _clips(fresh)
        motion = {"animation": args.get("animation", next((c for c in ("parado", "voo", "nada") if c in clips), clips[0] if clips else None))}
        if motion["animation"] not in (None, "nenhuma") and motion["animation"] not in clips:
            raise _error(f"animation não tem {motion['animation']!r}.", f"Clipes: {', '.join(clips) or 'nenhum, este animal é parado'}.")
    except Exception as exc:
        for obj in [o for o in bpy.data.objects if o not in known]:
            bpy.data.objects.remove(obj, do_unlink=True)
        if isinstance(exc, tools.ToolError):
            raise
        raise _error(f"Não consegui abrir o arquivo: {exc}", "Exporte de novo em .glb.", "IMPORT_FAILED")
    finally:
        bpy.context.scene.frame_start, bpy.context.scene.frame_end = frames[:2]
        bpy.context.scene.frame_set(frames[2])
    root = bpy.data.objects.new(name, None)
    root.empty_display_type = "ARROWS"
    coll.objects.link(root)
    for obj in fresh:
        for other in list(obj.users_collection):
            other.objects.unlink(obj)
        coll.objects.link(obj)
    if row is None:
        bpy.context.view_layer.update()
        low, high = _bounds(meshes)
        shift = Matrix.Translation(-Vector(((low.x + high.x) / 2, (low.y + high.y) / 2, low.z)))
        natural = max(high - low)
        factor = (size or natural) / natural
        fit = Matrix.Scale(factor, 4) @ shift
    else:
        natural = max(row["medidas_m"])
        factor = (size or natural) / natural
        fit = Matrix.Scale(factor, 4)
    for obj in [o for o in fresh if o.parent is None]:
        obj.parent = root
        obj.matrix_parent_inverse = fit @ obj.matrix_parent_inverse
    order = sorted(meshes, key=lambda o: -len(o.data.polygons))
    for i, obj in enumerate(order):
        obj.name = obj.data.name = f"{name}_Corpo" if i == 0 else f"{name}_Parte{i}"
        for slot in obj.material_slots:
            if slot.material and not slot.material.name.startswith("SN_Mat_"):
                slot.material.name = f"SN_Mat_{name[3:]}_{re.sub(r'[^A-Za-z0-9]+', '_', slot.material.name)[:20] or 'Pele'}"
                slot.material["meshloom_preset"], slot.material["meshloom_texture"] = "custom", "image"
    rigs = [o for o in fresh if o.type == "ARMATURE"]
    for i, obj in enumerate(rigs):
        obj.name = f"{name}_Rig" + (str(i + 1) if i else "")
        obj.data.display_type = "STICK"
    for i, obj in enumerate([o for o in fresh if o.type == "EMPTY"]):
        obj.name, obj.hide_viewport = f"{name}_No{i + 1}", False
        obj.empty_display_size = 0.001
    root.empty_display_size = natural * factor * 0.25
    for obj in fresh:
        # No resumo da cena entram só o controle e o corpo: um pavão tem 132 peças.
        if obj != order[0]:
            obj["meshloom_part"] = True
    if color:
        _wash(meshes, color)
    root.location, root.rotation_euler = location, [math.radians(a) for a in rotation]
    root["meshloom_pace"] = json.dumps({c: round(v * factor, 3) for c, v in ((row or {}).get("passo_m_s") or {}).items()})
    root["meshloom_ground"] = json.dumps({c: v * factor for c, v in ((row or {}).get("sola_m") or {}).items()})
    root["meshloom_fps"] = LIBRARY_FPS if row else bpy.context.scene.render.fps
    clip = _motion({**args, **motion}, clips, fresh, root, None)
    if row:
        root["meshloom_credit"] = f"{row['obra']}, de {row['autor']} ({row['licenca']}) {row['fonte']}"
    root["meshloom_animal"] = slug or os.path.basename(path)
    bpy.context.view_layer.update()
    scene.select_only(root)
    changed = scene.diff_state(before, scene.snapshot_state())
    scene.bump()
    size_now = [round(x * factor, 3) for x in row["medidas_m"]] if row else [round(x, 3) for x in (_bounds(meshes)[1] - _bounds(meshes)[0])]
    text = f"{name}: {row['nome'] if row else 'modelo do usuário'}, {size_now[0]} × {size_now[1]} × {size_now[2]} m, olhando para -Y. "
    text += f"Clipes: {', '.join(clips)}; tocando {clip or 'nenhum'}. " if clips else "Não tem animação própria: sirva parado ou anime o conjunto. "
    text += _pace_text(root, clip, args.get("travel_m"))
    text += f"Mova, gire e escale por {name}; troque clipe, velocidade ou percurso com animate_animal."
    if row and row["licenca"] != "CC0":
        text += f" Crédito obrigatório se publicar: {root['meshloom_credit']}."
    return {
        "summary": text,
        "data": {
            "name": name, "species": slug, "parts": [o.name for o in fresh], "armature": rigs[0].name if rigs else None, "size_m": size_now,
            "clips": {c: round(_seconds(fresh, c, root["meshloom_fps"]), 2) for c in clips}, "playing": clip, "credit": root.get("meshloom_credit"), "tris": sum(scene.triangles(o) for o in meshes),
        },
        "changed": changed,
    }


def animal_root(obj):
    while obj is not None:
        if "meshloom_animal" in obj:
            return obj
        obj = obj.parent
    return None


def remove_animal(root):
    names = []
    actions = scene.actions_of([*root.children_recursive, root])
    for obj in [*root.children_recursive, root]:
        names.append(obj.name)
        data = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        if isinstance(data, bpy.types.Mesh) and data.users == 0:
            bpy.data.meshes.remove(data)
        elif isinstance(data, bpy.types.Armature) and data.users == 0:
            bpy.data.armatures.remove(data)
    scene.purge_actions(actions)
    return names


def tool_animate_animal(args):
    tools._reject_unknown(args, {"object", "animation", "speed", "duration_s", "travel_m"}, 'Ex.: {"object":"SN_Rex","animation":"anda","travel_m":3}.')
    root = animal_root(tools._lookup(args.get("object")))
    if root is None:
        raise _error(f"{args.get('object')} não é um animal do add_animal.", "Use o name dado no add_animal.", "NOT_AN_ANIMAL")
    parts = list(root.children_recursive)
    clips = _clips(parts)
    if not clips and args.get("animation"):
        raise _error(f"{root.name} não tem clipes.", "Este modelo é parado: use travel_m ou anime o conjunto.")
    playing = next((t.name for o in _owners(parts) for t in o.animation_data.nla_tracks if not t.mute), None)
    before = scene.snapshot_state()
    if args.get("travel_m") is not None and root.animation_data:
        bpy.context.scene.frame_set(bpy.context.scene.frame_start)
        root.animation_data_clear()
    clip = _motion({k: v for k, v in args.items() if k != "object"}, clips, parts, root, playing)
    changed = tools._mark_modified(scene.diff_state(before, scene.snapshot_state()), root.name)
    scene.bump()
    sc = bpy.context.scene
    text = f"{root.name} toca {clip or 'nenhum clipe'} dos quadros {sc.frame_start} a {sc.frame_end}"
    if args.get("travel_m") is not None:
        text += f" e percorre {tools._fmt(float(args['travel_m']))} m para a frente"
    return {"summary": text + ". " + _pace_text(root, clip, args.get("travel_m")).strip(), "data": {"playing": clip, "clips": clips, "frame_end": sc.frame_end}, "changed": changed}


HANDLERS = {"add_animal": tool_add_animal, "animate_animal": tool_animate_animal}
MUTATING = {"add_animal", "animate_animal"}


def _load_schemas():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "animals_schemas.json")
    with open(path, encoding="utf-8") as fh:
        return [{"type": "function", "function": item} for item in json.load(fh)]


SCHEMAS = _load_schemas()
