import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from meshloom_addon import tools

failures = []


def check(label, condition, detail=""):
    print(("PASS" if condition else "FAIL"), label, detail)
    if not condition:
        failures.append(label)


def expect_error(label, code, fn, args):
    try:
        fn(args)
    except tools.ToolError as err:
        check(label, err.code == code, f"{err.code}: {err.message}")
    else:
        check(label, False, "nenhum erro")


print("branch:", bpy.app.version_string)

tools.tool_add_primitive(
    {
        "type": "cube",
        "name": "SN_MatTest_Base",
        "dimensions_m": [0.5, 0.5, 0.5],
        "location_m": [0, 0, 0.25],
    }
)

fabric = tools.tool_create_material(
    {
        "name": "SN_Mat_Tecido",
        "base_color": "#3A6EA5",
        "preset": "fabric",
        "roughness": 0.88,
    }
)
print("fabric:", fabric["summary"])
check("fabric texture noise", fabric["data"]["texture"] == "noise", fabric["data"]["texture"])
check("fabric color", fabric["data"]["base_color"] == "#3A6EA5", fabric["data"]["base_color"])
mat = bpy.data.materials.get("SN_Mat_Tecido")
check("fabric principled", mat is not None and mat.use_nodes)
check(
    "fabric bump node",
    mat is not None and any(node.type == "BUMP" for node in mat.node_tree.nodes),
)

assign = tools.tool_assign_material(
    {"object": "SN_MatTest_Base", "material": "SN_Mat_Tecido"}
)
print("assign:", assign["summary"])
cube = bpy.data.objects["SN_MatTest_Base"]
check("material slot", [slot.material.name for slot in cube.material_slots] == ["SN_Mat_Tecido"])
check("all faces assigned", all(poly.material_index == 0 for poly in cube.data.polygons))

wood = tools.tool_create_material(
    {
        "name": "SN_Mat_Madeira_Teste",
        "base_color": "#8B5A2B",
        "preset": "wood",
        "texture": "wave",
        "texture_scale": 5,
        "bump_strength": 0.2,
    }
)
print("wood:", wood["summary"])
check("wood texture wave", wood["data"]["texture"] == "wave", wood["data"]["texture"])
check(
    "wood mix node",
    any(
        node.type in {"MIX_RGB", "MIX"}
        for node in bpy.data.materials["SN_Mat_Madeira_Teste"].node_tree.nodes
    ),
)

top = tools.tool_assign_material(
    {
        "object": "SN_MatTest_Base",
        "material": "SN_Mat_Madeira_Teste",
        "faces": {"normal": [0, 0, 1], "tolerance_deg": 5},
    }
)
print("top:", top["summary"])
check("top face count", top["data"]["faces_assigned"] == 1, top["data"]["faces_assigned"])
check("two slots", len(cube.material_slots) == 2, len(cube.material_slots))
top_index = next(
    poly.material_index for poly in cube.data.polygons if poly.normal.z > 0.9
)
check("top face material index", top_index == 1, top_index)
per_face = [slot.material.name for slot in cube.material_slots]
check("cube slots names", per_face == ["SN_Mat_Tecido", "SN_Mat_Madeira_Teste"], per_face)

digest = tools.tool_scene_digest({"include": ["objects", "materials"]})
details = {item["name"]: item for item in digest["data"]["material_details"]}
check("digest has materials", set(details) == {"SN_Mat_Tecido", "SN_Mat_Madeira_Teste"}, sorted(details))
check(
    "digest material users",
    details["SN_Mat_Tecido"]["users"] == 1,
    details["SN_Mat_Tecido"]["users"],
)
object_entry = next(
    item for item in digest["data"]["objects"] if item["name"] == "SN_MatTest_Base"
)
check(
    "digest object materials",
    object_entry["materials"] == ["SN_Mat_Tecido", "SN_Mat_Madeira_Teste"],
    object_entry["materials"],
)

uv = tools.tool_uv_unwrap({"object": "SN_MatTest_Base", "mode": "smart", "margin": 0.02})
print("uv:", uv["summary"])
check("uv layer", len(cube.data.uv_layers) == 1, len(cube.data.uv_layers))
check("uv data", uv["data"]["uv_layers"] == [cube.data.uv_layers[0].name], uv["data"]["uv_layers"])
check("uv reporta o mesh no diff", uv["changed"]["modified"] == [cube.name], uv["changed"])

