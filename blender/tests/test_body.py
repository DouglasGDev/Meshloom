import atexit
import os
import sys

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


def expect_error(label, code, args):
    try:
        tools.tool_add_body(args)
    except tools.ToolError as error:
        check(label, error.code == code, f"{error.code}: {error.message}")
    else:
        check(label, False, "nenhum erro")


def bsdf_socket(obj, names):
    material = obj.data.materials[0]
    bsdf = next(
        (node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED"),
        None,
    )
    if bsdf is None:
        return None
    for candidate in names:
        for socket in bsdf.inputs:
            if socket.name == candidate:
                return socket
    return None


print("branch:", bpy.app.version_string)

body = tools.tool_add_body({"name": "SN_Corpo_Teste"})
print("add_body:", body["summary"])
obj = bpy.data.objects.get("SN_Corpo_Teste")
check("corpo existe", obj is not None and obj.type == "MESH", obj and obj.type)
check("malha continua densa", len(obj.data.polygons) > 500, len(obj.data.polygons))
check("sem primitivas soltas", body["data"]["polygons"] == len(obj.data.polygons))
check("uma malha, um material", len(obj.data.materials) == 1, obj.data.materials)
check("material de pele", obj.data.materials[0].name == "SN_Mat_Pele", obj.data.materials[0].name)
check("criou SN_Mat_Pele", body["data"]["material_created"] is True)
check("tris reportados", body["data"]["tris"] > 1000, body["data"]["tris"])

dims = [float(value) for value in obj.dimensions]
print("dimensions:", dims)
check("altura 1,75 m", abs(dims[2] - 1.75) < 0.01, dims[2])
check("ombros de corpo humano", 0.36 < dims[0] < 0.52, dims[0])
check("profundidade de corpo", 0.18 < dims[1] < 0.34, dims[1])

subsurface = bsdf_socket(obj, ("Subsurface Weight", "Subsurface"))
check("pele com subsurface", subsurface is not None and subsurface.default_value > 0.1,
      subsurface.default_value if subsurface else None)

landmarks = body["data"]["landmarks_m"]
check("bacia no meio do corpo", abs(landmarks["hips_m"][2] - 0.875) < 0.02, landmarks["hips_m"])
check("pescoço entre o peito e o topo",
      1.44 < landmarks["neck_top_m"][2] < landmarks["top_m"][2], landmarks["neck_top_m"])
check("base do rosto em 0,77", abs(landmarks["face_base_m"][2] - 1.352) < 0.002,
      landmarks["face_base_m"])
check("crânio no topo pedido", abs(landmarks["top_m"][2] - 1.75) < 0.002, landmarks["top_m"])
check("face_scale coerente com a altura", abs(body["data"]["face_scale"] - 1.076) < 0.005,
      body["data"]["face_scale"])
check("rosto sugerido termina no crânio",
      abs(landmarks["face_base_m"][2] + 0.37 * body["data"]["face_scale"] - 1.75) < 0.005,
      round(landmarks["face_base_m"][2] + 0.37 * body["data"]["face_scale"], 4))
check("gola do rosto pousa na linha dos ombros",
      abs(landmarks["face_base_m"][2]
          + tools.BODY_FACE_FLARE_FRACTION * 0.37 * body["data"]["face_scale"]
          - 0.824 * 1.75) < 0.02,
      round(landmarks["face_base_m"][2]
            + tools.BODY_FACE_FLARE_FRACTION * 0.37 * body["data"]["face_scale"], 4))
# O vale que o gate do crânio usa como base da cabeça é o MÍNIMO da descida da silhueta, e a
# descida tem de ser monotônica: com o passo proporcional (3,5% por banda = 3,78 mm nesta altura)
# o pescoço afinado da produção afina só 1,3 mm por banda e o passeio parava na bochecha — o mesmo
# corpo media base 0,125 m em vez de 0,108 m e a razão caía para 1,1992, "tubo, não calota"
# (.probe/mesh-quality/skull_walk.log). Prender aqui a ALTURA do vale e a do crânio é o que barra
# a regra voltar a apertar: as faixas têm 27 mm, então 1,559 e 1,586 são bandas diferentes.
craneo = tools._measure_skull(obj)
check("vale do pescoço medido no pescoço", abs(craneo["z_neck"] - 1.559) < 0.005,
      round(craneo["z_neck"], 4))
check("crânio mede a altura da calota", abs(craneo["rz"] - 0.096) < 0.005,
      round(craneo["rz"], 4))
check("o crânio é mais alto que largo", craneo["rz"] >= 0.8 * max(craneo["rx"], craneo["ry"]),
      (round(craneo["rx"], 4), round(craneo["ry"], 4), round(craneo["rz"], 4)))
check("punhos simétricos", abs(landmarks["wrist_L_m"][0] + landmarks["wrist_R_m"][0]) < 0.001,
      (landmarks["wrist_L_m"], landmarks["wrist_R_m"]))
check("pés no chão", abs(min(v.co.z for v in obj.data.vertices)) < 0.002,
      min(v.co.z for v in obj.data.vertices))
sole = [v.co for v in obj.data.vertices if v.co.z < 0.02]
check("calcanhar e ponta apoiam no chão",
      any(p.y > 0.02 for p in sole) and any(p.y < -0.10 for p in sole),
      (len(sole), round(min(p.y for p in sole), 3), round(max(p.y for p in sole), 3)))

normals = [polygon.normal for polygon in obj.data.polygons]
check("normais consistentes", all(len(n) == 3 for n in normals) and
      sum(1 for n in normals if n.length > 0.9) == len(normals), len(normals))
check("suave", all(polygon.use_smooth for polygon in obj.data.polygons))
check("sem modifiers pendurados", len(obj.modifiers) == 0, [m.type for m in obj.modifiers])

rig = tools.tool_add_armature({"type": "humanoid", "object": "SN_Corpo_Teste"})
print("rig:", rig["summary"])
armature = bpy.data.objects.get(rig["data"]["name"])
bones = {bone.name: bone for bone in armature.data.bones}
check("rig tem 20 ossos", len(bones) == 20, len(bones))
check("bacia na malha", abs(bones["hips"].head_local.z - 0.875) < 0.03,
      round(bones["hips"].head_local.z, 3))
check("ombro dentro do deltoide", 0.17 < abs(bones["upper_arm.L"].head_local.x) < 0.23,
      round(bones["upper_arm.L"].head_local.x, 3))
check("coxa dentro da coxa", 0.04 < abs(bones["thigh.L"].head_local.x) < 0.13,
      round(bones["thigh.L"].head_local.x, 3))
check("pescoço no pescoço", abs(bones["neck"].head_local.z - 1.435) < 0.03,
      round(bones["neck"].head_local.z, 3))
check("crânio coberto pelo osso da cabeça", bones["head"].tail_local.z < 1.75,
      round(bones["head"].tail_local.z, 3))

bound = tools.tool_bind_armature(
    {"armature": armature.name, "objects": ["SN_Corpo_Teste"], "mode": "auto"}
)
print("bind:", bound["summary"])
check("pesos automáticos no corpo", len(obj.vertex_groups) >= 8, len(obj.vertex_groups))
check("corpo vinculado ao rig", obj.parent == armature, obj.parent and obj.parent.name)

tools.tool_delete_object({"object": armature.name})
tools.tool_delete_object({"object": "SN_Corpo_Teste"})
for material in list(bpy.data.materials):
    if material.users == 0:
        bpy.data.materials.remove(material)

headless = tools.tool_add_body({"name": "SN_Corpo_Sem_Cabeca", "head": False, "height_m": 1.80})
print("headless:", headless["summary"])
body2 = bpy.data.objects.get("SN_Corpo_Sem_Cabeca")
check("pescoço é o topo", abs(body2.dimensions[2] - 1.80 * 0.86) < 0.02,
      round(body2.dimensions[2], 3))
check("avisa onde entra o rosto", "add_face" in headless["summary"], headless["summary"])
check("a sugestão de rosto aponta para o corpo",
      'add_face {"target":"SN_Corpo_Sem_Cabeca"}' in headless["summary"], headless["summary"])
check("números do encaixe medido vêm na sugestão",
      "1,391" in headless["summary"] and "scale 1.107" in headless["summary"],
      headless["summary"])
check("rosto sugerido fecha na altura anatômica",
      abs(headless["data"]["landmarks_m"]["face_base_m"][2]
          + 0.37 * headless["data"]["face_scale"] - 1.80) < 0.01,
      headless["data"]["landmarks_m"]["face_base_m"])
check("height_m na sugestão de rig", '"height_m":1.8' in headless["summary"],
      headless["summary"])

rig2 = tools.tool_add_armature(
    {"type": "humanoid", "object": "SN_Corpo_Sem_Cabeca", "height_m": 1.80}
)
armature2 = bpy.data.objects.get(rig2["data"]["name"])
bones2 = {bone.name: bone for bone in armature2.data.bones}
check("bacia anatômica sem cabeça", abs(bones2["hips"].head_local.z - 0.90) < 0.03,
      round(bones2["hips"].head_local.z, 3))
check("osso da cabeça sobre o pescoço", bones2["head"].head_local.z > 1.50,
      round(bones2["head"].head_local.z, 3))

placed = tools.tool_add_body(
    {"name": "SN_Corpo_Posto", "location_m": [1.0, 2.0, 0.5], "rotation_deg": [0.0, 0.0, 90.0],
     "skin_color": "#8D5B3B", "subdivision": 0}
)
print("posto:", placed["summary"])
body3 = bpy.data.objects.get("SN_Corpo_Posto")
check("pés no ponto informado", abs(body3.location.z - 0.5) < 1e-6, body3.location.z)
check("altura preservada", abs(body3.dimensions[2] - 1.75) < 0.01, round(body3.dimensions[2], 3))
check("landmark deslocado", abs(placed["data"]["landmarks_m"]["hips_m"][2] - 1.375) < 0.02,
      placed["data"]["landmarks_m"]["hips_m"])
check("rosto continua no eixo do corpo",
      abs(placed["data"]["landmarks_m"]["face_base_m"][0] - 1.0) < 0.001
      and abs(placed["data"]["landmarks_m"]["face_base_m"][1] - 2.0) < 0.001,
      placed["data"]["landmarks_m"]["face_base_m"])
check("90° gira o braço para +Y",
      abs(placed["data"]["landmarks_m"]["wrist_L_m"][0] - 1.053) < 0.01
      and abs(placed["data"]["landmarks_m"]["wrist_L_m"][1] - 2.196) < 0.01,
      placed["data"]["landmarks_m"]["wrist_L_m"])
check("subdivision 0 aceita", placed["data"]["subdivision"] == 0 and len(body3.data.polygons) > 100,
      len(body3.data.polygons))
check("tom de pele pedido", body3.data.materials[0].name == "SN_Mat_Pele",
      body3.data.materials[0].name)

digest = tools.tool_scene_digest({"include": ["objects"]})
entry = next(item for item in digest["data"]["objects"] if item["name"] == "SN_Corpo_Posto")
check("digest mostra a pele", entry["materials"] == ["SN_Mat_Pele"], entry["materials"])

before_errors = {obj.name for obj in bpy.data.objects}
expect_error("nome fora do padrão", "INVALID_PARAM", {"name": "Corpo"})
expect_error("altura baixa demais", "INVALID_PARAM", {"height_m": 0.1})
expect_error("altura alta demais", "INVALID_PARAM", {"height_m": 12.0})
expect_error("head não booleano", "INVALID_PARAM", {"head": "sim"})
expect_error("cor inválida", "INVALID_PARAM", {"skin_color": "moreno"})
expect_error("subdivision fora da faixa", "INVALID_PARAM", {"subdivision": 5})
expect_error("argumento desconhecido", "INVALID_PARAM", {"build": "magro"})
expect_error("nome repetido", "OBJECT_EXISTS", {"name": "SN_Corpo_Posto"})
expect_error("parent inexistente", "OBJECT_NOT_FOUND", {"name": "SN_Corpo_Orfao", "parent": "SN_Nada"})
leftover = sorted({obj.name for obj in bpy.data.objects} - before_errors)
check("nenhuma recusa deixa corpo órfão", leftover == [], leftover)

check("add_body no HANDLERS", "add_body" in tools.HANDLERS)
check("add_body é mutante", "add_body" in tools.MUTATING)
check(
    "add_body no manifest",
    any(
        schema["function"]["name"] == "add_body"
        for schema in tools.SCHEMAS
    ),
)

finished = True
print("RESULT", "FAIL" if failures else "PASS", failures)
bpy.ops.wm.quit_blender()
sys.exit(1 if failures else 0)
