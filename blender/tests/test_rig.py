import atexit
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from meshloom_addon import scene, tools

failures = []
finished = False


def _crash_gate():
    """Um teste que explode no meio imprimia só os PASS de antes e o Blender devolvia 0: a
    suíte parecia verde com metade das verificações rodadas. Sem o RESULT do fim, é FAIL."""
    if not finished:
        print("RESULT FAIL ['abortou antes de fechar as verificações']")
        # os._exit não flusha: sem isto o RESULT ficava no buffer e o log do crash não tinha
        # veredito nenhum — só o código de saída 1.
        sys.stdout.flush()
        os._exit(1)


atexit.register(_crash_gate)


def check(label, condition, detail=""):
    print(("PASS" if condition else "FAIL"), label, detail)
    if not condition:
        failures.append(label)


def expect_error(label, code, call):
    try:
        call()
        check(label, False, "nenhum erro")
    except tools.ToolError as error:
        check(label, error.code == code, f"{error.code}: {error.message}")


def part(name, dims, location):
    tools.tool_add_primitive(
        {
            "type": "cube",
            "name": name,
            "dimensions_m": dims,
            "location_m": location,
        }
    )


print("branch:", bpy.app.version_string)

part("SN_Corpo", [0.36, 0.22, 0.62], [0.0, 0.0, 1.10])
part("SN_Cabeca", [0.24, 0.24, 0.26], [0.0, 0.0, 1.54])
part("SN_BracoL", [0.12, 0.14, 0.56], [0.24, 0.0, 1.10])
part("SN_BracoR", [0.12, 0.14, 0.56], [-0.24, 0.0, 1.10])
part("SN_PernaL", [0.14, 0.16, 0.80], [0.10, 0.0, 0.40])
part("SN_PernaR", [0.14, 0.16, 0.80], [-0.10, 0.0, 0.40])

joined = tools.tool_group_objects(
    {
        "objects": [
            "SN_Corpo",
            "SN_Cabeca",
            "SN_BracoL",
            "SN_BracoR",
            "SN_PernaL",
            "SN_PernaR",
        ],
        "mode": "join",
        "name": "SN_Personagem",
    }
)
character = bpy.data.objects["SN_Personagem"]
check("personagem unido", joined["data"]["name"] == "SN_Personagem")
check("personagem tem 6 caixas", len(character.data.vertices) == 48,
      len(character.data.vertices))

rig = tools.tool_add_armature(
    {"type": "humanoid", "object": "SN_Personagem"}
)
rig_name = rig["data"]["name"]
check("rig nomeado pelo personagem", rig_name == "SN_Personagem_Rig", rig_name)
check("rig com 20 ossos", rig["data"]["bone_count"] == 20, rig["data"]["bone_count"])
check(
    "rig lista os ossos humanoides",
    rig["data"]["bones"] == tools.HUMANOID_BONES,
    rig["data"]["bones"][:4],
)

armature = bpy.data.objects[rig_name]
bones = armature.data.bones
parents = {bone.name: (bone.parent.name if bone.parent else None) for bone in bones}
check("hips sob root", parents["hips"] == "root", parents["hips"])
check("spine sob hips", parents["spine"] == "hips", parents["spine"])
check("head sob neck", parents["head"] == "neck", parents["head"])
check("braço L sob shoulder L", parents["upper_arm.L"] == "shoulder.L")
check("mão R sob forearm R", parents["hand.R"] == "forearm.R")
check("coxa R sob hips", parents["thigh.R"] == "hips")
check("pé L sob shin L", parents["foot.L"] == "shin.L")

check("rig cobre a altura do personagem", bones["head"].tail_local.z > 1.55,
      round(bones["head"].tail_local.z, 3))
check("root no chão", abs(bones["root"].head_local.z) < 0.01,
      round(bones["root"].head_local.z, 4))
check("braço dentro do corpo", 0.18 < abs(bones["upper_arm.L"].head_local.x) < 0.31,
      round(bones["upper_arm.L"].head_local.x, 3))
check("coxa sobre a perna", 0.03 < abs(bones["thigh.L"].head_local.x) < 0.17,
      round(bones["thigh.L"].head_local.x, 3))
check("pé aponta para frente (-Y)",
      bones["foot.L"].tail_local.y < bones["foot.L"].head_local.y,
      round(bones["foot.L"].tail_local.y, 3))
check("rig visível na frente", armature.show_in_front)

bound = tools.tool_bind_armature(
    {"armature": rig_name, "objects": ["SN_Personagem"], "mode": "auto"}
)
entry = bound["data"]["objects"][0]
check("bind concluído", entry["object"] == "SN_Personagem", entry)
check("bind usou auto ou caiu para envelope", entry["mode"] in {"auto", "envelope"},
      entry["mode"])
