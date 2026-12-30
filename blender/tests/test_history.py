"""Desfazer e refazer: um passo por ação, pelo mesmo caminho que o app usa."""

import os
import sys
import tempfile
from types import SimpleNamespace

import bpy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["MESHLOOM_STATE_DIR"] = tempfile.mkdtemp(prefix="meshloom-test-")

from meshloom_addon import history, parts, scene, server, tools

failures = []


def check(label, condition, detail=""):
    print("PASS" if condition else "FAIL", label, detail)
    if not condition:
        failures.append(label)


bpy.ops.wm.read_factory_settings(use_empty=True)
scene.ensure_collection()
engine = server.MeshloomServer()


def call(tool, **args):
    return engine._execute(SimpleNamespace(id="t", tool=tool, args=args))


def names():
    return sorted(o.name for o in scene.meshloom_objects())


def box(name, x=0.0):
    return call("add_primitive", type="cube", name=name, dimensions_m=[0.4, 0.4, 0.4], location_m=[x, 0, 0.2])


empty = call("undo")
check("sem ação não há o que desfazer", not empty["ok"] and empty["error"]["code"] == "NOTHING_TO_UNDO", empty)
check("os dois botões começam vazios", history.state() == {"undo": "", "redo": ""}, history.state())

check("duas caixas", box("SN_CaixaUm")["ok"] and box("SN_CaixaDois", 1)["ok"] and len(names()) == 2, names())
check("o botão mostra um nome curto", history.state()["undo"] == "SN_CaixaDois criado", history.state())
rev = scene.rev()
undone = call("undo")
check("desfazer volta uma ação só", names() == ["SN_CaixaUm"], names())
check("diz o que saiu", undone["ok"] and undone["changed"]["removed"] == ["SN_CaixaDois"] and "SN_CaixaDois" in undone["summary"], undone)
check("a cena conta como mudada", scene.rev() > rev)
call("redo")
check("refazer traz de volta", names() == ["SN_CaixaDois", "SN_CaixaUm"], names())
call("undo")
call("undo")
check("desfaz até o começo", names() == [] and not call("undo")["ok"], names())
call("redo")
check("refaz a partir do começo", names() == ["SN_CaixaUm"], names())
box("SN_CaixaTres", 2)
check("ação nova descarta o refazer", history.state()["redo"] == "" and not call("redo")["ok"], history.state())

call("set_transform", object="SN_CaixaTres", location_m=[5, 0, 0.2])
call("undo")
check("mover volta ao lugar", abs(bpy.data.objects["SN_CaixaTres"].location.x - 2) < 1e-5, bpy.data.objects["SN_CaixaTres"].location)

failed = box("SN_CaixaTres")
check("ação recusada não vira passo", not failed["ok"] and "SN_CaixaTres" in history.state()["undo"], history.state())
call("delete_object", object="SN_CaixaUm")
call("undo")
check("apagar por engano tem volta", "SN_CaixaUm" in names(), names())

# Arrastar no espelho não passa por MUTATING: registra o próprio passo.
obj = bpy.data.objects["SN_CaixaUm"]
start = obj.location.x
tools._DRAG.update(object=obj.name, right=tools.Vector((1, 0, 0)), forward=tools.Vector((0, 1, 0)), per_px=0.01, moved=0.0)
call("drag_move", dx_px=100, dy_px=0)
call("drag_end")
check("arrastou", abs(bpy.data.objects["SN_CaixaUm"].location.x - start - 1) < 1e-4)
call("undo")
check("arrasto desfeito", abs(bpy.data.objects["SN_CaixaUm"].location.x - start) < 1e-4)

call("set_frame", frame=7, frame_start=1, frame_end=20)
call("control_playback", action="play", loop=True)
call("set_transform", object="SN_CaixaUm", location_m=[0, 3, 0.2])
call("undo")
check("desfazer para a reprodução e não pula de quadro", not scene.is_playing() and bpy.context.scene.frame_current == 7, bpy.context.scene.frame_current)

parts._loaded["teste"] = (bpy.data.objects["SN_CaixaUm"].data, None)
call("set_transform", object="SN_CaixaUm", location_m=[0, 1, 0.2])
call("undo")
check("malha guardada é esquecida", not parts._loaded)
check("a IA não recebe estas ferramentas", not {"undo", "redo"} & set(tools.tool_names()))

for index in range(60):
    call("set_transform", object="SN_CaixaUm", location_m=[index, 0, 0.2])
for _ in range(50):
    call("undo")
check("cinquenta passos para trás", abs(bpy.data.objects["SN_CaixaUm"].location.x - 9) < 1e-4, bpy.data.objects["SN_CaixaUm"].location.x)

print("RESULT", "FAIL" if failures else "PASS", failures)
