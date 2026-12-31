"""Projetos: trocar de cena sem religar o Blender e sem misturar nem perder trabalho."""

import os
import sys
import tempfile
from types import SimpleNamespace

import bpy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STATE = tempfile.mkdtemp(prefix="meshloom-test-")
FIRST, SECOND, BROKEN = (os.path.join(STATE, "projetos", name, "cena.blend") for name in ("um", "dois", "quebrado"))
os.environ["MESHLOOM_STATE_DIR"] = STATE
os.environ["MESHLOOM_SCENE"] = FIRST

from meshloom_addon import history, parts, scene, server, tools

failures = []


def check(label, condition, detail=""):
    print("PASS" if condition else "FAIL", label, detail)
    if not condition:
        failures.append(label)


bpy.ops.wm.read_factory_settings(use_empty=True)
scene.clear_scene()
engine = server.MeshloomServer()


def call(tool, **args):
    return engine._execute(SimpleNamespace(id="t", tool=tool, args=args))


def names():
    return sorted(o.name for o in scene.meshloom_objects())


def box(name, x=0.0):
    return call("add_primitive", type="cube", name=name, dimensions_m=[0.4, 0.4, 0.4], location_m=[x, 0, 0.2])


bpy.app.handlers.depsgraph_update_post.append(engine._on_view_change)
box("SN_CaixaUm")
call("create_material", name="SN_Mat_Azul", base_color="#2244AA")
call("assign_material", object="SN_CaixaUm", material="SN_Mat_Azul")
call("set_frame", frame=9, frame_start=1, frame_end=40)
parts._loaded["teste"] = (bpy.data.objects["SN_CaixaUm"].data, None)
rev = scene.rev()

out = call("open_project", path=SECOND)
check("projeto novo abre vazio", out["ok"] and names() == [], (out, names()))
check("o anterior foi salvo antes", os.path.isfile(FIRST))
check("nada do anterior sobra", "SN_Mat_Azul" not in bpy.data.materials and bpy.context.scene.frame_end == 96, bpy.context.scene.frame_end)
check("a contagem de mudanças não volta", scene.rev() > rev, (rev, scene.rev()))
check("não dá para desfazer o outro projeto", history.state() == {"undo": "", "redo": ""} and not call("undo")["ok"], history.state())
check("malhas guardadas foram esquecidas", not parts._loaded)
check("projeto vazio não grava arquivo", not os.path.exists(SECOND))
check("o espelho continua avisado", bpy.app.handlers.depsgraph_update_post.count(engine._on_view_change) == 1)

box("SN_CaixaDois", 1)
check("modela no novo", names() == ["SN_CaixaDois"], names())
call("undo")
check("desfaz no novo", names() == [], names())
call("redo")
out = call("open_project", path=FIRST)
check("volta ao primeiro como estava", out["ok"] and names() == ["SN_CaixaUm"] and out["data"]["objects"] == 1, names())
check("com material e quadro", "SN_Mat_Azul" in bpy.data.materials and bpy.context.scene.frame_end == 40 and bpy.context.scene.frame_current == 9)
call("open_project", path=SECOND)
check("e o segundo também ficou", names() == ["SN_CaixaDois"], names())

call("set_environment", preset="estudio")
call("open_project", path=FIRST)
call("open_project", path=SECOND)
view = scene.find_view3d()[2].region_3d
check("reaberto com estúdio, a vista chega na peça", view.view_distance < 2.5, f"{view.view_distance:.2f} m de uma peça de 0,4")

os.makedirs(os.path.dirname(BROKEN))
with open(BROKEN, "wb") as fh:
    fh.write(b"isto nao e um blend")
out = call("open_project", path=BROKEN)
check("arquivo estragado não abre e devolve o que estava", not out["ok"] and out["error"]["code"] == "OPEN_FAILED" and "SN_CaixaDois" in names(), (out, names()))
check("e continua salvando no lugar certo", engine.scene_path == SECOND, engine.scene_path)
check("o arquivo estragado fica como estava", open(BROKEN, "rb").read() == b"isto nao e um blend")

box("SN_CaixaTres", 2)
save = engine.save_session
engine.save_session = lambda: False
out = call("open_project", path=FIRST)
check("sem conseguir salvar, não troca", not out["ok"] and out["error"]["code"] == "SAVE_FAILED" and "SN_CaixaTres" in names(), out)
engine.save_session = save

for bad in (os.path.join(STATE, "fora.blend"), os.path.join(STATE, "projetos", "..", "fora.blend"), os.path.join(STATE, "projetos", "x", "cena.txt"), ""):
    check(f"recusa caminho {os.path.basename(bad) or 'vazio'}", not call("open_project", path=bad)["ok"])
check("a IA não recebe esta ferramenta", "open_project" not in tools.tool_names() and "open_project" not in tools.HANDLERS)

print("RESULT", "FAIL" if failures else "PASS", failures)
