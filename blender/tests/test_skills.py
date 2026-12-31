"""Executa as receitas de app/skills/*/SKILL.md numa cena limpa: exemplo quebrado ensina errado.

  blender --background --factory-startup --python blender/tests/test_skills.py -- [habilidade ...] [--render pasta [--grande]]
"""

import glob
import json
import math
import os
import re
import sys
import tempfile

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "blender"))
os.environ["MESHLOOM_STATE_DIR"] = tempfile.mkdtemp(prefix="meshloom-test-")

from meshloom_addon import parts, people, scene as state, sounds, tools

SOUNDS = os.path.isfile(os.path.join(sounds.library(), "sons.json"))
NEED_SOUNDS = {"find_sound", "add_sound", "add_motion_sound"}

ARGS = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
RENDER = ARGS[ARGS.index("--render") + 1] if "--render" in ARGS else ""
ONLY = [a for a in ARGS if a not in ("--render", "--grande", RENDER)]
SIZE = (960, 720) if "--grande" in ARGS else (480, 360)
failures = []


def check(label, condition, detail=""):
    print("PASS" if condition else "FAIL", label, detail)
    if not condition:
        failures.append(label)


def recipe(name):
    text = open(os.path.join(ROOT, "app", "skills", name, "SKILL.md"), encoding="utf-8").read()
    for kind, body in re.findall(r"```(tools|python)\n(.*?)```", text, re.S):
        if kind == "python":
            yield "python_exec", {"code": body, "description": f"receita de {name}"}
            continue
        for line in body.strip().splitlines():
            tool, _, args = line.partition(" ")
            yield tool, json.loads(args)


LIVING = {"personagem", "rosto-e-cabelo", "animal"}


def run(name):
    ok = 0
    if name in LIVING and not os.path.isdir(people.library_dir()):
        print("SKIP", name, "sem o acervo em", people.library_dir())
        return False
    kits = os.path.isfile(os.path.join(parts._library(), "pecas.json"))
    for tool, args in recipe(name):
        if not kits and "kaykit_" in json.dumps(args):
            print("SKIP", name, tool, "sem os kits em", parts._library())
            continue
        if not SOUNDS and tool in NEED_SOUNDS:
            print("SKIP", name, tool, "sem os sons em", sounds.library())
            continue
        try:
            tools.HANDLERS[tool](args)
            ok += 1
        except Exception as error:
            check(f"{name}: {tool} {args.get('name') or args.get('object') or ''}", False, f"{error} {getattr(error, 'hint', '')}")
    check(f"{name}: receita executa", ok > 0, f"{ok} chamadas")
    return True


def clean():
    if bpy.context.scene.sequence_editor:
        bpy.context.scene.sequence_editor_clear()
    for data in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.actions, bpy.data.armatures, bpy.data.lights, bpy.data.cameras, bpy.data.hair_curves):
        for item in list(data):
            data.remove(item)
    bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, 96
    bpy.context.scene.render.fps = 30
    bpy.context.scene.frame_set(1)


def points(name):
    obj = bpy.data.objects[name].evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [obj.matrix_world @ v.co for v in obj.data.vertices]


def at(frame):
    bpy.context.scene.frame_set(frame)
    bpy.context.view_layer.update()


def bounds():
    pts = [p for o in bpy.context.scene.objects if o.type == "MESH" for p in points(o.name)]
    return [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]


def bone(rig, name, end="tail"):
    obj = bpy.data.objects[rig]
    return obj.matrix_world @ getattr(obj.pose.bones[name], end)


def check_grounded(name):
    low, _ = bounds()
    check(f"{name}: apoiado no chão", abs(low[2]) < 0.04, f"z mínimo {low[2]:.3f}")


def check_follow():
    """A vista sem janela chega perto da peça, ignora piso grande e larga quando o usuário gira."""
    _, _, space, _ = state.find_view3d()
    view = space.region_3d
    view.view_distance = 12
    state.follow_work()
    near = view.view_distance
    check("vista: chega perto da caneca", near < 0.5, f"{near:.2f} m")
    tools.HANDLERS["add_primitive"]({"type": "cube", "name": "SN_Piso", "dimensions_m": [6, 6, 0.02], "location_m": [0, 0, -0.01]})
    state.follow_work()
    check("vista: piso não afasta", abs(view.view_distance - near) < 1e-6, f"{view.view_distance:.2f} m")
    tools.HANDLERS["orbit_view"]({"zoom": 0.5})
    moved = view.view_distance
    state.follow_work()
    check("vista: respeita quem girou", view.view_distance == moved)


