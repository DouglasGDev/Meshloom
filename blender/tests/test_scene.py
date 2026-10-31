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

digest = tools.tool_scene_digest({})["data"]
check("digest tem câmera", digest["camera"] and digest["camera"]["name"] == "SN_Camera", digest["camera"])
check("digest tem render", digest["render"]["engine"] == "CYCLES", digest["render"])
check("digest tem mundo", digest["world"]["color"] is not None, digest["world"])
check("digest tem áudio", len(digest["audio"]) == 1, digest["audio"])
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

print("RESULT", "PASS" if not failures else "FAIL", failures)
if failures:
    raise SystemExit(1)
