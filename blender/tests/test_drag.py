import math
import os
import sys
from types import SimpleNamespace

import bpy
from mathutils import Euler, Vector

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from meshloom_addon import tools

failures = []


def check(label, condition, detail=""):
    print(("PASS" if condition else "FAIL"), label, detail)
    if not condition:
        failures.append(label)


bpy.ops.wm.read_factory_settings(use_empty=True)
box = tools.tool_add_primitive(
    {
        "type": "cube",
        "name": "SN_CaixaDrag",
        "dimensions_m": [0.4, 0.4, 0.4],
        "location_m": [0.0, 0.0, 0.2],
    }
)
check("caixa criada", box["data"]["location_m"] == [0.0, 0.0, 0.2], box["data"])

rotation = Euler((math.radians(65), 0.0, math.radians(32)), "XYZ").to_quaternion()
space = SimpleNamespace(region_3d=SimpleNamespace(view_rotation=rotation, view_distance=10.0))
right, forward, per_px = tools._drag_view_axes(space, None)
check("eixo direito é horizontal unitário", abs(right.z) < 1e-6 and abs(right.length - 1.0) < 1e-6)
check(
    "eixo frontal é horizontal unitário",
    abs(forward.z) < 1e-6 and abs(forward.length - 1.0) < 1e-6,
)
check("escala por pixel acompanha a distância", abs(per_px - 0.019) < 1e-6, per_px)

tools._drag_reset()
try:
    tools.tool_drag_move({"dx_px": 10, "dy_px": 0})
    check("arrastar sem begin é rejeitado", False)
except tools.ToolError as error:
    check("arrastar sem begin é rejeitado", error.code == "INVALID_STATE")

obj = bpy.data.objects["SN_CaixaDrag"]
tools._DRAG.update(
    {"object": obj.name, "right": right, "forward": forward, "per_px": per_px, "moved": 0.0}
)
moved = tools.tool_drag_move({"dx_px": 100, "dy_px": 0})
expected = right * (100 * per_px)
delta = Vector(moved["data"]["delta_m"])
check("deslocamento horizontal segue o eixo direito", (delta - expected).length < 1e-4, delta)
check("z permanece apoiado", abs(obj.location.z - 0.2) < 1e-5, obj.location.z)

up = tools.tool_drag_move({"dx_px": 0, "dy_px": -100})
delta_up = Vector(up["data"]["delta_m"])
check(
    "arrastar para cima aproxima do eixo frontal",
    (delta_up - forward * (100 * per_px)).length < 1e-4,
    delta_up,
)
check("acumula o total percorrido", up["data"]["moved_m"] > 100 * per_px * 1.9, up["data"]["moved_m"])

end = tools.tool_drag_end({})
check("fim do arrasto devolve o objeto", end["data"]["object"] == "SN_CaixaDrag", end["data"])
check("fim do arrasto zera o estado", tools._DRAG["object"] is None)
check("fim sem arrasto não falha", tools.tool_drag_end({})["data"]["object"] is None)

print("RESULT", "PASS" if not failures else "FAIL", failures)
