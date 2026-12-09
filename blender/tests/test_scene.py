import atexit
import json
import math
import os
import sys
import tempfile
import wave

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

STATE_DIR = tempfile.mkdtemp(prefix="meshloom-scene-")
os.environ["MESHLOOM_STATE_DIR"] = STATE_DIR

from meshloom_addon import scene, server, tools  # noqa: E402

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
print("state:", STATE_DIR)

caixa = tools.tool_add_primitive(
    {
        "type": "cube",
        "name": "SN_Caixa",
        "dimensions_m": [0.5, 0.5, 0.5],
        "location_m": [0.0, 0.0, 0.25],
    }
)
check("caixa base criada", caixa["data"]["name"] == "SN_Caixa")

camera = tools.tool_add_camera(
    {
        "name": "SN_Camera",
        "location_m": [0.0, -3.0, 1.5],
        "look_at": "SN_Caixa",
        "lens_mm": 85,
    }
)
check("câmera criada", camera["data"]["name"] == "SN_Camera")
check("câmera ativa", bpy.context.scene.camera is not None and bpy.context.scene.camera.name == "SN_Camera")
check("lente 85 mm", abs(bpy.context.scene.camera.data.lens - 85.0) < 1e-6)
check("tipo persp", bpy.context.scene.camera.data.type == "PERSP")
cam_obj = bpy.data.objects["SN_Camera"]
forward = cam_obj.matrix_world.to_quaternion() @ Vector((0.0, 0.0, -1.0))
target = Vector((0.0, 0.0, 0.25))
direction = (target - cam_obj.matrix_world.translation).normalized()
check("look_at mira a caixa", forward.dot(direction) > 0.999, round(forward.dot(direction), 4))
check("look_at resolvido", camera["data"]["look_at"] == [0.0, 0.0, 0.25], camera["data"]["look_at"])

ortho = tools.tool_add_camera(
    {
        "name": "SN_Camera_Ortho",
        "location_m": [0.0, -4.0, 2.0],
        "look_at": [0.0, 0.0, 0.25],
        "type": "ortho",
        "ortho_scale_m": 2.5,
        "activate": False,
    }
)
check("câmera ortográfica", bpy.context.scene.camera.name == "SN_Camera")
check("ortho_scale 2.5", abs(bpy.data.objects["SN_Camera_Ortho"].data.ortho_scale - 2.5) < 1e-6)
check("ortho registrada", ortho["data"]["type"] == "ortho")

expect_error(
    "câmera duplicada",
    "OBJECT_EXISTS",
    lambda: tools.tool_add_camera({"name": "SN_Camera", "location_m": [1, 1, 1]}),
)
expect_error(
    "câmera com campo desconhecido",
    "INVALID_PARAM",
    lambda: tools.tool_add_camera({"name": "SN_Camera_Tmp", "target": [0, 0, 0]}),
)
expect_error(
    "look_at junto com rotation_deg",
    "INVALID_PARAM",
    lambda: tools.tool_add_camera(
        {
            "name": "SN_Camera_Tmp",
            "look_at": [0, 0, 0],
            "rotation_deg": [0, 0, 0],
        }
    ),
)
expect_error(
    "câmera em cima do alvo",
    "INVALID_PARAM",
    lambda: tools.tool_add_camera(
        {"name": "SN_Camera_Tmp", "location_m": [0.0, 0.0, 0.25], "look_at": "SN_Caixa"}
    ),
)
check(
    "câmera recusada não sobra na cena",
    bpy.data.objects.get("SN_Camera_Tmp") is None,
    sorted(obj.name for obj in bpy.data.objects if "Tmp" in obj.name),
)
expect_error(
    "luz com look_at e rotation_deg",
    "INVALID_PARAM",
    lambda: tools.tool_add_light(
        {
            "name": "SN_Luz_Tmp",
            "type": "area",
            "location_m": [1, -1, 2],
            "look_at": "SN_Caixa",
            "rotation_deg": [45, 0, 0],
        }
    ),
)
expect_error(
    "luz mirando objeto inexistente",
    "OBJECT_NOT_FOUND",
    lambda: tools.tool_add_light(
        {"name": "SN_Luz_Tmp", "type": "area", "location_m": [1, -1, 2], "look_at": "SN_Nada"}
    ),
)
check(
    "luz recusada não sobra na cena",
    bpy.data.objects.get("SN_Luz_Tmp") is None,
    sorted(obj.name for obj in bpy.data.objects if "Tmp" in obj.name),
)

luz = tools.tool_add_light(
    {
        "name": "SN_Luz_Key",
        "type": "area",
        "location_m": [2.0, -2.0, 3.0],
        "look_at": "SN_Caixa",
        "energy": 300.0,
        "color": "#FFE0B2",
        "size_m": 1.5,
    }
)
lamp = bpy.data.lights["SN_Luz_Key"]
check("luz area criada", lamp.type == "AREA")
check("energia 300 W", abs(lamp.energy - 300.0) < 1e-6)
check("tamanho 1.5 m", abs(lamp.size - 1.5) < 1e-6)
check("cor aplicada", abs(lamp.color[0] - 1.0) < 0.01 and lamp.color[2] < lamp.color[0], lamp.color)
lamp_forward = bpy.data.objects["SN_Luz_Key"].matrix_world.to_quaternion() @ Vector(
    (0.0, 0.0, -1.0)
)
lamp_dir = (
    Vector((0.0, 0.0, 0.25)) - bpy.data.objects["SN_Luz_Key"].matrix_world.translation
).normalized()
check("luz mira a caixa", lamp_forward.dot(lamp_dir) > 0.999)

sun = tools.tool_add_light(
    {"name": "SN_Sol", "type": "sun", "location_m": [3, 3, 5], "look_at": [0, 0, 0], "energy": 4.0}
)
check("sol criado", bpy.data.lights["SN_Sol"].type == "SUN")
check("ângulo do sol padrão", abs(bpy.data.lights["SN_Sol"].angle - math.radians(0.526)) < 1e-4)
check("energia do sol", sun["data"]["energy"] == 4.0)