image_path = os.path.join(tempfile.gettempdir(), "meshloom_test_texture.png")
image = bpy.data.images.new("MeshloomTestTexture", 8, 8)
image.pixels = [0.8, 0.3, 0.2, 1.0] * (8 * 8)
image.filepath_raw = image_path
image.file_format = "PNG"
image.save()
image_material = tools.tool_create_material(
    {
        "name": "SN_Mat_Imagem_Teste",
        "base_color": "#FFFFFF",
        "preset": "custom",
        "texture": "image",
        "image_path": image_path,
    }
)
print("image:", image_material["summary"])
check("image texture", image_material["data"]["texture"] == "image", image_material["data"])
check("image stored", image_material["data"].get("image") == "meshloom_test_texture.png", image_material["data"].get("image"))
loaded = bpy.data.materials["SN_Mat_Imagem_Teste"].node_tree.nodes
check("image node", any(node.type == "TEX_IMAGE" and node.image for node in loaded))

expect_error(
    "invalid material name",
    "INVALID_PARAM",
    tools.tool_create_material,
    {"name": "Madeira", "base_color": "#FFFFFF"},
)
expect_error(
    "invalid color",
    "INVALID_PARAM",
    tools.tool_create_material,
    {"name": "SN_Mat_Cor_Invalida", "base_color": "azul"},
)
expect_error(
    "image without path",
    "INVALID_PARAM",
    tools.tool_create_material,
    {"name": "SN_Mat_Sem_Imagem", "base_color": "#FFFFFF", "texture": "image"},
)
expect_error(
    "image missing file",
    "INVALID_PARAM",
    tools.tool_create_material,
    {
        "name": "SN_Mat_Arquivo_Inexistente",
        "base_color": "#FFFFFF",
        "texture": "image",
        "image_path": os.path.join(tempfile.gettempdir(), "nao_existe_meshloom.png"),
    },
)
bpy.data.materials.new("SN_Mat_Importado")
expect_error(
    "material que veio de fora não é sobrescrito",
    "MATERIAL_EXISTS",
    tools.tool_create_material,
    {"name": "SN_Mat_Importado", "base_color": "#000000"},
)
expect_error(
    "missing material",
    "MATERIAL_NOT_FOUND",
    tools.tool_assign_material,
    {"object": "SN_MatTest_Base", "material": "SN_Mat_Nao_Existe"},
)
try:
    tools.tool_assign_material({"material": "SN_MatTest_Base"})
    check("object e material trocados", False, "nenhum erro")
except tools.ToolError as error:
    check(
        "object e material trocados",
        error.code == "INVALID_PARAM"
        and "trocados" in error.message
        and '"object": "SN_MatTest_Base"' in error.hint,
        f"{error.code}: {error.message} | {error.hint}",
    )
try:
    tools.tool_assign_material({"object": "SN_MatTest_Base", "material": "SN_MatTest_Base"})
    check("objeto passado como material", False, "nenhum erro")
except tools.ToolError as error:
    check(
        "objeto passado como material",
        error.code == "INVALID_PARAM" and "não um material" in error.message,
        f"{error.code}: {error.message}",
    )
try:
    tools.tool_assign_material({"material": "material_default"})
    check("material sem objeto", False, "nenhum erro")
except tools.ToolError as error:
    check(
        "material sem objeto",
        error.code == "INVALID_PARAM"
        and "Falta object" in error.message
        and "SN_MatTest_Base" in error.hint,
        f"{error.code}: {error.message} | {error.hint}",
    )
expect_error(
    "empty face selection",
    "EMPTY_SELECTION",
    tools.tool_assign_material,
    {
        "object": "SN_MatTest_Base",
        "material": "SN_Mat_Tecido",
        "faces": {"normal": [1, 0, 0], "tolerance_deg": 1, "bbox_min": [9, 9, 9], "bbox_max": [9.1, 9.1, 9.1]},
    },
)
try:
    shading = tools.tool_set_shading({"mode": "material"})
    print("PASS shading applied:", shading["summary"])
except tools.ToolError as err:
    check("shading without viewport", err.code == "CONTEXT_LOST", err.code)
expect_error(
    "invalid shading",
    "INVALID_PARAM",
    tools.tool_set_shading,
    {"mode": "clay"},
)

def bsdf_socket(material, names):
    bsdf = next(
        node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED"
    )
    for name in names:
        socket = bsdf.inputs.get(name)
        if socket is not None:
            return socket
    return None