def check_ball():
    def low(frame):
        at(frame)
        return min(p.z for p in points("SN_Bola"))

    lows = [low(f) for f in range(20, bpy.context.scene.frame_end + 1)]
    check("quique: não afunda no chão", min(lows) > -0.012, f"{min(lows):.3f}")
    check("quique: encosta no chão", min(lows) < 0.012, f"{min(lows):.3f}")
    check("quique: termina em repouso", abs(lows[-1]) < 0.005 and abs(lows[-1] - lows[-8]) < 1e-4, f"{lows[-1]:.3f}")
    # Bico no contato: a velocidade logo antes do chão é a maior da queda.
    first = next(i for i, z in enumerate(lows) if z < 0.02)
    check("quique: acelera até o chão", lows[first - 2] - lows[first - 1] > lows[1] - lows[2], first)


def check_hinge():
    at(1)
    closed = points("SN_TampaBau")
    back = [i for i, p in enumerate(closed) if p.y > 0.195 and p.z < 0.31]
    at(47)
    opened = points("SN_TampaBau")
    drift = max((opened[i] - closed[i]).length for i in back)
    check("dobradiça: borda do eixo fica no lugar", drift < 0.03, f"{drift:.3f}")
    check("dobradiça: tampa abre para cima", max(p.z for p in opened) > 0.6, f"{max(p.z for p in opened):.2f}")
    check("dobradiça: tampa não entra no baú", min(p.z for p in opened) > 0.25, f"{min(p.z for p in opened):.2f}")
    a, b = closed[0] - closed[-1], opened[0] - opened[-1]
    check("dobradiça: peça rígida", abs(a.length - b.length) < 1e-3)


def check_loop():
    def pose(frame):
        at(frame)
        return bpy.data.objects["SN_Cristal"].matrix_world.copy()

    a, b, c = pose(1), pose(97), pose(96)
    check("loop: emenda exata", max(abs(a[i][j] - b[i][j]) for i in range(4) for j in range(4)) < 1e-4)
    check("loop: último quadro não repete o primeiro", (a.to_quaternion().rotation_difference(c.to_quaternion())).angle > 0.03)


