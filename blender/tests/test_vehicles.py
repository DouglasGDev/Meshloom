"""Veículos e natureza: montam, ficam no chão, trocam peça e respeitam o que o usuário mexeu.

  blender --background --factory-startup --python blender/tests/test_vehicles.py
"""

import json
import math
import os
import sys
import tempfile

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "blender"))
os.environ["MESHLOOM_STATE_DIR"] = tempfile.mkdtemp(prefix="meshloom-test-")

from meshloom_addon import bikes, cars, modules, modules_nature, tools, vehicles

H = tools.HANDLERS
failures = []


def check(label, condition, detail=""):
    print("PASS" if condition else "FAIL", label, detail)
    if not condition:
        failures.append(label)


def refused(label, tool, args, code=None):
    try:
        H[tool](args)
    except tools.ToolError as error:
        check(label, code is None or error.code == code, error)
    else:
        check(label, False, "aceitou")


def clean():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)


def box(root):
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in [root, *root.children_recursive] if o.type == "MESH" for c in o.bound_box]
    return [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]


def finite(root):
    return all(math.isfinite(x) for o in [root, *root.children_recursive] for v in o.data.vertices for x in v.co)


clean()
# Todos os modelos, na versão leve, que passa pelo mesmo caminho em bem menos tempo.
for kind in vehicles.KINDS:
    r = H["add_vehicle"]({"name": "SN_Veiculo", "kind": kind, "low_poly": True})
    root = bpy.data.objects["SN_Veiculo"]
    lo, hi = box(root)
    model = vehicles.MODELS[kind]
    long = (model["cargo"][1] if model.get("cargo") else model["L"]) if kind in cars.MODELS else model["wb"] + model["R"] + model["Rf"]
    names = {o.name[11:] for o in root.children_recursive}
    check(f"{kind}: no chão", abs(lo[2]) < 0.03, round(lo[2], 3))
    check(f"{kind}: comprimento real", abs((hi[1] - lo[1]) - long) < 0.45, f"{hi[1] - lo[1]:.2f} de {long:.2f}")
    check(f"{kind}: centrado", abs(lo[0] + hi[0]) < 0.12, f"{lo[0]:.2f} {hi[0]:.2f}")
    wheels = {n for n in names if n.startswith("Roda")}
    check(f"{kind}: rodas separadas", wheels == ({"RodaD", "RodaT"} if kind in bikes.MODELS else {"RodaDE", "RodaDD", "RodaTE", "RodaTD"}), wheels)
    check(f"{kind}: malha sã", finite(root))
    clean()

for extra in cars.EXTRAS:
    H["add_vehicle"]({"name": "SN_Veiculo", "kind": "picape" if extra in ("santantonio", "capota") else "sedan", "extras": [extra], "low_poly": True})
    clean()
for extra in bikes.EXTRAS:
    H["add_vehicle"]({"name": "SN_Veiculo", "kind": "moto_custom", "extras": [extra], "low_poly": True})
    clean()
check("todo acessório monta", True, f"{len(cars.EXTRAS)} + {len(bikes.EXTRAS)}")
for body in vehicles.BODIES:
    H["add_vehicle"]({"name": "SN_Veiculo", "kind": "caminhao", "body": body, "low_poly": True})
    clean()

# Detalhado: peças, cor, portas e a mão do usuário.
r = H["add_vehicle"]({"name": "SN_Carro", "kind": "sedan", "color": "#336699", "location_m": [2, 1, 0], "rotation_deg": 30})
root = bpy.data.objects["SN_Carro"]
door, wheel, hood = (bpy.data.objects["SN_Carro_" + n] for n in ("PortaDE", "RodaDE", "Capo"))
check("sedan: 100 mil triângulos ou perto", 60000 < sum(len(p.vertices) - 2 for o in [root, *root.children] for p in o.data.polygons) < 160000)
check("sedan: roda da esquerda à direita de quem olha de frente", (root.matrix_world.inverted() @ wheel.matrix_world.translation).x > 0.5)
check("sedan: rodas dividem malha", wheel.data == bpy.data.objects["SN_Carro_RodaTE"].data)
H["edit_vehicle"]({"object": "SN_Carro_PortaDE", "open": {"portas": 60}})
check("editar pela peça alcança o carro; porta abre para fora", door.rotation_euler.z < -1 and bpy.data.objects["SN_Carro_PortaDD"].rotation_euler.z > 1)
hood.location.z += 0.4
rim = bpy.data.materials.new("SN_Mat_Meu")
wheel.data.materials[0] = rim
where = hood.location.copy()
r = H["edit_vehicle"]({"object": "SN_Carro", "wheels": "raiada", "color": "#AA2200"})
check("peça movida à mão fica onde está", (hood.location - where).length < 1e-5)
check("peça editada à mão é mantida e avisada", wheel.data.materials[0] == rim and "RodaDE" in r["summary"], r["summary"][-120:])
check("cor nova na lataria", any(m.name.endswith("AA2200") for m in root.data.materials))
check("lugar e porta aberta continuam", abs(root.location.x - 2) < 1e-6 and door.rotation_euler.z < -1)
r = H["edit_vehicle"]({"object": "SN_Carro", "reset": True})
check("reset refaz do molde", wheel.data.materials[0] != rim and (hood.location - where).length > 0.3)
count = len(root.children_recursive)
H["edit_vehicle"]({"object": "SN_Carro", "extras": ["asa"]})
check("acessório entra", "SN_Carro_Asa" in bpy.data.objects and len(root.children_recursive) == count + 1)
H["edit_vehicle"]({"object": "SN_Carro", "extras": []})
check("acessório sai", "SN_Carro_Asa" not in bpy.data.objects)
H["edit_vehicle"]({"object": "SN_Carro", "kind": "suv"})
check("troca de modelo no lugar", json.loads(root["meshloom_vehicle"])["kind"] == "suv" and abs(root.location.x - 2) < 1e-6)
refused("nada mudou", "edit_vehicle", {"object": "SN_Carro", "kind": "suv"})
refused("extra desconhecido", "add_vehicle", {"name": "SN_Outro", "kind": "sedan", "extras": ["turbina"]})
refused("extra de carro na moto", "add_vehicle", {"name": "SN_Outro", "kind": "moto", "extras": ["snorkel"]})
refused("kind desconhecido", "add_vehicle", {"name": "SN_Outro", "kind": "trator"})
refused("nome repetido", "add_vehicle", {"name": "SN_Carro", "kind": "moto"}, "OBJECT_EXISTS")
refused("edit_vehicle só em veículo", "edit_vehicle", {"object": "SN_Nada", "color": "#112233"})
clean()

