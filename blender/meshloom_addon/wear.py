"""Veste peças do add_module em pessoa, monstro ou animal, no tamanho e no lugar do corpo de cada um."""

import json
import math

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import assembly, modules, modules_monster, modules_wear as W, scene, tools

ITEMS = {}
for _kind in ("acessorio", "armadura", "arma"):
    for _style in W.KINDS[_kind][2]:
        ITEMS[_style] = (_kind, *W.WEAR.get((_kind, _style), (W.HAND, 0.0)))
PAIRED = {W.SHOULDER: ("E", "D"), W.FOREARM: ("E", "D"), W.SHIN: ("E", "D"), W.WRIST: ("E",), W.HAND: ("D",)}
SIDES = {"esquerda": "E", "direita": "D"}
# Corpo para o qual as peças foram desenhadas, em metros.
MODEL = {"cabeca": (0.155, 0.195, 0.235), "pescoco": 0.125, "peito": 0.32, "quadril": 0.3, "ombro": 0.13, "antebraco": 0.255, "canela": 0.42}


def _region(rig, bones, skin=False):
    """Pontos, no repouso, presos a estes ossos: corpo e roupa, porque a pele coberta não existe na malha."""
    pts = []
    for obj in rig.children:
        if obj.type != "MESH" or not obj.vertex_groups or skin and "meshloom_human" not in obj:
            continue
        index = {obj.vertex_groups[n].index for n in bones if n in obj.vertex_groups}
        pts += [v.co[:] for v in obj.data.vertices if sum(g.weight for g in v.groups if g.group in index) > 0.6]
    if not pts:
        raise modules._error("Não achei essa parte do corpo na malha.", "Escolha outra peça ou prenda à mão com parent_object.")
    return np.array(pts)


def _person_spots(rig):
    """{lugar: (osso, matriz no espaço do rig, escala)}; a matriz põe a peça de pé, de frente para -Y."""
    bone = rig.data.bones
    up = Matrix.Identity(4)
    head = _region(rig, ["head"], True)
    top = head[:, 2].max()
    skull = head[head[:, 2] > top - 0.6 * (top - head[:, 2].min())]
    wide, deep = np.ptp(skull[:, 0]), np.ptp(skull[:, 1])
    cy = (skull[:, 1].min() + skull[:, 1].max()) / 2
    k = max(wide / MODEL["cabeca"][0], deep / MODEL["cabeca"][1])
    # Do queixo ao topo; a malha da cabeça desce até o pescoço.
    eye = (bone["eye.L"].head_local + bone["eye.R"].head_local) / 2 if "eye.L" in bone else Vector((0, cy, top - 0.115 * k))
    tall = (top - eye.z) * 2.05
    out = {W.HEAD: ("head", lambda drop: Matrix.Translation((0, cy, top - drop * tall)), k * 1.04)}
    front = head[(np.abs(head[:, 2] - eye.z) < 0.02 * k) & (np.abs(head[:, 0]) < 0.012 * k)]
    bridge = front[:, 1].min() if len(front) else eye.y - 0.03 * k
    out["rosto"] = ("head", lambda drop: Matrix.Translation((0, bridge - 0.006 * k, eye.z - 0.024 * k + drop * k)), wide / 0.152)
    neck = _region(rig, ["neck"], True)
    low = neck[neck[:, 2] < np.percentile(neck[:, 2], 45)]
    width = np.ptp(low[:, 0]) if len(low) else 0.13
    collar = bone["neck"].head_local
    ny = (low[:, 1].min() + low[:, 1].max()) / 2 if len(low) else collar.y
    out[W.NECK] = ("chest", lambda drop: Matrix.Translation((0, ny, collar.z + 0.012)), max(0.8, width / MODEL["pescoco"]) * 1.02)
    chest = _region(rig, ["chest", "spine"])
    trunk = chest[np.abs(chest[:, 0]) < np.percentile(np.abs(chest[:, 0]), 85)]
    mid, waist = bone["chest"].head_local, bone["hips"].head_local
    size = np.ptp(trunk[:, 0]) / MODEL["peito"] * 1.18
    ty = (trunk[:, 1].min() + trunk[:, 1].max()) / 2
    out[W.CHEST] = ("chest", lambda drop: Matrix.Translation((0, ty, collar.z - 0.43 * size)), size)
    out[W.BACK] = ("chest", lambda drop: Matrix.Translation((0, trunk[:, 1].max() + 0.012, collar.z - 0.42 * size)), size)
    hips = _region(rig, ["hips"])
    band = hips[np.abs(hips[:, 2] - (waist.z + 0.05)) < 0.04]
    band = band if len(band) > 8 else hips
    out[W.HIPS] = ("hips", lambda drop: Matrix.Translation((0, (band[:, 1].min() + band[:, 1].max()) / 2, waist.z + 0.03)), np.ptp(band[:, 0]) / MODEL["quadril"] * 1.05)

    def along(a, b):
        """Peça desenhada para baixo (-Z) seguindo o membro, com a frente ainda para -Y."""
        down = (b - a).normalized()
        x = Vector((0, 1, 0)).cross(down).normalized() * -1
        x = -x if x.x < 0 else x
        z = -down
        y = z.cross(x).normalized()
        return Matrix((x, y, z)).transposed().to_4x4()

    for s, m in (("E", ".L"), ("D", ".R")):
        a, b = bone["upper_arm" + m].head_local, bone["forearm" + m].head_local
        c, d = bone["hand" + m].head_local, bone["hand" + m].tail_local
        out[W.SHOULDER + s] = ("upper_arm" + m, lambda drop, a=a: Matrix.Translation(a + Vector((0, 0, 0.012))), (b - a).length / 0.27 * 0.98)
        out[W.FOREARM + s] = ("forearm" + m, lambda drop, b=b, c=c: Matrix.Translation(b + (c - b) * 0.12) @ along(b, c), (c - b).length / MODEL["antebraco"])
        out[W.WRIST + s] = ("forearm" + m, lambda drop, b=b, c=c: Matrix.Translation(b + (c - b) * 0.93) @ along(b, c) @ Matrix.Rotation(math.radians(90 if s == "E" else -90), 4, "Z"), (c - b).length / MODEL["antebraco"] * 1.02)
        palm = c + (d - c) * 0.55
        inward = Vector((-1 if s == "E" else 1, 0, 0))
        out[W.HAND + s] = ("hand" + m, lambda drop, p=palm, q=inward: Matrix.Translation(p + q * 0.018 + Vector((0, -0.012, 0))) @ Matrix.Rotation(math.radians(62), 4, "X"), max(0.7, (d - c).length / 0.1 * 0.95))
        e, f = bone["shin" + m].head_local, bone["foot" + m].head_local
        out[W.SHIN + s] = ("shin" + m, lambda drop, e=e, f=f: Matrix.Translation(e + (f - e) * 0.06) @ along(e, f), (f - e).length / MODEL["canela"] * 1.12)
    return out


