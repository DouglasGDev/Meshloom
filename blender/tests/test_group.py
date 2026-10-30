import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from meshloom_addon import tools

failures = []


def check(label, condition, detail=""):
    print(("PASS" if condition else "FAIL"), label, detail)
    if not condition:
        failures.append(label)


def expect_error(label, code, args):
    try:
        tools.tool_group_objects(args)
    except tools.ToolError as error:
        check(label, error.code == code, f"{error.code}: {error.message}")
    else:
        check(label, False, "nenhum erro")


print("branch:", bpy.app.version_string)

tools.tool_add_primitive(
    {
        "type": "cube",
        "name": "SN_Fix_Base",
        "dimensions_m": [0.5, 0.5, 0.5],
        "location_m": [0.0, 0.0, 0.25],
    }
)
tools.tool_create_material(
    {"name": "SN_Mat_Fallback", "base_color": "#8B5A2B", "preset": "wood"}
)
fallback = tools.tool_assign_material(
    {"object": "SN_Fix_Base", "material": "material_default"}
)
check("material inválido cai no único SN_Mat_*", fallback["data"]["fallback_used"] is True,
      fallback["data"])
check("material aplicado é o existente", fallback["data"]["material"] == "SN_Mat_Fallback",
      fallback["data"]["material"])
check("summary avisa a substituição", "não existe" in fallback["summary"], fallback["summary"])
slots = [slot.material.name for slot in bpy.data.objects["SN_Fix_Base"].material_slots]
check("slot do material único", slots == ["SN_Mat_Fallback"], slots)

swapped = tools.tool_assign_material({"material": "SN_Fix_Base"})
check("object e material trocados são corrigidos com um material",
      swapped["data"]["swapped_args_fixed"] is True
      and swapped["data"]["object"] == "SN_Fix_Base"
      and swapped["data"]["material"] == "SN_Mat_Fallback",
      swapped["data"])
check("summary avisa a troca", "trocados" in swapped["summary"], swapped["summary"])

tools.tool_create_material(
    {"name": "SN_Mat_Segundo", "base_color": "#3A6EA5", "preset": "fabric"}
)
try:
    tools.tool_assign_material({"object": "SN_Fix_Base", "material": "material_default"})
except tools.ToolError as error:
    check(
        "com dois materiais o erro lista os nomes reais",
        error.code == "INVALID_PARAM"
        and "SN_Mat_Fallback" in error.hint
        and "SN_Mat_Segundo" in error.hint,
        f"{error.code}: {error.hint}",
    )
else:
    check("com dois materiais o erro lista os nomes reais", False, "nenhum erro")

try:
    tools.tool_assign_material({"object": "SN_Fix_Base", "material": "SN_Mat_Ausente"})
except tools.ToolError as error:
    check(
        "nome SN_Mat_* ausente devolve MATERIAL_NOT_FOUND com a lista",
        error.code == "MATERIAL_NOT_FOUND" and "SN_Mat_Fallback" in error.hint,
        f"{error.code}: {error.hint}",
    )
else:
    check("nome SN_Mat_* ausente devolve MATERIAL_NOT_FOUND com a lista", False, "nenhum erro")

legs = [
    ("SN_Fix_Perna1", (-0.19, -0.19)),
    ("SN_Fix_Perna2", (0.19, -0.19)),
    ("SN_Fix_Perna3", (-0.19, 0.19)),
    ("SN_Fix_Perna4", (0.19, 0.19)),
]
for name, (x, y) in legs:
    tools.tool_add_primitive(
        {
            "type": "cube",
            "name": name,
            "dimensions_m": [0.04, 0.04, 0.44],
            "location_m": [x, y, 0.22],
        }
    )
tools.tool_add_primitive(
    {
        "type": "cube",
        "name": "SN_Fix_Assento",
        "dimensions_m": [0.45, 0.45, 0.05],
        "location_m": [0.0, 0.0, 0.465],
    }
)
tools.tool_add_primitive(
    {
        "type": "cube",
        "name": "SN_Fix_Encosto",
        "dimensions_m": [0.45, 0.05, 0.5],
        "location_m": [0.0, 0.2, 0.74],
    }
)
tools.tool_uv_unwrap({"object": "SN_Fix_Assento", "mode": "cube"})
tools.tool_assign_material(
    {"object": "SN_Fix_Assento", "material": "SN_Mat_Fallback"}
)
tools.tool_assign_material(
    {"object": "SN_Fix_Perna1", "material": "SN_Mat_Segundo"}
)