# Duplicar e apagar levam o veículo inteiro.
H["add_vehicle"]({"name": "SN_Carro", "kind": "van", "low_poly": True})
parts = len(bpy.data.objects["SN_Carro"].children_recursive)
H["duplicate_object"]({"object": "SN_Carro", "mode": "linear", "count": 3, "offset_m": [3, 0, 0]})
twin = bpy.data.objects.get("SN_Carro_3")
check("cópia leva as peças", twin is not None and len(twin.children_recursive) == parts and abs(twin.location.x - 6) < 1e-5 and "SN_Carro_3_RodaDE" in bpy.data.objects)
H["edit_vehicle"]({"object": "SN_Carro_2", "color": "#00AA55"})
check("a cópia se edita sozinha", not any(m.name.endswith("00AA55") for m in bpy.data.objects["SN_Carro"].data.materials))
refused("veículo não se espelha", "duplicate_object", {"object": "SN_Carro", "mode": "mirror"})
H["delete_object"]({"object": "SN_Carro"})
check("apagar leva as peças", not [o for o in bpy.data.objects if o.name.startswith("SN_Carro_Roda")] and "SN_Carro_2_RodaDE" in bpy.data.objects)
clean()

# Exportar pelo nome leva as peças, e volta com elas animadas.
H["configure_scene"]({"fps": 30, "frame_start": 1, "frame_end": 60})
H["add_vehicle"]({"name": "SN_Carro", "kind": "hatch", "low_poly": True})
H["drive_vehicle"]({"object": "SN_Carro", "distance_m": 15, "sound": False, "frame_end": 60})
H["set_environment"]({"preset": "estudio"})
total = len(bpy.data.objects["SN_Carro"].children_recursive) + 1
for args in ({"objects": ["SN_Carro"], "filename": "carro"}, {"filename": "tudo"}):
    where = H["export_model"](args)["data"]
    path = next(v for v in where.values() if isinstance(v, str) and v.endswith(".glb"))
    old = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in old]
    moving = sum(o.animation_data is not None for o in new)
    check(f"GLB {args['filename']}: todas as peças, sem o fundo", sum(o.type == "MESH" for o in new) == total, f"{sum(o.type == 'MESH' for o in new)} de {total}")
    check(f"GLB {args['filename']}: carro e rodas animados", moving >= 5, moving)
    for o in new:
        bpy.data.objects.remove(o)
clean()

# Guidão vira garfo, farol e roda no eixo inclinado.
H["add_vehicle"]({"name": "SN_Moto", "kind": "moto", "low_poly": True})
wheel = bpy.data.objects["SN_Moto_RodaD"]
bpy.context.view_layer.update()
a = wheel.matrix_world.copy()
H["edit_vehicle"]({"object": "SN_Moto", "open": {"guidao": 30}})
bpy.context.view_layer.update()
b = bpy.data.objects["SN_Moto_RodaD"].matrix_world
check("guidão vira a roda da frente", math.degrees(a.to_quaternion().rotation_difference(b.to_quaternion()).angle) > 25)
check("a traseira não vira", bpy.data.objects["SN_Moto_RodaT"].parent.name == "SN_Moto")
clean()