spot = tools.tool_add_light(
    {
        "name": "SN_Spot",
        "type": "spot",
        "location_m": [1, -1, 2],
        "look_at": [0, 0, 0.25],
        "angle_deg": 40,
        "spot_blend": 0.5,
        "size_m": 0.3,
    }
)
check("spot criado", bpy.data.lights["SN_Spot"].type == "SPOT")
check("spot angle 40°", abs(math.degrees(bpy.data.lights["SN_Spot"].spot_size) - 40.0) < 1e-4)
check("spot blend", abs(bpy.data.lights["SN_Spot"].spot_blend - 0.5) < 1e-6)
check("spot raio suave", abs(bpy.data.lights["SN_Spot"].shadow_soft_size - 0.3) < 1e-6)
check("spot registrado", spot["data"]["type"] == "spot")

# --- rig de três pontos: omitir location_m tem de dar três luzes em três lugares,
# porque três luzes no mesmo ponto são uma só e o rosto sai chato.
rig_center, rig_size = tools._collection_center()
rig_index = tools._light_count()
rig_created = []
for slot in range(3):
    rig_created.append(
        tools.tool_add_light(
            {"name": f"SN_Rig_{slot}", "type": "area", "look_at": "SN_Caixa"}
        )
    )
rig_roles = [item["data"]["auto_rig"] for item in rig_created]
check(
    "slots seguem o ciclo de LIGHT_RIG",
    rig_roles == [tools.LIGHT_RIG[(rig_index + i) % 3][0] for i in range(3)],
    f"index {rig_index} -> {rig_roles}",
)
check(
    "as três luzes ocupam papéis diferentes",
    sorted(rig_roles) == ["SN_Fill", "SN_Key", "SN_Rim"],
    rig_roles,
)
check(
    "os papéis do rig já são nomes SN_* válidos",
    all(role.startswith("SN_") for role in rig_roles),
    rig_roles,
)
check(
    "resumo anuncia o rig automático",
    all("Posição automática de 3-pontos" in item["summary"] for item in rig_created),
    rig_created[0]["summary"],
)
rig_pos = {
    item["data"]["auto_rig"]: item["data"]["location_m"] for item in rig_created
}
rig_pairs = [
    (a, b)
    for a, b in (
        ("SN_Key", "SN_Fill"),
        ("SN_Key", "SN_Rim"),
        ("SN_Fill", "SN_Rim"),
    )
]
check(
    "as três luzes ficam separadas",
    all(
        sum((rig_pos[a][k] - rig_pos[b][k]) ** 2 for k in range(3)) ** 0.5 > 0.5
        for a, b in rig_pairs
    ),
    [
        (f"{a}-{b}", round(sum((rig_pos[a][k] - rig_pos[b][k]) ** 2 for k in range(3)) ** 0.5, 3))
        for a, b in rig_pairs
    ],
)
check(
    "key na frente à direita, fill na frente à esquerda",
    rig_pos["SN_Key"][0] > rig_center.x
    and rig_pos["SN_Key"][1] < rig_center.y
    and rig_pos["SN_Fill"][0] < rig_center.x
    and rig_pos["SN_Fill"][1] < rig_center.y,
    [rig_pos["SN_Key"], rig_pos["SN_Fill"]],
)
check("rim atrás do assunto", rig_pos["SN_Rim"][1] > rig_center.y, rig_pos["SN_Rim"])
check(
    "key é a mais alta e a fill a mais baixa",
    rig_pos["SN_Key"][2] > rig_pos["SN_Rim"][2] > rig_pos["SN_Fill"][2],
    {role: round(item[2], 3) for role, item in rig_pos.items()},
)
rig_flat = {
    role: ((item[0] - rig_center.x) ** 2 + (item[1] - rig_center.y) ** 2) ** 0.5
    for role, item in rig_pos.items()
}
check(
    "fill abre mais o ângulo que a key",
    rig_flat["SN_Fill"] > rig_flat["SN_Key"],
    {role: round(value, 3) for role, value in rig_flat.items()},
)
check(
    "location_m explícita desliga o rig",
    tools.tool_add_light(
        {"name": "SN_Rig_Manual", "type": "area", "location_m": [1.0, -1.0, 2.0]}
    )["data"]["auto_rig"]
    is None,
)
for item in rig_created:
    light_obj = bpy.data.objects[item["data"]["name"]]
    light_data = light_obj.data
    bpy.data.objects.remove(light_obj, do_unlink=True)
    if light_data.users == 0:
        bpy.data.lights.remove(light_data)
manual_obj = bpy.data.objects["SN_Rig_Manual"]
manual_data = manual_obj.data
bpy.data.objects.remove(manual_obj, do_unlink=True)
if manual_data.users == 0:
    bpy.data.lights.remove(manual_data)
check(
    "rig de teste desmontado sem sobra",
    tools._light_count() == rig_index and "SN_Rig_0" not in bpy.data.objects,
    tools._light_count(),
)

expect_error(
    "luz com tipo inválido",
    "INVALID_PARAM",
    lambda: tools.tool_add_light({"name": "SN_Luz_X", "type": "laser"}),
)
expect_error(
    "luz com cor inválida",
    "INVALID_PARAM",
    lambda: tools.tool_add_light({"name": "SN_Luz_X", "color": "branco"}),
)

conf = tools.tool_configure_scene(
    {
        "world_color": "#202830",
        "world_strength": 0.75,
        "engine": "cycles",
        "resolution_px": [320, 180],
        "samples": 16,
        "fps": 24,
        "frame_start": 1,
        "frame_end": 48,
    }
)
check("engine cycles", bpy.context.scene.render.engine == "CYCLES", bpy.context.scene.render.engine)
check("resolução 320×180", [bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y] == [320, 180])
check("samples 16", bpy.context.scene.cycles.samples == 16)
check("fps 24", bpy.context.scene.render.fps == 24)
check("frames 1–48", [bpy.context.scene.frame_start, bpy.context.scene.frame_end] == [1, 48])
world = scene.world_state()
check("mundo criado", world["name"] is not None, world)
check("cor do mundo", str(world["color"]).upper() == "#202830", world["color"])
check("força do mundo", abs(world["strength"] - 0.75) < 1e-3, world["strength"])
check("config reporta engine", conf["data"]["engine"] == "CYCLES")

