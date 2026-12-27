"""Veículos modulares: add_vehicle monta as peças e edit_vehicle troca só o que foi pedido.

O carro é um objeto-raiz (a carroceria) com as peças como filhas: mover a raiz leva tudo, e roda,
porta e capô giram no próprio eixo. A receita fica guardada na raiz, por isso dá para trocar a
roda ou a cor depois sem refazer posição nem animação.
"""

import json
import math
import re
import zlib

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import bikes, buildkit, cars, modules, scene, tools

FACE = Matrix.Rotation(math.radians(-90), 4, "Z")  # frente +X vira -Y
MODELS = {**cars.MODELS, **bikes.MODELS}
KINDS = tuple(MODELS)
error = modules._error
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
BODIES = ("bau", "cacamba", "tanque", "plataforma")
KEYS = {"low_poly", "kind", "color", "second_color", "wheels", "wheel_color", "lights", "grille", "extras", "body", "open", "scale"}
OPEN = {"portas", "capo", "porta_malas", "porta_frente_esquerda", "porta_frente_direita", "porta_tras_esquerda", "porta_tras_direita", "porta_lateral", "guidao"}


def _choice(args, key, options):
    value = args.get(key)
    if value is not None and value not in options:
        raise error(f"{key} não tem {value!r}.", f"Use: {', '.join(options)}.")
    return value


def _hex(args, key):
    value = args.get(key)
    if value is not None and not HEX.match(str(value)):
        raise error(f"{key} precisa ser hex #RRGGBB.", 'Ex.: "#C2512F".')
    return value.upper() if value else None


def _spec(args):
    kind = _choice(args, "kind", KINDS) or "sedan"
    extras = args.get("extras")
    if extras is None:
        extras = MODELS[kind].get("extras", [])
    if not isinstance(extras, list):
        raise error("extras é uma lista.", f"Use: {', '.join(cars.EXTRAS)}.")
    known = bikes.EXTRAS if kind in bikes.MODELS else cars.EXTRAS
    for item in extras:
        if item not in known:
            raise error(f"{kind} não tem o extra {item!r}.", f"Use: {', '.join(known)}.")
    opened = args.get("open") or {}
    if not isinstance(opened, dict) or set(opened) - OPEN:
        raise error("open é {peça: graus}.", f"Peças: {', '.join(sorted(OPEN))}.")
    return {
        "kind": kind, "color": _hex(args, "color"), "second": _hex(args, "second_color"),
        "wheel": _choice(args, "wheels", cars.WHEELS), "wheel_color": _hex(args, "wheel_color"),
        "light": _choice(args, "lights", cars.LIGHTS), "grille": _choice(args, "grille", cars.GRILLES),
        "extras": list(dict.fromkeys(extras)), "body": _choice(args, "body", BODIES),
        "open": {k: tools._num(v, f"open.{k}", -45.0 if k == "guidao" else 0.0, 45.0 if k == "guidao" else 90.0) for k, v in opened.items()},
        "scale": tools._num(args.get("scale"), "scale", 0.01, 100.0, 1.0),
        "low": bool(args.get("low_poly")),
    }


def _wheel_side(base, sign, k, double=0.0):
    """A roda é feita uma vez, com a face em +Z, e virada para o lado de fora de cada lado."""
    b = buildkit.Build()
    turned = Matrix.Scale(k, 4) @ FACE @ buildkit.turn(-90 * sign, "X")
    b.materials = list(base.materials)
    b.verts = [turned @ v for v in base.verts]
    b.faces, b.uvs, b.slots, b.smooth = [list(f) for f in base.faces], list(base.uvs), list(base.slots), list(base.smooth)
    if double:
        n, step = len(b.verts), FACE @ Vector((0, -sign * double * k, 0))
        b.verts += [v + step for v in b.verts]
        b.faces += [[i + n for i in f] for f in b.faces]
        b.uvs, b.slots, b.smooth = b.uvs * 2, b.slots * 2, b.smooth * 2
    return b


def _pieces(spec):
    with buildkit.low_poly(spec.get("low")):
        return _assemble(spec)