check(
    "fallback coerente com o modo",
    entry["fallback"] == (entry["mode"] != "auto"),
    entry,
)
check("personagem parentado na armadura", character.parent is armature,
      character.parent)
modifier = next(
    (m for m in character.modifiers if m.type == "ARMATURE"), None
)
check("modifier de armadura criado", modifier is not None and modifier.object is armature)
check("bind devolve os 20 ossos", len(bound["data"]["bones"]) == 20,
      len(bound["data"]["bones"]))

for group in list(character.vertex_groups):
    character.vertex_groups.remove(group)
empty = tools.tool_bind_armature(
    {"armature": rig_name, "objects": ["SN_Personagem"], "mode": "empty"}
)
check("bind vazio sem grupos", empty["data"]["objects"][0]["vertex_groups"] == 0,
      empty["data"]["objects"][0])
head_group = character.vertex_groups.new(name="head")
head_group.add(list(range(len(character.data.vertices))), 1.0, "REPLACE")
check("grupo de peso criado", len(character.vertex_groups) == 1)


def evaluated_points():
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = character.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    points = [evaluated.matrix_world @ vertex.co for vertex in mesh.vertices]
    evaluated.to_mesh_clear()
    return points


rest_clear = tools.tool_pose_bone({"armature": rig_name, "clear": True})
bpy.context.view_layer.update()
rest = evaluated_points()
check("clear em pose de repouso não muda nada",
      rest_clear["changed"]["modified"] == [], rest_clear["changed"])
posed = tools.tool_pose_bone(
    {
        "armature": rig_name,
        "bone": "head",
        "rotation_deg": [40.0, 0.0, 0.0],
        "keyframe": False,
    }
)
bpy.context.view_layer.update()
moved = evaluated_points()
check(
    "pose move a malha ligada",
    sum((a - b).length for a, b in zip(rest, moved)) > 0.3,
    round(sum((a - b).length for a, b in zip(rest, moved)), 3),
)
check("pose sem keyframe não cria ação", posed["data"]["action"] is None,
      posed["data"]["action"])
check("pose reporta armadura e malha deformada no diff",
      posed["changed"]["modified"] == [character.name, rig_name], posed["changed"])
cleared_pose = tools.tool_pose_bone({"armature": rig_name, "clear": True})
check("clear depois de posar reporta armadura e malha",
      cleared_pose["changed"]["modified"] == [character.name, rig_name],
      cleared_pose["changed"])
bpy.context.view_layer.update()
back = evaluated_points()
check(
    "clear devolve a pose de repouso",
    max((a - b).length for a, b in zip(rest, back)) < 1e-4,
    round(max((a - b).length for a, b in zip(rest, back)), 6),
)

walk = tools.tool_pose_bone(
    {
        "armature": rig_name,
        "poses": [
            {"bone": "thigh.L", "frame": 1, "rotation_deg": [25.0, 0.0, 0.0]},
            {"bone": "thigh.R", "frame": 1, "rotation_deg": [-25.0, 0.0, 0.0]},
            {"bone": "upper_arm.L", "frame": 1, "rotation_deg": [-20.0, 0.0, 0.0]},
            {"bone": "thigh.L", "frame": 300, "rotation_deg": [-25.0, 0.0, 0.0]},
            {"bone": "thigh.R", "frame": 300, "rotation_deg": [25.0, 0.0, 0.0]},
        ],
        "action_name": "SN_Andar",
        "interpolation": "LINEAR",
    }
)
check("ação de pose nomeada", walk["data"]["action"] == "SN_Andar",
      walk["data"]["action"])
check("chaves nos dois frames", sorted(set(walk["data"]["frames"])) == [1, 300],
      walk["data"]["frames"])
check("faixa da ação", walk["data"]["action_range"] == [1.0, 300.0],
      walk["data"]["action_range"])
check("cena estendida até 300", bpy.context.scene.frame_end >= 300,
      bpy.context.scene.frame_end)
action = bpy.data.actions["SN_Andar"]
curves = tools._action_fcurves(action)
check("9 curvas de rotação", len(curves) == 9, len(curves))
check(
    "interpolação LINEAR nos ossos",
    all(
        point.interpolation == "LINEAR"
        for curve in curves
        for point in curve.keyframe_points
    ),
)
check(
    "curvas por osso",
    all(
        any(f'"{bone}"' in curve.data_path for curve in curves)
        for bone in ("thigh.L", "thigh.R", "upper_arm.L")
    ),
)