skin = tools.tool_create_material(
    {"name": "SN_Mat_Pele_Teste", "base_color": "#E0B8A8", "preset": "skin"}
)
print("skin:", skin["summary"])
skin_mat = bpy.data.materials["SN_Mat_Pele_Teste"]
check("skin preset", skin["data"]["preset"] == "skin", skin["data"]["preset"])
check("skin subsurface reportado", skin["data"].get("subsurface") == 0.28, skin["data"])
check(
    "skin subsurface no bsdf",
    bsdf_socket(skin_mat, ("Subsurface Weight", "Subsurface")).default_value > 0.2,
)
check(
    "skin radius em metros",
    tuple(round(v, 4) for v in bsdf_socket(
        skin_mat, ("Subsurface Radius",)
    ).default_value) == (0.014, 0.005, 0.003),
    list(bsdf_socket(skin_mat, ("Subsurface Radius",)).default_value),
)
check(
    "skin escala de subsurface 1",
    bsdf_socket(skin_mat, ("Subsurface Scale",)).default_value == 1.0,
)
check(
    "skin liga cor por um mix procedural",
    any(node.type in {"MIX_RGB", "MIX"} for node in skin_mat.node_tree.nodes)
    and bsdf_socket(skin_mat, ("Base Color",)).is_linked,
    [node.type for node in skin_mat.node_tree.nodes],
)
check(
    "skin tem dois noises (mancha larga + poros)",
    sum(1 for node in skin_mat.node_tree.nodes if node.type == "TEX_NOISE") == 2,
    [node.type for node in skin_mat.node_tree.nodes],
)
check(
    "skin liga roughness em vez de deixar fixa",
    bsdf_socket(skin_mat, ("Roughness",)).is_linked,
)
pore_bump = next(
    node for node in skin_mat.node_tree.nodes if node.type == "BUMP"
)
check(
    "skin bump em milímetro",
    abs(pore_bump.inputs["Distance"].default_value - 0.0012) < 1e-6,
    pore_bump.inputs["Distance"].default_value,
)
check("skin summary diz pele procedural", "pele procedural" in skin["summary"], skin["summary"])

hair = tools.tool_create_material(
    {"name": "SN_Mat_Cabelo_Teste", "base_color": "#1A1210", "preset": "hair"}
)
print("hair:", hair["summary"])
hair_mat = bpy.data.materials["SN_Mat_Cabelo_Teste"]
check("hair preset", hair["data"]["preset"] == "hair", hair["data"]["preset"])
check(
    "hair anisotropic no bsdf",
    bsdf_socket(hair_mat, ("Anisotropic",)).default_value > 0.5,
)
check(
    "hair coat no bsdf",
    bsdf_socket(hair_mat, ("Coat Weight",)).default_value > 0.3,
)
check(
    "hair tem wave de fios",
    any(node.type == "TEX_WAVE" for node in hair_mat.node_tree.nodes),
    [node.type for node in hair_mat.node_tree.nodes],
)
check("hair summary diz cabelo procedural", "cabelo procedural" in hair["summary"], hair["summary"])

# O preset não é a única porta: um custom ainda pode pedir subsurface explicitamente
# e uma imagem continua mandando na cor (o detalhe procedural não a atropela).
tuned = tools.tool_create_material(
    {"name": "SN_Mat_Pele_Tuning", "base_color": "#F5DEB4", "preset": "custom", "subsurface": 0.18}
)
check(
    "custom aceita subsurface explícito",
    tuned["data"].get("subsurface") == 0.18,
    tuned["data"],
)
skin_on_image = tools.tool_create_material(
    {
        "name": "SN_Mat_Pele_Imagem",
        "base_color": "#E0B8A8",
        "preset": "skin",
        "texture": "image",
        "image_path": image_path,
    }
)
image_bsdf = next(
    node for node in bpy.data.materials["SN_Mat_Pele_Imagem"].node_tree.nodes
    if node.type == "BSDF_PRINCIPLED"
)
check(
    "skin com imagem não desliga a imagem",
    image_bsdf.inputs["Base Color"].is_linked
    and sum(1 for node in bpy.data.materials["SN_Mat_Pele_Imagem"].node_tree.nodes if node.type == "TEX_IMAGE") == 1,
    skin_on_image["summary"],
)

expect_error(
    "preset invalido segue INVALID_PARAM",
    "INVALID_PARAM",
    tools.tool_create_material,
    {"name": "SN_Mat_Preset_Burrado", "base_color": "#FFFFFF", "preset": "pele"},
)

# Textura baixada sai na cor pedida, já nos pixels; a imagem do usuário nunca muda de cor.
state = tempfile.mkdtemp(prefix="meshloom-cor-")
os.environ["MESHLOOM_STATE_DIR"] = state
os.makedirs(os.path.join(state, "textures"))
wood = os.path.join(state, "textures", "oak_diff_1k.png")
source = bpy.data.images.new("MeshloomMadeira", 8, 8)
source.pixels = ([0.8, 0.7, 0.5, 1.0] * 4 + [0.5, 0.4, 0.3, 1.0] * 4) * 8
source.filepath_raw, source.file_format = wood, "PNG"
source.save()


