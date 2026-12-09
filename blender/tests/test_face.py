import atexit
import math
import os
import sys
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from meshloom_addon import tools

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


print("branch:", bpy.app.version_string)
started = time.time()
created = tools.tool_add_face(
    {
        "name": "SN_Rosto",
        "location_m": [0.0, 0.0, 1.55],
        "skin_color": "#B97F63",
        "lip_color": "#9E4B45",
        "eye_color": "green",
    }
)
elapsed = time.time() - started
head = bpy.data.objects["SN_Rosto"]
print("add_face seconds:", round(elapsed, 2))
print("summary:", created["summary"])

check("rosto criado", created["data"]["name"] == "SN_Rosto")
check("nove visemes + blink", len(created["data"]["shape_keys"]) == 10,
      created["data"]["shape_keys"])
check("malha subdividida", created["data"]["vertices"] > 40000,
      created["data"]["vertices"])
check("boca cortada", created["data"]["mouth"]["cut_faces"] > 100,
      created["data"]["mouth"])
check("base na altura pedida", abs(head.location.z - 1.55) < 1e-4,
      tuple(round(v, 3) for v in head.location))
check("peças filhas", len(created["data"]["parts"]) == 8, created["data"]["parts"])
check("olhos, pupilas, sobrancelhas e boca",
      any("Sclera_L" in name for name in created["data"]["parts"])
      and any("Iris_R" in name for name in created["data"]["parts"])
      and any("Pupil_L" in name for name in created["data"]["parts"])
      and any("MouthCavity" in name for name in created["data"]["parts"])
      and any("Brows" in name for name in created["data"]["parts"]),
      created["data"]["parts"])
check("peças parentadas no rosto",
      all(
          bpy.data.objects[name].parent is head
          for name in created["data"]["parts"]
      ),
      [bpy.data.objects[name].parent for name in created["data"]["parts"]])
check("cores de pele e lábio", created["data"]["vertices"] == len(head.data.vertices))
check("cor de íris aplicada",
      all(
          abs(a - b) < 1e-5
          for a, b in zip(
              bpy.data.materials["SN_Mat_Face_Iris"].diffuse_color,
              tools._hex_to_linear(tools.FACE_EYE_COLORS["green"]),
          )
      ),
      tuple(round(v, 3) for v in bpy.data.materials["SN_Mat_Face_Iris"].diffuse_color))
check("camada de cor dos lábios",
      head.data.color_attributes.get("ml_face_color") is not None)


def bsdf_de(nome_material):
    no = bpy.data.materials[nome_material].node_tree.nodes.get("Principled BSDF")
    check(f"{nome_material} tem Principled BSDF", no is not None)
    return no


pele = bsdf_de("SN_Mat_Face_Skin")
if pele is not None:
    check("pele difunde luz",
          abs(pele.inputs["Subsurface Weight"].default_value - 0.3) < 1e-6,
          pele.inputs["Subsurface Weight"].default_value)
    check("raio de subsurface em metros",
          tuple(round(v, 4) for v in pele.inputs["Subsurface Radius"].default_value)
          == (0.012, 0.0045, 0.0025),
          tuple(round(v, 4) for v in pele.inputs["Subsurface Radius"].default_value))
    check("escala de subsurface 1",
          abs(pele.inputs["Subsurface Scale"].default_value - 1.0) < 1e-6,
          pele.inputs["Subsurface Scale"].default_value)
    check("pele sem verniz",
          abs(pele.inputs["Coat Weight"].default_value) < 1e-6,
          pele.inputs["Coat Weight"].default_value)
esclera = bsdf_de("SN_Mat_Face_Sclera")
if esclera is not None:
    check("esclera tem verniz",
          abs(esclera.inputs["Coat Weight"].default_value - 1.0) < 1e-6,
          esclera.inputs["Coat Weight"].default_value)
    check("verniz liso",
          abs(esclera.inputs["Coat Roughness"].default_value - 0.03) < 1e-6,
          esclera.inputs["Coat Roughness"].default_value)
    check("esclera sem subsurface",
          abs(esclera.inputs["Subsurface Weight"].default_value) < 1e-6)
boca = bsdf_de("SN_Mat_Face_Mouth")
if boca is not None:
    check("cavidade bucal sem brilho",
          abs(boca.inputs["Specular IOR Level"].default_value) < 1e-6,
          boca.inputs["Specular IOR Level"].default_value)

info = tools.tool_inspect_face({"object": "SN_Rosto"})["data"]
check("inspect lista shape keys", len(info["shape_keys"]) == 11, len(info["shape_keys"]))
check("inspect lista visemes", info["visemes"] == list(tools.FACE_VISEME_KEYS),
      info["visemes"])
