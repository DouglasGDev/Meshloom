"""Câmera em volta do assunto: alvo parado no quadro, laço sem tranco, e chamar de novo troca o movimento."""

import math
import os
import sys
import tempfile

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["MESHLOOM_STATE_DIR"] = tempfile.mkdtemp(prefix="meshloom-orbita-")

from meshloom_addon import scene, tools  # noqa: E402

H = tools.HANDLERS
S = bpy.context.scene
failures = []


def check(label, condition, detail=""):
    print(("PASS" if condition else "FAIL"), label, detail)
    if not condition:
        failures.append(label)


def refuses(label, args, code="INVALID_PARAM"):
    try:
        H["orbit_camera"](args)
        check(label, False, "não recusou")
    except tools.ToolError as error:
        check(label, error.code == code, error.message)


def at(frame, point):
    S.frame_set(frame)
    bpy.context.view_layer.update()
    return S.camera.matrix_world.translation.copy(), world_to_camera_view(S, S.camera, Vector(point))


scene.clear_scene()
scene.ensure_collection()
tools.tool_add_primitive({"type": "cube", "name": "SN_Peca", "dimensions_m": [0.4, 0.4, 0.4], "location_m": [1, 0, 0.2]})
H["add_camera"]({"name": "SN_Camera", "location_m": [1, -2, 0.9], "look_at": "SN_Peca"})
MID = (1, 0, 0.2)

out = H["orbit_camera"]({"seconds": 4})
last = S.frame_end
frames = range(1, last + 1, 7)
spots = [at(f, MID) for f in frames]
check("volta de 360 com a duração pedida", out["data"]["loop"] and last == 4 * S.render.fps, (last, out["summary"]))
check("o alvo fica no meio do quadro", all(abs(s.x - 0.5) < 0.01 and abs(s.y - 0.5) < 0.01 for _, s in spots))
far = (Vector((1, -2, 0.9)) - Vector(MID)).length
check("e à mesma distância", all(abs((p - Vector(MID)).length - far) < 1e-3 for p, _ in spots))
angle = lambda p: math.atan2(p.y, p.x - 1)
steps = [(angle(at(f + 1, MID)[0]) - angle(at(f, MID)[0])) % (2 * math.pi) for f in (1, 30, last - 1)]
join = (angle(at(1, MID)[0]) - angle(at(last, MID)[0])) % (2 * math.pi)
check("passo constante, inclusive na emenda do laço", max(steps + [join]) - min(steps + [join]) < 1e-3, (steps, join))
check("começa no enquadramento que já havia", (at(1, MID)[0] - Vector((1, -2, 0.9))).length < 1e-3, at(1, MID)[0])

out = H["orbit_camera"]({"degrees": 60, "seconds": 3, "zoom": 0.7})
a, b = at(1, MID)[0], at(S.frame_end, MID)[0]
check("volta parcial aproxima e para nas pontas", abs((b - Vector(MID)).length / (a - Vector(MID)).length - 0.7) < 0.01 and (at(1, MID)[0] - at(9, MID)[0]).length < 1e-4 and not out["data"]["loop"], (a, b))
check("chamar de novo troca, não soma", len([o for o in bpy.data.objects if o.get("meshloom_orbit")]) == 1 and abs((a - Vector(MID)).length - far) < 1e-3, (a - Vector(MID)).length)

H["keyframe_object"]({"object": "SN_Peca", "keys": [{"frame": 1, "rotation_deg": [0, 0, 0]}, {"frame": 400, "rotation_deg": [0, 0, 90]}]})
H["orbit_camera"]({"seconds": 2})
check("outra animação mais longa não é cortada", S.frame_end == 400, S.frame_end)

H["delete_object"]({"object": "SN_Camera"})
out = H["orbit_camera"]({"target": "SN_Peca"})
check("sem câmera, cria uma", S.camera is not None and out["data"]["camera"] == S.camera.name, out["summary"])
check("e ela mira a peça", abs(at(50, MID)[1].x - 0.5) < 0.01)
refuses("parada não é órbita", {"degrees": 0})
refuses("peça não é câmera", {"camera": "SN_Peca"})

print("RESULT", "FAIL" if failures else "PASS", failures or "")
