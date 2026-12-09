import atexit
import math
import os
import sys
import tempfile

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from meshloom_addon import tools

failures = []
finished = False


def _crash_gate():
    # Blender volta 0 mesmo quando o script aborta no meio: sem um veredito impresso,
    # exit 0 não é prova. O mesmo gate que test_refine.py usa.
    if not finished:
        print("RESULT FAIL ['abortou antes de fechar as verificações']")
        sys.stdout.flush()
        os._exit(1)


atexit.register(_crash_gate)


def check(label, condition, detail=""):
    print(("PASS" if condition else "FAIL"), label, detail)
    if not condition:
        failures.append(label)


def expect_error(label, code, fn, args):
    try:
        fn(args)
    except tools.ToolError as err:
        check(label, err.code == code, f"{err.code}: {err.message}")
    else:
        check(label, False, "nenhum erro")


def close(a, b, tol=0.01):
    return abs(a - b) <= tol


print("branch:", bpy.app.version_string)
check("import_model anunciado", "import_model" in tools.tool_names())
check("import_model mutante", "import_model" in tools.MUTATING)

mat = bpy.data.materials.new("OakRaw")
mat.use_nodes = True
bsdf = mat.node_tree.nodes.get("Principled BSDF")
if bsdf is not None:
    bsdf.inputs["Base Color"].default_value = (0.38, 0.24, 0.12, 1.0)

bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.45))
body = bpy.context.active_object
body.name = "SourceBody"
body.scale = (0.4, 0.4, 0.45)
body.data.materials.append(mat)

bpy.ops.mesh.primitive_cube_add(size=1, location=(0.25, 0, 0.7))
arm = bpy.context.active_object
arm.name = "SourceArm"
arm.scale = (0.05, 0.4, 0.2)
arm.data.materials.append(mat)

bpy.ops.object.select_all(action="DESELECT")
body.select_set(True)
arm.select_set(True)
bpy.context.view_layer.objects.active = body

tmpdir = tempfile.mkdtemp(prefix="meshloom-import-")
glb_path = os.path.join(tmpdir, "modelo_teste.glb")
bpy.ops.export_scene.gltf(filepath=glb_path, export_format="GLB", use_selection=True)
check("glb exportado", os.path.isfile(glb_path) and os.path.getsize(glb_path) > 0)

for obj in (body, arm):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.data.materials.remove(mat)
for mesh in list(bpy.data.meshes):
    if mesh.users == 0:
        bpy.data.meshes.remove(mesh)

before_names = {obj.name for obj in bpy.data.objects}
result = tools.tool_import_model({"path": glb_path, "name": "SN_ModeloTeste"})
imported = bpy.data.objects.get("SN_ModeloTeste")
new_objects = [obj for obj in bpy.data.objects if obj.name not in before_names]
new_meshes = [obj for obj in new_objects if obj.type == "MESH"]
print("summary:", result["summary"])

check("objeto SN_ModeloTeste existe", imported is not None and imported.type == "MESH")
check("malhas importadas fundidas", len(new_meshes) == 1, f"{len(new_meshes)} malha(s)")
check("sem pai sobrando", imported is not None and imported.parent is None)
check("tris positivos", result["data"]["tris"] > 0, str(result["data"]["tris"]))
check("modo import", result["data"]["mode"] == "import")
check("fonte CC0", result["data"]["source"] == "Poly Haven (CC0)")
check("source_path", result["data"]["source_path"] == os.path.abspath(glb_path))
check(
    "changed adicionou o objeto",
    result["changed"].get("added") == ["SN_ModeloTeste"],
    str(result["changed"]),
)

materials = result["data"]["materials"]
check(
    "materiais renomeados",
    bool(materials) and all(name.startswith("SN_Mat_") for name in materials),
    str(materials),
)
check(
    "material original renomeado",
    bpy.data.materials.get("SN_Mat_OakRaw") is not None,
    str([m.name for m in bpy.data.materials]),
)