def _assemble(spec):
    """[(sufixo, malha, matriz local à raiz, mãe)] com a frente em -Y e na escala pedida."""
    k = spec["scale"]
    made, wheels = [], {}
    if spec["kind"] in bikes.MODELS:
        car = bikes.Bike(spec)
        frames = {}
        for name, (build, frame, mother) in car.parts.items():
            frames[name] = frame
            full = Matrix.Translation(frame.translation * k) @ frame.to_3x3().to_4x4()
            inside = full.inverted()
            build.verts = [inside @ (v * k) for v in build.verts]
            up = frames.get(mother)
            up = Matrix.Translation(up.translation * k) @ up.to_3x3().to_4x4() if up else FACE.inverted()
            made.append((name, build, up.inverted() @ full, mother))
        first = made[0]
        first[1].verts = [FACE @ v for v in first[1].verts]
        made[0] = (first[0], first[1], Matrix.Identity(4), None)
        return car, made
    car = cars.Car(spec)
    for name, part in car.parts.items():
        spot = Matrix.Translation(FACE @ (Vector(part[1]) * k))
        if name.startswith("Roda"):
            base, _, sign, double = part
            key = (sign, bool(double))
            if key not in wheels:
                wheels[key] = _wheel_side(base, sign, k, car.m["tire"] * 1.12 if double else 0.0)
            made.append((name, wheels[key], spot, None))
        elif part[0].faces:
            pivot = Vector(part[1])
            part[0].verts = [FACE @ ((v - pivot) * k) for v in part[0].verts]
            made.append((name, part[0], spot, None))
    made.sort(key=lambda p: p[0] != "Carroceria")
    return car, made


def _opening(name, opened):
    """Giro da peça móvel, em graus, no eixo da dobradiça."""
    if name in ("Capo", "PortaMalas"):
        return (0, opened.get("capo" if name == "Capo" else "porta_malas", 0.0))
    if name.startswith("Porta"):
        side = "esquerda" if name.endswith("E") else "direita"
        where = "frente" if name.startswith("PortaD") else "tras"
        return (1 if side == "esquerda" else -1, opened.get(f"porta_{where}_{side}", opened.get("portas", 0.0)))
    return (0, 0.0)


def _pose(obj, name, opened):
    axis, angle = _opening(name, opened)
    if name == "Direcao":
        obj.rotation_euler = (obj.matrix_basis.to_3x3() @ Matrix.Rotation(math.radians(opened.get("guidao", 0.0)), 3, "Z")).to_euler()
        return
    if name == "PortaPassageiros" or not name.startswith(("Porta", "Capo")):
        return
    if name.startswith("PortaC"):  # van: corre para trás, por fora
        slide = opened.get("porta_lateral", 0.0) / 90
        obj.location += Vector((axis * 0.09 * min(1, slide * 8), 1.18 * slide, 0)) * obj["meshloom_scale"]
    elif name == "Capo":
        obj.rotation_euler = (math.radians(-angle), 0, 0)
    elif name == "PortaMalas":
        obj.rotation_euler = (math.radians(angle), 0, 0)
    else:
        obj.rotation_euler = (0, 0, math.radians(-angle * axis))


def _summary(root, car, made, extra=""):
    names = [p[0] for p in made[1:]]
    size = [round(v, 2) for v in _size(root)]
    tris = sum(scene.triangles(o) for o in [root, *root.children_recursive])
    text = f"{root.name}: {car.m['kind']}, {size[0]} × {size[1]} × {size[2]} m, {len(made)} peças, {tris} tris. Frente para -Y. Peças filhas: {root.name}_ + {', '.join(names)}.{extra}"
    if any(n.startswith("Roda") for n in names):
        radius = car.m["R"] * json.loads(root["meshloom_vehicle"])["scale"]
        text += f" Roda gira em X: 360° anda {2 * math.pi * radius:.2f} m."
    return text, {"name": root.name, "size_m": size, "parts": [f"{root.name}_{n}" for n in names], "wheel_radius_m": round(car.m["R"], 4)}


def _size(root):
    bpy.context.view_layer.update()
    inv = root.matrix_world.inverted()
    pts = [inv @ o.matrix_world @ Vector(c) for o in [root, *root.children_recursive] for c in o.bound_box]
    return [max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)]


def _print(obj):
    """Impressão da peça: muda se alguém editou a malha ou trocou o material dela."""
    mesh = obj.data
    co = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", co)
    data = np.round(co, 4).tobytes() + "|".join(m.name if m else "" for m in mesh.materials).encode()
    return f"{len(mesh.polygons)}:{zlib.crc32(data)}"


def _rest(obj):
    return [round(v, 5) for v in (*obj.location, *obj.rotation_euler, *obj.scale)]


def _settle(obj):
    """Guarda como a peça saiu do molde; o que diferir disso foi alguém que mexeu."""
    obj["meshloom_print"], obj["meshloom_rest"] = _print(obj), _rest(obj)


def _touched(obj):
    moved = "meshloom_rest" in obj and any(abs(a - b) > 1e-4 for a, b in zip(obj["meshloom_rest"], _rest(obj)))
    return moved, "meshloom_print" in obj and obj["meshloom_print"] != _print(obj)


