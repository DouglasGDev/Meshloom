import os
import sys
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from meshloom_addon import scene, tools

failures = []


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


print("branch:", bpy.app.version_string)

piso = tools.tool_add_primitive(
    {
        "type": "cube",
        "name": "SN_Piso",
        "dimensions_m": [2.0, 2.0, 0.2],
        "location_m": [0.0, 0.0, 0.1],
    }
)
check("piso criado", piso["data"]["name"] == "SN_Piso")

bola = tools.tool_add_primitive(
    {
        "type": "sphere",
        "name": "SN_BolaAnim",
        "dimensions_m": [0.3, 0.3, 0.3],
        "location_m": [0.0, 0.0, 1.2],
    }
)
check("bola de animação criada", bola["data"]["name"] == "SN_BolaAnim")

anim = tools.tool_keyframe_object(
    {
        "object": "SN_BolaAnim",
        "keys": [
            {
                "frame": 1,
                "location_m": [0.0, 0.0, 1.2],
                "rotation_deg": [0.0, 0.0, 0.0],
            },
            {
                "frame": 15,
                "location_m": [0.5, 0.0, 1.2],
                "rotation_deg": [0.0, 0.0, 90.0],
            },
        ],
        "interpolation": "LINEAR",
    }
)
check("ação criada", anim["data"]["action"].startswith("SN_"), anim["data"]["action"])
check("canais animados", anim["data"]["channels"] == ["location", "rotation_euler"],
      anim["data"]["channels"])
check("faixa da ação", anim["data"]["action_range"] == [1.0, 15.0],
      anim["data"]["action_range"])
check("6 curvas", anim["data"]["fcurves"] == 6, anim["data"]["fcurves"])
check("keyframe reporta o objeto no diff",
      anim["changed"]["modified"] == ["SN_BolaAnim"], anim["changed"])

action = bpy.data.actions[anim["data"]["action"]]
curves = tools._action_fcurves(action)
linear = all(
    point.interpolation == "LINEAR"
    for curve in curves
    for point in curve.keyframe_points
)
check("interpolação LINEAR aplicada", linear)
check("chaves por curva", all(len(c.keyframe_points) == 2 for c in curves))

tools.tool_set_frame({"frame": 8})
bpy.context.view_layer.update()
mid = scene.object_state(bpy.data.objects["SN_BolaAnim"])
check("frame 8 avaliado no meio", abs(mid["location_m"][0] - 0.25) < 0.02,
      mid["location_m"])

digest = tools.tool_scene_digest({})["data"]
check(
    "digest lista detalhes da ação",
    digest["action_details"]
    and digest["action_details"][0]["frame_range"] == [1.0, 15.0],
    digest.get("action_details"),
)
animated = next(o for o in digest["objects"] if o["name"] == "SN_BolaAnim")
check("digest marca objeto animado", animated.get("action") == action.name, animated)
check("digest traz faixa da cena", digest["frame_range"] == [1, 250], digest["frame_range"])

extended = tools.tool_keyframe_object(
    {
        "object": "SN_BolaAnim",
        "action_name": "SN_BolaAnim_Quique",
        "keys": [{"frame": 30, "location_m": [1.0, 0.0, 1.2]}],
    }
)
extended_action = bpy.data.actions[extended["data"]["action"]]
check("chaves somam na mesma ação", len(tools._action_fcurves(extended_action)) == 6,
      len(tools._action_fcurves(extended_action)))
check("ação renomeada", extended["data"]["action"] == "SN_BolaAnim_Quique")
check("faixa da ação cobre as duas chamadas",
      extended["data"]["action_range"] == [1.0, 30.0], extended["data"]["action_range"])

prefixed = tools.tool_keyframe_object(
    {
        "object": "SN_BolaAnim",
        "action_name": "BolaPrefixo",
        "keys": [{"frame": 45, "location_m": [1.5, 0.0, 1.2]}],
    }
)
check("action_name sem SN_ é prefixado", prefixed["data"]["action"] == "SN_BolaPrefixo",
      prefixed["data"]["action"])
check("acumula chaves após renomear", prefixed["data"]["action_range"] == [1.0, 45.0],
      prefixed["data"]["action_range"])