tools.tool_configure_scene({"engine": "workbench"})
check("workbench aplicado", bpy.context.scene.render.engine == "BLENDER_WORKBENCH")
workbench = tools.tool_configure_scene({"samples": 8})
check("workbench avisa samples", bool(workbench.get("warnings")), workbench.get("warnings"))
expect_error(
    "engine inválido",
    "INVALID_PARAM",
    lambda: tools.tool_configure_scene({"engine": "octane"}),
)

tools.tool_configure_scene({"engine": "cycles", "samples": 4, "resolution_px": [320, 180]})
render = tools.tool_render_camera({"camera": "SN_Camera", "width_px": 128, "height_px": 72, "samples": 1})
path = render["data"]["path"]
check("render gerou arquivo", os.path.isfile(path), path)
check("render dentro do state", os.path.abspath(path).startswith(os.path.abspath(STATE_DIR)), path)
with open(path, "rb") as handle:
    magic = handle.read(8)
check("render é PNG", magic == b"\x89PNG\r\n\x1a\n", magic)
check("render 128×72", [render["data"]["width"], render["data"]["height"]] == [128, 72])
check("render câmera correta", render["data"]["camera"] == "SN_Camera")
check("render restaura resolução", [bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y] == [320, 180])
check("render tem artifact", render["data"]["artifact_id"].startswith("render_"), render["data"]["artifact_id"])
check("render ms positivo", render["data"]["ms"] > 0)
check(
    "render reporta o frame renderizado",
    render["data"]["frame"] == bpy.context.scene.frame_current,
    (render["data"]["frame"], bpy.context.scene.frame_current),
)
check(
    "render cita o frame no resumo",
    f"no frame {render['data']['frame']}" in render["summary"],
    render["summary"],
)

# --- brilho do render: quadro escuro tem de apontar a luz que falta
luzes = [obj for obj in bpy.data.objects if obj.type == "LIGHT"]
energias = {obj.name: obj.data.energy for obj in luzes}
for obj in luzes:
    obj.hide_render = True
tools.tool_configure_scene({"world_strength": 0.0})
escuro = tools.tool_render_camera(
    {"camera": "SN_Camera", "width_px": 128, "height_px": 72, "samples": 1}
)
check("render conta luzes", escuro["data"]["lights"] == 0, escuro["data"]["lights"])
check(
    "render mede brilho e realce",
    isinstance(escuro["data"]["brightness"], float)
    and isinstance(escuro["data"]["highlight"], float)
    and escuro["data"]["highlight"] >= escuro["data"]["brightness"],
    (escuro["data"]["brightness"], escuro["data"]["highlight"]),
)
check(
    "realce medido no assunto do quadro",
    escuro["data"]["highlight_scope"] == "subject"
    and escuro["data"]["subject"] == "SN_Caixa",
    (escuro["data"]["highlight_scope"], escuro["data"]["subject"]),
)
regiao_caixa = tools._subject_region(
    bpy.data.objects["SN_Camera"], bpy.data.objects["SN_Caixa"]
)
check(
    "região do assunto é um retângulo dentro do quadro",
    regiao_caixa is not None
    and 0.0 <= regiao_caixa[0] < regiao_caixa[2] <= 1.0
    and 0.0 <= regiao_caixa[1] < regiao_caixa[3] <= 1.0
    and (regiao_caixa[2] - regiao_caixa[0]) > 0.05,
    regiao_caixa,
)
check(
    "quadro sem realce é escuro",
    escuro["data"]["dark"] is True
    and escuro["data"]["highlight"] < tools.DARK_RENDER_HIGHLIGHT,
    escuro["data"],
)
check(
    "quadro escuro avisa e pede add_light",
    "O quadro está escuro" in escuro["summary"]
    and "não tem luz nenhuma" in escuro["summary"]
    and "renderize de novo" in escuro["summary"],
    escuro["summary"],
)
sugestao = json.loads(
    escuro["summary"].split("add_light ", 1)[1].split(" e renderize de novo.", 1)[0]
)
check("luz sugerida é uma key area", sugestao["name"] == "SN_Key_Light" and sugestao["type"] == "area", sugestao)
check("luz sugerida mira o assunto", sugestao["look_at"] == "SN_Caixa", sugestao["look_at"])
check("luz sugerida tem energia", sugestao["energy"] >= 100, sugestao)
cam_obj = bpy.data.objects["SN_Camera"]
antes_de_mover = cam_obj.matrix_world.translation.copy()
eixo = cam_obj.matrix_world.to_quaternion() @ Vector((0, 0, -1))
cam_obj.matrix_world.translation = antes_de_mover - eixo * 4.0
longe = json.loads(tools._light_suggestion(cam_obj))
cam_obj.matrix_world.translation = antes_de_mover
check(
    "assunto mais longe pede key mais forte",
    longe["energy"] > sugestao["energy"],
    (sugestao["energy"], longe["energy"]),
)
cam_pos = bpy.data.objects["SN_Camera"].matrix_world.translation
cam_frente = bpy.data.objects["SN_Camera"].matrix_world.to_quaternion() @ Vector((0, 0, -1))
para_luz = Vector(sugestao["location_m"]) - cam_pos
check(
    "luz sugerida cai na frente da câmera",
    cam_frente.dot(para_luz.normalized()) > 0.3,
    round(cam_frente.dot(para_luz.normalized()), 3),
)
check(
    "luz sugerida iluminaria o assunto",
    (Vector((0, 0, 0.25)) - cam_pos).normalized().dot(
        (Vector((0, 0, 0.25)) - Vector(sugestao["location_m"])).normalized()
    )
    < 0.95,
    sugestao["location_m"],
)
aceita = tools.tool_add_light(sugestao)
check("add_light sugerido é aceito", aceita["data"]["name"] == "SN_Key_Light", aceita["data"])
bpy.data.objects.remove(bpy.data.objects["SN_Key_Light"], do_unlink=True)
bpy.data.lights.remove(bpy.data.lights["SN_Key_Light"])
digest_escuro = tools.tool_scene_digest({})
check("digest conta luzes", digest_escuro["data"]["lights"] == 0, digest_escuro["data"]["lights"])
check(
    "digest avisa que o render sairia escuro",
    "nenhuma luz" in digest_escuro["summary"],
    digest_escuro["summary"],
)