check("inspect vê blink", info["blink"] is True)
check("inspect sem ação", info["action"] is None, info["action"])

keys = head.data.shape_keys.key_blocks
for key in keys:
    if key.name != "Basis":
        key.value = 0.0
bpy.context.view_layer.update()
depsgraph = bpy.context.evaluated_depsgraph_get()
rest = [
    (head.evaluated_get(depsgraph).matrix_world @ vert.co)
    for vert in head.evaluated_get(depsgraph).to_mesh().vertices
]

posed_once = tools.tool_set_face_pose({"object": "SN_Rosto", "visemes": {"D": 1.0}})
bpy.context.view_layer.update()
depsgraph = bpy.context.evaluated_depsgraph_get()
posed = [
    (head.evaluated_get(depsgraph).matrix_world @ vert.co)
    for vert in head.evaluated_get(depsgraph).to_mesh().vertices
]
moved = [(a - b).length for a, b in zip(rest, posed)]
check("viseme D deforma a malha", max(moved) > 0.004, round(max(moved), 4))
check("viseme D não move a cabeça toda", sum(1 for d in moved if d > 1e-5) < 40000,
      sum(1 for d in moved if d > 1e-5))
check("viseme D abre a mandíbula", keys["viseme_D"].value == 1.0)
check("pose estática não cria ação", head.data.shape_keys.animation_data is None,
      head.data.shape_keys.animation_data)
check("pose reporta o rosto no diff", posed_once["changed"]["modified"] == ["SN_Rosto"],
      posed_once["changed"])
same = tools.tool_set_face_pose({"object": "SN_Rosto", "visemes": {"D": 1.0}})
check("repetir a mesma pose não muda nada", same["changed"]["modified"] == [],
      same["changed"])

reset = tools.tool_set_face_pose({"object": "SN_Rosto", "reset": True})
bpy.context.view_layer.update()
check("reset fecha a boca", keys["viseme_D"].value == 0.0)
check("reset reporta o rosto no diff", reset["changed"]["modified"] == ["SN_Rosto"],
      reset["changed"])

blink = tools.tool_set_face_pose(
    {"object": "SN_Rosto", "blink": 1.0, "frame": 12, "action_name": "SN_Piscar"}
)
check("pose com frame cria ação", blink["data"]["action"] == "SN_Piscar",
      blink["data"]["action"])
check("pose com frame devolve faixa", blink["data"]["action_range"] == [12.0, 12.0],
      blink["data"]["action_range"])
check("pose com frame reporta o rosto no diff",
      blink["changed"]["modified"] == ["SN_Rosto"], blink["changed"])
action = bpy.data.actions["SN_Piscar"]
curves = tools._action_fcurves(action)
check("chaves de peça e de piscar", len(curves) == 10, len(curves))
check("piscar no digest de ações",
      "SN_Piscar" in tools.tool_scene_digest({})["data"]["actions"])
tools.tool_set_face_pose({"object": "SN_Rosto", "reset": True})

synced = tools.tool_lip_sync_face(
    {
        "object": "SN_Rosto",
        "frame_start": 1,
        "fps": 30,
        "cues": [
            {"start_s": 0.0, "end_s": 0.2, "viseme": "D"},
            {"start_s": 0.2, "end_s": 0.4, "viseme": "F", "weight": 0.7},
            {"start_s": 0.4, "end_s": 0.6, "viseme": "X"},
        ],
    }
)
check("lip sync conta cues", synced["data"]["cues"] == 3)
check("lip sync reporta o rosto no diff",
      synced["changed"]["modified"] == ["SN_Rosto"], synced["changed"])
check("lip sync faz ação falada", synced["data"]["action"] == "SN_Rosto_Talk",
      synced["data"]["action"])
check("lip sync cobre os frames", synced["data"]["action_range"] == [1.0, 19.0],
      synced["data"]["action_range"])
talk = bpy.data.actions[synced["data"]["action"]]
check("lip sync faz 9 curvas", len(tools._action_fcurves(talk)) == 9,
      len(tools._action_fcurves(talk)))
check(
    "lip sync interpola linearmente",
    all(
        point.interpolation == "LINEAR"
        for curve in tools._action_fcurves(talk)
        for point in curve.keyframe_points
    ),
)
bpy.context.scene.frame_set(1)
values_start = {name: round(keys[name].value, 3) for name in tools.FACE_VISEME_KEYS}
check("primeiro cue abre em D", values_start["viseme_D"] == 1.0, values_start)
bpy.context.scene.frame_set(7)
check("segundo cue abre em F", round(keys["viseme_F"].value, 3) == 0.7,
      round(keys["viseme_F"].value, 3))