expect_error(
    "chave sem canal é rejeitada",
    "INVALID_PARAM",
    lambda: tools.tool_keyframe_object(
        {"object": "SN_BolaAnim", "keys": [{"frame": 2}]}
    ),
)
expect_error(
    "interpolação inválida é rejeitada",
    "INVALID_PARAM",
    lambda: tools.tool_keyframe_object(
        {
            "object": "SN_BolaAnim",
            "keys": [{"frame": 2, "location_m": [0, 0, 1]}],
            "interpolation": "SMOOTH",
        }
    ),
)

mod = tools.tool_add_modifier(
    {"object": "SN_Piso", "type": "BEVEL", "params": {"width": 0.05, "segments": 2},
     "apply": True}
)
check("bevel aplicado", mod["data"]["applied"] and mod["data"]["modifiers"] == [],
      mod["data"]["modifiers"])
check("bevel adiciona geometria", mod["data"]["tris"] > 12, mod["data"]["tris"])

array = tools.tool_add_modifier(
    {"object": "SN_Piso", "type": "ARRAY", "params": {"count": 3, "offset": [0.0, 0.0, 0.3]}}
)
check("array mantém modificador", array["data"]["modifiers"] == ["SN_Array"],
      array["data"]["modifiers"])
bpy.data.objects["SN_Piso"].modifiers.remove(bpy.data.objects["SN_Piso"].modifiers["SN_Array"])

nested = tools.tool_add_modifier(
    {"object": "SN_Piso", "params": {"type": "BEVEL", "width": 0.01, "segments": 2}}
)
check("type aninhado em params é aceito", nested["data"]["modifiers"] == ["SN_Bevel"],
      nested["data"]["modifiers"])
bpy.data.objects["SN_Piso"].modifiers.remove(bpy.data.objects["SN_Piso"].modifiers["SN_Bevel"])

expect_error(
    "modificador inválido é rejeitado",
    "INVALID_PARAM",
    lambda: tools.tool_add_modifier({"object": "SN_Piso", "type": "DISPLACE"}),
)

esfera = tools.tool_add_primitive(
    {
        "type": "sphere",
        "name": "SN_EsferaFisica",
        "dimensions_m": [0.3, 0.3, 0.3],
        "location_m": [0.0, 0.0, 1.2],
    }
)
check("esfera física criada", esfera["data"]["name"] == "SN_EsferaFisica")

expect_error(
    "ACTIVE em objeto animado é rejeitado",
    "INVALID_PARAM",
    lambda: tools.tool_add_rigid_body(
        {"object": "SN_BolaAnim", "type": "ACTIVE", "shape": "SPHERE"}
    ),
)

expect_error(
    "ACTIVE em piso achatado é rejeitado",
    "INVALID_PARAM",
    lambda: tools.tool_add_rigid_body(
        {"object": "SN_Piso", "type": "ACTIVE", "shape": "BOX"}
    ),
)

solo = tools.tool_add_rigid_body(
    {"object": "SN_Piso", "type": "PASSIVE", "shape": "BOX", "mass": 0}
)
check("piso PASSIVE aceita mass 0", solo["data"]["type"] == "PASSIVE" and solo["data"]["bodies"] == ["SN_Piso"],
      solo["data"]["bodies"])

corpo = tools.tool_add_rigid_body(
    {
        "object": "SN_EsferaFisica",
        "type": "ACTIVE",
        "shape": "SPHERE",
        "mass": 0.5,
        "restitution": 0.3,
    }
)
check("esfera ACTIVE", corpo["data"]["type"] == "ACTIVE" and len(corpo["data"]["bodies"]) == 2,
      corpo["data"]["bodies"])
check("corpo sem bake", corpo["data"]["baked"] is False)

bake = tools.tool_bake_physics({"frame_start": 1, "frame_end": 24})
check("física simulada", bake["data"]["baked"] is True and bake["data"]["bodies"] == ["SN_EsferaFisica", "SN_Piso"],
      bake["data"]["bodies"])
moves = {item["object"]: item["moved_m"] for item in bake["data"].get("moves", [])}
check(
    "bake reporta o deslocamento dos corpos ativos",
    moves.get("SN_EsferaFisica", 0) > 0.3,
    moves,
)
check("bake reporta os corpos movidos no diff",
      "SN_EsferaFisica" in bake["changed"]["modified"], bake["changed"])

