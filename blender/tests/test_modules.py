"""Peças modulares, encaixe, casa por planta, mapa e kits prontos.

  blender --background --factory-startup --python blender/tests/test_modules.py
"""

import json
import math
import os
import sys
import tempfile
import zipfile

import bmesh
import bpy
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "blender"))
STATE = tempfile.mkdtemp(prefix="meshloom-test-")
os.environ["MESHLOOM_STATE_DIR"] = STATE

from meshloom_addon import modules as M, parts as P, surfaces, tools

H = tools.HANDLERS
failures = []


def check(label, condition, detail=""):
    print("PASS" if condition else "FAIL", label, detail)
    if not condition:
        failures.append(label)


def refuses(label, tool, args, code="INVALID_PARAM"):
    count = len(bpy.data.objects)
    try:
        H[tool](args)
        check(label, False, "aceitou")
    except tools.ToolError as error:
        check(label, error.code == code and bool(error.hint) and len(bpy.data.objects) == count, f"{error.code} {error}")


def clean():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def box(name):
    b = tools._bbox_world(bpy.data.objects[name])
    return b["min"], b["max"]


def healthy(obj):
    me = obj.data
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    uv = np.empty(len(me.loops) * 2)
    me.uv_layers[0].data.foreach_get("uv", uv)
    areas = np.array([p.area for p in me.polygons])
    return np.isfinite(co).all() and np.isfinite(uv).all() and not me.validate() and (areas < 1e-12).mean() < 0.02


def outward(obj):
    """Volume com sinal: face virada para dentro derruba o total."""
    me = obj.data
    me.calc_loop_triangles()
    v = np.array([p.co[:] for p in me.vertices])
    t = np.array([p.vertices[:] for p in me.loop_triangles])
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)


