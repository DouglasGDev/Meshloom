"""Conjuntos: prédio, monstro e afins são peças do add_module montadas e presas a uma raiz.

Cada peça continua ajustável sozinha (edit_module, painel Ajustar) e o conjunto também: ao refazer
o conjunto, o que alguém mudou numa peça (medida, cor, lugar, malha, animação) é mantido.
"""

import json
import math

import bpy
from mathutils import Euler, Matrix, Vector

from . import modules, scene, tools

TAG = "meshloom_set"
FAMILIES = {}


class Piece:
    """spec é o do add_module; mother é o nome (sem prefixo) da peça em que esta se prende."""

    def __init__(self, name, spec, at=(0, 0, 0), turn=(0, 0, 0), mother="", scale=(1, 1, 1)):
        self.name, self.mother = name, mother
        self.spec = {k: v for k, v in spec.items() if v is not None}
        self.at = at
        self.turn = (0, 0, turn) if isinstance(turn, (int, float)) else turn
        self.scale = scale


class Family:
    """name aparece no painel; keys são os campos aceitos; plan(spec) devolve as peças, a raiz primeiro."""

    def __init__(self, name, tool, keys, check, plan, fields, summary, lift=None):
        self.lift = lift
        self.name, self.tool, self.keys = name, tool, keys
        self.check, self.plan, self.fields, self.summary = check, plan, fields, summary
        FAMILIES[name] = self


def root_of(obj):
    while obj is not None and TAG not in obj:
        obj = obj.parent
    return obj


def read(root):
    data = json.loads(root[TAG])
    return FAMILIES[data["family"]], data["spec"]


def _rest(obj):
    return [round(v, 5) for v in (*obj.location, *obj.rotation_euler, *obj.scale)]


def _moved(obj):
    return "meshloom_rest" in obj and any(abs(a - b) > 1e-4 for a, b in zip(obj["meshloom_rest"], _rest(obj)))


def _dress(obj, spec, meshes, reset):
    """Põe a malha do molde na peça, somando o que a pessoa mudou nela. True se a malha era editada à mão."""
    own = json.loads(obj.get("meshloom_own", "null"))
    now = json.loads(obj.get("meshloom_spec", "null"))
    if obj.data is not None and own is not None and not reset:
        if obj.get("meshloom_print") != modules.mesh_print(obj):
            obj["meshloom_own"] = json.dumps(spec)
            return True
        if now is not None and now.get("kind") == spec["kind"]:
            changed = {k: v for k, v in now.items() if own.get(k) != v}
            dropped = [k for k in own if k not in now]
            built = {k: v for k, v in {**spec, **changed}.items() if k not in dropped}
        elif now is not None:  # trocaram a peça por outra
            built = now
        else:
            built = spec
    else:
        built = spec
    key = json.dumps(built, sort_keys=True)
    if key not in meshes:
        meshes[key] = modules._piece_mesh(obj.name, built)
    old = obj.data
    obj.data = meshes[key]
    if old is not None and old.users == 0 and old is not meshes[key]:
        bpy.data.meshes.remove(old)
    obj["meshloom_module"] = built["kind"]
    modules._remember(obj, built)
    obj["meshloom_own"] = json.dumps(spec)
    return False


def _place(obj, piece):
    obj.location, obj.rotation_euler, obj.scale = piece.at, [math.radians(v) for v in piece.turn], piece.scale
    obj["meshloom_rest"] = _rest(obj)


def _join(root, family, spec, reset=False):
    pieces = family.plan(spec)
    meshes, kept, wanted = {}, [], set()
    before = {o.name: o for o in root.children_recursive if o.get("meshloom_part_of") == root.name}
    if _dress(root, pieces[0].spec, meshes, reset):
        kept.append(root.name)
    for piece in pieces[1:]:
        full = f"{root.name}_{piece.name}"
        wanted.add(full)
        obj = before.get(full)
        fresh = obj is None
        if fresh:
            # Malha provisória: o objeto precisa nascer como malha para receber a do molde.
            obj = bpy.data.objects.new(full, bpy.data.meshes.new("_vazia"))
            scene.ensure_collection().objects.link(obj)
            obj["meshloom_part_of"] = root.name
        if _dress(obj, piece.spec, meshes, reset):
            kept.append(full)
        mother = bpy.data.objects.get(f"{root.name}_{piece.mother}") if piece.mother else root
        if obj.parent is not (mother or root):
            obj.parent = mother or root
            obj.matrix_parent_inverse = Matrix.Identity(4)
        if fresh or reset or not (_moved(obj) or obj.animation_data):
            _place(obj, piece)
        elif full not in kept:
            kept.append(full)
    for name, obj in before.items():
        if name not in wanted:
            for child in list(obj.children):  # o que a pessoa prendeu ali volta para a raiz
                world = child.matrix_world.copy()
                child.parent = root
                child.matrix_world = world
            mesh = obj.data
            bpy.data.objects.remove(obj)
            if mesh is not None and mesh.users == 0:
                bpy.data.meshes.remove(mesh)
    root[TAG] = json.dumps({"family": family.name, "spec": spec})
    return pieces, kept