def _attach_children(root, made, spec, keep=None):
    """Põe ou atualiza as peças; devolve as que ficaram como o usuário deixou."""
    keep, opened, kept = keep or {}, spec["open"], []
    meshes = {}
    for name, b, spot, mother in made[1:]:
        full = f"{root.name}_{name}"
        if id(b) not in meshes:
            meshes[id(b)] = b.mesh(full)
        old = keep.get(full)
        if old is not None:
            moved, edited = _touched(old)
            if edited:
                kept.append(name)
            else:
                old.data = meshes[id(b)]
            if not moved and not old.animation_data:
                old.matrix_basis = spot
                _pose(old, name, opened)
            if not moved and not edited:
                _settle(old)
            continue
        obj = bpy.data.objects.new(full, meshes[id(b)])
        scene.ensure_collection().objects.link(obj)
        obj.parent = bpy.data.objects.get(f"{root.name}_{mother}") if mother else root
        obj.matrix_basis = spot
        obj["meshloom_module"], obj["meshloom_scale"] = "peca_de_veiculo", spec["scale"]
        _pose(obj, name, opened)
        _settle(obj)
    for mesh in meshes.values():
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)
    return kept


def tool_add_vehicle(args):
    args = {k: v for k, v in args.items() if v is not None}
    tools._reject_unknown(args, KEYS | {"name", "location_m", "rotation_deg", "attach"}, 'Ex.: {"name":"SN_Carro","kind":"suv","color":"#1F5FA8"}.')
    name = modules._free(args.get("name"))
    spec = _spec(args)
    location = tools._vec(args.get("location_m", [0, 0, 0]), "location_m")
    rotation = modules._turn(args.get("rotation_deg"))
    car, made = _pieces(spec)
    taken = [f"{name}_{p[0]}" for p in made if bpy.data.objects.get(f"{name}_{p[0]}")]
    if taken:
        raise error(f"Já existe {taken[0]}.", "Escolha outro name.", "OBJECT_EXISTS")
    before = scene.snapshot_state()
    root = modules._new(name, made[0][1], location)
    root.rotation_euler = [math.radians(v) for v in rotation]
    root["meshloom_module"] = "veiculo"
    root["meshloom_vehicle"] = json.dumps(spec)
    _attach_children(root, made, spec)
    root["meshloom_print"] = _print(root)
    if args.get("attach") is not None:
        modules._snap(root, args["attach"])
    text, data = _summary(root, car, made)
    return modules._finish(before, [root], text, data)


def tool_edit_vehicle(args):
    args = dict(args)
    tools._reject_unknown(args, KEYS | {"object", "reset"}, 'Ex.: {"object":"SN_Carro","wheels":"raiada","open":{"portas":60}}.')
    root = tools._lookup(args.pop("object", None))
    while root.parent is not None and "meshloom_vehicle" not in root:
        root = root.parent
    if "meshloom_vehicle" not in root:
        raise error(f"{root.name} não é um veículo do add_vehicle.", "Para outra peça use set_transform, assign_material ou delete_object.")
    old = json.loads(root["meshloom_vehicle"])
    names = {"low_poly": "low", "second_color": "second", "wheels": "wheel", "lights": "light"}
    merged = {
        "kind": old["kind"], "color": old["color"], "second_color": old["second"], "wheels": old["wheel"], "wheel_color": old["wheel_color"],
        "low_poly": old.get("low", False), "lights": old["light"], "grille": old["grille"], "extras": old["extras"], "body": old["body"], "open": old["open"], "scale": old["scale"],
    }
    if args.get("kind") and args["kind"] != old["kind"] and "extras" not in args:
        merged["extras"] = None
    if isinstance(args.get("open"), dict):
        args["open"] = {**old["open"], **args["open"]}
    reset = bool(args.pop("reset", False))
    merged.update(args)  # null apaga a escolha e volta ao padrão do modelo
    spec = _spec(merged)
    changed_keys = sorted(k for k in KEYS if spec.get(names.get(k, k)) != old.get(names.get(k, k)))
    if not changed_keys and not reset:
        raise error("Nada mudou.", f"Campos: {', '.join(sorted(KEYS))}.")
    before = scene.snapshot_state()
    car, made = _pieces(spec)
    keep = {o.name: o for o in root.children_recursive}
    wanted = {f"{root.name}_{p[0]}" for p in made}
    meshes = [root.data] + [o.data for o in keep.values() if o.type == "MESH"]
    kept = []
    if root.get("meshloom_print") == _print(root) or reset:
        root.data = made[0][1].mesh(root.name)
        root["meshloom_print"] = _print(root)
    else:
        kept.append(made[0][0])
    root["meshloom_vehicle"] = json.dumps(spec)
    if reset:
        for obj in keep.values():
            obj.pop("meshloom_print", None)
            obj.pop("meshloom_rest", None)
    kept += _attach_children(root, made, spec, keep)
    for name, obj in keep.items():
        if obj.get("meshloom_module") == "peca_de_veiculo" and name not in wanted:
            bpy.data.objects.remove(obj)
    for mesh in set(meshes):
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)
    note = f" Mudou: {', '.join(changed_keys) or 'tudo refeito do molde'}."
    if kept:
        note += f" Mantive como você deixou: {', '.join(kept)} (reset true refaz do molde)."
    text, data = _summary(root, car, made, note)
    return modules._finish(before, [root], text, data)