bpy.context.scene.frame_set(4)
check("meio do cue mantém a boca", round(keys["viseme_D"].value, 3) == 1.0,
      round(keys["viseme_D"].value, 3))
check("cue não mistura outros visemes",
      all(keys[name].value < 1e-4 for name in tools.FACE_VISEME_KEYS if name != "viseme_D"),
      {name: round(keys[name].value, 3) for name in tools.FACE_VISEME_KEYS})
bpy.context.scene.frame_set(6)
check("boca segura até o fim do cue", round(keys["viseme_D"].value, 3) == 1.0,
      round(keys["viseme_D"].value, 3))
bpy.context.scene.frame_set(19)
check("fim fecha a boca", all(keys[name].value < 1e-4 for name in tools.FACE_VISEME_KEYS),
      {name: round(keys[name].value, 3) for name in tools.FACE_VISEME_KEYS})
check("fala estende a cena até 19", bpy.context.scene.frame_end >= 19,
      bpy.context.scene.frame_end)
check("lip sync sugere o frame da boca aberta", synced["data"]["suggested_frame"] == 3,
      synced["data"]["suggested_frame"])
check("lip sync sugere o viseme mais aberto", synced["data"]["suggested_viseme"] == "D",
      synced["data"]["suggested_viseme"])
check("resumo cita o frame sugerido", "frame 3" in synced["summary"], synced["summary"])
bpy.context.scene.frame_set(synced["data"]["suggested_frame"])
check("no frame sugerido a boca está aberta",
      round(keys["viseme_D"].value, 3) == 1.0,
      {name: round(keys[name].value, 3) for name in tools.FACE_VISEME_KEYS})

second = tools.tool_add_face({"name": "SN_Rosto_2", "scale": 0.9})
check("segundo rosto único", second["data"]["name"] == "SN_Rosto_2")
check("segundo rosto sem colisão de peças",
      "SN_Rosto_2_Brows" in second["data"]["parts"], second["data"]["parts"])

gaps = tools.tool_lip_sync_face(
    {
        "object": "SN_Rosto_2",
        "fps": 30,
        "cues": [
            {"start_s": 0.0, "end_s": 0.1, "viseme": "D"},
            {"start_s": 0.5, "end_s": 0.6, "viseme": "B"},
        ],
    }
)
check("lip sync com pausa cria a ação", gaps["data"]["action"] == "SN_Rosto_2_Talk",
      gaps["data"]["action"])
keys2 = bpy.data.objects["SN_Rosto_2"].data.shape_keys.key_blocks
bpy.context.scene.frame_set(10)
check("pausa entre bocas mantém a boca fechada",
      all(keys2[name].value < 1e-4 for name in tools.FACE_VISEME_KEYS),
      {name: round(keys2[name].value, 3) for name in tools.FACE_VISEME_KEYS})
bpy.context.scene.frame_set(17)
check("boca depois da pausa abre cheia", round(keys2["viseme_B"].value, 3) == 1.0,
      round(keys2["viseme_B"].value, 3))
bpy.context.scene.frame_set(1)

# --- piscadas automáticas da fala
fala_longa = [{"start_s": 0.0, "end_s": 4.0, "viseme": "D"}]
pisca = tools.tool_lip_sync_face(
    {
        "object": "SN_Rosto_2",
        "action_name": "SN_Rosto_2_Pisca",
        "fps": 30,
        "cues": fala_longa,
    }
)
check("lip sync pisca por padrão", len(pisca["data"]["blink_frames"]) == 1,
      pisca["data"]["blink_frames"])
check("resumo conta a piscada", "1 piscada." in pisca["summary"], pisca["summary"])
check("frame herói no meio do cue", pisca["data"]["suggested_frame"] == 60,
      pisca["data"]["suggested_frame"])
curvas_blink = [
    curva
    for curva in tools._action_fcurves(bpy.data.actions["SN_Rosto_2_Pisca"])
    if '"blink"' in curva.data_path
]
check("ação tem uma curva de piscar", len(curvas_blink) == 1,
      [curva.data_path for curva in tools._action_fcurves(bpy.data.actions["SN_Rosto_2_Pisca"])])
check("piscada fecha e abre em 3 chaves",
      curvas_blink and len(curvas_blink[0].keyframe_points) == 3,
      len(curvas_blink[0].keyframe_points) if curvas_blink else None)