for obj in luzes:
    obj.hide_render = False
    obj.data.energy = 0.0
fraca = tools.tool_render_camera(
    {"camera": "SN_Camera", "width_px": 128, "height_px": 72, "samples": 1}
)
check(f"render conta as {len(luzes)} luzes", fraca["data"]["lights"] == len(luzes),
      fraca["data"]["lights"])
check(
    "aviso com luzes fracas manda subir energy",
    f"{len(luzes)} luz(es)" in fraca["summary"] and "suba a energy" in fraca["summary"],
    fraca["summary"],
)
check(
    "o aviso de quadro escuro nomeia a tool que sobe a energy",
    "set_light" in fraca["summary"],
    fraca["summary"],
)
check("aviso com luzes não inventa add_light", "add_light {" not in fraca["summary"], fraca["summary"])

for obj in luzes:
    obj.data.energy = energias[obj.name]
tools.tool_configure_scene({"world_color": "#FFFFFF", "world_strength": 1.0})
claro = tools.tool_render_camera(
    {"camera": "SN_Camera", "width_px": 128, "height_px": 72, "samples": 1}
)
check(
    "cena iluminada sai mais clara",
    claro["data"]["brightness"] > escuro["data"]["brightness"],
    (escuro["data"]["brightness"], claro["data"]["brightness"]),
)
check(
    "render claro não avisa de escuridão",
    "escuro" not in claro["summary"]
    and claro["data"]["dark"] is False
    and claro["data"]["highlight"] >= tools.DARK_RENDER_HIGHLIGHT,
    (claro["summary"], claro["data"]),
)
check("digest volta a contar luzes",
      tools.tool_scene_digest({})["data"]["lights"] == len(luzes),
      tools.tool_scene_digest({})["data"]["lights"])

# --- set_light: o aviso de quadro escuro manda "suba a energy", então tem de existir
# como subir sem recriar a luz. Medido ao vivo em 2026-11-05 o agente tentou energy no
# set_transform seis vezes, recriou as três do rig e levou OBJECT_EXISTS.
antes = bpy.data.objects["SN_Luz_Key"].data.energy
key_ajustada = tools.tool_set_light({"object": "SN_Luz_Key", "energy": 900})
check(
    "set_light muda a energy na lâmpada",
    abs(bpy.data.objects["SN_Luz_Key"].data.energy - 900.0) < 1e-6,
    bpy.data.objects["SN_Luz_Key"].data.energy,
)
check(
    "set_light reporta antes e depois",
    key_ajustada["data"]["changes"]["energy"]["before"] == round(antes, 3)
    and key_ajustada["data"]["changes"]["energy"]["after"] == 900.0,
    key_ajustada["data"]["changes"],
)
check(
    "resumo de set_light cita o papel em watts",
    "energy" in key_ajustada["summary"] and "900" in key_ajustada["summary"],
    key_ajustada["summary"],
)
check(
    "set_light aparece como mutação para o app",
    "SN_Luz_Key" in (key_ajustada["changed"]["modified"] or []),
    key_ajustada["changed"],
)
tools.tool_set_light({"object": "SN_Luz_Key", "energy": antes})

tinta = tools.tool_set_light({"object": "SN_Luz_Key", "color": "#FF8000"})
cor = tuple(bpy.data.objects["SN_Luz_Key"].data.color[:3])
check(
    "set_light troca a cor e devolve o par",
    tinta["data"]["changes"]["color"] == {"before": "#FFE0B2", "after": "#FF8000"}
    and abs(cor[0] - tools._hex_to_linear("#FF8000")[0]) < 1e-6,
    (tinta["data"]["changes"]["color"], cor),
)
check(
    "set_light só mexe no que foi pedido",
    abs(bpy.data.objects["SN_Luz_Key"].data.energy - antes) < 1e-6,
    bpy.data.objects["SN_Luz_Key"].data.energy,
)

sol = tools.tool_set_light({"object": "SN_Sol", "energy": 4.0, "angle_deg": 2.0})
check(
    "sun aceita angle_deg e mede em W/m²",
    abs(math.degrees(bpy.data.objects["SN_Sol"].data.angle) - 2.0) < 1e-3
    and abs(bpy.data.objects["SN_Sol"].data.energy - 4.0) < 1e-6
    and "W/m²" in sol["summary"],
    (math.degrees(bpy.data.objects["SN_Sol"].data.angle), sol["summary"]),
)
lampada = next(
    item["light"] for item in tools.tool_scene_digest({})["data"]["objects"]
    if item["name"] == "SN_Luz_Key"
)
check(
    "o digest devolve a lâmpada ajustada, não só a posição",
    lampada["kind"] == "area" and abs(lampada["energy"] - antes) < 1e-6
    and lampada["color"].startswith("#") and "size_m" in lampada,
    lampada,
)

# --- o include estreito não pode esvaziar a cena na frase do digest
# Defeito ao vivo de 2026-11-05 (turno do personagem, 78 chamadas, closed por limite):
# scene_digest {"include":["camera"]} devolveu "5 objeto(s), 0 tris" numa cena com
# 16 476 tris. O objeto e a luz dessa frase são contados na coleção inteira; o tris
# somava só a lista detalhada — que o próprio include esvaziou. Cena vazia é o que o
# modelo lê de um "0 tris", e cena vazia é o convite para apagar o que está ali.
cheio = tools.tool_scene_digest({})["data"]
so_camera = tools.tool_scene_digest({"include": ["camera"]})
check(
    "digest com meshes tem tris",
    cheio["total_tris"] > 0 and cheio["object_count"] > 0,
    (cheio["object_count"], cheio["total_tris"]),
)
check(
    "include sem objects conta os tris da cena toda",
    so_camera["data"]["total_tris"] == cheio["total_tris"],
    (so_camera["data"]["total_tris"], cheio["total_tris"]),
)
check(
    "frase do include estreito não anuncia cena sem geometria",
    "0 tris" not in so_camera["summary"],
    so_camera["summary"],
)
check(
    "include sem objects não devolve a lista mas diz que foi ele quem cortou",
    so_camera["data"]["objects"] == [] and 'include ["objects"]' in so_camera["summary"],
    so_camera["summary"],
)
check(
    "include sem objects ainda devolve o que foi pedido",
    so_camera["data"]["camera"] is not None,
    so_camera["data"]["camera"],
)
toque = tools.tool_scene_digest({"max_objects": 1})["data"]
check(
    "max_objects corta a lista, não a geometria contada",
    len(toque["objects"]) == 1 and toque["total_tris"] == cheio["total_tris"],
    (len(toque["objects"]), toque["total_tris"], cheio["total_tris"]),
)