def _vehicle_of(obj):
    while obj is not None and "meshloom_vehicle" not in obj:
        obj = obj.parent
    return obj


def tool_drive_vehicle(args):
    """Anda de verdade: arranca, curva e freia, com a roda girando no chão e a moto deitando."""
    args = {k: v for k, v in args.items() if v is not None}
    tools._reject_unknown(args, {"object", "distance_m", "turn_deg", "frame_start", "frame_end", "from_stop", "to_stop", "door", "sound"}, 'Ex.: {"object":"SN_Carro","distance_m":60}.')
    root = _vehicle_of(tools._lookup(args.get("object")))
    if root is None:
        raise error("drive_vehicle só dirige veículo do add_vehicle.", "Para outro objeto use keyframe_object.")
    sc = bpy.context.scene
    distance = tools._num(args.get("distance_m"), "distance_m", -500.0, 5000.0, 50.0)
    turn = math.radians(tools._num(args.get("turn_deg"), "turn_deg", -720.0, 720.0, 0.0))
    first = tools._int(args.get("frame_start"), "frame_start", 0, 100000, sc.frame_start)
    fps = sc.render.fps / sc.render.fps_base
    # Sem quadro final, a cena estica até uma arrancada plausível: pico perto de 90 km/h.
    need = first + round(fps * (abs(distance) * 1.7 / 25 + (3.6 if args.get("door") else 0)))
    last = tools._int(args.get("frame_end"), "frame_end", 1, 100000, max(sc.frame_end, need, first + 30))
    if last - first < 10:
        raise error("O percurso precisa de 10 quadros ou mais.", "Aumente frame_end.")
    spec = json.loads(root["meshloom_vehicle"])
    model = MODELS[spec["kind"]]
    bike = spec["kind"] in bikes.MODELS
    before = scene.snapshot_state()
    kids = {o.name[len(root.name) + 1 :]: o for o in root.children_recursive}
    go = first
    if args.get("door") and "PortaDE" in kids:  # entra, bate a porta e só então sai
        door, go = kids["PortaDE"], first + round(fps * 3.6)
        if last - go < 10:
            raise error("Não sobra quadro para andar depois da porta.", f"Use frame_end acima de {go + 60}.")
        for frame, angle in ((first, -55), (first + round(fps * 0.9), -55), (first + round(fps * 1.4), 0)):
            door.rotation_euler = (0, 0, math.radians(angle))
            door.keyframe_insert("rotation_euler", frame=frame)
    # Velocidade em trapézio com cantos macios; a área sob ela é o percurso.
    n = last - go
    t = np.linspace(0, 1, n * 4 + 1)
    soft = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1))
    pace = np.ones_like(t)
    if args.get("from_stop", True):
        pace = pace * soft(t / 0.8) ** 0.7
    if args.get("to_stop", False):
        pace = pace * soft((1 - t) / 0.28) ** 0.8
    along = np.concatenate([[0], np.cumsum((pace[1:] + pace[:-1]) / 2)])
    along = along / along[-1] * distance
    share = soft((along / distance - 0.12) / 0.76) if distance else np.zeros_like(along)
    base = root.rotation_euler.z
    heading = base + turn * share
    step = np.diff(along)
    mid = (heading[1:] + heading[:-1]) / 2
    x = root.location.x + np.concatenate([[0], np.cumsum(step * np.sin(mid))])
    y = root.location.y + np.concatenate([[0], np.cumsum(-step * np.cos(mid))])
    speed = np.gradient(along) * 4 * fps
    bend = np.gradient(heading) / np.where(np.abs(np.gradient(along)) < 1e-6, np.inf, np.gradient(along))
    scale = spec["scale"]
    wheels = {name: o for name, o in kids.items() if name.startswith("Roda")}
    rest = {name: tuple(o.rotation_euler) for name, o in wheels.items()}
    axle = (model["wb"] if bike else model["axles"][1] - model["axles"][0]) * scale
    fork = kids.get("Direcao")
    fork_rest = fork.matrix_basis.to_3x3().copy() if fork else None
    every = 2 if turn else 3
    frames = sorted({go, last, *range(go, last, every)})
    for f in frames:
        i = (f - go) * 4
        lean = math.atan(speed[i] ** 2 * bend[i] / 9.81) * 0.85 if bike else 0.0
        root.location = (x[i], y[i], root.location.z)
        root.rotation_euler = (root.rotation_euler.x, max(-0.9, min(0.9, lean)), heading[i])
        root.keyframe_insert("location", frame=f)
        root.keyframe_insert("rotation_euler", frame=f)
        steer = max(-0.6, min(0.6, math.atan(axle * bend[i])))
        for name, o in wheels.items():
            radius = (model["Rf"] if bike and name == "RodaD" else model["R"]) * scale
            a = rest[name]
            o.rotation_euler = (a[0] + along[i] / radius, a[1], steer if not bike and name.startswith("RodaD") else a[2])
            o.keyframe_insert("rotation_euler", frame=f)
        if fork is not None and turn:
            fork.rotation_euler = (fork_rest @ Matrix.Rotation(steer, 3, "Z")).to_euler()
            fork.keyframe_insert("rotation_euler", frame=f)
    for o in [root, *wheels.values(), *([fork] if fork is not None and turn else [])]:
        for curve in _curves(o.animation_data.action):
            for key in curve.keyframe_points:
                if go <= key.co.x <= last:
                    key.interpolation = "LINEAR"
    sc.frame_end = max(sc.frame_end, last)
    sc.frame_set(first)
    text = f"{root.name} anda {abs(distance):g} m do quadro {go} ao {last}, até {np.abs(speed).max() * 3.6:.0f} km/h"
    text += f", virando {math.degrees(turn):g}°" if turn else ""
    text += ", rodas no passo do chão." if not args.get("door") else ", depois de bater a porta; rodas no passo do chão."
    data = {"name": root.name, "end_location_m": [round(float(x[-1]), 3), round(float(y[-1]), 3), round(root.location.z, 3)], "top_kmh": round(float(np.abs(speed).max()) * 3.6, 1), "frame_start": first, "frame_end": last}
    if np.abs(speed).max() > 95:
        text += " Está rápido demais para parecer real: aumente frame_end ou diminua distance_m."
    from . import sounds

    if args.get("sound", True):
        try:
            heard = sounds.tool_add_motion_sound({"object": root.name, "stop": bool(args.get("to_stop", False))})
            text += " Som: " + heard["summary"]
        except tools.ToolError as problem:
            text += f" Sem som: {problem}"
    return modules._finish(before, [root], text, data)