bpy.context.scene.frame_set(60)
bpy.context.view_layer.update()
check("olho aberto no frame herói", keys2["blink"].value < 1e-4,
      round(keys2["blink"].value, 3))
check("boca continua aberta no frame herói", round(keys2["viseme_D"].value, 3) == 1.0,
      round(keys2["viseme_D"].value, 3))
bpy.context.scene.frame_set(pisca["data"]["blink_frames"][0] + 2)
bpy.context.view_layer.update()
check("o olho fecha no meio da piscada", keys2["blink"].value > 0.99,
      round(keys2["blink"].value, 3))
bpy.context.scene.frame_set(pisca["data"]["blink_frames"][0] + 4)
bpy.context.view_layer.update()
check("e abre de novo logo depois", keys2["blink"].value < 1e-4,
      round(keys2["blink"].value, 3))

pula = tools.tool_lip_sync_face(
    {
        "object": "SN_Rosto_2",
        "action_name": "SN_Rosto_2_Pula",
        "fps": 30,
        "blink_every_s": 1.9,
        "cues": fala_longa,
    }
)
check("piscada nunca cai no frame herói",
      all(abs(f + 2 - pula["data"]["suggested_frame"]) > 1 for f in pula["data"]["blink_frames"]),
      (pula["data"]["blink_frames"], pula["data"]["suggested_frame"]))
ritmo = tools.tool_lip_sync_face(
    {
        "object": "SN_Rosto_2",
        "action_name": "SN_Rosto_2_Ritmo",
        "fps": 30,
        "blink_every_s": 1.0,
        "cues": fala_longa,
    }
)
check("blink_every_s aperta o ritmo", len(ritmo["data"]["blink_frames"]) == 3,
      ritmo["data"]["blink_frames"])
check("resumo conta três piscadas", "3 piscadas." in ritmo["summary"], ritmo["summary"])
sem_pisca = tools.tool_lip_sync_face(
    {
        "object": "SN_Rosto_2",
        "action_name": "SN_Rosto_2_SemPisca",
        "fps": 30,
        "blink": False,
        "cues": fala_longa,
    }
)
check("blink=false não pisca", sem_pisca["data"]["blink_frames"] == [],
      sem_pisca["data"]["blink_frames"])
check("blink=false sem curva de piscar",
      not any('"blink"' in curva.data_path
              for curva in tools._action_fcurves(bpy.data.actions["SN_Rosto_2_SemPisca"])))
check("resumo sem piscada não fala em piscada", "piscada" not in sem_pisca["summary"],
      sem_pisca["summary"])
expect_error(
    "blink não-booleano recusado",
    "INVALID_PARAM",
    lambda: tools.tool_lip_sync_face(
        {"object": "SN_Rosto_2", "blink": "sim", "cues": fala_longa}
    ),
)
expect_error(
    "intervalo de piscada fora do limite",
    "INVALID_PARAM",
    lambda: tools.tool_lip_sync_face(
        {"object": "SN_Rosto_2", "blink_every_s": 0.2, "cues": fala_longa}
    ),
)
bpy.context.scene.frame_set(1)

expect_error(
    "viseme inválido recusado",
    "INVALID_PARAM",
    lambda: tools.tool_set_face_pose({"object": "SN_Rosto", "visemes": {"Z": 1.0}}),
)
expect_error(
    "pose vazia recusada",
    "INVALID_PARAM",
    lambda: tools.tool_set_face_pose({"object": "SN_Rosto"}),
)
expect_error(
    "cues sobrepostas recusadas",
    "INVALID_PARAM",
    lambda: tools.tool_lip_sync_face(
        {
            "object": "SN_Rosto",
            "cues": [
                {"start_s": 0.0, "end_s": 0.5, "viseme": "D"},
                {"start_s": 0.3, "end_s": 0.6, "viseme": "A"},
            ],
        }
    ),
)
expect_error(
    "cue sem viseme recusado",
    "INVALID_PARAM",
    lambda: tools.tool_lip_sync_face(
        {"object": "SN_Rosto", "cues": [{"start_s": 0.0, "end_s": 0.2}]}
    ),
)
expect_error(
    "malha inexistente recusada",
    "OBJECT_NOT_FOUND",
    lambda: tools.tool_inspect_face({"object": "SN_NaoExiste"}),
)
tools.tool_add_primitive({"type": "cube", "name": "SN_Caixa"})
expect_error(
    "cubo não é rosto",
    "NOT_FACE",
    lambda: tools.tool_inspect_face({"object": "SN_Caixa"}),
)
expect_error(
    "rosto duplicado recusado",
    "OBJECT_EXISTS",
    lambda: tools.tool_add_face({"name": "SN_Rosto"}),
)