def add(family, args):
    args = {k: v for k, v in args.items() if v is not None}
    tools._reject_unknown(args, set(family.keys) | {"name", "location_m", "rotation_deg", "attach"}, f"Campos: {', '.join(sorted(family.keys))}.")
    name = modules._free(args.get("name"))
    if len(name) > 36:
        raise modules._error("name longo demais para nomear as peças.", "Use até 36 caracteres.")
    location = tools._vec(args.get("location_m", [0, 0, 0]), "location_m")
    rotation = modules._turn(args.get("rotation_deg"))
    spec = family.check({k: v for k, v in args.items() if k in family.keys})
    taken = [f"{name}_{p.name}" for p in family.plan(spec)[1:] if bpy.data.objects.get(f"{name}_{p.name}")]
    if taken:
        raise modules._error(f"Já existe {taken[0]}.", "Escolha outro name.", "OBJECT_EXISTS")
    before = scene.snapshot_state()
    root = bpy.data.objects.new(name, bpy.data.meshes.new("_vazia"))
    scene.ensure_collection().objects.link(root)
    try:
        pieces, _ = _join(root, family, spec)
    except tools.ToolError:
        remove(root)
        raise
    root.location, root.rotation_euler = location, [math.radians(v) for v in rotation]
    _lift(root, family, spec)
    if args.get("attach") is not None:
        bpy.context.view_layer.update()
        try:
            modules._snap(root, args["attach"], bounds(root))
        except tools.ToolError:
            remove(root)
            raise
    return _finish(before, root, family, spec, pieces, "")


def edit(family, args):
    args = dict(args)
    tools._reject_unknown(args, set(family.keys) | {"object", "reset"}, f"Campos: {', '.join(sorted(family.keys))}.")
    obj = tools._lookup(args.pop("object", None))
    root = root_of(obj)
    if root is None or read(root)[0] is not family:
        raise modules._error(f"{obj.name} não faz parte de um {family.name}.", "Peça solta: edit_module. Outra coisa: set_transform, assign_material.")
    reset = bool(args.pop("reset", False))
    if not args and not reset:
        raise modules._error("Nada mudou.", f"Campos: {', '.join(sorted(family.keys))}.")
    merged = {**read(root)[1], **args}
    if args.get("kind") and args["kind"] != read(root)[1].get("kind"):
        merged = {**args}  # outro tipo começa do molde dele
    spec = family.check({k: v for k, v in merged.items() if v is not None})
    before = scene.snapshot_state()
    pieces, kept = _join(root, family, spec, reset)
    _lift(root, family, spec)
    note = f" Mudou: {', '.join(sorted(args)) or 'tudo refeito do molde'}."
    if kept:
        note += f" Mantive como você deixou: {', '.join(kept[:8])} (reset true refaz do molde)."
    return _finish(before, root, family, spec, pieces, note)


def _lift(root, family, spec):
    """A raiz do monstro é o corpo, no alto das pernas: location_m é o chão, e o corpo sobe isto."""
    new = family.lift(spec) if family.lift else 0.0
    old = root.get("meshloom_lift", 0.0)
    if abs(new - old) > 1e-6 and not (root.animation_data and root.animation_data.action):
        root.location.z += new - old
        root["meshloom_lift"] = new


def _finish(before, root, family, spec, pieces, note):
    names = [root.name] + [f"{root.name}_{p.name}" for p in pieces[1:]]
    text, data = family.summary(root, spec, names)
    shown = ", ".join(n[len(root.name) + 1 :] for n in names[1:25]) + ("..." if len(names) > 25 else "")
    text += f" Peças: {root.name}_ + {shown}. Cada uma se ajusta com edit_module ou set_transform; mover {root.name} leva tudo.{note}"
    result = modules._finish(before, [root], text, {"name": root.name, "objects": names, **data})
    result["data"]["bbox_world"] = bounds(root)
    return result


def bounds(root):
    boxes = [tools._bbox_world(o) for o in (root, *root.children_recursive) if o.type == "MESH"]
    return {"min": [min(b["min"][i] for b in boxes) for i in range(3)], "max": [max(b["max"][i] for b in boxes) for i in range(3)]}


def remove(root):
    for obj in [*root.children_recursive, root]:
        mesh = obj.data if obj.type == "MESH" else None
        bpy.data.objects.remove(obj)
        if mesh is not None and mesh.users == 0:
            bpy.data.meshes.remove(mesh)


def copy(root, name, matrix):
    """Cópia inteira, com as peças dividindo a malha com o original."""
    twins = {}
    for old in (root, *root.children_recursive):
        new = old.copy()
        new.animation_data_clear()
        scene.ensure_collection().objects.link(new)
        twins[old] = new
        new.name = name if old is root else name + old.name[len(root.name) :] if old.name.startswith(root.name) else old.name
        if "meshloom_part_of" in new:
            new["meshloom_part_of"] = name
        if old is not root:
            new.parent = twins[old.parent]
            new.matrix_parent_inverse = old.matrix_parent_inverse.copy()
    twins[root].parent = None
    twins[root].matrix_world = matrix
    return twins[root]


def number(args, key, low, high, default):
    return tools._num(args.get(key), key, low, high, default)


def choice(args, key, options, default):
    value = args.get(key, default)
    if value not in options:
        raise modules._error(f"{key} não tem {value!r}.", f"Use: {', '.join(options)}.")
    return value


def color(args, key, default=None):
    value = args.get(key, default)
    if value is None:
        return None
    return modules._surface("plastico", value, ("plastico", None), key)[1]