member_names = [name for name, _ in legs] + ["SN_Fix_Assento", "SN_Fix_Encosto"]
joined = tools.tool_group_objects(
    {"objects": member_names, "mode": "join", "name": "SN_Cadeira_Fixa"}
)
print("join:", joined["summary"])
data = joined["data"]
check("objeto final com o nome pedido", data["name"] == "SN_Cadeira_Fixa", data["name"])
check("members listados", data["members"] == member_names, data["members"])
check("peças originais removidas", all(bpy.data.objects.get(name) is None for name in member_names))
check(
    "dimensões da cadeira unida",
    abs(data["dimensions_m"][0] - 0.45) < 0.001
    and abs(data["dimensions_m"][1] - 0.45) < 0.001
    and abs(data["dimensions_m"][2] - 0.99) < 0.001,
    data["dimensions_m"],
)
check("base no chão", abs(data["bbox_world"]["min"][2]) < 0.001, data["bbox_world"])
check(
    "dois materiais preservados",
    set(data["materials"]) == {"SN_Mat_Fallback", "SN_Mat_Segundo"},
    data["materials"],
)
check("UV preservada no join", bool(data["uv_layers"]), data["uv_layers"])
digest = tools.tool_scene_digest({"include": ["objects", "materials"]})["data"]
names = {obj["name"] for obj in digest["objects"]}
check(
    "digest tem só a cadeira unida",
    "SN_Cadeira_Fixa" in names and not (set(member_names) & names),
    sorted(names),
)
joined_state = next(obj for obj in digest["objects"] if obj["name"] == "SN_Cadeira_Fixa")
check(
    "digest traz limites do mundo",
    joined_state.get("bounds_m", [[None, None, None], [None, None, None]])[0][2] == 0
    and abs(joined_state["bounds_m"][1][2] - 0.99) < 0.001,
    joined_state.get("bounds_m"),
)

expect_error(
    "argumento desconhecido é recusado",
    "INVALID_PARAM",
    {"objects": ["SN_Cadeira_Fixa", "SN_Fix_Base"], "mode": "join", "parents": ["x"]},
)
expect_error(
    "objects repetidos são recusados",
    "INVALID_PARAM",
    {"objects": ["SN_Cadeira_Fixa", "SN_Cadeira_Fixa"], "mode": "join"},
)
expect_error(
    "objects com menos de duas peças é recusado",
    "INVALID_PARAM",
    {"objects": ["SN_Cadeira_Fixa"], "mode": "join"},
)

tools.tool_add_primitive(
    {
        "type": "cube",
        "name": "SN_Fix_A",
        "dimensions_m": [0.2, 0.2, 0.2],
        "location_m": [2.0, 0.0, 0.1],
    }
)
tools.tool_add_primitive(
    {
        "type": "cube",
        "name": "SN_Fix_B",
        "dimensions_m": [0.2, 0.2, 0.2],
        "location_m": [3.0, 0.0, 0.1],
    }
)
parented = tools.tool_group_objects(
    {"objects": ["SN_Fix_A", "SN_Fix_B"], "mode": "parent"}
)
print("parent:", parented["summary"])
check("root é o primeiro por padrão", parented["data"]["root"] == "SN_Fix_A",
      parented["data"]["root"])
child = bpy.data.objects["SN_Fix_B"]
check("filho parenteado", child.parent is not None and child.parent.name == "SN_Fix_A")
check("posição no mundo mantida", abs(child.matrix_world.translation.x - 3.0) < 1e-6,
      list(child.matrix_world.translation))
expect_error(
    "parent cíclico é recusado",
    "INVALID_PARAM",
    {"objects": ["SN_Fix_A", "SN_Fix_B"], "mode": "parent", "root": "SN_Fix_B"},
)

tools.tool_add_primitive(
    {
        "type": "cube",
        "name": "SN_Fix_P1",
        "dimensions_m": [0.2, 0.2, 0.2],
        "location_m": [4.0, 0.0, 0.1],
    }
)
tools.tool_add_primitive(
    {
        "type": "cube",
        "name": "SN_Fix_P2",
        "dimensions_m": [0.2, 0.2, 0.2],
        "location_m": [5.0, 0.0, 0.1],
    }
)
for name in ("SN_Fix_P1", "SN_Fix_P2"):
    tools.tool_add_rigid_body({"object": name, "type": "ACTIVE", "mass": 1})
stripped = tools.tool_group_objects(
    {"objects": ["SN_Fix_P1", "SN_Fix_P2"], "mode": "join", "name": "SN_Fix_Juntas"}
)
print("join com física:", stripped["summary"])
check(
    "física removida antes do join",
    stripped["data"].get("rigid_bodies_removed") == ["SN_Fix_P1", "SN_Fix_P2"],
    stripped["data"].get("rigid_bodies_removed"),
)
check("objeto unido sem corpo rígido", bpy.data.objects["SN_Fix_Juntas"].rigid_body is None)

tools.tool_add_primitive(
    {
        "type": "cube",
        "name": "SN_Fix_AnimA",
        "dimensions_m": [0.2, 0.2, 0.2],
        "location_m": [6.0, 0.0, 0.1],
    }
)
tools.tool_add_primitive(
    {
        "type": "cube",
        "name": "SN_Fix_AnimB",
        "dimensions_m": [0.2, 0.2, 0.2],
        "location_m": [6.4, 0.0, 0.1],
    }
)
tools.tool_keyframe_object(
    {
        "object": "SN_Fix_AnimB",
        "keys": [
            {"frame": 1, "location_m": [6.4, 0.0, 0.1]},
            {"frame": 15, "location_m": [6.4, 0.0, 0.5]},
        ],
    }
)
expect_error(
    "peça animada não é unida",
    "INVALID_PARAM",
    {"objects": ["SN_Fix_AnimA", "SN_Fix_AnimB"], "mode": "join"},
)

print("RESULT", "FAIL" if failures else "PASS", failures)
bpy.ops.wm.quit_blender()
sys.exit(1 if failures else 0)