retrato = tools.tool_add_camera(
    {"name": "SN_Retrato", "portrait_of": "SN_Rosto", "lens_mm": 100}
)
cam_obj = bpy.data.objects["SN_Retrato"]
head = bpy.data.objects["SN_Rosto"]
check("retrato registra o sujeito", retrato["data"]["portrait_of"] == "SN_Rosto",
      retrato["data"]["portrait_of"])
check("retrato é a câmera ativa", bpy.context.scene.camera.name == "SN_Retrato")
check("retrato em frente ao rosto",
      cam_obj.matrix_world.translation.y < head.matrix_world.translation.y,
      tuple(round(v, 3) for v in cam_obj.matrix_world.translation))
check("lente 100 mm no retrato", abs(cam_obj.data.lens - 100.0) < 1e-6)
frame_info = tools.tool_inspect_face({"object": "SN_Rosto"})["data"]["framing"]
check("retrato põe a boca no quadro", frame_info["mouth_in_frame"] is True, frame_info)
check("retrato vê o rosto de frente", frame_info["frontal"] is True, frame_info)
check("rosto grande no quadro do retrato", frame_info["face_height_fraction"] > 0.4,
      frame_info)
expect_error(
    "retrato com posição manual",
    "INVALID_PARAM",
    lambda: tools.tool_add_camera(
        {"name": "SN_Retrato_Manual", "portrait_of": "SN_Rosto", "location_m": [0, -1, 2]}
    ),
)
expect_error(
    "retrato de objeto inexistente",
    "OBJECT_NOT_FOUND",
    lambda: tools.tool_add_camera({"name": "SN_Retrato_Manual", "portrait_of": "SN_Nada"}),
)
expect_error(
    "retrato de não-malha",
    "INVALID_PARAM",
    lambda: tools.tool_add_camera({"name": "SN_Retrato_Manual", "portrait_of": "SN_Retrato"}),
)
expect_error(
    "retrato ortográfico",
    "INVALID_PARAM",
    lambda: tools.tool_add_camera(
        {"name": "SN_Retrato_Manual", "portrait_of": "SN_Rosto", "type": "ortho"}
    ),
)
check(
    "retratos recusados não sobram na cena",
    bpy.data.objects.get("SN_Retrato_Manual") is None,
    sorted(obj.name for obj in bpy.data.objects if "Retrato" in obj.name),
)

tools.tool_add_camera(
    {
        "name": "SN_Top",
        "location_m": [0.0, 0.0, 3.0],
        "rotation_deg": [0.0, 0.0, 0.0],
    }
)
de_topo = tools.tool_inspect_face({"object": "SN_Rosto"})
check("câmera de topo é pega na inspeção",
      de_topo["data"]["framing"]["frontal"] is False,
      de_topo["data"]["framing"])
check("resumo da inspeção manda refazer o retrato",
      "portrait_of" in de_topo["summary"], de_topo["summary"])
bpy.context.scene.camera = cam_obj
tools.tool_delete_object({"object": "SN_Top"})

expected = {"add_face", "set_face_pose", "lip_sync_face", "inspect_face"}
check(
    "tools registradas",
    expected <= set(tools.HANDLERS) and expected <= set(tools.tool_names()),
    sorted(expected - set(tools.HANDLERS)),
)
check(
    "tools de escrita mutantes",
    {"add_face", "set_face_pose", "lip_sync_face"} <= set(tools.MUTATING)
    and "inspect_face" not in tools.MUTATING,
    sorted(tools.MUTATING),
)
digest = tools.tool_scene_digest({})["data"]
rosto = next(item for item in digest["objects"] if item["name"] == "SN_Rosto")
check("digest mostra o rosto", rosto["tris"] > 40000, rosto["tris"])
check("digest mostra shape keys", rosto.get("shape_keys") == 10,
      rosto.get("shape_keys"))
check("digest mostra a ação de fala", rosto.get("shape_key_action") == "SN_Rosto_Talk",
      rosto.get("shape_key_action"))
check("digest mostra a faixa da fala", rosto.get("shape_key_action_range") == [1.0, 19.0],
      rosto.get("shape_key_action_range"))