HAND_AT = {"musculoso": (0.09, -0.15, -0.93), "magro": (0.07, -0.09, -0.92), "osso": (0.06, -0.08, -0.8), "pedra": (0.1, -0.08, -0.94), "tentaculo": (0.22, -0.32, -0.8)}


def _monster_spots(root):
    """Mesma ideia, com as peças do monstro no lugar dos ossos: {lugar: (peça, matriz local da peça, escala)}."""
    spec = assembly.read(root)[1]
    piece = lambda name: bpy.data.objects.get(f"{root.name}_{name}")
    out = {}

    def box(obj):
        co = np.empty(len(obj.data.vertices) * 3)
        obj.data.vertices.foreach_get("co", co)
        return co.reshape(-1, 3)

    head = piece("Cabeca") or piece("Cabeca1") or piece("Cabeca2")
    if head is not None:
        from .monsters import HEAD

        info = HEAD[spec["head"]]
        base = (W_size("monstro_cabeca", spec["head"]))[2]
        now = json.loads(head["meshloom_spec"])["height_m"]
        f = now / base
        co = box(head)
        top = info["top"] * f
        skull = co[(co[:, 2] > top - 0.13 * f) & (co[:, 1] > -0.2 * f)]
        wide = np.ptp(skull[:, 0]) if len(skull) else 0.2 * f
        cy = (np.percentile(skull[:, 1], 5) + np.percentile(skull[:, 1], 95)) / 2 if len(skull) else 0.0
        k = max(0.3 * f, wide / 0.155) * (0.95 if spec["head"] == "lobo" else 1.05)
        out[W.HEAD] = (head, lambda drop: Matrix.Translation((0, cy, top - drop * 0.22 * k)), k)
        if info["eyes"]:
            x, y, z, r = info["eyes"][0]
            w = max(0.034, x) * f / 0.034
            out["rosto"] = (head, lambda drop: Matrix.Translation((0, (y - r - 0.012) * f, z * f - 0.024 * w + drop * w)), w)
        out[W.NECK] = (head, lambda drop: Matrix.Translation((0, 0.01 * f, 0.0)), 1.35 * f)
    S = json.loads(root["meshloom_spec"])["height_m"] / W_size("monstro_corpo", spec["body"])[2]
    if spec["body"] in ("bipede", "gordo", "magro", "esqueleto", "pedra"):
        girth = {"bipede": 1.45, "gordo": 1.75, "magro": 1.05, "esqueleto": 1.0, "pedra": 1.95}[spec["body"]] * S
        out[W.CHEST] = (root, lambda drop: Matrix.Translation((0, 0, 0.97 * S - 0.46 * girth)), girth)
        out[W.BACK] = (root, lambda drop: Matrix.Translation((0, {"gordo": 0.2, "pedra": 0.22}.get(spec["body"], 0.15) * S, 0.45 * S)), girth * 0.85)
        out[W.HIPS] = (root, lambda drop: Matrix.Translation((0, -0.03 * S if spec["body"] == "gordo" else 0, 0.17 * S)), {"gordo": 2.5, "magro": 0.92, "esqueleto": 1.0}.get(spec["body"], 1.3) * S)
        if W.NECK not in out:
            out[W.NECK] = (root, lambda drop: Matrix.Translation((0, 0, 0.98 * S)), 1.35 * S)
    for s in ("E", "D"):
        arm = piece("Braco" + s) or piece("Braco1" + s)
        if arm is not None:
            f = json.loads(arm["meshloom_spec"])["height_m"] / W_size("monstro_braco", spec["arms"])[2]
            fat = 1.6 if spec["arms"] in ("musculoso", "pedra") else 0.9
            out[W.SHOULDER + s] = (arm, lambda drop, f=f: Matrix.Translation((0.03 * f, 0, 0.02 * f)), fat * f)
            if spec["arms"] in HAND_AT:
                p = Vector(HAND_AT[spec["arms"]]) * f
                out[W.HAND + s] = (arm, lambda drop, p=p: Matrix.Translation(p) @ Matrix.Rotation(math.radians(62), 4, "X"), 1.5 * f)
                out[W.FOREARM + s] = (arm, lambda drop, f=f: Matrix.Translation((0.09 * f, 0.01 * f, -0.42 * f)) @ Matrix.Rotation(math.radians(-14), 4, "X"), fat * f * 1.05)
                out[W.WRIST + s] = (arm, lambda drop, f=f: Matrix.Translation((0.09 * f, -0.09 * f, -0.7 * f)), fat * f)
    return out