def check_walk():
    scene = bpy.context.scene
    lows, planted = [], []
    cycle = 8 * max(1, round(scene.render.fps / 8))
    for f in range(1, 1 + cycle):
        at(f)
        lows.append(min(p.z for p in points("SN_Pessoa")))
        planted.append([bone("SN_Rig", f"foot.{s}", "head") for s in "LR"])
    check("caminhada: pés no chão", max(map(abs, lows)) < 0.03, f"{min(lows):.3f} a {max(lows):.3f}")
    at(1)
    left, right = (bone("SN_Rig", f"foot.{s}", "head").y for s in "LR")
    at(1 + cycle // 2)
    left2, right2 = (bone("SN_Rig", f"foot.{s}", "head").y for s in "LR")
    check("caminhada: pernas trocam", left < right - 0.3 and right2 < left2 - 0.3, f"{right - left:.2f} {left2 - right2:.2f}")
    # Pé de apoio (o esquerdo, da descida à subida) quase parado no mundo.
    stance = [p[0].y for p in planted[4 : cycle // 2 - 1]]
    check("caminhada: pé de apoio não patina", max(stance) - min(stance) < 0.12, f"{max(stance) - min(stance):.3f} m")
    at(scene.frame_end)
    check("caminhada: anda para a frente (-Y)", bone("SN_Rig", "hips").y < -3, f"{bone('SN_Rig', 'hips').y:.2f}")


def check_wave():
    at(41)
    hand, shoulder = bone("SN_Rig", "hand.R"), bone("SN_Rig", "upper_arm.R", "head")
    check("aceno: mão acima do ombro", hand.z > shoulder.z + 0.25, f"{hand.z:.2f} {shoulder.z:.2f}")
    at(49)
    check("aceno: a mão balança", (bone("SN_Rig", "hand.R") - hand).length > 0.12)
    at(90)
    check("aceno: volta ao repouso", bone("SN_Rig", "hand.R").z < 1.0)


def check_robot():
    at(1)
    rest = points("SN_AnteR")
    at(38)
    up = points("SN_AnteR")
    size = lambda pts: max((p - pts[0]).length for p in pts)
    check("robô: peça não entorta", abs(size(rest) - size(up)) < 1e-4)
    check("robô: mão sobe", max(p.z for p in points("SN_MaoR")) > 0.24, f"{max(p.z for p in points('SN_MaoR')):.2f}")
    check("robô: lado esquerdo parado", max(p.z for p in points("SN_MaoL")) < 0.13)


def check_camera():
    from bpy_extras.object_utils import world_to_camera_view

    scene = bpy.context.scene
    spots, places = [], []
    for f in (1, 70, scene.frame_end):
        at(f)
        spots.append(world_to_camera_view(scene, scene.camera, Vector((0, 0, 0.2))))
        places.append(scene.camera.matrix_world.translation.copy())
    check("câmera: alvo parado no quadro", all(abs(s.x - 0.5) < 0.02 and abs(s.y - 0.5) < 0.02 for s in spots), spots)
    check("câmera: anda e aproxima", (places[0] - places[2]).length > 0.8 and spots[2].z < spots[0].z * 0.9)


def strips():
    editor = bpy.context.scene.sequence_editor
    return {s.name: s for s in editor.strips} if editor else {}


def check_vehicle():
    at(1)
    open_door = max(abs(p.x) for p in points("SN_Carro_PortaDE"))
    at(40)
    shut = max(abs(p.x) for p in points("SN_Carro_PortaDE"))
    check("veículo: porta fecha", open_door > shut + 0.4, f"{open_door:.2f} {shut:.2f}")
    at(140)
    a, wheel = bpy.data.objects["SN_Carro"].matrix_world.translation.y, bpy.data.objects["SN_Carro_RodaTD"].rotation_euler.x
    at(170)
    walked = a - bpy.data.objects["SN_Carro"].matrix_world.translation.y
    turned = bpy.data.objects["SN_Carro_RodaTD"].rotation_euler.x - wheel
    check("veículo: roda não patina", abs(turned * 0.335 - walked) < 0.03 * walked, f"{walked:.2f} m, roda {turned * 0.335:.2f} m")
    check("veículo: tem som" if SOUNDS else "veículo: sem a biblioteca, sem som", ("SN_Som_Carro" in strips()) == SOUNDS)


def check_sound():
    if SOUNDS:
        check("sonoplastia: bola e chuva", {"SN_Som_Bola", "SN_Som_Chuva"} <= set(strips()), list(strips()))


def check_low():
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj.name.startswith("SN_Carro"):
            if any(p.use_smooth for p in obj.data.polygons):
                check("low poly: facetado", False, obj.name)
    total = sum(len(o.data.loop_triangles) or len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH" and not o.get("meshloom_env"))
    check("low poly: cena leve", total < 12000, total)


CHECKS = {
    "veiculo": check_vehicle,
    "sonoplastia": check_sound,
    "low-poly": check_low,
    "louca-e-vidro": check_follow,
    "animar-objeto": check_ball,
    "animar-dobradica": check_hinge,
    "animar-loop": check_loop,
    "animar-caminhada": check_walk,
    "animar-gesto": check_wave,
    "animar-camera": check_camera,
    "robo": check_robot,
}
GROUNDED = {"modelar-forma", "moveis", "louca-e-vidro", "produto-e-eletronico", "personagem", "robo"}
FRAMES = {"robo": (1, 30, 38), "animar-objeto": (14, 26, 34, 48), "animar-dobradica": (1, 26, 47), "animar-caminhada": (1, 9, 17, 25), "animar-gesto": (1, 33, 41)}


def render(name):
    """Só para olhar: a luz da receita, ou o estúdio pronto quando ela não traz."""
    scene = bpy.context.scene
    frames = FRAMES.get(name, (1,))
    at(frames[-1])
    low, high = bounds()
    if name == "animar-objeto":
        low, high = [-0.2, -0.2, 0], [0.2, 0.2, 1.35]
    size = max(high[i] - low[i] for i in range(3))
    center = Vector([(low[i] + high[i]) / 2 for i in range(3)])
    calls = [tool for tool, _ in recipe(name)]
    if "set_environment" in calls and "add_camera" in calls:
        pass  # a receita já traz luz e câmera
    elif name not in ("ambiente", "animar-camera"):
        tools.HANDLERS["set_environment"]({"preset": "estudio"})
        side = Vector((1, -0.12, 0.12)) if name == "animar-caminhada" else Vector((0.5, -0.9, 0.36))
        tools.HANDLERS["add_camera"]({"name": "SN_Camera", "location_m": list(center + side.normalized() * size * 3.9), "look_at": list(center), "lens_mm": 60})
    elif name == "ambiente":
        tools.HANDLERS["add_camera"]({"name": "SN_Camera", "location_m": [1.6, -3.6, 1.5], "look_at": [-0.2, 0.9, 1.2], "lens_mm": 28})
    scene.render.resolution_x, scene.render.resolution_y = SIZE
    scene.render.resolution_percentage = 100
    for f in frames if name != "animar-camera" else (1, 70, scene.frame_end):
        at(f)
        if name == "animar-caminhada":
            scene.camera.location.y = bone("SN_Rig", "hips").y
        scene.render.filepath = os.path.join(RENDER, f"{name}_{f:03d}.png")
        bpy.ops.render.render(write_still=True)


names = sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(ROOT, "app", "skills", "*", "SKILL.md")))
for skill in ONLY or names:
    clean()
    if not run(skill):
        continue
    if skill in GROUNDED:
        check_grounded(skill)
    if skill in CHECKS:
        CHECKS[skill]()
    if RENDER:
        render(skill)
print("RESULT", "FAIL" if failures else "PASS", failures)
sys.exit(1 if failures else 0)