def painted(name, color, path):
    out = tools.tool_create_material({"name": name, "base_color": color, "preset": "wood", "texture": "image", "image_path": path})
    image = next(n.image for n in bpy.data.materials[name].node_tree.nodes if n.type == "TEX_IMAGE")
    pixels = list(image.pixels)
    linear = [[tools._hex_to_linear("#" + f"{round(v * 255):02X}" * 3)[0] for v in pixels[c::4]] for c in range(3)]
    return out["summary"], image, [sum(c) / len(c) for c in linear], pixels


wanted = tools._hex_to_linear("#5B7B82")[:3]
text, image, mean, pixels = painted("SN_Mat_Tingida", "#5B7B82", wood)
check("textura baixada fica na cor pedida", max(abs(a - b) for a, b in zip(mean, wanted)) < 0.02 and "já na cor pedida" in text, (mean, wanted, text))
check("e o desenho dela continua", max(pixels[0::4]) - min(pixels[0::4]) > 0.1)
check("a imagem vai dentro do projeto", image.packed_file is not None)
check("mesma cor de novo não duplica a imagem", painted("SN_Mat_Tingida2", "#5B7B82", wood)[1] == image)
text, image, _, _ = painted("SN_Mat_Original", "#FFFFFF", wood)
check("branco mantém a cor da textura", image.filepath and "dela mesma" in text, text)
text, image, _, _ = painted("SN_Mat_Foto", "#5B7B82", image_path)
check("imagem do usuário não muda de cor", bpy.path.abspath(image.filepath) == image_path and "dela mesma" in text, text)

nodes = bpy.data.materials["SN_Mat_Tingida"].node_tree.nodes
bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
check("relevo do preset vale na imagem", bsdf.inputs["Normal"].is_linked and not any(n.type == "MAPPING" for n in nodes))
tools.tool_create_material({"name": "SN_Mat_Escala", "base_color": "#5B7B82", "preset": "fabric", "texture": "image", "image_path": wood, "texture_scale": 5, "bump_strength": 0, "sheen": 0.5})
nodes = bpy.data.materials["SN_Mat_Escala"].node_tree.nodes
bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
grow = next(n for n in nodes if n.type == "MAPPING")
check("escala e relevo pedidos valem na imagem", abs(grow.inputs["Scale"].default_value[0] - 5) < 1e-5 and not bsdf.inputs["Normal"].is_linked)
tint = list(bsdf.inputs["Sheen Tint"].default_value)[:3]
check("penugem na cor do tecido, e não branca", tint[0] < tint[1] < tint[2] < 0.6, tint)

# A mesma ação em várias peças, e o material que muda depois de aplicado.
H = tools.HANDLERS
pieces = [f"SN_Lote_{i}" for i in range(4)]
for i, piece in enumerate(pieces):
    tools.tool_add_primitive({"type": "cube", "name": piece, "dimensions_m": [0.2, 0.2, 0.2], "location_m": [i, 9, 0.1]})
out = H["uv_unwrap"]({"object": pieces, "mode": "cube"})
check("UV de várias peças numa chamada", sorted(out["changed"]["modified"]) == pieces and out["data"]["objects"] == pieces, out["summary"])
out = H["assign_material"]({"object": pieces, "material": "SN_Mat_Escala"})
worn = lambda: {p: [m.name for m in bpy.data.objects[p].data.materials] for p in pieces}
check("material em várias peças numa chamada", all(v == ["SN_Mat_Escala"] for v in worn().values()) and set(pieces) <= set(out["changed"]["modified"]), out["summary"])
out = H["uv_unwrap"]({"object": '["SN_Lote_0", "SN_Lote_1"]'})
check("lista mandada como texto também vale", out["data"]["objects"] == pieces[:2], out["summary"])
expect_error("nome errado na lista não muda nenhuma", "OBJECT_NOT_FOUND", H["assign_material"], {"object": [pieces[0], "SN_Nao_Ha"], "material": "SN_Mat_Tingida"})
check("nenhuma mesmo", worn()[pieces[0]] == ["SN_Mat_Escala"], worn())
expect_error("lista vazia é recusada", "INVALID_PARAM", H["uv_unwrap"], {"object": []})
count = len(bpy.data.materials)
out = tools.tool_create_material({"name": "SN_Mat_Escala", "base_color": "#3B2416", "preset": "wood", "texture": "none"})
remade = bpy.data.materials["SN_Mat_Escala"]
check("o mesmo nome refaz o material nas peças que o usam", "refeito" in out["summary"] and sorted(out["changed"]["modified"]) == pieces and len(bpy.data.materials) == count, out["summary"])
check("sem resto do antigo", remade["meshloom_base_color"] == "#3B2416" and "meshloom_image" not in remade and not any(n.type == "TEX_IMAGE" for n in remade.node_tree.nodes))

print("RESULT", "FAIL" if failures else "PASS", failures)
bpy.ops.wm.quit_blender()
sys.exit(1 if failures else 0)