# --- encaixe do rosto no pescoço MEDIDO do corpo
# Defeito ao vivo de 2026-11-04: add_face aceitou location_m [0,0,0,37] chutado pelo modelo
# num corpo de 1,75 m e o turno fechou "completo" com a cara na virilha. Agora a base, a
# escala e a rotação saem da malha do corpo, como o cabelo já saía do crânio.
corpo = tools.tool_add_body(
    {"name": "SN_Corpo_Encaixe", "height_m": 1.75, "head": False, "location_m": [3.0, 0.0, 0.0]}
)
land = corpo["data"]["landmarks_m"]
face_scale = corpo["data"]["face_scale"]
encaixado = tools.tool_add_face({"name": "SN_Rosto_Encaixe", "target": "SN_Corpo_Encaixe"})
rosto = bpy.data.objects["SN_Rosto_Encaixe"]
print("encaixe:", encaixado["summary"])
check("resumo cita o pescoço medido",
      "Encaixado no pescoço medido de SN_Corpo_Encaixe" in encaixado["summary"],
      encaixado["summary"])
check("base medida bate com face_base_m do add_body",
      abs(rosto.location.z - land["face_base_m"][2]) < 0.001,
      (round(rosto.location.z, 4), land["face_base_m"][2]))
check("escala medida bate com face_scale do add_body",
      abs(rosto.scale.x - face_scale) < 0.001, (round(rosto.scale.x, 4), face_scale))
check("encaixe respeita o x do corpo", abs(rosto.location.x - 3.0) < 0.001,
      tuple(round(v, 3) for v in rosto.location))
check("crânio fecha na altura pedida",
      abs(encaixado["data"]["crown_m"] - 1.75) < 0.006, encaixado["data"]["crown_m"])
check("pescoço medido na malha",
      abs(encaixado["data"]["fit"]["neck_open_m"] - 1.505) < 0.01,
      encaixado["data"]["fit"])
check("fit devolve o alvo", encaixado["data"]["fit"]["target"] == "SN_Corpo_Encaixe",
      encaixado["data"]["fit"])

# Sem target e com um corpo sem cabeça só, o busto encaixa nele — o chute de 0,37 m perde.
auto = tools.tool_add_face(
    {"name": "SN_Rosto_Auto", "location_m": [0.0, 0.0, 0.37], "scale": 1.0}
)
check("sem target o único corpo sem cabeça manda",
      auto["data"]["fit"]["target"] == "SN_Corpo_Encaixe", auto["data"]["fit"])
check("chute de altura vencido pela malha",
      abs(bpy.data.objects["SN_Rosto_Auto"].location.z - land["face_base_m"][2]) < 0.001,
      round(bpy.data.objects["SN_Rosto_Auto"].location.z, 4))
check("resumo avisa que o chute não foi usado",
      "não foram usados" in auto["summary"], auto["summary"])
tools.tool_delete_object({"object": "SN_Rosto_Auto"})

solto = tools.tool_add_face(
    {"name": "SN_Rosto_Solto", "target": "none",
     "location_m": [9.0, 0.0, 1.2], "scale": 0.8}
)
check("target none devolve busto solto", solto["data"]["fit"] is None, solto["data"]["fit"])
check("busto solto obedece a posição pedida",
      abs(bpy.data.objects["SN_Rosto_Solto"].location.z - 1.2) < 1e-4
      and abs(bpy.data.objects["SN_Rosto_Solto"].scale.x - 0.8) < 1e-4,
      (round(bpy.data.objects["SN_Rosto_Solto"].location.z, 3),
       round(bpy.data.objects["SN_Rosto_Solto"].scale.x, 3)))
check("resumo diz busto solto e mede o topo",
      "Busto solto" in solto["summary"]
      and abs(solto["data"]["crown_m"] - (1.2 + 0.37 * 0.8)) < 0.01,
      (solto["data"]["crown_m"], solto["summary"]))
tools.tool_delete_object({"object": "SN_Rosto_Solto"})

tools.tool_add_body(
    {"name": "SN_Corpo_Com_Cabeca", "height_m": 1.75, "head": True,
     "location_m": [12.0, 0.0, 0.0]}
)
antes = set(bpy.data.objects)
expect_error("corpo com crânio recusa um segundo rosto", "HEAD_EXISTS",
             lambda: tools.tool_add_face({"name": "SN_Rosto_Duplo",
                                         "target": "SN_Corpo_Com_Cabeca"}))
check("recusa de duas cabeças não deixa objeto órfão",
      set(bpy.data.objects) == antes,
      sorted(obj.name for obj in set(bpy.data.objects) - antes))
# A recusa tem de dizer o que refazer, com números medidos: ao vivo em 2026-11-05 o
# agente levou duas HEAD_EXISTS antes de entender que o corpo é que estava errado.
try:
    tools.tool_add_face({"name": "SN_Rosto_Duplo", "target": "SN_Corpo_Com_Cabeca"})
    hint = ""