def inside_out(obj):
    """Quantas ilhas fechadas da malha estão do avesso."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    size = max(obj.dimensions)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=size * 1e-6)
    seen, bad = set(), 0
    for start in bm.faces:
        if start in seen:
            continue
        isle, todo = [], [start]
        seen.add(start)
        while todo:
            face = todo.pop()
            isle.append(face)
            for edge in face.edges:
                for other in edge.link_faces:
                    if other not in seen:
                        seen.add(other)
                        todo.append(other)
        if all(len(e.link_faces) == 2 for f in isle for e in f.edges):
            total = sum(f.verts[0].co.dot((f.verts[i].co).cross(f.verts[i + 1].co)) for f in isle for i in range(1, len(f.verts) - 1))
            bad += total < -(size**3) * 1e-9
    bm.free()
    return bad


# ------------------------------------------------------------------ cada peça, cada estilo
manual = json.load(open(os.path.join(ROOT, "blender", "meshloom_addon", "modules_schemas.json"), encoding="utf-8"))
declared = {item["name"]: item for item in manual}
check("manual e handlers batem", set(declared) == set(M.HANDLERS) | set(P.HANDLERS))
check("manual lista todas as peças", declared["add_module"]["parameters"]["properties"]["kind"]["enum"] == list(M.KINDS), "rode blender/acervo/manual_pecas.py")
check("manual lista todos os materiais", declared["add_module"]["parameters"]["properties"]["material"]["enum"] == list(surfaces.SURFACES))
check("manual lista todos os estilos", all(f"{k} ({'/'.join(v[2])}" in declared["add_module"]["description"] for k, v in M.KINDS.items() if v[2]))
FLOATING = {"sacada", "telhado"}  # presos no alto: o Z é o do encaixe
# Origem na junta ou no punho, e não no chão: monstro, roupa e arma.
JOINT = {*M.modules_monster.KINDS, *M.modules_wear.KINDS}
LEAFY = set(M.modules_plants.KINDS)  # folha é malha de um lado só, não tem volume
ONLY = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []  # "-- pecas" ou "-- resto"
for kind, (_, _, styles, *_rest) in M.KINDS.items():
    if kind in M.modules_nature.KINDS or ONLY and "pecas" not in ONLY:  # test_vehicles.py cuida da natureza
        continue
    for style in styles or ("",):
        clean()
        args = {"name": "SN_Peca", "kind": kind}
        if style:
            args["style"] = style
        H["add_module"](args)
        obj = bpy.data.objects["SN_Peca"]
        lo, hi = box("SN_Peca")
        want = M.Params(kind, args).size
        open_skin = kind in LEAFY or kind in ("monstro_asa", "monstro_orelha", "monstro_dorso", "monstro_corpo")
        good = healthy(obj) and (open_skin or outward(obj) > 0)
        ground = kind in FLOATING or kind in JOINT or abs(lo[2]) < 0.03 * max(want)
        flipped = inside_out(obj)
        near = kind == "janela" or all(hi[i] - lo[i] < max(want[i] * 1.35, want[i] + 1.05) for i in range(3))
        check(f"peça {kind} {style}", good and ground and near and not flipped, f"{flipped} do avesso; {[round(hi[i] - lo[i], 3) for i in range(3)]} base {lo[2]:.4f} volume {outward(obj):.4f}")

# Medidas pedidas são as medidas entregues.
for kind, size in {"parede": (4.2, 0.2, 3.1), "mesa": (2.0, 1.0, 0.8), "estante": (1.4, 0.35, 2.2), "piso": (7, 5, 0.2), "muralha": (9, 1.5, 6), "container": (12.2, 2.44, 2.59)}.items():
    clean()
    H["add_module"]({"name": "SN_Peca", "kind": kind, "width_m": size[0], "depth_m": size[1], "height_m": size[2]})
    dims = bpy.data.objects["SN_Peca"].dimensions
    check(f"medida de {kind}", abs(dims.x - size[0]) < 0.1 and abs(dims.z - size[2]) < 0.05, str(tuple(round(d, 3) for d in dims)))
clean()
H["add_module"]({"name": "SN_Roda", "kind": "roda", "height_m": 1.28})
dims = bpy.data.objects["SN_Roda"].dimensions
check("uma medida escala a roda inteira", abs(dims.z - 1.28) < 0.02 and abs(dims.x - 0.42) < 0.02, str(tuple(dims)))

# Engrenagens do mesmo módulo encostam sem atravessar.
clean()
a = H["add_module"]({"name": "SN_GearA", "kind": "engrenagem", "width_m": 0.22, "count": 20})["data"]
m = a["module_m"]
H["add_module"]({"name": "SN_GearB", "kind": "engrenagem", "width_m": m * 14, "count": 12, "location_m": [m * 16, 0, 0], "rotation_deg": 15})
from mathutils.bvhtree import BVHTree


def tree(name):
    bm = bmesh.new()
    bm.from_mesh(bpy.data.objects[name].data)
    bm.transform(bpy.data.objects[name].matrix_world)
    out = BVHTree.FromBMesh(bm)
    bm.free()
    return out


check("dentes engrenam sem se atravessar", not tree("SN_GearA").overlap(tree("SN_GearB")))

# Parede com vãos: o vão existe mesmo e a folha abre.
clean()
H["add_module"]({"name": "SN_Parede", "kind": "parede", "width_m": 5, "openings": [{"kind": "porta", "x_m": 1, "open_deg": 90}, {"kind": "vao", "x_m": 3, "width_m": 1, "height_m": 2.2}]})
wall = tree("SN_Parede")
from mathutils import Vector

check("vão atravessa a parede", wall.ray_cast(Vector((0.5, -3, 1)), Vector((0, 1, 0)))[0] is None)
check("porta aberta deixa passar", wall.ray_cast(Vector((-1.3, -3, 1)), Vector((0, 1, 0)))[0] is None)
check("parede cheia barra", wall.ray_cast(Vector((2.2, -3, 1)), Vector((0, 1, 0)))[0] is not None)

# Encaixe.
clean()
H["add_module"]({"name": "SN_Mesa", "kind": "mesa", "location_m": [2, 1, 0.3]})
H["add_module"]({"name": "SN_Caixa", "kind": "caixa", "style": "papelao", "attach": {"to": "SN_Mesa", "side": "top", "align": "start"}})
(ml, mh), (cl, ch) = box("SN_Mesa"), box("SN_Caixa")
check("em cima, alinhado na ponta", abs(cl[2] - mh[2]) < 1e-4 and abs(cl[0] - ml[0]) < 1e-4 and abs(cl[1] - ml[1]) < 1e-4)
for side, axis, sign in (("left", 0, -1), ("right", 0, 1), ("front", 1, -1), ("back", 1, 1), ("bottom", 2, -1)):
    H["snap_to"]({"object": "SN_Caixa", "to": "SN_Mesa", "side": side, "gap_m": 0.1})
    (ml, mh), (cl, ch) = box("SN_Mesa"), box("SN_Caixa")
    gap = cl[axis] - mh[axis] if sign > 0 else ml[axis] - ch[axis]
    check(f"encosta em {side}", abs(gap - 0.1) < 1e-4, f"{gap:.5f}")
clean()
H["add_module"]({"name": "SN_Fila", "kind": "parede", "width_m": 2, "repeat": {"count": [3, 1, 2]}})
dims = bpy.data.objects["SN_Fila"].dimensions
check("repeat emenda sem vão", abs(dims.x - 6) < 1e-4 and abs(dims.z - 5.4) < 1e-4, str(tuple(dims)))

# Só a cor do detalhe: ele continua do material dele.
for kind, style, want in (("cadeira", "estofada", "Tecido"), ("cama", None, "Tecido"), ("luminaria", "mesa", "Tecido"), ("bancada", "pia", "Marmore"), ("torre", "telhado", "TelhaPlana"), ("parede", None, "Reboco")):
    clean()
    H["add_module"]({"name": "SN_Peca", "kind": kind, "second_color": "#37545C", **({"style": style} if style else {})})
    names = [m.name for m in bpy.data.objects["SN_Peca"].data.materials]
    check(f"cor do detalhe em {kind}", any(want in n and "37545C" in n for n in names), str(names))

# Móvel no ar avisa; no chão, no piso da casa ou no andar de cima, não.
clean()
floats = lambda name, z, **k: H["add_module"]({"name": name, "kind": "estante", "location_m": [0, 0, z], **k})["data"].get("floating", False)
check("estante no ar avisa", floats("SN_Solta", 1.5))
check("estante no chão não avisa", not floats("SN_Chao", 0))
H["add_module"]({"name": "SN_Laje", "kind": "piso", "width_m": 4, "depth_m": 4, "height_m": 0.2, "location_m": [0, 0, 5]})
check("estante no andar de cima não avisa", not floats("SN_Cima", 5.2))

# Recusas claras, sem sobrar objeto.
clean()
refuses("kind desconhecido", "add_module", {"name": "SN_Xis", "kind": "nave"})
refuses("estilo de outra peça", "add_module", {"name": "SN_Xis", "kind": "mesa", "style": "caracol"})
refuses("cor inválida", "add_module", {"name": "SN_Xis", "kind": "mesa", "color": "azul"})
refuses("campo inventado", "add_module", {"name": "SN_Xis", "kind": "mesa", "tamanho": 3})
refuses("vão fora da parede", "add_module", {"name": "SN_Xis", "kind": "parede", "openings": [{"kind": "janela", "x_m": 0.1}]})
refuses("vãos sobrepostos", "add_module", {"name": "SN_Xis", "kind": "parede", "openings": [{"kind": "janela", "x_m": 1.4}, {"kind": "porta", "x_m": 1.6}]})
refuses("encaixe sem alvo", "add_module", {"name": "SN_Xis", "kind": "mesa", "attach": {"to": "SN_Nada", "side": "top"}}, "OBJECT_NOT_FOUND")
refuses("repetição absurda", "add_module", {"name": "SN_Xis", "kind": "corrente", "repeat": {"count": [100, 100, 1]}})

# ------------------------------------------------------------------ casa
PLANS = {
    "retangular": ["QQQBB", "QQQHH", "SSSCC", "SSSCC"],
    "em L": ["QQQQ....", "QQQQ....", "SSSSCCCC", "SSSSCCCC"],
    "em U": ["QQ..EE", "QQ..EE", "SSSSSS", "SSSSSS"],
    "um cômodo": ["LLL", "LLL"],
    "com varanda": ["QQQCC", "SSSCC", "SSSVV"],
    "blocos soltos": ["SS..GG", "SS..GG"],
}
for label, plan in PLANS.items():
    for roof in ("duas_aguas", "quatro_aguas", "uma_agua", "plano"):
        clean()
        out = H["build_house"]({"name": "SN_Casa", "plan": plan, "cell_m": 1.5, "roof": roof, "wall_material": "tijolo"})
        objs = [bpy.data.objects[n] for n in out["data"]["objects"]]
        lo, hi = box("SN_Casa_Telhado")
        w, d = max(map(len, plan)) * 1.5, len(plan) * 1.5
        check(f"casa {label}, {roof}", all(healthy(o) for o in objs) and lo[0] <= -w / 2 and hi[0] >= w / 2 and lo[1] <= -d / 2 and hi[1] >= d / 2)
        if roof == "duas_aguas":
            linked, todo = {"."}, [set(x["between"]) for x in [*out["data"]["doors"], *out["data"]["gates"]]]
            for _ in todo:
                for pair in todo:
                    if pair & linked:
                        linked |= pair
            check(f"todo cômodo tem caminho até a rua, {label}", linked >= set("".join(plan)), str(todo))
clean()
out = H["build_house"]({"name": "SN_Casa", "plan": PLANS["retangular"], "cell_m": 1.5})
roof, floor = tree("SN_Casa_Telhado"), tree("SN_Casa_Piso")
xs, ys = np.meshgrid(np.linspace(-3.5, 3.5, 15), np.linspace(-2.8, 2.8, 13))
points = [Vector((float(x), float(y), 1.5)) for x, y in zip(xs.ravel(), ys.ravel())]
check("telhado cobre a casa toda", all(roof.ray_cast(p, Vector((0, 0, 1)))[0] is not None for p in points))
check("piso sem buraco", all(floor.ray_cast(p, Vector((0, 0, -1)))[0] is not None for p in points))
walls = tree("SN_Casa")
# Em volta, a 2,6 m de altura (acima de janela e porta), a parede fecha por todos os lados.
ring = [Vector((math.cos(t), math.sin(t), 0)) for t in np.linspace(0, 2 * math.pi, 181)]
check("parede externa fechada nos cantos", all(walls.ray_cast(Vector((0.1, 0.1, 2.75)), r)[0] is not None for r in ring))
info = out["data"]["rooms"]["B"]
check("medida do cômodo no retorno", info["type"] == "banheiro" and info["x_m"] == [0.75, 3.75] and info["y_m"] == [1.5, 3.0], str(info))
door = bpy.data.objects["SN_Casa_Porta1"]
check("porta gira na dobradiça", abs(door.bound_box[0][0]) < 1e-4 and door.parent is bpy.data.objects["SN_Casa"])
clean()
out = H["build_house"]({"name": "SN_Varanda", "plan": ["QQQSSS", "QQQSSS", "QQQSSS", "VVVVVV", "VVVVVV"]})
check("da varanda se entra na sala, e dela no quarto", {frozenset(d["between"]) for d in out["data"]["doors"]} == {frozenset(".V"), frozenset("VS"), frozenset("SQ")}, str(out["data"]["doors"]))
porch = tree("SN_Varanda")
hits = [porch.ray_cast(Vector((x, -6, 1.6)), Vector((0, 1, 0)), 4.0)[0] for x in (-2.2, -1.2, -0.4, 0.4, 1.2, 2.2)]
check("varanda na frente fica aberta", all(h is None for h in hits), str(hits))
check("varanda tem passagem sem guarda-corpo", porch.ray_cast(Vector((0.2, -6, 0.6)), Vector((0, 1, 0)), 4.0)[0] is None)
glass = {bpy.data.objects["SN_Varanda"].data.materials[p.material_index].name for p in bpy.data.objects["SN_Varanda"].data.polygons if abs(p.center.y + 0.5) < 0.25}
check("fachada atrás da varanda tem janela", any("vidro" in g.lower() for g in glass), str(sorted(glass)))
clean()
out = H["build_house"]({"name": "SN_Predio", "plan": ["EEE", "EHE"], "cell_m": 2.5, "floors": 5, "roof": "plano"})
_, hi = box("SN_Predio_Telhado")
check("prédio de 5 andares", abs(out["data"]["storey_m"] * 5 - hi[2]) < 0.8 and "SN_Predio_Andar5" in out["data"]["objects"], f"{hi[2]:.2f}")
clean()
refuses("planta vazia", "build_house", {"name": "SN_Casa", "plan": ["...."]})
refuses("tipo de cômodo inventado", "build_house", {"name": "SN_Casa", "plan": ["SS"], "rooms": {"S": "piscina"}})
refuses("porta entre cômodos que não se tocam", "build_house", {"name": "SN_Casa", "plan": ["SHB"], "cell_m": 2, "doors": ["SB"]})

# ------------------------------------------------------------------ mapa
clean()
out = H["build_layout"]({"name": "SN_Bairro", "cell_m": 10, "map": ["A#A", "###", "A#."], "legend": {"#": "rua", "g": {"kind": "piso", "height_m": 0.27}, "A": {"kind": "torre", "on": "g", "face": "#"}}})
objs = [o for o in bpy.data.objects if o.name.startswith("SN_Bairro_")]
road = [o for o in objs if "_Rua" in o.name]
check("mapa tem todas as peças", out["data"]["count"] == 11 and len(objs) == 11, str(out["data"]["count"]))
check("cópias dividem a malha", len({o.data.name for o in objs}) < len(objs))
check("cruzamento no meio", any("cruzamento" in o.data.name and o.location.length < 1e-6 for o in road))
towers = [o for o in objs if "_Torre" in o.name]
check("peça fica sobre a base", all(abs(o.location.z - 0.27) < 1e-4 for o in towers))
# Cada ligação de rua tem de encostar asfalto com asfalto, em qualquer forma.
for shape in (["##", "#."], ["##", ".#"], ["#.", "##"], [".#", "##"], ["###", ".#."], [".#.", "###"], ["#.", "##", "#."], [".#", "##", ".#"]):
    clean()
    H["build_layout"]({"name": "SN_Rua", "cell_m": 10, "map": shape, "legend": {"#": "rua"}})
    pieces = [o for o in bpy.data.objects if o.type == "MESH"]
    grid = [r.ljust(3, ".") for r in shape][::-1]
    fine = True
    trees = []
    bpy.context.view_layer.update()
    for o in pieces:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bm.transform(o.matrix_world)
        trees.append(BVHTree.FromBMesh(bm))
        bm.free()
    cols, rows = max(map(len, shape)), len(shape)
    for y in range(rows):
        for x in range(cols):
            for dx, dy in ((1, 0), (0, 1)):
                if grid[y][x] == "#" and x + dx < cols and y + dy < rows and grid[y + dy][x + dx] == "#":
                    cx, cy = (x + 0.5 + dx / 2 - cols / 2) * 10, (y + 0.5 + dy / 2 - rows / 2) * 10
                    for side in (-0.05, 0.05):
                        p = Vector((cx + dx * side + dy * 1.0, cy + dy * side + dx * 1.0, 5))
                        hits = [h[0].z for h in (t.ray_cast(p, Vector((0, 0, -1))) for t in trees) if h[0]]
                        fine &= bool(hits) and max(hits) < 0.2
    check(f"rua contínua em {'/'.join(shape)}", fine)
clean()
refuses("letra sem legenda", "build_layout", {"name": "SN_Mapa", "map": ["ab"], "legend": {"a": "piso"}})
refuses("legenda com objeto que não existe", "build_layout", {"name": "SN_Mapa", "map": ["a"], "legend": {"a": {"object": "SN_Nada"}}}, "OBJECT_NOT_FOUND")

# ------------------------------------------------------------------ kits do usuário
clean()
H["add_module"]({"name": "SN_Cubo", "kind": "caixa", "style": "caixote"})
glb = H["export_model"]({"filename": "Kart_Vermelho", "format": "glb"})["data"]["path"]
kits = P.user_dir()
os.makedirs(kits)
with zipfile.ZipFile(os.path.join(kits, "Meu Kit.zip"), "w") as z:
    z.write(glb, "modelos/Kart_Vermelho.glb")
    z.write(glb, "../fora.glb")
    z.writestr("modelos/script.py", "print('nunca')")
found = H["find_part"]({"query": "kart"})
check("acha peça do kit do usuário", found["data"]["parts"][0]["id"] == "meu_kit/Kart_Vermelho", found["summary"][:120])
listed = [os.path.join(r, f) for r, _, fs in os.walk(STATE) for f in fs]
check("zip não escapa da pasta nem traz script", not os.path.exists(os.path.join(STATE, "fora.glb")) and not any(f.endswith(".py") for f in listed) and not os.path.exists(os.path.join(kits, "fora.glb")))
clean()
out = H["add_part"]({"name": "SN_Kart", "part": "meu_kit/Kart_Vermelho", "height_m": 1.2, "location_m": [1, 2, 0]})
lo, hi = box("SN_Kart")
check("peça do kit entra no tamanho e no lugar", abs(hi[2] - 1.2) < 1e-3 and abs(lo[2]) < 1e-4 and abs((lo[0] + hi[0]) / 2 - 1) < 1e-3)
check("importar não deixa sobra na cena", len(bpy.data.objects) == 1, str([o.name for o in bpy.data.objects]))
refuses("peça que não existe", "add_part", {"name": "SN_Xis", "part": "meu_kit/Foguete"}, "MODEL_NOT_FOUND")

if os.path.isfile(os.path.join(P._library(), "pecas.json")):
    for words, want in {"barril": "barrel", "baú": "chest", "carro de polícia": "car", "hambúrguer": "burger", "árvores": "tree", "parede": "wall", "cama": "bed", "sofá": "couch"}.items():
        ids = [i["id"].split("/")[1].lower() for i in H["find_part"]({"query": words, "limit": 5})["data"]["parts"]]
        check(f"busca {words}", bool(ids) and any(want in i for i in ids), str(ids[:3]))
    clean()
    H["add_part"]({"name": "SN_Bau", "part": "kaykit_dungeon/chest"})
    H["add_part"]({"name": "SN_Barril", "part": "kaykit_dungeon/barrel_large", "attach": {"to": "SN_Bau", "side": "right"}})
    check("kit divide um material só", len({m.name for n in ("SN_Bau", "SN_Barril") for m in bpy.data.objects[n].data.materials}) == 1)
    H["build_layout"]({"name": "SN_Fase", "cell_m": 3, "map": ["ff", "ff"], "legend": {"f": {"part": "kaykit_dungeon/floor_tile_large"}}})
    check("kit no mapa divide a malha", len({o.data.name for o in bpy.data.objects if o.name.startswith("SN_Fase_")}) == 1)
else:
    print("SKIP kits prontos sem", P._library())

# ------------------------------------------------------------------ sai para outros programas
clean()
H["build_house"]({"name": "SN_Casa", "plan": ["SSC", "SSC"], "cell_m": 2, "wall_material": "tijolo"})
out = H["export_model"]({"filename": "Casa", "format": "glb"})
clean()
bpy.ops.import_scene.gltf(filepath=out["data"]["path"])
images = {i.name for i in bpy.data.images}
check("GLB leva as texturas das peças", any("tijolo" in i for i in images) and any("telha" in i for i in images) and "não cabe" not in out["summary"], str(sorted(images)[:6]))

print("RESULT", "FAIL" if failures else "PASS", failures)
sys.stdout.flush()
if failures:
    sys.exit(1)
