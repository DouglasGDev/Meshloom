import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from meshloom_addon import tools

failures = []


def world(name):
    obj = bpy.data.objects[name]
    bpy.context.view_layer.update()
    loc = obj.matrix_world.translation
    return [round(loc.x, 5), round(loc.y, 5), round(loc.z, 5)]


def check(label, actual, expected, tol=1e-4):
    ok = all(abs(a - e) <= tol for a, e in zip(actual, expected))
    print(("PASS" if ok else "FAIL"), label, actual, "expected", expected)
    if not ok:
        failures.append(label)


print("branch:", bpy.app.version_string)
tools.tool_add_primitive(
    {"type": "cube", "name": "SN_Cube", "dimensions_m": [0.5, 0.5, 0.5], "location_m": [0, 0, 0.25]}
)
tools.tool_add_primitive(
    {"type": "cylinder", "name": "SN_Cyl", "dimensions_m": [0.4, 0.4, 0.4], "location_m": [1.0, 0, 0.2]}
)
result = tools.tool_add_primitive(
    {"type": "sphere", "name": "SN_Ball", "dimensions_m": [0.3, 0.3, 0.3], "rest_on": "SN_Cube"}
)
check("rest_on create center", world("SN_Ball"), [0, 0, 0.65])
ball = bpy.data.objects["SN_Ball"]
print("parent after create:", ball.parent.name if ball.parent else None)
if ball.parent is None or ball.parent.name != "SN_Cube":
    failures.append("parent after create")

tools.tool_set_transform({"object": "SN_Cube", "location_m": [0.1, 0, 0.25]})
check("parent follow x", world("SN_Ball"), [0.1, 0, 0.65])
check("parent follow cube", world("SN_Cube"), [0.1, 0, 0.25])

tools.tool_set_transform({"object": "SN_Ball", "rest_on": "SN_Cyl"})
check("rest_on reposition", world("SN_Ball"), [1.0, 0, 0.55])
print("parent after reposition:", ball.parent.name if ball.parent else None)
if ball.parent is None or ball.parent.name != "SN_Cyl":
    failures.append("parent after reposition")

tools.tool_set_transform({"object": "SN_Ball", "location_m": [0.3, 0.2, 0.9], "parent": "SN_Cube"})
check("world location on parented child", world("SN_Ball"), [0.3, 0.2, 0.9])
check("cube before delta", world("SN_Cube"), [0.1, 0, 0.25])

tools.tool_set_transform({"object": "SN_Cube", "delta_m": [0.1, 0, 0]})
check("delta moves support", world("SN_Cube"), [0.2, 0, 0.25])
check("delta carries child", world("SN_Ball"), [0.4, 0.2, 0.9])

tools.tool_set_transform({"object": "SN_Ball", "delta_m": [0, 0, 0.1]})
check("delta on parented child", world("SN_Ball"), [0.4, 0.2, 1.0])
check("parent unchanged by child delta", world("SN_Cube"), [0.2, 0, 0.25])

try:
    tools.tool_set_transform(
        {"object": "SN_Ball", "location_m": [0, 0, 1], "delta_m": [0.1, 0, 0]}
    )
    failures.append("delta + location accepted")
    print("FAIL delta + location accepted")
except tools.ToolError as err:
    print("PASS delta + location rejected:", err.code)

tools.tool_add_primitive(
    {"type": "sphere", "name": "SN_Bad", "dimensions_m": [0.2, 0.2, 0.2], "location_m": [0.35, -0.1, 9], "rest_on": "SN_Cube"}
)
check("rest_on + location uses x,y and support z", world("SN_Bad"), [0.35, -0.1, 0.6])
bad = bpy.data.objects["SN_Bad"]
if bad.parent is None or bad.parent.name != "SN_Cube":
    failures.append("parent after rest_on + location")

tools.tool_delete_object({"object": "SN_Bad"})
if bpy.data.objects.get("SN_Bad") is not None:
    failures.append("delete removes object")

result = tools.tool_add_primitive({})
default_cube = result["data"]["name"]
check("defaults cube rests on floor", world(default_cube), [0, 0, 0.5])
check(
    "defaults dimensions",
    [round(v, 5) for v in bpy.data.objects[default_cube].dimensions],
    [1, 1, 1],
)
if default_cube != "SN_Cube_2":
    failures.append("default name collision")
if "Padrões aplicados" not in result["summary"]:
    failures.append("defaults not reported")

result = tools.tool_add_primitive({"type": "sphere", "dimensions_m": [0.2, 0.2, 0.2]})
sphere_default = result["data"]["name"]
check("default name and location", world(sphere_default), [0, 0, 0.1])
if sphere_default != "SN_Sphere":
    failures.append("sphere default name")

result = tools.tool_add_primitive({"name": "SN_SemTipo", "dimensions_m": [0.1, 0.1, 0.4]})
check("missing type defaults cube", world("SN_SemTipo"), [0, 0, 0.2])
if "type=cube" not in result["summary"]:
    failures.append("missing type not reported")

for temp_name in (default_cube, sphere_default, "SN_SemTipo"):
    tools.tool_delete_object({"object": temp_name})

result = tools.tool_delete_object({"object": "SN_Cube"})
print("delete parent:", result["summary"], "children:", result["data"]["children_unparented"])
if bpy.data.objects.get("SN_Cube") is not None:
    failures.append("delete parent removes object")
check("child keeps world location after parent delete", world("SN_Ball"), [0.4, 0.2, 1.0])
if ball.parent is not None:
    failures.append("child unparented after parent delete")

try:
    tools.tool_delete_object({"object": "SN_Bad"})
    failures.append("delete missing accepted")
    print("FAIL delete missing accepted")
except tools.ToolError as err:
    print("PASS delete missing rejected:", err.code)

try:
    tools.tool_set_transform({"delta_m": [0.1, 0, 0]})
    failures.append("missing object accepted")
    print("FAIL missing object accepted")
except tools.ToolError as err:
    print("PASS missing object rejected:", err.code, "hint:", bool(err.hint))
    if not err.hint:
        failures.append("missing object without hint")

print("RESULT", "FAIL" if failures else "PASS", failures)
bpy.ops.wm.quit_blender()
sys.exit(1 if failures else 0)