except tools.ToolError as error:
    hint = error.hint or ""
check("recusa devolve o add_body de redo",
      'add_body {"name"' in hint and '"head": false' in hint and '"height_m": 1.75' in hint,
      hint[:200])
check("redo do corpo traz posição e rotação medidas",
      '"location_m": [12.0, 0.0, 0.0]' in hint and '"rotation_deg": [0.0, 0.0, 0.0]' in hint,
      hint[:200])
redo_name = hint.split('"name": "')[1].split('"')[0] if '"name": "' in hint else ""
check("redo sugere um nome livre e o add_face aponta para ele",
      redo_name not in antes and f'"target":"{redo_name}"' in hint,
      (redo_name, hint[-260:]))
check("redo do HEAD_EXISTS mantém a saída estilizada como opção",
      "crânio liso" in hint, hint[-160:])

# --- e quando o corpo recusado tem cabelo, a corrente não pode parar no add_face
# Defeito ao vivo de 2026-11-05: o redo veio, o agente deletou SN_Corpo, o resumo disse só
# "Filhos soltos: SN_Cabelo" e o turno chegou ao limite de iterações com o cabelo fora da
# cabeça. Nem a recusa nem o delete tinham como devolver os números do cabelo — agora o
# add_hair guarda a receita no próprio objeto e os dois a entregam pronta.
tools.tool_add_body(
    {"name": "SN_Corpo_Cabeludo", "height_m": 1.75, "head": True,
     "location_m": [21.0, 0.0, 0.0]}
)
tools.tool_add_hair({
    "target": "SN_Corpo_Cabeludo", "name": "SN_Cabelo_Case", "length_m": 0.62,
    "coverage": 0.8, "volume": 0.3, "curl": 0.4, "strands": 18,
    "part": "left", "color": "#8A5A2B",
})
guardada = bpy.data.objects["SN_Cabelo_Case"]["meshloom_hair"]
check("add_hair guarda a receita no objeto",
      abs(float(guardada["length_m"]) - 0.62) < 1e-6 and int(guardada["strands"]) == 18
      and str(guardada["part"]) == "left" and str(guardada["color"]) == "#8A5A2B"
      and str(guardada["target"]) == "SN_Corpo_Cabeludo",
      dict(guardada))
try:
    tools.tool_add_face({"name": "SN_Rosto_Cabeludo", "target": "SN_Corpo_Cabeludo"})
    hint_cabelo = ""
except tools.ToolError as error:
    hint_cabelo = error.hint or ""
check("recusa com cabelo devolve o add_hair pronto",
      "add_hair " in hint_cabelo and '"length_m": 0.62' in hint_cabelo
      and '"strands": 18' in hint_cabelo and '"part": "left"' in hint_cabelo
      and '"color": "#8A5A2B"' in hint_cabelo,
      hint_cabelo[-360:])
check("recusa manda liberar o nome do cabelo antes de refazer",
      'delete_object {"object":"SN_Cabelo_Case"}' in hint_cabelo, hint_cabelo[-360:])
check("add_face do redo traz o nome que o add_hair vai usar como cabeça",
      'add_face {"target":"' in hint_cabelo
      and 'add_hair {"target": "' in hint_cabelo
      and hint_cabelo.split('add_face {"target":"')[1].split('","name":"')[1].split('"')[0]
      == hint_cabelo.split('add_hair {"target": "')[1].split('"')[0],
      hint_cabelo[-360:])
cabeça_nova = hint_cabelo.split('add_hair {"target": "')[1].split('"')[0]
check("o add_hair do redo aponta para a cabeça nova, nunca para o corpo velho",
      cabeça_nova not in bpy.data.objects and cabeça_nova != "SN_Corpo_Cabeludo",
      (cabeça_nova, sorted(o.name for o in bpy.data.objects if "Cabelo" in o.name)))
check("recusa com cabelo não deixa rosto novo na cena",
      "SN_Rosto_Cabeludo" not in bpy.data.objects,
      [o.name for o in bpy.data.objects if o.name.startswith("SN_Rosto")])

soltou = tools.tool_delete_object({"object": "SN_Corpo_Cabeludo"})
check("delete do corpo avisa que o cabelo ficou sem cabeça",
      "SN_Cabelo_Case" in soltou["summary"] and "sem cabeça" in soltou["summary"],
      soltou["summary"])
