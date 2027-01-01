"""Garagem na planta: portão na rua, do lado certo, sem cortar parede à mão."""

import json
import os
import sys
import tempfile

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["MESHLOOM_STATE_DIR"] = tempfile.mkdtemp(prefix="meshloom-garagem-")

from meshloom_addon import scene, tools  # noqa: E402

H = tools.HANDLERS
failures = []


def check(label, condition, detail=""):
    print(("PASS" if condition else "FAIL"), label, detail)
    if not condition:
        failures.append(label)


def clean():
    scene.clear_scene()
    scene.ensure_collection()


def corners(name):
    obj = bpy.data.objects[name]
    points = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    return [min(p[i] for p in points) for i in range(3)], [max(p[i] for p in points) for i in range(3)]


def wall(name):
    obj = bpy.data.objects[name]
    return BVHTree.FromPolygons([obj.matrix_world @ v.co for v in obj.data.vertices], [p.vertices for p in obj.data.polygons])


PLAN = ["QQQHSSS", "QQQHSSS", "GGGHSSS", "GGGHSSS", "GGGHSSS"]
clean()
out = H["build_house"]({"name": "SN_Casa", "plan": PLAN, "floors": 2, "trim_color": "#2B2F34"})["data"]
check("garagem ganha um portão sem pedir", [g["name"] for g in out["gates"]] == ["SN_Casa_Portao"] and "SN_Casa_Portao" in out["objects"], out["gates"])
low, high = corners("SN_Casa_Portao")
check("na frente, da largura da garagem", abs(low[1] + 2.5) < 0.25 and low[0] > -3.5 and high[0] < -0.5 and high[0] - low[0] > 2.2, (low, high))
ray = lambda z: wall("SN_Casa").ray_cast(Vector((-2, -6, z)), Vector((0, 1, 0)), 4.5)[0]
check("a parede tem o vão para o carro passar", ray(0.6) is None and ray(1.8) is None and ray(2.75) is not None, [ray(z) for z in (0.6, 1.8, 2.75)])
check("a porta de gente continua na sala", any(set(d["between"]) == {".", "S"} for d in out["doors"]) and not any(set(d["between"]) == {".", "G"} for d in out["doors"]), out["doors"])
check("no retorno o cômodo ainda é garagem", out["rooms"]["G"]["type"] == "garagem", out["rooms"]["G"])
upper = {m.name for m in bpy.data.objects["SN_Casa_Piso2"].data.materials}
check("no andar de cima ela vira quarto", not any("Piso2_Portao" in o.name for o in bpy.data.objects) and len([o for o in bpy.data.objects if "Portao" in o.name]) == 1 and any("Assoalho" in n for n in upper), upper)

clean()
out = H["build_house"]({"name": "SN_Casa", "plan": PLAN, "doors": ["S.", "SH", {"between": "G.", "open_deg": 90}]})["data"]
low, high = corners("SN_Casa_Portao")
check("aberto, recolhe para dentro", high[1] > -1.0 and low[1] > -2.75, (low, high))

# Garagem que só encosta na rua pela direita, pela esquerda ou pelos fundos.
for side, plan, axis, sign in (
    ("direita", ["SSSSS", "SSGGG", "SSGGG", "SSGGG", "SSSSS"], 0, 1),
    ("esquerda", ["SSSSS", "GGGSS", "GGGSS", "GGGSS", "SSSSS"], 0, -1),
    ("fundos", ["GGGSS", "GGGSS", "SSSSS", "SSSSS"], 1, 1),
):
    clean()
    H["build_house"]({"name": "SN_Casa", "plan": plan, "doors": ["S.", "SG", {"between": "G.", "open_deg": 90}]})
    low, high = corners("SN_Casa_Portao")
    half = (len(plan[0]) if axis == 0 else len(plan)) / 2
    inside = low[axis] if sign > 0 else -high[axis]
    outside = high[axis] if sign > 0 else -low[axis]
    check(f"na {side}, o trilho também corre para dentro", outside < half + 0.25 and inside < half - 1.5, (low, high))

clean()
out = H["build_house"]({"name": "SN_Casa", "plan": ["SSSG", "SSSG"]})["data"]
check("garagem estreita demais fica sem portão", out["gates"] == [], out["gates"])
clean()
out = H["build_house"]({"name": "SN_Casa", "plan": PLAN, "doors": ["S.", "SH", {"between": "G.", "style": "lisa"}]})["data"]
check("porta de gente pedida na garagem é respeitada", out["gates"] == [] and any(set(d["between"]) == {".", "G"} for d in out["doors"]), out)

clean()
parts = H["build_house"]({"name": "SN_Pecas", "version": "componentes", "plan": PLAN})["data"]
kinds = [json.loads(bpy.data.objects[n]["meshloom_spec"])["kind"] for n in parts["objects"]]
check("na casa em componentes o portão é peça solta", kinds.count("portao_garagem") == 1, kinds)
low, high = corners(next(n for n, k in zip(parts["objects"], kinds) if k == "portao_garagem"))
check("e fica no mesmo lugar", abs(low[1] + 2.5) < 0.25 and high[0] < -0.5, (low, high))

print("RESULT", "FAIL" if failures else "PASS", failures or "")