# Dirigir: percurso, curva, roda que não patina e moto que deita.
for kind in ("sedan", "moto"):
    H["configure_scene"]({"fps": 30, "frame_start": 1, "frame_end": 121})
    H["add_vehicle"]({"name": "SN_Veiculo", "kind": kind, "low_poly": True, "location_m": [1, 2, 0]})
    r = H["drive_vehicle"]({"object": "SN_Veiculo", "distance_m": 40, "turn_deg": 90, "sound": False, "to_stop": True})
    root, back = bpy.data.objects["SN_Veiculo"], bpy.data.objects["SN_Veiculo_RodaT" + ("" if kind == "moto" else "E")]
    path, spin, lean, far = 0.0, [], 0.0, None
    for f in range(1, 122):
        bpy.context.scene.frame_set(f)
        now = root.location.copy()
        if far is not None:
            path += (now - far).length
        far = now
        spin.append(back.rotation_euler.x)
        lean = max(lean, abs(root.rotation_euler.y))
    turned = (spin[-1] - spin[0]) * vehicles.MODELS[kind]["R"]
    check(f"dirigir {kind}: percorre o pedido", abs(path - 40) < 0.6, round(path, 2))
    check(f"dirigir {kind}: roda não patina", abs(turned - 40) < 0.3, round(turned, 2))
    check(f"dirigir {kind}: vira 90 graus à esquerda", abs(math.degrees(root.rotation_euler.z) - 90) < 1 and root.location.x > 8, tuple(round(v, 2) for v in root.location))
    check(f"dirigir {kind}: {'deita' if kind == 'moto' else 'não deita'} na curva", (lean > 0.15) == (kind == "moto"), round(lean, 3))
    check(f"dirigir {kind}: começa e acaba parado", abs(spin[1] - spin[0]) < 0.2 and abs(spin[-1] - spin[-2]) < 0.2)
    clean()
H["configure_scene"]({"fps": 30, "frame_start": 1, "frame_end": 60})
H["add_vehicle"]({"name": "SN_Veiculo", "kind": "suv", "low_poly": True})
d = H["drive_vehicle"]({"object": "SN_Veiculo", "distance_m": 45, "door": True, "sound": False})["data"]
check("sem quadro final, a cena estica e a velocidade é plausível", 40 < d["top_kmh"] < 120 and bpy.context.scene.frame_end == d["frame_end"] > 150, d)
clean()
refused("dirigir só veículo", "drive_vehicle", {"object": "SN_Nada"})

# Natureza pelo mesmo contrato das outras peças.
for kind, (_, size, styles, *_rest) in modules_nature.KINDS.items():
    for style in styles:
        for low in (True, False) if style == styles[0] else (True,):
            a = modules._params({"kind": kind, "style": style, "low_poly": low})[1]
            H["add_module"]({"name": "SN_Planta", "kind": kind, "style": style, "low_poly": low})
            o = bpy.data.objects["SN_Planta"]
            lo, hi = box(o)
            check(f"{kind} {style}{' leve' if low else ''}: altura e base", kind == "agua" or abs(hi[2] - a.H) < a.H * 0.16 and lo[2] > -a.H * 0.2, f"{lo[2]:.2f} a {hi[2]:.2f} de {a.H:g}")
            clean()
shapes = []
for seed in (1, 2):
    H["add_module"]({"name": "SN_Planta", "kind": "arvore", "count": seed, "low_poly": False})
    shapes.append(round(sum(v.co.x * i for i, v in enumerate(bpy.data.objects["SN_Planta"].data.vertices)), 3))
    clean()
check("count muda a árvore", shapes[0] != shapes[1], shapes)

# Reajustar peça pronta.
H["add_module"]({"name": "SN_Mesa", "kind": "mesa", "width_m": 1.2, "location_m": [3, 0, 0], "rotation_deg": 45})
mesa = bpy.data.objects["SN_Mesa"]
H["edit_module"]({"object": "SN_Mesa", "width_m": 2.0, "color": "#224466"})
check("edit_module muda medida e guarda o lugar", abs(mesa.dimensions.x - 2.0) < 0.02 and abs(mesa.location.x - 3) < 1e-6 and abs(mesa.rotation_euler.z - math.radians(45)) < 1e-6, tuple(mesa.dimensions))
H["add_module"]({"name": "SN_Porta", "kind": "porta", "width_m": 1.1, "location_m": [6, 0, 0]})
H["edit_module"]({"object": "SN_Porta", "style": "vidro"})
check("estilo novo mantém a largura pedida", json.loads(bpy.data.objects["SN_Porta"]["meshloom_spec"])["width_m"] == 1.1)
mesa.data.vertices[0].co.z += 0.2
refused("não apaga edição à mão", "edit_module", {"object": "SN_Mesa", "color": "#FF0000"}, "EDITED_BY_HAND")
H["edit_module"]({"object": "SN_Mesa", "color": "#FF0000", "reset": True})
check("reset aplica assim mesmo", "FF0000" in mesa["meshloom_spec"])
H["edit_module"]({"object": "SN_Mesa", "low_poly": True})
check("low poly da peça", not any(p.use_smooth for p in mesa.data.polygons))
H["add_primitive"]({"type": "cube", "name": "SN_Cubo", "dimensions_m": [1, 1, 1]})
refused("edit_module só em módulo", "edit_module", {"object": "SN_Cubo", "width_m": 2})

print("RESULT", "FAIL" if failures else "PASS", failures)
sys.exit(1 if failures else 0)