# --- ok de set_transform que não moveu nada não pode ler como progresso
# No mesmo turno, 14 dos 17 set_transform "ok" não mudaram nada: o modelo mandava
# energy junto com location_m, levava INVALID_PARAM, derrubava a energy e reemitia a
# posição que já estava lá. Cada reemissão contava como avanço e realimentou o laço
# até o teto de iterações.
tools.tool_add_primitive(
    {"type": "cube", "name": "SN_Bloco_NoOp", "dimensions_m": [0.4, 0.4, 0.4],
     "location_m": [4.0, 0.0, 0.2]}
)
na_luz = tools.tool_scene_digest({"include": ["objects"]})["data"]["objects"]
pos_key = next(item["location_m"] for item in na_luz if item["name"] == "SN_Luz_Key")
rev_antes = tools.tool_scene_digest({})["data"]["rev"]

mesmo_lugar = tools.tool_set_transform(
    {"object": "SN_Bloco_NoOp", "location_m": [4.0, 0.0, 0.2]}
)
print("no-op malha:", mesmo_lugar["summary"])
check(
    "set_transform no lugar diz que nada mudou",
    "Nada mudou" in mesmo_lugar["summary"] and "SN_Bloco_NoOp" in mesmo_lugar["summary"],
    mesmo_lugar["summary"],
)
check(
    "set_transform de malha no lugar não sugere set_light",
    "set_light" not in mesmo_lugar["summary"],
    mesmo_lugar["summary"],
)
check(
    "nada mudou não entra no diff que o app lê como mutação",
    mesmo_lugar["changed"] == {"added": [], "modified": [], "removed": []},
    mesmo_lugar["changed"],
)
mesma_luz = tools.tool_set_transform({"object": "SN_Luz_Key", "location_m": pos_key})
check(
    "luz reemitida onde já está aponta a tool do brilho",
    "Nada mudou" in mesma_luz["summary"] and "set_light" in mesma_luz["summary"],
    mesma_luz["summary"],
)
check(
    "ok sem mudança não sobe a rev da cena",
    tools.tool_scene_digest({})["data"]["rev"] == rev_antes,
    (tools.tool_scene_digest({})["data"]["rev"], rev_antes),
)
de_lado = tools.tool_set_transform({"object": "SN_Bloco_NoOp", "location_m": [4.5, 0.0, 0.2]})
check(
    "quando move de verdade o resumo não fala em nada mudou",
    "Nada mudou" not in de_lado["summary"] and "SN_Bloco_NoOp" in de_lado["changed"]["modified"],
    (de_lado["summary"], de_lado["changed"]),
)
tools.tool_delete_object({"object": "SN_Bloco_NoOp"})

def mensagem_de_erro(call):
    try:
        call()
    except tools.ToolError as error:
        return f"{error.code}: {error.message}"
    return "nenhum erro"


expect_error("sun recusa size_m", "INVALID_PARAM",
             lambda: tools.tool_set_light({"object": "SN_Sol", "size_m": 1.0}))
size_recusado = mensagem_de_erro(lambda: tools.tool_set_light({"object": "SN_Sol", "size_m": 1.0}))
check(
    "recusa de size_m no sol aponta angle_deg",
    "angle_deg" in size_recusado,
    size_recusado,
)
holofote = tools.tool_set_light({"object": "SN_Spot", "angle_deg": 60.0, "spot_blend": 0.5})
check(
    "spot aceita abertura e suavidade",
    abs(math.degrees(bpy.data.objects["SN_Spot"].data.spot_size) - 60.0) < 1e-3
    and abs(bpy.data.objects["SN_Spot"].data.spot_blend - 0.5) < 1e-6,
    holofote["data"]["changes"],
)
expect_error("area recusa spot_blend", "INVALID_PARAM",
             lambda: tools.tool_set_light({"object": "SN_Luz_Key", "spot_blend": 0.4}))
blend_recusado = mensagem_de_erro(
    lambda: tools.tool_set_light({"object": "SN_Luz_Key", "spot_blend": 0.4})
)
check("recusa de spot_blend cita o holofote", "spot" in blend_recusado, blend_recusado)

expect_error("set_light em objeto que não é luz", "NOT_A_LIGHT",
             lambda: tools.tool_set_light({"object": "SN_Caixa", "energy": 1}))
expect_error("set_light sem luz na cena", "OBJECT_NOT_FOUND",
             lambda: tools.tool_set_light({"object": "SN_Nada", "energy": 1}))
expect_error("set_light sem nada para mudar", "INVALID_PARAM",
             lambda: tools.tool_set_light({"object": "SN_Luz_Key"}))
expect_error("set_light não move luz", "INVALID_PARAM",
             lambda: tools.tool_set_light({"object": "SN_Luz_Key", "location_m": [0, 0, 0]}))
expect_error("set_light exige color hex", "INVALID_PARAM",
             lambda: tools.tool_set_light({"object": "SN_Luz_Key", "color": "branco"}))
nao_mudou = mensagem_de_erro(lambda: tools.tool_set_light({"object": "SN_Luz_Key"}))
check(
    "set_light sem propriedade avisa que não há o que mudar",
    "nada para mudar" in nao_mudou,
    nao_mudou,
)
check(
    "set_light recusado não mexe em nada",
    abs(bpy.data.objects["SN_Luz_Key"].data.energy - antes) < 1e-6,
    bpy.data.objects["SN_Luz_Key"].data.energy,
)