digest = tools.tool_scene_digest({})["data"]
digests = {item["name"]: item for item in digest["armatures"]}
check("digest lista o rig", rig_name in digests, list(digests))
rig_info = digests[rig_name]
check("digest do rig tem 20 ossos", rig_info["bone_count"] == 20,
      rig_info["bone_count"])
check("digest do rig guarda a ação", rig_info.get("action") == "SN_Andar", rig_info)
check("digest do rig guarda a faixa", rig_info.get("action_range") == [1.0, 300.0],
      rig_info.get("action_range"))
posed_bones = {item["bone"]: item for item in rig_info["pose"]}
check("digest mostra coxa L posada", "thigh.L" in posed_bones, rig_info["pose"])
if "thigh.L" in posed_bones:
    check(
        "ângulo da coxa L em graus",
        abs(posed_bones["thigh.L"]["rotation_deg"][0] - 25.0) < 1.0,
        posed_bones["thigh.L"],
    )
character_state = next(
    item for item in digest["objects"] if item["name"] == "SN_Personagem"
)
check("digest liga malha à armadura", character_state.get("armature") == rig_name,
      character_state.get("armature"))
check("digest conta grupos de vértices", character_state.get("vertex_groups") == 1,
      character_state.get("vertex_groups"))

cleared = tools.tool_pose_bone({"armature": rig_name, "clear": True})
check("clear zera todos os ossos", cleared["data"]["cleared"] == 20,
      cleared["data"]["cleared"])
check(
    "pose zerada no digest",
    all(
        abs(value) < 1e-3
        for item in scene.armature_state(armature)["pose"]
        for value in item["rotation_deg"]
    )
    or not scene.armature_state(armature)["pose"],
    scene.armature_state(armature)["pose"],
)

custom = tools.tool_add_armature(
    {
        "type": "custom",
        "name": "SN_RigCaixa",
        "bones": [
            {"name": "root", "head_m": [0.0, 0.0, 0.0], "tail_m": [0.0, 0.0, 0.4]},
            {
                "name": "lid",
                "head_m": [0.0, 0.0, 0.4],
                "tail_m": [0.0, 0.3, 0.4],
                "parent": "root",
                "connect": True,
            },
        ],
    }
)
custom_arm = bpy.data.objects["SN_RigCaixa"]
check("rig custom criado", custom["data"]["bone_count"] == 2,
      custom["data"]["bone_count"])
check("osso custom conectado", custom_arm.data.bones["lid"].use_connect)
check("osso custom parentado", custom_arm.data.bones["lid"].parent.name == "root")
check("connect exige head igual ao tail do pai",
      (custom_arm.data.bones["lid"].head_local
       - custom_arm.data.bones["root"].tail_local).length < 1e-4)

expect_error(
    "type inválido é recusado",
    "INVALID_PARAM",
    lambda: tools.tool_add_armature({"type": "quadruped"}),
)
expect_error(
    "rig duplicado é recusado",
    "OBJECT_EXISTS",
    lambda: tools.tool_add_armature({"name": rig_name}),
)
expect_error(
    "custom sem bones é recusado",
    "INVALID_PARAM",
    lambda: tools.tool_add_armature({"type": "custom"}),
)
expect_error(
    "pai inexistente é recusado",
    "INVALID_PARAM",
    lambda: tools.tool_add_armature(
        {
            "type": "custom",
            "bones": [
                {
                    "name": "child",
                    "head_m": [0.0, 0.0, 0.0],
                    "tail_m": [0.0, 0.0, 0.2],
                    "parent": "root",
                }
            ],
        }
    ),
)
expect_error(
    "osso sem comprimento é recusado",
    "INVALID_PARAM",
    lambda: tools.tool_add_armature(
        {
            "type": "custom",
            "bones": [{"name": "zero", "head_m": [0, 0, 0], "tail_m": [0, 0, 0]}],
        }
    ),
)
expect_error(
    "armadura não é malha",
    "INVALID_PARAM",
    lambda: tools.tool_add_armature({"object": rig_name}),
)
expect_error(
    "bind exige malha existente",
    "OBJECT_NOT_FOUND",
    lambda: tools.tool_bind_armature(
        {"armature": rig_name, "objects": ["SN_NaoExiste"]}
    ),
)
expect_error(
    "bind recusa armadura como malha",
    "INVALID_PARAM",
    lambda: tools.tool_bind_armature(
        {"armature": rig_name, "objects": [custom["data"]["name"]]}
    ),
)
expect_error(
    "pose exige osso existente",
    "BONE_NOT_FOUND",
    lambda: tools.tool_pose_bone(
        {"armature": rig_name, "bone": "tail", "rotation_deg": [0, 0, 10]}
    ),
)
expect_error(
    "pose sem canais é recusada",
    "INVALID_PARAM",
    lambda: tools.tool_pose_bone({"armature": rig_name, "bone": "head"}),
)
expect_error(
    "pose com keyframe exige frame",
    "INVALID_PARAM",
    lambda: tools.tool_pose_bone(
        {"armature": rig_name, "bone": "head", "rotation_deg": [0, 0, 10]}
    ),
)
expect_error(
    "pose recusa objeto que não é armadura",
    "INVALID_PARAM",
    lambda: tools.tool_pose_bone(
        {"armature": "SN_Personagem", "bone": "head", "rotation_deg": [0, 0, 10]}
    ),
)
expect_error(
    "ação de outro rig não é reutilizada",
    "ACTION_EXISTS",
    lambda: tools.tool_pose_bone(
        {
            "armature": "SN_RigCaixa",
            "bone": "lid",
            "frame": 5,
            "rotation_deg": [0.0, 30.0, 0.0],
            "action_name": "SN_Andar",
        }
    ),
)

