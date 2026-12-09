import atexit
import os
import sys

import bpy
from mathutils import Vector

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


def world_points(obj):
    """Pontos já com os modificadores aplicados: sem isso a pose do osso não aparece."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    return [evaluated.matrix_world @ vertex.co for vertex in evaluated.data.vertices]


def relative_points(obj):
    origin = obj.matrix_world @ Vector((0.0, 0.0, 0.0))
    return [point - origin for point in world_points(obj)]


print("branch:", bpy.app.version_string)

body = tools.tool_add_body({"name": "SN_Corpo", "height_m": 1.75, "head": True})
print("add_body:", body["summary"])
top_m = body["data"]["landmarks_m"]["top_m"][2]

hair = tools.tool_add_hair({"target": "SN_Corpo"})
print("add_hair:", hair["summary"])
obj = bpy.data.objects.get("SN_Cabelo")
check("cabelo existe", obj is not None and obj.type == "MESH", obj and obj.type)
check("malha com faces", obj is not None and len(obj.data.polygons) > 1500, len(obj.data.polygons))
check("tris reportados", hair["data"]["tris"] > 3000, hair["data"]["tris"])
check("um material só", len(obj.data.materials) == 1, obj.data.materials)
check("material de cabelo", obj.data.materials[0].name == "SN_Mat_Cabelo", obj.data.materials[0].name)
check("criou SN_Mat_Cabelo", hair["data"]["material_created"] is True)
check(
    "preset hair anisotrópico",
    obj.data.materials[0].get("meshloom_preset") == "hair"
    and float(obj.data.materials[0].get("meshloom_anisotropic", 0)) > 0.3,
    obj.data.materials[0].get("meshloom_anisotropic"),
)
check("cor padrão", hair["data"]["color"] == "#2A2118", hair["data"]["color"])
check("target registrado", hair["data"]["target"] == "SN_Corpo")
check("sem osso (corpo sem rig)", hair["data"]["bone"] is None, hair["data"]["bone"])

box = hair["data"]["bounds_m"]
print("bounds:", box)
print("skull:", hair["data"]["skull_m"])
check("cabelo acima do topo do crânio", box["max"][2] > top_m, box["max"][2])
check(
    "sem champignon de 10 cm",
    box["max"][2] - top_m < 0.05,
    round(box["max"][2] - top_m, 4),
)
check(
    "ponta caiu com o comprimento pedido",
    0.25 < top_m - box["min"][2] < 0.60,
    round(top_m - box["min"][2], 4),
)

body_dims = bpy.data.objects["SN_Corpo"].dimensions
width = box["max"][0] - box["min"][0]
check("cabelo não mais largo que os ombros", width < body_dims[0], (width, body_dims[0]))
check("cabelo mais largo que o crânio pelado", width > 0.14, width)

rels = relative_points(obj)
rx = hair["data"]["skull_m"]["radius_m"][0]
ry = hair["data"]["skull_m"]["radius_m"][1]
rz = hair["data"]["skull_m"]["radius_m"][2]
face_zone = [point for point in rels if point.y < -0.55 * ry and point.z < 0.05 * rz]
check("nada de cabelo sobre a cara", not face_zone, len(face_zone))
crown = [point for point in rels if point.z > 0.75 * rz]
check("coroa coberta", len(crown) > 40, len(crown))
strip = [point for point in rels if abs(point.x) < 0.35 * rx and point.y < -0.5 * ry]
front_lowest = min((point.z for point in strip), default=None)
check(
    "linha do cabelo acima do meio da testa",
    bool(strip) and front_lowest is not None and front_lowest > 0.30 * rz,
    (round(front_lowest, 4) if front_lowest is not None else None, round(0.30 * rz, 4)),
)

check("filiado ao corpo", obj.parent is not None and obj.parent.name == "SN_Corpo", obj.parent)
check(
    "parent inverse identidade (herda a transformação do alvo)",
    all(abs(obj.matrix_parent_inverse[i][j] - (1.0 if i == j else 0.0)) < 1e-6 for i in range(3) for j in range(3)),
)
check("sem modificador sobrando", len(obj.modifiers) == 0, [m.type for m in obj.modifiers])

digest = tools.tool_scene_digest({"include": ["objects"]})
entry = next((item for item in digest["data"]["objects"] if item["name"] == "SN_Cabelo"), None)
check("cabelo aparece no digest", entry is not None and entry["materials"] == ["SN_Mat_Cabelo"], entry)

# comprimento: 0 = calota, 0,9 m = cabelo comprido
tools.tool_delete_object({"object": "SN_Cabelo"})
short = tools.tool_add_hair({"name": "SN_Cabelo_Curto", "target": "SN_Corpo", "length_m": 0.0})
long = tools.tool_add_hair({"name": "SN_Cabelo_Long", "target": "SN_Corpo", "length_m": 0.9})
short_drop = short["data"]["landmarks_m"]["hair_top_m"][2] - short["data"]["bounds_m"]["min"][2]
long_drop = long["data"]["landmarks_m"]["hair_top_m"][2] - long["data"]["bounds_m"]["min"][2]
print("drops:", round(short_drop, 4), round(long_drop, 4))
check("calota quase não desce", short_drop < 0.20, short_drop)
check("0,9 m desce quase 0,9 m", 0.65 < long_drop < 1.05, long_drop)
tools.tool_delete_object({"object": "SN_Cabelo_Curto"})
tools.tool_delete_object({"object": "SN_Cabelo_Long"})

# coverage: linha do cabelo alta (cabelo ralo) para acima da nuca
low_cover = tools.tool_add_hair({"name": "SN_Cabelo_Ralo", "target": "SN_Corpo", "coverage": 0.35, "length_m": 0.0})
full_cover = tools.tool_add_hair({"name": "SN_Cabelo_Cheio", "target": "SN_Corpo", "coverage": 1.0, "length_m": 0.0})
check(
    "coverage 0,35 para mais acima que 1,0",
    low_cover["data"]["bounds_m"]["min"][2] > full_cover["data"]["bounds_m"]["min"][2],
    (low_cover["data"]["bounds_m"]["min"][2], full_cover["data"]["bounds_m"]["min"][2]),
)
tools.tool_delete_object({"object": "SN_Cabelo_Ralo"})
tools.tool_delete_object({"object": "SN_Cabelo_Cheio"})

# volume: cabelo cacheado/afro sai do crânio
flat = tools.tool_add_hair({"name": "SN_Cabelo_Rente", "target": "SN_Corpo", "volume": 0.0})
puffy = tools.tool_add_hair({"name": "SN_Cabelo_Afro", "target": "SN_Corpo", "volume": 0.8})
flat_width = flat["data"]["bounds_m"]["max"][0] - flat["data"]["bounds_m"]["min"][0]
puffy_width = puffy["data"]["bounds_m"]["max"][0] - puffy["data"]["bounds_m"]["min"][0]
check("volume 0,8 é mais largo que volume 0", puffy_width > flat_width * 1.15, (flat_width, puffy_width))
check(
    "afro não encosta no chão",
    puffy["data"]["bounds_m"]["min"][2] > 1.0,
    puffy["data"]["bounds_m"]["min"][2],
)
tools.tool_delete_object({"object": "SN_Cabelo_Rente"})
tools.tool_delete_object({"object": "SN_Cabelo_Afro"})

# mechas: mais strands = mais colunas de malha
few = tools.tool_add_hair({"name": "SN_Cabelo_Poucas", "target": "SN_Corpo", "strands": 6, "length_m": 0.2})
many = tools.tool_add_hair({"name": "SN_Cabelo_Muitas", "target": "SN_Corpo", "strands": 60, "curl": 0.9, "length_m": 0.2})
check("6 mechas tem menos vértices que 60", few["data"]["vertices"] < many["data"]["vertices"] * 0.6,
      (few["data"]["vertices"], many["data"]["vertices"]))
tools.tool_delete_object({"object": "SN_Cabelo_Poucas"})
tools.tool_delete_object({"object": "SN_Cabelo_Muitas"})

# partição: a risca muda a malha, sem mudar o número de vértices
center_part = tools.tool_add_hair({"name": "SN_Cabelo_Centro", "target": "SN_Corpo", "part": "center"})
left_part = tools.tool_add_hair({"name": "SN_Cabelo_Lado", "target": "SN_Corpo", "part": "left"})
check("part aceita", left_part["data"]["part"] == "left", left_part["data"]["part"])
same_shape = center_part["data"]["vertices"] == left_part["data"]["vertices"]
mesh_a = [tuple(round(value, 5) for value in vertex.co) for vertex in bpy.data.objects["SN_Cabelo_Centro"].data.vertices]
mesh_b = [tuple(round(value, 5) for value in vertex.co) for vertex in bpy.data.objects["SN_Cabelo_Lado"].data.vertices]
check("partição desloca a malha", same_shape and mesh_a != mesh_b, same_shape)
tools.tool_delete_object({"object": "SN_Cabelo_Centro"})
tools.tool_delete_object({"object": "SN_Cabelo_Lado"})

# cor: reaproveita SN_Mat_Cabelo em vez de duplicar material
ruivo = tools.tool_add_hair({"name": "SN_Cabelo_Ruivo", "target": "SN_Corpo", "color": "#B87A3A"})
copies = [mat for mat in bpy.data.materials if mat.name.startswith("SN_Mat_Cabelo")]
check("material de cabelo único", len(copies) == 1, [mat.name for mat in copies])
check("retint reportado", ruivo["data"]["material_retint"] == "#B87A3A", ruivo["data"]["material_retint"])
check("cor aplicada no material", copies[0].get("meshloom_base_color") == "#B87A3A",
      copies[0].get("meshloom_base_color"))
check("cabelo ruivo usa o material único",
      bpy.data.objects["SN_Cabelo_Ruivo"].data.materials[0].name == "SN_Mat_Cabelo")
tools.tool_delete_object({"object": "SN_Cabelo_Ruivo"})

# rig: o cabelo segue o osso da cabeça
tools.tool_add_armature({"name": "SN_Rig", "type": "humanoid", "object": "SN_Corpo"})
tools.tool_bind_armature({"armature": "SN_Rig", "objects": ["SN_Corpo"], "mode": "auto"})
rigged = tools.tool_add_hair({"name": "SN_Cabelo_Rig", "target": "SN_Corpo", "length_m": 0.35})
check("achou o osso da cabeça", rigged["data"]["bone"] == "head", rigged["data"]["bone"])
hair_obj = bpy.data.objects["SN_Cabelo_Rig"]
check("modificador de armadura no cabelo", any(m.type == "ARMATURE" for m in hair_obj.modifiers),
      [m.type for m in hair_obj.modifiers])
check("grupo de vértices do osso", [g.name for g in hair_obj.vertex_groups] == ["head"],
      [g.name for g in hair_obj.vertex_groups])
check("cabelo rigado filho da armadura", hair_obj.parent is not None and hair_obj.parent.type == "ARMATURE",
      hair_obj.parent and hair_obj.parent.name)
def mean_shift(points_a, points_b):
    """Deslocamento médio por vértice: é o que a deformação do osso produz, não uma ponta só."""
    return sum((a - b).length for a, b in zip(points_a, points_b)) / len(points_a)


rest_points = world_points(hair_obj)
tools.tool_pose_bone(
    {
        "armature": "SN_Rig",
        "poses": [{"bone": "head", "frame": 1, "rotation_deg": [0, 45, 0]}],
        "keyframe": False,
    }
)
bpy.context.view_layer.update()
posed_points = world_points(hair_obj)
moved = mean_shift(rest_points, posed_points)
check("girar a cabeça 45° leva o cabelo", moved > 0.02, round(moved, 4))
tools.tool_pose_bone({"armature": "SN_Rig", "clear": True})
bpy.context.view_layer.update()
back = mean_shift(rest_points, world_points(hair_obj))
check("o cabelo volta com o reset da pose", back < 0.001, round(back, 5))
tools.tool_delete_object({"object": "SN_Cabelo_Rig"})
tools.tool_delete_object({"object": "SN_Rig"})

# rosto CC0: o cabelo casa no busto de add_face na escala pedida
face = tools.tool_add_face({"name": "SN_Face", "location_m": [0.0, 0.0, 0.0], "scale": 1.0})
print("add_face:", face["summary"])
face_obj = bpy.data.objects["SN_Face"]
face_top = max((face_obj.matrix_world @ Vector(corner)).z for corner in face_obj.bound_box)
on_face = tools.tool_add_hair(
    {"name": "SN_Cabelo_Face", "target": "SN_Face", "length_m": 0.45, "curl": 0.5, "strands": 34}
)
face_hair = bpy.data.objects["SN_Cabelo_Face"]
face_points = world_points(face_hair)
zs = [point.z for point in face_points]
check("cabelo no rosto encosta no topo da cabeça", abs(max(zs) - face_top) < 0.03, (round(max(zs), 4), round(face_top, 4)))
check("cabelo do rosto desce 0,45 m", 0.30 < max(zs) - min(zs) < 0.75, round(max(zs) - min(zs), 4))
check("filiado ao rosto", face_hair.parent is not None and face_hair.parent.name == "SN_Face", face_hair.parent)
face_rels = relative_points(face_hair)
face_ry = on_face["data"]["skull_m"]["radius_m"][1]
face_rz = on_face["data"]["skull_m"]["radius_m"][2]
covering = [point for point in face_rels if point.y < -0.55 * face_ry and point.z < 0.05 * face_rz]
check("rosto continua descoberto", not covering, len(covering))
check("cabelo do rosto tem volume", min(face_hair.dimensions) > 0.05, [round(value, 3) for value in face_hair.dimensions])
tools.tool_delete_object({"object": "SN_Cabelo_Face"})
tools.tool_delete_object({"object": "SN_Face"})

before_errors = {obj.name for obj in bpy.data.objects}
before_materials = {mat.name for mat in bpy.data.materials}
expect_error("target ausente", "INVALID_PARAM", lambda: tools.tool_add_hair({"length_m": 0.3}))
expect_error("target vazio", "INVALID_PARAM", lambda: tools.tool_add_hair({"target": "  "}))
expect_error("target inexistente", "OBJECT_NOT_FOUND", lambda: tools.tool_add_hair({"target": "SN_Nada"}))
expect_error("argumento desconhecido", "INVALID_PARAM", lambda: tools.tool_add_hair({"target": "SN_Corpo", "style": "coque"}))
expect_error("nome fora do padrão", "INVALID_PARAM", lambda: tools.tool_add_hair({"target": "SN_Corpo", "name": "Cabelo"}))
expect_error("comprimento alto demais", "INVALID_PARAM", lambda: tools.tool_add_hair({"target": "SN_Corpo", "length_m": 3.0}))
expect_error("coverage rala demais", "INVALID_PARAM", lambda: tools.tool_add_hair({"target": "SN_Corpo", "coverage": 0.1}))
expect_error("volume fora da faixa", "INVALID_PARAM", lambda: tools.tool_add_hair({"target": "SN_Corpo", "volume": 1.5}))
expect_error("curl texto", "INVALID_PARAM", lambda: tools.tool_add_hair({"target": "SN_Corpo", "curl": "muito"}))
expect_error("strands fora da faixa", "INVALID_PARAM", lambda: tools.tool_add_hair({"target": "SN_Corpo", "strands": 300}))
expect_error("part inexistente", "INVALID_PARAM", lambda: tools.tool_add_hair({"target": "SN_Corpo", "part": "meio"}))
expect_error("cor inválida", "INVALID_PARAM", lambda: tools.tool_add_hair({"target": "SN_Corpo", "color": "ruivo"}))

tools.tool_add_hair({"name": "SN_Cabelo_Repetido", "target": "SN_Corpo"})
expect_error("nome repetido", "OBJECT_EXISTS", lambda: tools.tool_add_hair({"name": "SN_Cabelo_Repetido", "target": "SN_Corpo"}))
tools.tool_delete_object({"object": "SN_Cabelo_Repetido"})

tools.tool_add_camera({"name": "SN_Cam_Cabelo", "location_m": [2.0, -2.0, 1.6]})
expect_error("target que não é malha", "UNSUPPORTED", lambda: tools.tool_add_hair({"target": "SN_Cam_Cabelo"}))
tools.tool_delete_object({"object": "SN_Cam_Cabelo"})

tools.tool_add_primitive(
    {"type": "cube", "name": "SN_Caixa", "dimensions_m": [0.4, 0.4, 0.4], "location_m": [3.0, 0.0, 0.2]}
)
expect_error("caixa não tem crânio", "HEAD_NOT_FOUND", lambda: tools.tool_add_hair({"target": "SN_Caixa"}))
tools.tool_add_body({"name": "SN_Corpo_Sem_Cabeca", "height_m": 1.7, "head": False, "location_m": [5.0, 0.0, 0.0]})
expect_error("pescoço sem cabeça", "HEAD_NOT_FOUND", lambda: tools.tool_add_hair({"target": "SN_Corpo_Sem_Cabeca"}))
tools.tool_delete_object({"object": "SN_Caixa"})
tools.tool_delete_object({"object": "SN_Corpo_Sem_Cabeca"})

leftover = sorted({obj.name for obj in bpy.data.objects} - before_errors)
check("nenhuma recusa deixa objeto órfão", leftover == [], leftover)
check("nenhuma recusa deixa material órfão", sorted({mat.name for mat in bpy.data.materials} - before_materials) == [],
      sorted({mat.name for mat in bpy.data.materials} - before_materials))

check("add_hair no HANDLERS", "add_hair" in tools.HANDLERS)
check("add_hair é mutante", "add_hair" in tools.MUTATING)
schema = next((item for item in tools.SCHEMAS if item["function"]["name"] == "add_hair"), None)
check("add_hair no manifest", schema is not None)
check("add_hair em tool_names", "add_hair" in tools.tool_names(), len(tools.tool_names()))
check("target obrigatório", schema["function"]["parameters"].get("required") == ["target"],
      schema["function"]["parameters"].get("required"))
check("schema fecha propriedades extras", schema["function"]["parameters"]["additionalProperties"] is False)
check("schema cobre todos os argumentos", set(schema["function"]["parameters"]["properties"]) == {
    "name", "target", "length_m", "coverage", "volume", "curl", "strands", "part", "color",
}, sorted(schema["function"]["parameters"]["properties"]))

finished = True
print("RESULT", "FAIL" if failures else "PASS", failures)
bpy.ops.wm.quit_blender()
sys.exit(1 if failures else 0)