box = result["data"]["bbox_world"]
dims = [round(box["max"][i] - box["min"][i], 3) for i in range(3)]
check("base em z=0", close(box["min"][2], 0.0), str(box["min"][2]))
check("centro x em 0", close((box["min"][0] + box["max"][0]) / 2, 0.0), str(box))
check("centro y em 0", close((box["min"][1] + box["max"][1]) / 2, 0.0), str(box))
check("largura x", close(dims[0], 0.475), str(dims))
check("profundidade y", close(dims[1], 0.4), str(dims))
check("altura z", close(dims[2], 0.575), str(dims))
check(
    "dimensões no digest",
    all(close(result["data"]["dimensions_m"][i], dims[i], 0.001) for i in range(3)),
    str(result["data"]["dimensions_m"]),
)

expect_error(
    "nome duplicado recusado",
    "OBJECT_EXISTS",
    tools.tool_import_model,
    {"path": glb_path, "name": "SN_ModeloTeste"},
)

placed = tools.tool_import_model(
    {
        "path": glb_path,
        "name": "SN_ModeloPosicionado",
        "location_m": [1.5, -0.5, 0.6],
        "rotation_deg": [0.0, 0.0, 90.0],
    }
)
placed_box = placed["data"]["bbox_world"]
placed_center = [(placed_box["min"][i] + placed_box["max"][i]) / 2 for i in range(3)]
placed_dims = [round(placed_box["max"][i] - placed_box["min"][i], 3) for i in range(3)]
check(
    "location centraliza o modelo",
    all(
        close(placed_center[i], [1.5, -0.5, 0.6][i], 0.02)
        for i in range(3)
    ),
    str(placed_center),
)
check(
    "rotação 90° troca x/y",
    close(placed_dims[0], 0.4) and close(placed_dims[1], 0.475),
    str(placed_dims),
)
check(
    "rotação aplicada",
    close(placed["data"]["rotation_deg"][2], 90.0, 0.1),
    str(placed["data"]["rotation_deg"]),
)

scaled = tools.tool_import_model(
    {"path": glb_path, "name": "SN_ModeloEscalado", "scale": [0.5, 0.5, 0.5]}
)
check(
    "escala aplicada",
    close(scaled["data"]["dimensions_m"][2], 0.2875),
    str(scaled["data"]["dimensions_m"]),
)
check(
    "escala normalizada",
    all(close(value, 1.0, 0.0001) for value in bpy.data.objects["SN_ModeloEscalado"].scale),
    str(list(bpy.data.objects["SN_ModeloEscalado"].scale)),
)
check(
    "base em z=0 após escala",
    close(scaled["data"]["bbox_world"]["min"][2], 0.0),
    str(scaled["data"]["bbox_world"]["min"]),
)

bad_ext = os.path.join(tmpdir, "modelo.obj")
with open(bad_ext, "w", encoding="utf-8") as fh:
    fh.write("# obj vazio\n")
expect_error(
    "extensão recusada",
    "INVALID_PARAM",
    tools.tool_import_model,
    {"path": bad_ext, "name": "SN_ModeloRuim"},
)
expect_error(
    "arquivo ausente",
    "MODEL_NOT_FOUND",
    tools.tool_import_model,
    {"path": os.path.join(tmpdir, "nao_existe.glb"), "name": "SN_ModeloAusente"},
)
expect_error(
    "campo desconhecido",
    "INVALID_PARAM",
    tools.tool_import_model,
    {"path": glb_path, "name": "SN_ModeloExtra", "material": "SN_Mat_OakRaw"},
)
expect_error(
    "nome inválido",
    "INVALID_PARAM",
    tools.tool_import_model,
    {"path": glb_path, "name": "ModeloSemPrefixo"},
)

orphans = [mesh.name for mesh in bpy.data.meshes if mesh.users == 0]
check("sem malhas órfãs", orphans == [], str(orphans))
print("objetos finais:", [obj.name for obj in bpy.data.objects])

if failures:
    print("FALHAS:", failures)
    print("RESULT", "FAIL", failures)
    sys.exit(1)
finished = True
print("RESULT", "PASS", failures)