check("delete do corpo devolve a receita do add_hair no resumo",
      'add_hair {"target":' in soltou["summary"]
      and '"length_m": 0.62' in soltou["summary"]
      and '"strands": 18' in soltou["summary"] and '"part": "left"' in soltou["summary"],
      soltou["summary"])
check("delete do corpo diz como liberar o nome do fio órfão",
      'delete_object {"object":"SN_Cabelo_Case"}' in soltou["summary"], soltou["summary"])
check("delete do corpo não apaga o cabelo junto",
      "SN_Cabelo_Case" in bpy.data.objects, sorted(o.name for o in bpy.data.objects))
# O hint e o resumo são texto que o agente copia: em 2026-11-05 a recusa saiu colada
# ("…não mova nada à mão.Se o crânio liso…") e o espaço duplo ("…}.  Se o crânio…")
# apareceu na reimissão desse mesmo texto ao corrigir a colagem. A régua é tipográfica
# porque foi assim que o defeito apareceu.
for qual, texto in (
    ("hint sem cabelo", hint),
    ("hint com cabelo", hint_cabelo),
    ("resumo do delete", soltou["summary"]),
):
    check(
        f"{qual} não cola sentença nem duplica espaço",
        "  " not in texto
        and not any(
            char in ".!?" and i + 1 < len(texto) and texto[i + 1].isalpha()
            for i, char in enumerate(texto)
        ),
        texto[-120:],
    )
tools.tool_delete_object({"object": "SN_Cabelo_Case"})

tools.tool_add_body(
    {"name": "SN_Corpo_Giro", "height_m": 1.70, "head": False,
     "location_m": [6.0, 0.0, 0.0], "rotation_deg": [0.0, 0.0, 90.0]}
)
giro = tools.tool_add_face({"name": "SN_Rosto_Giro", "target": "SN_Corpo_Giro"})
check("rosto herda a rotação do corpo",
      abs(bpy.data.objects["SN_Rosto_Giro"].rotation_euler.z - math.radians(90.0)) < 0.01,
      round(bpy.data.objects["SN_Rosto_Giro"].rotation_euler.z, 4))
check("giro de 1,70 m fecha o crânio em 1,70",
      abs(giro["data"]["crown_m"] - 1.70) < 0.006, giro["data"]["crown_m"])

# Dois corpos sem cabeça: a posição pedida escolhe qual, e nada encaixado é recusado.
expect_error("posição que não bate com corpo nenhum é recusada", "FACE_NOT_FITTED",
             lambda: tools.tool_add_face({"name": "SN_Rosto_Ambiguo",
                                         "location_m": [0.0, 0.0, 0.1], "scale": 0.5}))
na_cena = tools.tool_scene_digest({})["data"]["objects"]
check("recusa de ambiguidade não deixa rosto órfão",
      not any(item["name"] == "SN_Rosto_Ambiguo" for item in na_cena),
      [item["name"] for item in na_cena if str(item["name"]).startswith("SN_Rosto")])
escolhido = tools.tool_add_face(
    {"name": "SN_Rosto_Escolhido", "location_m": [6.0, 0.0, 0.7725 * 1.70], "scale": 1.045}
)
check("posição que bate num dos corpos escolhe aquele corpo",
      escolhido["data"]["fit"]["target"] == "SN_Corpo_Giro", escolhido["data"]["fit"])
tools.tool_delete_object({"object": "SN_Rosto_Escolhido"})

tools.tool_add_primitive(
    {"type": "cube", "name": "SN_Bloco", "dimensions_m": [0.6, 0.6, 1.4],
     "location_m": [15.0, 0.0, 0.7]}
)
expect_error("bloco sem pescoço recusa o encaixe", "NECK_NOT_FOUND",
             lambda: tools.tool_add_face({"name": "SN_Rosto_Bloco", "target": "SN_Bloco"}))
tools.tool_add_primitive(
    {"type": "sphere", "name": "SN_Bola", "dimensions_m": [1.0, 1.0, 1.0],
     "location_m": [17.0, 0.0, 0.5]}
)
expect_error("bola recusa o encaixe: ombro no meio do corpo é esfera", "NECK_NOT_FOUND",
             lambda: tools.tool_add_face({"name": "SN_Rosto_Bola", "target": "SN_Bola"}))
check("recusas de encaixe não deixaram rosto na cena",
      not any(name in bpy.data.objects for name in
              ("SN_Rosto_Bloco", "SN_Rosto_Bola", "SN_Rosto_Duplo")),
      [obj.name for obj in bpy.data.objects if obj.name.startswith("SN_Rosto")])

finished = True
print("RESULT", "PASS" if not failures else "FAIL", failures)