# --- régua com alfa: fundo transparente não pode diluir o brilho medido
def png_brilho(nome, pixels, largura=2, altura=2, regiao=None):
    img = bpy.data.images.new(nome, width=largura, height=altura, alpha=True)
    try:
        canais = [canal for cor in pixels for canal in cor]
        img.pixels.foreach_set(canais)
        caminho = os.path.join(STATE_DIR, nome + ".png")
        img.filepath_raw = caminho
        img.file_format = "PNG"
        img.save()
        return tools._render_exposure(caminho, region=regiao), caminho
    finally:
        bpy.data.images.remove(img)


branco = (1.0, 1.0, 1.0, 1.0)
preto = (0.0, 0.0, 0.0, 1.0)
vazio = (0.0, 0.0, 0.0, 0.0)
(opaco, realce_opaco, _), caminho_opaco = png_brilho("regua_opaco", [branco] * 8, 4, 2)
(transparente, _, _), caminho_transparente = png_brilho(
    "regua_todo_transparente", [vazio] * 8, 4, 2
)
check("régua lê PNG opaco", os.path.isfile(caminho_opaco) and opaco is not None, opaco)
check("quadro todo transparente mede 0", transparente == 0.0, transparente)

# --- o realce é o que separa assunto aceso de quadro lavado
(acesso, realce_acesso, _), _ = png_brilho(
    "regua_assunto_aceso", [branco, branco] + [preto] * 6, 4, 2
)
cinza = (0.35, 0.35, 0.35, 1.0)
(lavado, realce_lavado, _), _ = png_brilho("regua_quadro_lavado", [cinza] * 8, 4, 2)
check(
    "assunto aceso sobre fundo escuro passa pela média derrubada",
    acesso < tools.DARK_RENDER_HIGHLIGHT <= realce_acesso,
    (acesso, realce_acesso),
)
check(
    "quadro lavado não tem realce acima da média",
    realce_lavado < tools.DARK_RENDER_HIGHLIGHT and abs(realce_lavado - lavado) < 1e-6,
    (lavado, realce_lavado),
)

# --- o realce que decide é o do assunto: metade clara, metade escura, mesma média
(_, realce_lados, assunto_escuro), caminho_lados = png_brilho(
    "regua_lados",
    [branco, branco, preto, preto] * 2,
    4,
    2,
    regiao=(0.62, 0.0, 1.0, 1.0),
)
(_, _, assunto_claro) = tools._render_exposure(caminho_lados, region=(0.0, 0.0, 0.38, 1.0))
check(
    "fundo claro não aprova assunto escuro",
    realce_lados >= tools.DARK_RENDER_HIGHLIGHT
    and assunto_escuro is not None
    and assunto_escuro <= 0.05,
    (realce_lados, assunto_escuro),
)
check(
    "região certa devolve o lado claro",
    assunto_claro is not None and assunto_claro >= tools.DARK_RENDER_HIGHLIGHT,
    assunto_claro,
)
(_, _, base_clara), _ = png_brilho(
    "regua_linhas",
    [branco] * 4 + [preto] * 4,
    4,
    2,
    regiao=(0.0, 0.0, 1.0, 0.38),
)
check(
    "região usa y de baixo para cima, como o quadro",
    base_clara is not None and base_clara >= tools.DARK_RENDER_HIGHLIGHT,
    base_clara,
)
(_, _, fora) = tools._render_exposure(caminho_lados, region=(0.30, 0.30, 0.31, 0.31))
check(
    "região sem pixel amostrado não vira veredito",
    fora is None,
    fora,
)


def medias_png(caminho):
    """Brilho médio com e sem pesar pelo alfa, na mesma amostragem da régua."""
    img = bpy.data.images.load(caminho, check_existing=False)
    try:
        img.scale(64, 32)
        dados = img.pixels[:]
    finally:
        bpy.data.images.remove(img)
    n = len(dados) // 4
    total = 0.0
    ponderado = 0.0
    peso = 0.0
    for index in range(n):
        o = index * 4
        luminancia = 0.2126 * dados[o] + 0.7152 * dados[o + 1] + 0.0722 * dados[o + 2]
        total += luminancia
        alfa = dados[o + 3]
        if alfa > 0.0:
            peso += alfa
            ponderado += alfa * luminancia
    return round(total / n, 3), (round(ponderado / peso, 3) if peso else 0.0)


(metade, _, _), caminho_metade = png_brilho(
    "regua_meio_transparente", [branco, branco, vazio, vazio] * 2, 4, 2
)
se_alfa, com_alfa = medias_png(caminho_metade)
check(
    "metade visível dilui sem pesar o alfa",
    se_alfa < 0.75 * com_alfa,
    (se_alfa, com_alfa),
)
check(
    "fundo transparente não dilui o brilho medido",
    metade is not None and abs(metade - com_alfa) <= 0.02 and metade > 0.75 * opaco,
    (opaco, metade, com_alfa),
)

tools.tool_add_camera(
    {"name": "SN_Camera_Chaos", "location_m": [0.0, 0.0, 50.0], "rotation_deg": [90.0, 0.0, 0.0], "activate": False}
)
sem_alvo = json.loads(tools._light_suggestion(bpy.data.objects["SN_Camera_Chaos"]))
check(
    "sem assunto no quadro a luz mira um ponto",
    isinstance(sem_alvo["look_at"], list) and len(sem_alvo["look_at"]) == 3,
    sem_alvo["look_at"],
)
check(
    "assunto fora do quadro não tem região",
    tools._subject_region(
        bpy.data.objects["SN_Camera_Chaos"], bpy.data.objects["SN_Caixa"]
    )
    is None,
    tools._subject_region(
        bpy.data.objects["SN_Camera_Chaos"], bpy.data.objects["SN_Caixa"]
    ),
)
sem_assunto = tools.tool_render_camera(
    {"camera": "SN_Camera_Chaos", "width_px": 128, "height_px": 72, "samples": 1}
)
check(
    "render sem assunto mede o quadro inteiro",
    sem_assunto["data"]["highlight_scope"] == "frame"
    and sem_assunto["data"]["subject"] is None
    and isinstance(sem_assunto["data"]["frame_highlight"], float),
    sem_assunto["data"],
)
bpy.data.objects.remove(bpy.data.objects["SN_Camera_Chaos"], do_unlink=True)
bpy.data.cameras.remove(bpy.data.cameras["SN_Camera_Chaos"])