start_z = bpy.data.objects["SN_EsferaFisica"].matrix_world.translation.z
tools.tool_set_frame({"frame": 24})
bpy.context.view_layer.update()
end_z = bpy.data.objects["SN_EsferaFisica"].matrix_world.translation.z
check("esfera caiu com a simulação", end_z < start_z - 0.3, f"start {start_z:.3f} end {end_z:.3f}")

physics_digest = tools.tool_scene_digest({})["data"]
check(
    "digest mostra física simulada",
    physics_digest["physics"]
    and physics_digest["physics"]["baked"] is True
    and physics_digest["physics"]["bodies"] == ["SN_EsferaFisica", "SN_Piso"],
    physics_digest.get("physics"),
)
check(
    "digest marca corpo rígido no objeto",
    any(o.get("rigid_body") == "ACTIVE" for o in physics_digest["objects"]),
)
esfera_state = next(
    o for o in physics_digest["objects"] if o["name"] == "SN_EsferaFisica"
)
check(
    "digest traz a massa do corpo rígido",
    esfera_state.get("mass_kg") == 0.5,
    esfera_state.get("mass_kg"),
)

tools.tool_add_primitive(
    {
        "type": "cube",
        "name": "SN_BlocoAlvo",
        "dimensions_m": [0.3, 0.3, 0.3],
        "location_m": [0.0, 0.0, 0.2],
    }
)
tools.tool_add_rigid_body(
    {"object": "SN_BlocoAlvo", "type": "ACTIVE", "shape": "BOX", "mass": 0.5}
)
bake_alvo = tools.tool_bake_physics({"frame_start": 1, "frame_end": 24})
impacts = bake_alvo["data"].get("impacts") or []
check(
    "bake reporta contato da esfera com a caixa",
    any(
        item["object"] == "SN_BlocoAlvo" and item["penetration_m"] >= 0
        for item in impacts
    ),
    impacts,
)

play = tools.tool_control_playback({"action": "play", "from_frame": 1})
check("play inicia reprodução", play["data"]["playing"] is True, play["data"])
pause = tools.tool_control_playback({"action": "pause"})
check("pause interrompe reprodução", pause["data"]["playing"] is False, pause["data"])



def play_past_end():
    # Simula o laço do motor sem janela passando do último quadro.
    timeline = bpy.context.scene
    timeline.frame_set(timeline.frame_end - 1)
    scene._headless["due"] = time.perf_counter() - 1.0
    scene.step_headless_playback()
    return timeline.frame_current


looped = tools.tool_control_playback({"action": "play", "loop": True})
check("play com loop volta ao começo", play_past_end() == bpy.context.scene.frame_start)
check("play com loop continua tocando", scene.is_playing() is True)
check("control_playback anuncia o loop no resultado", looped["data"]["loop"] is True, looped["data"])
tools.tool_control_playback({"action": "play", "loop": False})
check("play sem loop para no último quadro", play_past_end() == bpy.context.scene.frame_end)
check("play sem loop desliga ao chegar no fim", scene.is_playing() is False)
tools._arm_playback_watch(bpy.context.scene.frame_end)
check("com janela, o corte no fim fica armado", tools._PLAYBACK["armed"] is True, tools._PLAYBACK)
tools._stop_playback_watch()
paused = tools.tool_control_playback({"action": "pause"})
check("pause desarma o corte", tools._PLAYBACK["armed"] is False, tools._PLAYBACK)
check("control_playback devolve a faixa", paused["data"]["frame_end"] == bpy.context.scene.frame_end, paused["data"])

expect_error(
    "loop não booleano é rejeitado",
    "INVALID_PARAM",
    lambda: tools.tool_control_playback({"action": "play", "loop": "sim"}),
)

state = scene.playback_state()
check(
    "playback_state espelha a linha do tempo",
    state["frame"] == bpy.context.scene.frame_current
    and state["frame_start"] == bpy.context.scene.frame_start
    and state["frame_end"] == bpy.context.scene.frame_end
    and state["fps"] == bpy.context.scene.render.fps
    and state["playing"] is False,
    state,
)
dig = scene.digest()
check(
    "digest traz playing, frame_range e fps",
    dig["playing"] is False
    and dig["frame_range"] == [state["frame_start"], state["frame_end"]]
    and dig["fps"] == state["fps"],
    {k: dig[k] for k in ("playing", "frame_range", "fps")},
)
check(
    "digest parado não anuncia reprodução no resumo",
    "reprodução em andamento" not in tools.tool_scene_digest({})["summary"],
    tools.tool_scene_digest({})["summary"],
)
tools.tool_control_playback({"action": "play"})
check(
    "digest tocando anuncia reprodução no resumo",
    "reprodução em andamento" in tools.tool_scene_digest({})["summary"]
    and scene.digest()["playing"] is True,
    tools.tool_scene_digest({})["summary"],
)
tools.tool_control_playback({"action": "pause"})

