"""Ferramentas de modelagem: forma por perfil, booleana, faces, cópias e exportação."""

import json
import math
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["MESHLOOM_STATE_DIR"] = tempfile.mkdtemp(prefix="meshloom-test-")

from meshloom_addon import modeling, scene, tools

failures = []


def check(label, condition, detail=""):
    print("PASS" if condition else "FAIL", label, detail)
    if not condition:
        failures.append(label)


def near(a, b, tol=1e-3):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def expect_error(label, code, call, says=""):
    count = len(bpy.data.objects)
    try:
        call()
        check(label, False, "nenhum erro")
    except tools.ToolError as error:
        text = f"{error.message} {error.hint}"
        check(label, error.code == code and says in text, f"{error.code}: {text}")
    check(label + " (cena intacta)", len(bpy.data.objects) == count)


def shape(**args):
    return tools.HANDLERS["add_shape"](args)["data"]


def dims(name):
    bpy.context.view_layer.update()
    return tuple(bpy.data.objects[name].dimensions)


def main():
    for name in modeling.HANDLERS:
        check(f"{name} registrado", name in tools.HANDLERS and name in tools.tool_names())
    check("export não é mutação", "export_model" not in tools.MUTATING)

    # lathe: cilindro conhecido, pela fórmula do prisma de 64 lados
    d = shape(kind="lathe", name="SN_Cil", profile=[[0, 0], [0.1, 0], [0.1, 0.3], [0, 0.3]], segments=64)
    expected = 0.5 * 64 * 0.01 * math.sin(2 * math.pi / 64) * 0.3
    check("lathe fechado", d["watertight"])
    check("lathe volume", abs(d["volume_m3"] - expected) < 1e-6, f"{d['volume_m3']} {expected}")
    check("lathe usa coordenadas do mundo", near(d["bbox_world"]["min"], [-0.1, -0.1, 0]), d["bbox_world"])
    d = shape(kind="lathe", name="SN_Vaso", profile=[[0, 0], [0.1, 0], [0.12, 0.2]], wall_m=0.01)
    check("lathe oco fechado", d["watertight"])
    d = shape(kind="lathe", name="SN_Medido", profile=[[0, 1], [1, 1], [2, 6]], height_m=0.3, wall_m=0.01)
    box = d["bbox_world"]
    check("height_m manda na altura", abs(box["max"][2] - box["min"][2] - 0.3) < 1e-4, box)
    check("height_m guarda a proporção", abs(box["max"][0] - 0.12) < 2e-3, box)
    check("height_m mantém a base", abs(box["min"][2] - 1.0) < 1e-4, box)
    expect_error("height_m em perfil plano", "INVALID_PARAM", lambda: shape(kind="lathe", name="SN_Plano", profile=[[0, 0], [1, 0]], height_m=0.3), "altura")
    solid = shape(kind="lathe", name="SN_VasoCheio", profile=[[0, 0], [0.1, 0], [0.12, 0.2], [0, 0.2]])
    check("lathe oco pesa menos", d["volume_m3"] < solid["volume_m3"] * 0.35, f"{d['volume_m3']} {solid['volume_m3']}")
    d = shape(kind="lathe", name="SN_Tubo", profile=[[0.05, 0], [0.05, 0.2]], wall_m=0.01)
    check("lathe tubo aberto nas duas pontas é fechado como malha", d["watertight"], d)
    d = shape(kind="lathe", name="SN_Aberto", profile=[[0.05, 0], [0.08, 0.1], [0.05, 0.2]], smooth=True)
    check("lathe sem parede ganha tampas", d["watertight"])

    # extrude
    square = [[-0.2, 0], [0.2, 0], [0.2, 0.4], [-0.2, 0.4]]
    d = shape(kind="extrude", name="SN_Placa", outline=square, depth_m=0.05)
    check("extrude volume", abs(d["volume_m3"] - 0.4 * 0.4 * 0.05) < 1e-7, d["volume_m3"])
    hole = [[-0.05, 0.1], [0.05, 0.1], [0.05, 0.2], [-0.05, 0.2]]
    d = shape(kind="extrude", name="SN_Furada", outline=square, holes=[hole], depth_m=0.05, axis="y")
    check("extrude com furo", d["watertight"] and abs(d["volume_m3"] - 0.15 * 0.05) < 1e-7, d["volume_m3"])
    check("extrude axis y fica de pé", near(dims("SN_Furada"), (0.4, 0.05, 0.4)), dims("SN_Furada"))
    d = shape(kind="extrude", name="SN_FuradaB", outline=square, holes=[hole], depth_m=0.05, bevel_m=0.008)
    check("extrude com bevel e furo fechado", d["watertight"] and d["volume_m3"] < 0.0075, d["volume_m3"])
    check("bevel não cresce a peça", near(dims("SN_FuradaB"), (0.4, 0.4, 0.05)), dims("SN_FuradaB"))
    check("extrude axis x", near((shape(kind="extrude", name="SN_Lado", outline=square, depth_m=0.1, axis="x") and dims("SN_Lado")), (0.1, 0.4, 0.4)))

    # sweep
    d = shape(kind="sweep", name="SN_Reto", path=[[0, 0, 0], [0, 0, 1]], radius_m=0.05, cap="flat", segments=32)
    check("sweep volume", abs(d["volume_m3"] - 0.5 * 32 * 0.0025 * math.sin(2 * math.pi / 32)) < 1e-6, d["volume_m3"])
    d = shape(kind="sweep", name="SN_Alca", path=[[0, 0, 0], [0.1, 0, 0.1], [0.2, 0, 0]], radius_m=[0.02, 0.01])
    check("sweep curvo fechado", d["watertight"], d["volume_m3"])
    ring = [[math.cos(a) * 0.3, math.sin(a) * 0.3, 0.1] for a in [i * math.pi / 4 for i in range(8)]]
    d = shape(kind="sweep", name="SN_Anel", path=ring, closed=True, radius_m=0.02)
    check("sweep em anel fechado", d["watertight"])
    check("sweep anel volume de toro", abs(d["volume_m3"] / (2 * math.pi**2 * 0.3 * 0.0004) - 1) < 0.03, d["volume_m3"])
    d = shape(kind="sweep", name="SN_Barra", path=[[0, 0, 0.5], [1, 0, 0.5]], section_m=[0.08, 0.02])
    check("section_m: largura no plano, altura em Z", near(dims("SN_Barra"), (1, 0.08, 0.02)), dims("SN_Barra"))
    check("sweep barra fechada", d["watertight"])

    # loft
    sections = [{"at_m": 0, "size_m": [0.4, 0.4]}, {"at_m": 0.1, "size_m": [0.5, 0.5]}, {"at_m": 0.2, "size_m": [0.4, 0.4]}]
    d = shape(kind="loft", name="SN_Loft", sections=sections)
    check("loft fechado", d["watertight"])
    check("loft não passa do tamanho pedido", near(dims("SN_Loft"), (0.5, 0.5, 0.2)), dims("SN_Loft"))
    d = shape(kind="loft", name="SN_LoftBox", sections=[{"at_m": 0, "size_m": [0.4, 0.2], "round": 0}, {"at_m": 1, "size_m": [0.4, 0.2], "round": 0}], axis="x")
    check("loft round 0 quase enche a caixa", d["volume_m3"] > 0.08 * 0.96, d["volume_m3"])
    check("loft axis x", near(dims("SN_LoftBox"), (1, 0.4, 0.2)), dims("SN_LoftBox"))

    # posição e apoio
    d = shape(kind="lathe", name="SN_Posto", profile=[[0, 0], [0.1, 0], [0.1, 0.2], [0, 0.2]], location_m=[1, 2, 3])
    check("location_m é o centro", near(d["bbox_world"]["min"], [0.9, 1.9, 2.9]), d["bbox_world"])
    d = shape(kind="lathe", name="SN_Sobre", profile=[[0, 0], [0.05, 0], [0, 0.1]], rest_on="SN_Posto")
    check("rest_on apoia no topo", abs(d["bbox_world"]["min"][2] - 3.1) < 1e-4, d["bbox_world"])

    # erros legíveis, sem deixar objeto pela metade
    expect_error("kind inválido", "INVALID_PARAM", lambda: shape(kind="box", name="SN_Erro"))
    expect_error("campo de outro kind", "INVALID_PARAM", lambda: shape(kind="lathe", name="SN_Erro", path=[[0, 0, 0]]), "path")
    expect_error("raio negativo", "INVALID_PARAM", lambda: shape(kind="lathe", name="SN_Erro", profile=[[-1, 0], [1, 1]]))
    expect_error("contorno cruzado", "INVALID_PARAM", lambda: shape(kind="extrude", name="SN_Erro", outline=[[0, 0], [1, 1], [1, 0], [0, 1]], depth_m=0.1), "cruza")
    expect_error("extrude sem depth_m", "INVALID_PARAM", lambda: shape(kind="extrude", name="SN_Erro", outline=square), "depth_m")
    expect_error("at_m fora de ordem", "INVALID_PARAM", lambda: shape(kind="loft", name="SN_Erro", sections=[sections[0], sections[2], sections[1]]))
    expect_error("nome repetido", "OBJECT_EXISTS", lambda: shape(kind="extrude", name="SN_Placa", outline=square, depth_m=0.1))
    expect_error("material inexistente", "MATERIAL_NOT_FOUND", lambda: shape(kind="extrude", name="SN_Erro", outline=square, depth_m=0.1, material="SN_Mat_Nada"))

    # boolean
    def box(name, size, at):
        tools.tool_add_primitive({"type": "cube", "name": name, "dimensions_m": size, "location_m": at})

    boolean = tools.HANDLERS["boolean_op"]
    box("SN_Bloco", [1, 1, 1], [5, 0, 0.5])
    box("SN_Furo", [0.5, 0.5, 2], [5, 0, 0.5])
    r = boolean({"object": "SN_Bloco", "cutter": "SN_Furo"})
    check("difference volume", abs(r["data"]["volume_after_m3"] - 0.75) < 1e-4, r["summary"])
    check("difference fechada", r["data"]["watertight"])
    check("cutter some e é declarado", "SN_Furo" in r["changed"]["removed"], r["changed"])
    box("SN_Longe", [0.1, 0.1, 0.1], [9, 9, 9])
    expect_error("cutter longe", "INVALID_PARAM", lambda: boolean({"object": "SN_Bloco", "cutter": "SN_Longe"}), "não encosta")
    box("SN_Tudo", [3, 3, 3], [5, 0, 0.5])
    polys = len(bpy.data.objects["SN_Bloco"].data.polygons)
    expect_error("cutter apagaria a peça", "EMPTY_RESULT", lambda: boolean({"object": "SN_Bloco", "cutter": "SN_Tudo"}))
    check("falha devolve a malha", len(bpy.data.objects["SN_Bloco"].data.polygons) == polys)
    tools.tool_delete_object({"object": "SN_Tudo"})
    box("SN_Mais", [1, 1, 1], [5.5, 0, 0.5])
    r = boolean({"object": "SN_Bloco", "cutter": "SN_Mais", "operation": "union", "keep_cutter": True})
    check("union mantém cutter pedido", bpy.data.objects.get("SN_Mais") is not None and r["data"]["watertight"], r["summary"])

    # Caixas encostadas: a soldagem não pode deixar três faces na mesma quina, que riscava a vista de sombra.
    box("SN_Vizinha1", [1, 1, 1], [20, 0, 0.5])
    box("SN_Vizinha2", [1, 1, 1], [21, 1, 0.5])
    tools.HANDLERS["group_objects"]({"objects": ["SN_Vizinha1", "SN_Vizinha2"], "name": "SN_Vizinhas"})
    box("SN_Corte", [0.2, 0.2, 2], [20, 0, 0.5])
    r = boolean({"object": "SN_Vizinhas", "cutter": "SN_Corte"})
    mesh = bpy.data.objects["SN_Vizinhas"].data
    used = [0] * len(mesh.edges)
    for loop in mesh.loops:
        used[loop.edge_index] += 1
    check("corte não solda caixas vizinhas pela quina", max(used) == 2, max(used))

    # Várias peças de uma vez, e o outro lado com o nome do outro lado.
    for label in ("SN_BracoL", "SN_MaoL", "SN_PeEsq", "SN_Mel"):
        box(label, [0.1, 0.2, 0.3], [30.5, 3, 0.5])
    copy = tools.HANDLERS["duplicate_object"]
    r = copy({"object": ["SN_BracoL", "SN_MaoL", "SN_PeEsq", "SN_Mel"], "mode": "mirror", "axis": "x", "center_m": [30, 0, 0]})
    check("espelho de uma lista, com o nome do lado", r["data"]["created"] == ["SN_BracoR", "SN_MaoR", "SN_PeDir", "SN_Mel_2"] and set(r["changed"]["added"]) == set(r["data"]["created"]), r["data"])
    check("no lugar espelhado", abs(bpy.data.objects["SN_MaoR"].matrix_world.translation.x - 29.5) < 1e-4)
    r = copy({"object": "SN_BracoL", "mode": "mirror", "axis": "x", "center_m": [31, 0, 0]})
    check("lado que já existe não é trocado", r["data"]["created"] == ["SN_BracoL_2"], r["data"])
    box("SN_NoCentro", [0.1, 0.1, 0.1], [30, 3, 0.5])
    total = len(bpy.data.objects)
    expect_error("lista com uma peça no centro não copia nenhuma", "INVALID_PARAM", lambda: copy({"object": ["SN_MaoL", "SN_NoCentro"], "mode": "mirror", "axis": "x", "center_m": [30, 0, 0]}), "em cima")
    check("nenhuma cópia sobrou", len(bpy.data.objects) == total, len(bpy.data.objects) - total)

    # edit_faces
    edit = tools.HANDLERS["edit_faces"]
    box("SN_Caixa", [1, 1, 1], [0, 5, 0.5])
    top = {"normal": [0, 0, 1]}
    r = edit({"object": "SN_Caixa", "op": "inset", "faces": top, "amount_m": 0.1})
    inner = {"normal": [0, 0, 1], "bbox_min": [-0.35, 4.65, 0.9], "bbox_max": [0.35, 5.35, 1.1]}
    r = edit({"object": "SN_Caixa", "op": "extrude", "faces": inner, "amount_m": -0.3})
    _, volume = modeling._open_edges(bpy.data.objects["SN_Caixa"].data)
    check("inset + extrude negativo cava", volume is not None and abs(volume - (1 - 0.64 * 0.3)) < 1e-4, volume)
    box("SN_Torre", [1, 1, 1], [0, 8, 0.5])
    r = edit({"object": "SN_Torre", "op": "extrude", "faces": top, "amount_m": 0.5, "scale": 0.5})
    check("extrude sobe e fica fechado", r["data"]["watertight"] and abs(dims("SN_Torre")[2] - 1.5) < 1e-4, r["summary"])
    r = edit({"object": "SN_Torre", "op": "bevel", "faces": top, "amount_m": 0.05})
    check("bevel fechado", r["data"]["watertight"], r["summary"])
    r = edit({"object": "SN_Torre", "op": "delete", "faces": top})
    check("delete avisa malha aberta", not r["data"]["watertight"] and "abertas" in r["summary"], r["summary"])
    expect_error("seletor vazio", "EMPTY_SELECTION", lambda: edit({"object": "SN_Caixa", "op": "inset", "faces": {"normal": [1, 1, 1], "tolerance_deg": 1}, "amount_m": 0.1}))
    expect_error("inset sem amount", "INVALID_PARAM", lambda: edit({"object": "SN_Caixa", "op": "inset", "faces": top}), "amount_m")

    # duplicate
    dup = tools.HANDLERS["duplicate_object"]
    shape(kind="sweep", name="SN_Perna", path=[[0.2, 0.2, 0.4], [0.25, 0.26, 0]], radius_m=[0.02, 0.012])
    r = dup({"object": "SN_Perna", "mode": "mirror", "axis": "xy"})
    check("mirror xy faz quatro pernas", r["data"]["created"] == ["SN_Perna_2", "SN_Perna_3", "SN_Perna_4"], r["summary"])
    box4 = tools._bbox_world(bpy.data.objects["SN_Perna_4"])
    box1 = tools._bbox_world(bpy.data.objects["SN_Perna"])
    check("a quarta é o espelho da primeira", near([-v for v in box4["max"][:2]], box1["min"][:2]), (box1, box4))
    vols = []
    for name in ["SN_Perna"] + r["data"]["created"]:
        obj = bpy.data.objects[name]
        import bmesh

        bm = bmesh.new()
        bm.from_mesh(obj.data)
        vols.append(bm.calc_volume(signed=True) * obj.matrix_world.determinant())
        bm.free()
        check(f"{name} sem escala negativa", obj.matrix_world.determinant() > 0)
    check("normais para fora em todas", all(v > 0 for v in vols), vols)
    box("SN_Raio", [0.1, 0.1, 0.1], [1, 0, 6])
    r = dup({"object": "SN_Raio", "mode": "radial", "count": 5})
    at = [bpy.data.objects[n].matrix_world.translation for n in r["data"]["created"]]
    check("radial cria 4 no mesmo raio", len(at) == 4 and all(abs(math.hypot(p.x, p.y) - 1) < 1e-4 for p in at))
    r = dup({"object": "SN_Raio", "mode": "linear", "count": 3, "offset_m": [0, 0, 0.5]})
    check("linear continua a numeração", r["data"]["created"] == ["SN_Raio_6", "SN_Raio_7"], r["data"]["created"])
    box("SN_Centro", [0.1, 0.1, 0.1], [0, 0, 9])
    expect_error("cópia sobre a original", "INVALID_PARAM", lambda: dup({"object": "SN_Centro", "mode": "radial", "count": 4}), "em cima")

    # export
    export = tools.HANDLERS["export_model"]
    tools.tool_create_material({"name": "SN_Mat_Teste", "base_color": "#AA3322"})
    tools.tool_assign_material({"object": "SN_Vaso", "material": "SN_Mat_Teste"})
    r = export({"objects": ["SN_Vaso", "SN_Placa"], "filename": "teste"})
    tris = scene.triangles(bpy.data.objects["SN_Vaso"]) + scene.triangles(bpy.data.objects["SN_Placa"])
    check("glb relido com os mesmos tris", r["data"]["verified"]["tris"] == tris, (r["summary"], tris))
    check("glb leva o material", r["data"]["verified"]["materials"] == ["SN_Mat_Teste"], r["data"]["verified"])
    again = export({"objects": ["SN_Vaso"], "filename": "teste"})
    check("exportar de novo não sobrescreve", again["data"]["path"] != r["data"]["path"] and os.path.isfile(r["data"]["path"]))
    for fmt in ("stl", "obj", "fbx", "blend"):
        r = export({"objects": ["SN_Vaso"], "filename": "t_" + fmt, "format": fmt})
        check(f"exporta {fmt}", os.path.getsize(r["data"]["path"]) > 0, r["data"]["bytes"])
    expect_error("filename com pasta", "INVALID_PARAM", lambda: export({"filename": "../fora"}))
    json.dumps(tools.SCHEMAS)


try:
    main()
except Exception:
    import traceback

    traceback.print_exc()
    failures.append("exceção")
print("RESULT", "PASS" if not failures else "FAIL", failures)