def W_size(kind, style):
    return (modules_monster.STYLES.get((kind, style)) or (None,))[0] or modules_monster.KINDS[kind][1]


KEYS = {"object", "item", "side", "color", "material", "detail_color", "detail_material", "second_color", "second_material", "scale", "name", "low_poly", "count", "keep_hair"}


def tool_wear_item(args):
    args = {k: v for k, v in args.items() if v is not None}
    tools._reject_unknown(args, KEYS, 'Ex.: {"object":"SN_Ana","item":"chapeu","color":"#3A2A20"}.')
    who = tools._lookup(args.get("object"))
    item = args.get("item")
    if item not in ITEMS:
        raise modules._error(f"item não tem {item!r}.", f"Peças: {', '.join(ITEMS)}. Blusa, calça, vestido e calçado de pessoa: edit_human com outfit, top, bottom e shoes.")
    kind, place, drop = ITEMS[item]
    from . import people

    rig, root = people.person_rig(who), assembly.root_of(who)
    if rig is not None:
        spots = _person_spots(rig)
    elif root is not None and assembly.read(root)[0].name == "monstro":
        spots = _monster_spots(root)
    else:
        raise modules._error(f"{who.name} não é pessoa nem monstro montado.", "Outro objeto: add_module com attach, ou parent_object.")
    side = args.get("side")
    if side is not None and side not in (*SIDES, "ambos"):
        raise modules._error("side é esquerda, direita ou ambos.")
    if place in PAIRED:
        ends = ("E", "D") if side == "ambos" else (SIDES[side],) if side else PAIRED[place]
        if item.startswith("escudo") and side is None:
            ends = ("E",)
        places = [place + e for e in ends]
    else:
        places = [place]
    missing = [p for p in places if p not in spots]
    if missing:
        raise modules._error(f"{who.name} não tem onde pôr {item}.", "Esse corpo não tem essa parte. Use add_module e parent_object para prender onde quiser.")
    size = tools._num(args.get("scale"), "scale", 0.3, 4.0, 1.0)
    owner = rig or root
    stem = owner.name[: -len("_Rig")] if owner.name.endswith("_Rig") else owner.name
    before = scene.snapshot_state()
    made, base = [], W.STYLES.get((kind, item), (None,))[0] or W.KINDS[kind][1]
    for spot in places:
        holder, seat, k = spots[spot]
        end = spot[-1] if spot[-1] in "ED" and place in PAIRED else ""
        name = args.get("name") or f"{stem}_{item.title().replace('_', '')}{end}"
        if args.get("name") and len(places) > 1:
            name += "_" + end
        old = bpy.data.objects.get(name)
        if old is not None and "meshloom_worn" in old:  # vestir de novo troca a peça
            mesh = old.data
            bpy.data.objects.remove(old)
            if mesh.users == 0:
                bpy.data.meshes.remove(mesh)
        name = modules._free(name)
        if item == "capa" and rig is None:  # sem arrastar no chão
            k = min(k, 0.9 * (holder.matrix_world @ seat(drop)).translation.z / 1.3)
        spec = {"kind": kind, "style": item, "height_m": round(base[2] * k * size, 5), **{key: args[key] for key in ("color", "material", "detail_color", "detail_material", "second_color", "second_material", "low_poly", "count") if key in args}}
        obj = modules._new(name, modules._build(modules._params(spec)[1]))
        obj["meshloom_module"] = kind
        modules._remember(obj, spec)
        matrix = seat(drop)
        if item.startswith("escudo"):
            out = 1 if end == "E" else -1
            matrix = Matrix.Translation(matrix.translation + Vector((out * 0.05 * k, -0.02 * k, 0.1 * k))) @ Matrix.Rotation(math.radians(out * 50), 4, "Z") @ (Matrix.Translation((0, 0, -0.14 * k)) if item == "escudo" else Matrix.Identity(4))
        elif item == "bolsa":
            matrix = Matrix.Translation(matrix.translation + Vector((0, 0, -0.37 * k * size)))
        if end == "D" and place == W.SHOULDER and rig is not None:
            matrix = matrix @ Matrix.Diagonal((-1, 1, 1, 1))
        if rig is not None:
            obj.parent, obj.parent_type, obj.parent_bone = rig, "BONE", holder
            bone = rig.data.bones[holder]
            # Filho de osso conta da ponta dele.
            obj.matrix_parent_inverse = (bone.matrix_local @ Matrix.Translation((0, bone.length, 0))).inverted()
            obj.matrix_basis = matrix
        else:
            obj.parent = holder
            obj.matrix_parent_inverse = Matrix.Identity(4)
            obj.matrix_basis = matrix
        obj["meshloom_worn"] = json.dumps({**{k_: v for k_, v in args.items() if k_ != "object"}, "side": {"E": "esquerda", "D": "direita"}.get(end)})
        made.append(obj)
    hidden = ""
    if rig is not None and place == W.HEAD and item != "coroa" and not args.get("keep_hair", False):
        hair = bpy.data.objects.get(stem + "_Cabelo")
        if hair is not None and not hair.hide_render:
            hair.hide_viewport = hair.hide_render = True
            hair["meshloom_under_hat"] = True
            hidden = f" O cabelo foi escondido para não atravessar a peça; keep_hair true mostra (bom com cabelo curto ou solto por baixo)."
    bpy.context.view_layer.update()
    names = ", ".join(o.name for o in made)
    text = f"{names} em {stem}, no tamanho do corpo; acompanha pose e animação.{hidden} Ajuste com edit_module ou set_transform; delete_object tira."
    return modules._finish(before, made, text, {"objects": [o.name for o in made], "wearer": owner.name, "place": place})


def worn_by(rig):
    return [o for o in rig.children if "meshloom_worn" in o]


def undress(rig):
    """edit_human refaz a pessoa: guarda o que ela veste para vestir de novo."""
    kept = []
    for obj in worn_by(rig):
        args = json.loads(obj["meshloom_worn"])
        spec = json.loads(obj["meshloom_spec"])
        for key in ("color", "material", "detail_color", "detail_material", "second_color", "second_material", "low_poly", "count"):
            if key in spec:
                args[key] = spec[key]
        kept.append({**args, "name": obj.name})
    return kept


HANDLERS = {"wear_item": tool_wear_item}
MUTATING = set(HANDLERS)
SCHEMAS = []