tools.tool_configure_scene({"world_color": "#202830", "world_strength": 0.75})

wav_path = os.path.join(STATE_DIR, "voz_teste.wav")
with wave.open(wav_path, "wb") as handle:
    handle.setnchannels(1)
    handle.setsampwidth(2)
    handle.setframerate(22050)
    handle.writeframes(b"\x00\x00" * 2205)
audio = tools.tool_add_audio({"path": wav_path, "name": "SN_Voz", "frame_start": 5, "volume": 0.8})
check("áudio adicionado", audio["data"]["frame_start"] == 5)
check("áudio estende cena", bpy.context.scene.frame_end >= audio["data"]["frame_end"], bpy.context.scene.frame_end)
editor = bpy.context.scene.sequence_editor
strips = getattr(editor, "strips", None)
if strips is None:
    strips = getattr(editor, "sequences", None)
strip = next((item for item in strips if item.name == "SN_Voz"), None)
check("faixa de som existe", strip is not None, [item.name for item in strips])
check("volume da faixa", strip is not None and abs(strip.volume - 0.8) < 1e-6)
check(
    "áudio no digest",
    any(item["name"] == "SN_Voz" for item in scene.audio_state()),
    scene.audio_state(),
)
acentuada = tools.tool_add_audio({"path": wav_path, "name": "SN_Voz_Narração"})
check("nome acentuado é aceito", acentuada["data"]["name"] == "SN_Voz_Narração", acentuada["data"])
check(
    "faixa acentuada no digest",
    any(item["name"] == "SN_Voz_Narração" for item in scene.audio_state()),
    [item["name"] for item in scene.audio_state()],
)
check("material acentuado é aceito", tools._check_material_name("SN_Mat_Cabeça") == "SN_Mat_Cabeça")
for rotulo, nome in (
    ("nome sem prefixo", "Voz"),
    ("nome com espaço", "SN_Voz Teste"),
    ("nome com slash", "SN_Voz/Extra"),
    ("nome longo demais", "SN_" + "A" * 70),
):
    expect_error(rotulo, "INVALID_PARAM", lambda n=nome: tools.tool_add_audio({"path": wav_path, "name": n}))
expect_error(
    "áudio duplicado",
    "AUDIO_EXISTS",
    lambda: tools.tool_add_audio({"path": wav_path, "name": "SN_Voz"}),
)
expect_error(
    "áudio inexistente",
    "FILE_NOT_FOUND",
    lambda: tools.tool_add_audio({"path": os.path.join(STATE_DIR, "nao_existe.wav")}),
)
expect_error(
    "áudio com extensão inválida",
    "INVALID_PARAM",
    lambda: tools.tool_add_audio({"path": os.path.join(STATE_DIR, "texto.txt")}),
)

antes = [bpy.context.scene.frame_start, bpy.context.scene.frame_end]
expect_error(
    "set_frame não colapsa a faixa da cena",
    "INVALID_PARAM",
    lambda: tools.tool_set_frame({"frame": 6, "frame_start": 6, "frame_end": 6}),
)
check(
    "faixa intacta após a recusa",
    [bpy.context.scene.frame_start, bpy.context.scene.frame_end] == antes,
    [bpy.context.scene.frame_start, bpy.context.scene.frame_end],
)
expect_error(
    "set_frame não deixa o áudio fora da faixa",
    "INVALID_PARAM",
    lambda: tools.tool_set_frame({"frame": 90, "frame_start": 80, "frame_end": 100}),
)
navegou = tools.tool_set_frame({"frame": 5})
check(
    "set_frame navega sem tocar na faixa",
    navegou["data"]["frame"] == 5
    and [navegou["data"]["frame_start"], navegou["data"]["frame_end"]] == antes,
    navegou["data"],
)
encurtou = tools.tool_set_frame({"frame": 5, "frame_end": 6})
check(
    "set_frame permite sub-faixa que cobre o áudio",
    [encurtou["data"]["frame_start"], encurtou["data"]["frame_end"]] == [antes[0], 6],
    encurtou["data"],
)
tools.tool_set_frame({"frame": 1, "frame_end": antes[1]})

digest = tools.tool_scene_digest({})["data"]
check("digest tem câmera", digest["camera"] and digest["camera"]["name"] == "SN_Camera", digest["camera"])
check("digest tem render", digest["render"]["engine"] == "CYCLES", digest["render"])
check("digest tem mundo", digest["world"]["color"] is not None, digest["world"])
check(
    "digest tem áudio",
    sorted(item["name"] for item in digest["audio"]) == ["SN_Voz", "SN_Voz_Narração"],
    digest["audio"],
)
types = {obj["name"]: obj["type"] for obj in digest["objects"]}
check("digest lista câmeras", types.get("SN_Camera") == "CAMERA", types.get("SN_Camera"))
check("digest lista luzes", types.get("SN_Luz_Key") == "LIGHT", types.get("SN_Luz_Key"))
check(
    "digest aceita include extra",
    tools.tool_scene_digest({"include": ["objects", "camera", "render", "world", "audio"]})["data"]["rev"]
    == digest["rev"],
)

script = tools.tool_python_exec(
    {
        "code": "bpy.context.scene.render.fps = 25\nprint('fps', bpy.context.scene.render.fps)",
        "description": "Ajusta o fps da cena via escape hatch",
        "expected_changes": {},
    }
)
check("python_exec habilitado", bpy.context.scene.render.fps == 25)
check("python_exec stdout", "fps 25" in script["data"]["stdout"], script["data"]["stdout"])
expect_error(
    "python_exec bloqueia import",
    "POLICY_DENIED",
    lambda: tools.tool_python_exec({"code": "import os", "description": "import proibido no teste"}),
)
os.environ["MESHLOOM_DISABLE_PYTHON"] = "1"
expect_error(
    "python_exec desligável por env",
    "POLICY_DENIED",
    lambda: tools.tool_python_exec(
        {
            "code": "x = 1",
            "description": "teste do desligamento por variável",
            "expected_changes": {},
        }
    ),
)
del os.environ["MESHLOOM_DISABLE_PYTHON"]