def remove_vehicle(root):
    from . import sounds

    tree = [root, *root.children_recursive]
    gone = [o.name for o in tree]
    meshes = {o.data for o in tree if o.type == "MESH"}
    actions = scene.actions_of(tree)
    _, strips = tools._audio_strips(bpy.context.scene)
    for strip in [s for s in strips or [] if s.name == sounds.track_name(root)]:
        strips.remove(strip)
    for o in tree:
        bpy.data.objects.remove(o)
    for mesh in meshes:
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)
    scene.purge_actions(actions)
    return gone


def copy_vehicle(root, matrix):
    """Outro igual, com peças próprias que dividem a malha; sem a animação do primeiro."""
    n = 2
    while bpy.data.objects.get(f"{root.name}_{n}") is not None:
        n += 1
    name, twins = f"{root.name}_{n}", {}
    for old in [root, *root.children_recursive]:
        new = old.copy()
        new.animation_data_clear()
        new.name = name if old is root else name + old.name[len(root.name) :]
        scene.ensure_collection().objects.link(new)
        twins[old] = new
        if old is not root:
            new.parent, new.matrix_parent_inverse = twins[old.parent], old.matrix_parent_inverse.copy()
    twins[root].matrix_world = matrix
    return twins[root]


def _curves(action):
    if hasattr(action, "fcurves"):
        return list(action.fcurves)
    return [c for layer in action.layers for strip in layer.strips for bag in strip.channelbags for c in bag.fcurves]


HANDLERS = {"add_vehicle": tool_add_vehicle, "edit_vehicle": tool_edit_vehicle, "drive_vehicle": tool_drive_vehicle}
MUTATING = set(HANDLERS)
SCHEMAS = []