expected_tools = {"add_armature", "bind_armature", "pose_bone"}
check(
    "tools registradas no addon",
    expected_tools <= set(tools.HANDLERS) and expected_tools <= set(tools.MUTATING),
    sorted(tools.HANDLERS),
)
check(
    "schemas expõem as tools de rig",
    expected_tools <= set(tools.tool_names()),
    tools.tool_names(),
)

# Peça dura: um osso por peça, sem entortar.
for label, at in (("SN_BlocoBase", [5, 0, 0.5]), ("SN_BlocoTopo", [5, 0, 1.5]), ("SN_Chapeu", [5.6, 0, 0.7])):
    tools.tool_add_primitive({"type": "cube", "name": label, "dimensions_m": [0.4, 0.4, 0.4], "location_m": at})
tools.tool_add_armature({"type": "custom", "name": "SN_RigDuro", "bones": [{"name": "base", "head_m": [5, 0, 0], "tail_m": [5, 0, 1]}, {"name": "topo", "head_m": [5, 0, 1], "tail_m": [5, 0, 2], "parent": "base"}]})
blocks = ["SN_BlocoBase", "SN_BlocoTopo", "SN_Chapeu"]
hard = tools.tool_bind_armature({"armature": "SN_RigDuro", "objects": blocks, "mode": "rigid"})
bones_of = lambda out: {item["object"]: item["bone"] for item in out["data"]["objects"]}
check("rígido: cada peça segue o osso mais perto", bones_of(hard) == {"SN_BlocoBase": "base", "SN_BlocoTopo": "topo", "SN_Chapeu": "base"}, hard["summary"])
hard = tools.tool_bind_armature({"armature": "SN_RigDuro", "objects": blocks, "parts": {"topo": ["SN_Chapeu"]}})
check("rígido: parts corrige o osso de uma peça", bones_of(hard)["SN_Chapeu"] == "topo" and bones_of(hard)["SN_BlocoBase"] == "base", hard["summary"])
check("rígido: um grupo só, peso cheio", all(len(bpy.data.objects[n].vertex_groups) == 1 and all(abs(v.groups[0].weight - 1) < 1e-6 for v in bpy.data.objects[n].data.vertices) for n in blocks))
tools.tool_pose_bone({"armature": "SN_RigDuro", "bone": "topo", "rotation_deg": [60, 0, 0], "frame": 1})


def edges_now(name):
    shaped = bpy.data.objects[name].evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = shaped.to_mesh()
    points = [shaped.matrix_world @ v.co for v in mesh.vertices]
    sizes = [(points[a] - points[b]).length for a, b in (e.vertices for e in mesh.edges)]
    shaped.to_mesh_clear()
    return points, sizes


points, sizes = edges_now("SN_BlocoTopo")
check("rígido: girou inteiro, sem entortar", max(abs(s - 0.4) for s in sizes) < 1e-4 and max(abs(p.y) for p in points) > 0.3, sizes)
check("rígido: a base ficou parada", max(abs(p.y) for p in edges_now("SN_BlocoBase")[0]) < 0.201)
for label, bad in (("rígido: osso que não existe", {"cauda": ["SN_Chapeu"]}), ("rígido: peça fora da lista", {"topo": ["SN_Personagem"]})):
    try:
        tools.tool_bind_armature({"armature": "SN_RigDuro", "objects": blocks, "parts": bad})
        check(label, False)
    except tools.ToolError as error:
        check(label, error.code == "INVALID_PARAM" and bones_of(hard)["SN_Chapeu"] == "topo", error.message)

finished = True
print("RESULT", "PASS" if not failures else "FAIL", failures)