check("espelho 24 fps padrão", abs(1.0 / server.MIRROR_INTERVAL - 24.0) < 1e-6, server.MIRROR_INTERVAL)
os.environ["MESHLOOM_MIRROR_FPS"] = "30"
check("espelho configurável", server._mirror_fps() == 30.0)
os.environ["MESHLOOM_MIRROR_FPS"] = "abc"
check("espelho tolera valor inválido", server._mirror_fps() == 24.0)
del os.environ["MESHLOOM_MIRROR_FPS"]

# --- câmera selada dentro do assunto: o escuro é enquadramento, não luz
# Medido no turno ao vivo de 2026-11-05: add_camera {"location_m":[0,0,1,5],
# "look_at":"SN_Face"} pôs a câmera dentro do crânio (caixa y -0,132…0,132) e o
# render saiu 0,04/0,041 com a energy dobrada três vezes seguidas. O hint tem de
# dizer isso, e o número que ele devolve tem de ser colável como JSON.
def frase_ok(texto):
    return "  " not in texto and not any(
        char in ".!?" and i + 1 < len(texto) and texto[i + 1].isalpha()
        for i, char in enumerate(texto)
    )


def json_do_hint(texto, marcador):
    try:
        ponto = json.loads("[" + texto.split(marcador)[1].split("]")[0] + "]")
    except Exception:
        return None
    return ponto if len(ponto) == 3 and all(isinstance(v, float) for v in ponto) else None


selada = tools.tool_add_primitive(
    {
        "type": "cube",
        "name": "SN_Caixa_Selada",
        "dimensions_m": [0.5, 0.5, 0.5],
        "location_m": [3.0, 0.0, 0.25],
    }
)
dentro = tools.tool_add_camera(
    {
        "name": "SN_Cam_Dentro",
        "location_m": [3.0, -0.1, 0.25],
        "look_at": "SN_Caixa_Selada",
        "lens_mm": 100,
    }
)
check("câmera dentro da caixa não é recusada (POV continua possível)",
      "SN_Cam_Dentro" in bpy.data.objects, sorted(o.name for o in bpy.data.objects if "Dentro" in o.name))
check("add_camera avisa que a câmera está dentro do alvo",
      dentro["data"]["inside_subject"] == "SN_Caixa_Selada", dentro["data"]["inside_subject"])
check("aviso aponta o avesso da malha, não a luz",
      "avesso" in dentro["summary"] and "energy" in dentro["summary"], dentro["summary"][-260:])
pronto = json_do_hint(dentro["summary"], "location_m [")
check("o location_m pronto do hint é JSON colável", pronto is not None,
      dentro["summary"].split("location_m [")[1][:40])
check("hint da câmera selada não cola sentença nem duplica espaço", frase_ok(dentro["summary"]),
      dentro["summary"][-120:])
ponto_livre = tools.tool_add_camera(
    {"name": "SN_Cam_Ponto", "location_m": [3.0, -0.1, 0.25], "look_at": [3.0, 0.0, 0.25],
     "activate": False}
)
check("look_at num ponto não dispara o aviso (sem malha apontada)",
      ponto_livre["data"]["inside_subject"] is None, ponto_livre["data"]["inside_subject"])

for obj in [o for o in bpy.data.objects if o.type == "LIGHT"]:
    obj.hide_render = True
tools.tool_configure_scene({"world_strength": 0.0})
dentro_render = tools.tool_render_camera(
    {"camera": "SN_Cam_Dentro", "width_px": 128, "height_px": 72, "samples": 1}
)
check("o assunto do quadro é a caixa que engoliu a câmera",
      dentro_render["data"]["subject"] == "SN_Caixa_Selada", dentro_render["data"]["subject"])
check("render escuro com câmera dentro aponta a câmera, não a luz",
      dentro_render["data"]["dark"] is True
      and dentro_render["data"]["dark_cause"] == "camera",
      (dentro_render["data"]["dark"], dentro_render["data"]["dark_cause"]))
check("o veredito diz que o motivo não é a luz",
      "não é a luz" in dentro_render["summary"], dentro_render["summary"][-300:])
check("com a câmera selada o resumo não manda mexer em luz",
      "set_light" not in dentro_render["summary"]
      and "add_light" not in dentro_render["summary"], dentro_render["summary"][-300:])
recuo = json_do_hint(dentro_render["summary"], '"location_m":[')
check("o set_transform pronto do render é JSON colável", recuo is not None,
      dentro_render["summary"].split('"location_m":[')[1][:40])
check("veredito da câmera selada não cola sentença nem duplica espaço",
      frase_ok(dentro_render["summary"]), dentro_render["summary"][-120:])
tools.tool_set_transform({"object": "SN_Cam_Dentro", "location_m": recuo})
de_fora = tools.tool_render_camera(
    {"camera": "SN_Cam_Dentro", "width_px": 128, "height_px": 72, "samples": 1}
)
check("a posição sugerida tira a câmera de dentro",
      de_fora["data"]["dark_cause"] != "camera",
      (de_fora["data"]["dark_cause"], de_fora["data"]["subject"]))
check("sem luz nenhuma o escuro volta a mandar criar a luz",
      de_fora["data"]["dark_cause"] == "lights"
      and "add_light" in de_fora["summary"]
      and "set_light" not in de_fora["summary"],
      (de_fora["data"]["lights"], de_fora["summary"][-260:]))
tools.tool_add_light(
    {"name": "SN_Luz_Fracal", "type": "point", "location_m": [10.0, 10.0, 10.0],
     "energy": 0.001}
)
fracal = tools.tool_render_camera(
    {"camera": "SN_Cam_Dentro", "width_px": 128, "height_px": 72, "samples": 1}
)
check("com luz insuficiente na cena o escuro aponta a luz que já existe",
      fracal["data"]["dark_cause"] == "lights"
      and "set_light" in fracal["summary"]
      and "add_light" not in fracal["summary"],
      (fracal["data"]["lights"], fracal["data"]["dark"], fracal["summary"][-260:]))

finished = True
print("RESULT", "PASS" if not failures else "FAIL", failures)
if failures:
    raise SystemExit(1)