expect_error(
    "frame inválido é rejeitado",
    "INVALID_PARAM",
    lambda: tools.tool_set_frame({"frame": 0}),
)

pilha = tools.tool_add_primitive(
    {
        "type": "cube",
        "name": "SN_CaixaPilha",
        "dimensions_m": [0.2, 0.2, 0.2],
        "rest_on": "SN_Piso",
    }
)
check("peça apoiada nasce com pai", bpy.data.objects["SN_CaixaPilha"].parent is not None,
      pilha["data"].get("parent"))
soltou = tools.tool_add_rigid_body(
    {"object": "SN_CaixaPilha", "type": "ACTIVE", "shape": "BOX", "mass": 0.5}
)
check(
    "corpo rígido desvincula o pai",
    soltou["data"]["unparented"] is True
    and bpy.data.objects["SN_CaixaPilha"].parent is None,
    soltou["data"].get("unparented"),
)
check(
    "peça mantém a altura ao desvincular",
    abs(bpy.data.objects["SN_CaixaPilha"].matrix_world.translation.z - 0.3) < 1e-4,
    bpy.data.objects["SN_CaixaPilha"].matrix_world.translation.z,
)

tools.tool_add_primitive(
    {
        "type": "cube",
        "name": "SN_ChaoInferido",
        "dimensions_m": [4, 4, 0.1],
        "location_m": [0, 0, 0.05],
    }
)
sem_tipo = tools.tool_add_rigid_body(
    {"object": "SN_ChaoInferido", "shape": "BOX", "mass": 0}
)
check(
    "sem type e massa 0 infere PASSIVE",
    sem_tipo["data"]["type"] == "PASSIVE" and sem_tipo["data"]["type_inferred"] is True,
    sem_tipo["data"].get("type"),
)
tools.tool_add_primitive(
    {
        "type": "cube",
        "name": "SN_CuboInferido",
        "dimensions_m": [0.3, 0.3, 0.3],
        "rest_on": "SN_ChaoInferido",
    }
)
massa_positiva = tools.tool_add_rigid_body(
    {"object": "SN_CuboInferido", "shape": "BOX", "mass": 0.5}
)
check(
    "sem type e massa positiva infere ACTIVE",
    massa_positiva["data"]["type"] == "ACTIVE"
    and massa_positiva["data"]["type_inferred"] is True,
    massa_positiva["data"].get("type"),
)
expect_error(
    "type inválido continua rejeitado",
    "INVALID_PARAM",
    lambda: tools.tool_add_rigid_body(
        {"object": "SN_CuboInferido", "type": "PAREDE", "mass": 0.5}
    ),
)
expect_error(
    "chave location é rejeitada em add_primitive",
    "INVALID_PARAM",
    lambda: tools.tool_add_primitive(
        {
            "type": "cube",
            "name": "SN_CuboChaveErrada",
            "dimensions_m": [0.5, 0.5, 0.5],
            "location": [0, 0, 0],
        }
    ),
)
check(
    "add_primitive com chave errada não cria objeto",
    "SN_CuboChaveErrada" not in bpy.data.objects,
    list(bpy.data.objects.keys())[-3:],
)
expect_error(
    "chave translation é rejeitada em set_transform",
    "INVALID_PARAM",
    lambda: tools.tool_set_transform(
        {"object": "SN_CuboInferido", "translation": [0, 0, 0.5]}
    ),
)
expect_error(
    "chave mass_kg é rejeitada em add_rigid_body",
    "INVALID_PARAM",
    lambda: tools.tool_add_rigid_body(
        {"object": "SN_CuboInferido", "type": "ACTIVE", "mass_kg": 5}
    ),
)
check(
    "corpo existente permanece após chave errada",
    bpy.data.objects["SN_CuboInferido"].rigid_body is not None,
    bpy.data.objects["SN_CuboInferido"].rigid_body,
)

print("RESULT", "PASS" if not failures else "FAIL", failures)
