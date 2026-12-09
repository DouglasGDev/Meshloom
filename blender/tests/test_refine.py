# analyze_mesh / refine_mesh — a régua de higiene de malha.
#
# Existe porque o personagem era declarado pronto com a malha suja: medido em
# .probe/mesh-quality/defect_cal.log, defect_where.log e prod_tools.log, o busto de add_face
# saía com 17 vértices duplicados a 0,042 mm, uma ilha órfã de 8 vértices e 6 faces menores
# que a régua, grudadas no plano do lábio (z 0,185) onde _face_cut_mouth corta. Nenhuma outra
# tool dizia isso, então o agente exportava e o usuário via o respingo.
#
# Cada número cobrado aqui vem de um log, não de receita da internet — e os três ops do
# default são cobrados UM A UM (keysig_perf.log) porque a ordem muda o resultado: o
# dissolve_degenerate antes do drop_islands deixa sobras do respingo.
#
# As mutações que este arquivo procurou e encontrou, todas preservadas como check:
#   - a 0,052 mm o remove_doubles tirava os 24 duplicados e CRIAVA 1 aresta não-manifold;
#     a 0,042 mm (o padrão) tira 17 e não cria — o check "fator velho cria o defeito" abaixo
#     continua medindo os dois lado a lado, então trocar MESH_MERGE_FACTOR em vermelho quebra.
#   - sem o gate por op, o dissolve_degenerate comia 1 face a cada chamada num mesh limpo
#     (51860→51859→51858, nogate_proof.log) e refine_mesh parava de ser idempotente.
#   - a assinatura amostrada "de 8 em 8" mentia ~20× mais desvio que a soma cheia no mesmo
#     refine (8,28% vs 0,41%, sigsample_proof.log): o remove_doubles reordena os vértices,
#     então só a soma sobre TODOS é comparável.
#
# Uso: blender --background --factory-startup --python blender/tests/test_refine.py
import atexit
import json
import os
import sys
import time

import bmesh
import bpy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from meshloom_addon import scene, tools  # noqa: E402

failures = []
finished = False


def _crash_gate():
    if not finished:
        print("RESULT FAIL ['abortou antes de fechar as verificações']")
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


def ruler(obj, factor=None, max_verts=None):
    args = {"object": obj.name}
    if factor is not None:
        args["merge_factor"] = factor
    if max_verts is not None:
        args["max_island_verts"] = max_verts
    return tools.tool_analyze_mesh(args)["data"]


def merged_multi(me, dist):
    """Quantas arestas não-manifold o remove_doubles desta distância cria, medido num bmesh
    clonado — o caminho que o produto usa dentro do merge_doubles."""
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=dist)
    out = sum(1 for edge in bm.edges if len(edge.link_faces) > 2)
    bm.free()
    return out


cube = bpy.data.objects.get("Cube")
if cube is not None:
    bpy.data.objects.remove(cube, do_unlink=True)

print("branch:", bpy.app.version_string)
tools.tool_add_body({"name": "SN_Corpo", "height_m": 1.75, "head": False})
started = time.time()
tools.tool_add_face({"name": "SN_Cara", "target": "SN_Corpo"})
print("add_face seconds:", round(time.time() - started, 2))
face = bpy.data.objects["SN_Cara"]
encaixe = face.location[:]

# ---------------------------------------------------------------- registro
check("analyze_mesh anunciado", "analyze_mesh" in tools.HANDLERS
      and "analyze_mesh" in tools.tool_names())
check("refine_mesh anunciado", "refine_mesh" in tools.HANDLERS
      and "refine_mesh" in tools.tool_names())
check("refine_mesh é mutante", "refine_mesh" in tools.MUTATING)
check("analyze_mesh não é mutante", "analyze_mesh" not in tools.MUTATING)
check("schema de analyze_mesh tem object obrigatório",
      next(s for s in tools.SCHEMAS
           if s["function"]["name"] == "analyze_mesh")["function"]["parameters"]["required"]
      == ["object"])
check("schema de refine_mesh lista os nove ops",
      len(next(s for s in tools.SCHEMAS
               if s["function"]["name"] == "refine_mesh")["function"]["parameters"]
          ["properties"]["ops"]["items"]["enum"]) == 9)
check("schemas serializam em JSON",
      isinstance(json.dumps([s for s in tools.SCHEMAS
                             if s["function"]["name"] in ("analyze_mesh", "refine_mesh")]), str))
check("todo tool anunciado tem handler", set(tools.tool_names()) <= set(tools.HANDLERS),
      sorted(set(tools.tool_names()) - set(tools.HANDLERS)))

# ---------------------------------------------------------------- a régua lê o defeito
before = ruler(face)
check("busto com o tamanho medido", (before["verts"], before["faces"]) == (51965, 51887),
      (before["verts"], before["faces"]))
check("diagonal e distância da régua", (before["diag_m"], before["dist_m"]) == (0.52112, 4.17e-05),
      (before["diag_m"], before["dist_m"]))
check("17 vértices duplicados a 0,042 mm", before["duplicates"] == 17, before["duplicates"])
check("6 faces abaixo da régua", before["degenerate_faces"] == 6, before["degenerate_faces"])
check("ilha órfã de 8 vértices", before["island_sizes"] == [51957, 8]
      and before["doomed_islands"] == 1 and before["doomed_island_verts"] == 8,
      (before["island_sizes"], before["doomed_island_verts"]))
check("189 arestas abertas (a boca)", before["open_edges"] == 189, before["open_edges"])
check("sem não-manifold nem aresta solta antes de mexer",
      before["multi_edges"] == 0 and before["free_edges"] == 0,
      (before["multi_edges"], before["free_edges"]))
check("11 shape keys, um UV, zero modificadores",
      (before["shape_keys"], before["uv_layers"], before["modifiers"]) == (11, 1, 0),
      (before["shape_keys"], before["uv_layers"], before["modifiers"]))
check("volume positivo — não está do avesso",
      before["volume_m3"] > 0 and before["inside_out"] is False,
      (before["volume_m3"], before["inside_out"]))
check("136 tris e 107 ngons (o corte da boca)",
      (before["tris"], before["ngons"]) == (136, 107), (before["tris"], before["ngons"]))

# O doc (§17.1) lista os campos um por um; se o analyze_mesh ganhar ou perder um, a lista
# acima e o número publicado têm de quebrar juntos — senão a régua documentada é ficção.
CAMPOS = ("verts", "faces", "diag_m", "dist_m", "tris", "ngons", "open_edges", "free_edges",
          "multi_edges", "degenerate_faces", "duplicates", "loose_verts", "islands",
          "island_sizes", "doomed_islands", "doomed_island_verts", "volume_m3", "inside_out",
          "uv_layers", "vertex_groups", "shape_keys", "modifiers")
check("a régua expõe os 22 campos do doc", all(k in before for k in CAMPOS),
      [k for k in CAMPOS if k not in before])
face.vertex_groups.new(name="SN_Tempo_Grupo")
grupos = tools.tool_analyze_mesh({"object": "SN_Cara"})["data"]["vertex_groups"]
face.vertex_groups.remove(face.vertex_groups["SN_Tempo_Grupo"])
check("vertex_groups é lido do objeto, não chutado",
      grupos == before["vertex_groups"] + 1, (before["vertex_groups"], grupos))

issues = " | ".join(before["issues"])
check("summary nomeia os três defeitos",
      "duplicado" in issues and "ilha órfã" in issues and "degenerada" in issues, issues)
check("as 189 bordas NÃO são chamadas de buraco (tem shape keys)",
      "buraco" not in issues, issues)
check("redo vem na ordem medida do default",
      before["redo"] == ["merge_doubles", "drop_islands", "dissolve_degenerate"],
      before["redo"])
resumo = tools.tool_analyze_mesh({"object": "SN_Cara"})["summary"]
colável = json.loads(resumo.split("refine_mesh ", 1)[1])
check("o redo impresso no resumo é JSON que reemite a mesma chamada",
      colável["object"] == "SN_Cara" and colável["ops"] == before["redo"],
      resumo.split("refine_mesh ", 1)[1])

# ---------------------------------------------------------------- read-only de verdade
rev = scene.rev()
untouched = ruler(face)
check("analyze_mesh não altera a malha",
      (untouched["verts"], untouched["faces"]) == (before["verts"], before["faces"]),
      (untouched["verts"], untouched["faces"]))
check("analyze_mesh não sobe a rev da cena", scene.rev() == rev, (rev, scene.rev()))
check("analyze_mesh devolve changed vazio",
      tools.tool_analyze_mesh({"object": "SN_Cara"})["changed"]
      == {"added": [], "modified": [], "removed": []})
check("analyze_mesh avisa que há o que limpar",
      any("refine_mesh" in warning
          for warning in tools.tool_analyze_mesh({"object": "SN_Cara"})["warnings"]))

# ---------------------------------------------------------------- o corpo não é culpado
body = ruler(bpy.data.objects["SN_Corpo"])
check("as 3 cascas do corpo são intencionais", body["island_sizes"] == [1834, 1834, 802],
      body["island_sizes"])
check("corpo sem duplicado nem ilha condenada",
      body["duplicates"] == 0 and body["doomed_island_verts"] == 0
      and body["degenerate_faces"] == 0, body["island_sizes"])
check("corpo não tem nada a refinar", body["redo"] == [], body["redo"])
check("corpo só é pego por faltar UV", body["issues"] == ["sem mapa UV"], body["issues"])

# ---------------------------------------------------------------- a escolha do fator
# Os dois lados da decisão, medidos na malha intacta: o padrão novo não cria defeito e o
# velho cria. Se alguém voltar MESH_MERGE_FACTOR para 1e-4, o primeiro check abaixo cai.
dist = tools._mesh_dist(face, tools.MESH_MERGE_FACTOR)
check("padrão 0,042 mm não cria aresta não-manifold", merged_multi(face.data, dist) == 0,
      merged_multi(face.data, dist))
check("a 0,052 mm o merge cria 1 não-manifold (por isso não é o padrão)",
      merged_multi(face.data, tools._mesh_dist(face, 1e-4)) == 1,
      merged_multi(face.data, tools._mesh_dist(face, 1e-4)))

# ---------------------------------------------------------------- recusas
expect_error("nome fora da régua", "INVALID_PARAM",
             lambda: tools.tool_analyze_mesh({"object": "Rosto"}))
expect_error("objeto inexistente", "OBJECT_NOT_FOUND",
             lambda: tools.tool_analyze_mesh({"object": "SN_Inexistente"}))
expect_error("refine em objeto inexistente", "OBJECT_NOT_FOUND",
             lambda: tools.tool_refine_mesh({"object": "SN_Inexistente"}))
tools.tool_add_camera({"name": "SN_Foto"})
expect_error("câmera não é mesh", "INVALID_PARAM",
             lambda: tools.tool_analyze_mesh({"object": "SN_Foto"}))
expect_error("refine recusa câmera", "INVALID_PARAM",
             lambda: tools.tool_refine_mesh({"object": "SN_Foto"}))
expect_error("fill_holes em malha com visema", "UNSUPPORTED",
             lambda: tools.tool_refine_mesh({"object": "SN_Cara", "ops": ["fill_holes"]}))
expect_error("smooth em malha com visema", "UNSUPPORTED",
             lambda: tools.tool_refine_mesh({"object": "SN_Cara", "ops": ["smooth"]}))
expect_error("op que não existe", "INVALID_PARAM",
             lambda: tools.tool_refine_mesh({"object": "SN_Cara", "ops": ["weld"]}))
expect_error("ops vazio", "INVALID_PARAM",
             lambda: tools.tool_refine_mesh({"object": "SN_Cara", "ops": []}))
expect_error("ops não é lista", "INVALID_PARAM",
             lambda: tools.tool_refine_mesh({"object": "SN_Cara", "ops": "merge_doubles"}))
expect_error("merge_factor zero", "INVALID_PARAM",
             lambda: tools.tool_refine_mesh({"object": "SN_Cara", "merge_factor": 0}))
expect_error("merge_factor bool", "INVALID_PARAM",
             lambda: tools.tool_refine_mesh({"object": "SN_Cara", "merge_factor": True}))
expect_error("max_island_verts como texto", "INVALID_PARAM",
             lambda: tools.tool_refine_mesh({"object": "SN_Cara", "max_island_verts": "16"}))
expect_error("quad_angle fora da faixa", "INVALID_PARAM",
             lambda: tools.tool_refine_mesh({"object": "SN_Cara", "quad_angle_deg": 120}))
expect_error("max_hole_sides fora da faixa", "INVALID_PARAM",
             lambda: tools.tool_refine_mesh({"object": "SN_Cara", "max_hole_sides": 64}))
check("as recusas não tocaram na malha",
      (len(face.data.vertices), len(face.data.polygons)) == (51965, 51887),
      (len(face.data.vertices), len(face.data.polygons)))
try:
    tools.tool_refine_mesh({"object": "SN_Cara", "ops": ["fill_holes"]})
except tools.ToolError as error:
    check("recusa de fill_holes explica a boca", "lábio" in error.message, error.message[:80])
    check("hint de fill_holes é colável", "refine_mesh" in (error.hint or ""), error.hint)
    check("recusa nomeia os 11 shape keys", "11 shape keys" in error.message, error.message[:60])
try:
    tools.tool_refine_mesh({"object": "SN_Cara", "ops": ["smooth"]})
except tools.ToolError as error:
    check("recusa de smooth explica a gola", "gola" in error.message, error.message[:80])
    check("hint de smooth aponta o único suavize permitido",
          "auto_smooth" in (error.hint or ""), error.hint)

# ---------------------------------------------------------------- o default limpa
started = time.time()
refined = tools.tool_refine_mesh({"object": "SN_Cara"})
print("refine_mesh seconds:", round(time.time() - started, 2))
data = refined["data"]
check("51965→51940 vértices", (data["before"]["verts"], data["after"]["verts"]) == (51965, 51940),
      (data["before"]["verts"], data["after"]["verts"]))
check("51887→51860 faces", (data["before"]["faces"], data["after"]["faces"]) == (51887, 51860),
      (data["before"]["faces"], data["after"]["faces"]))
check("a ilha de 8 saiu", data["after"]["island_sizes"] == [51940],
      data["after"]["island_sizes"])
check("zero duplicados depois", data["after"]["duplicates"] == 0, data["after"]["duplicates"])
check("zero faces degeneradas depois", data["after"]["degenerate_faces"] == 0,
      data["after"]["degenerate_faces"])
check("189→183 bordas abertas (o respingo tinha 6)",
      (data["before"]["open_edges"], data["after"]["open_edges"]) == (189, 183),
      (data["before"]["open_edges"], data["after"]["open_edges"]))
check("nenhum defeito criado pelos ops", data["created"] == [], data["created"])
check("não-manifold continua zero", data["after"]["multi_edges"] == 0,
      data["after"]["multi_edges"])
check("os três defeitos contam como limpos",
      set(data["closed"]) == {"duplicates", "doomed_island_verts", "degenerate_faces"},
      data["closed"])
check("cada op aparece uma vez no aplicado",
      data["applied"] == ["merge_doubles", "drop_islands: 8 vértices", "dissolve_degenerate"],
      data["applied"])
check("os 11 shape keys continuaram lá", data["after"]["shape_keys"] == 11,
      data["after"]["shape_keys"])
check("nenhum shape key perdeu a malha", data["keys_lost"] == [], data["keys_lost"])
# 0,020 mm medido em prod_tools.log; o teto de 0,10 mm vem do piso da régua de superfície
# (refine_verify.log: 0,1360 mm de controle, 0,1012 mm depois dos três ops com o fator velho).
check("pico de viseme abaixo de 0,10 mm", data["key_peak_delta_mm"] < 0.10,
      data["key_peak_delta_mm"])
check("soma das chaves variou menos de 2%", data["key_sum_drift_pct"] < 2.0,
      data["key_sum_drift_pct"])
check("warning registra as chaves preservadas",
      any("shape keys preservados" in warning for warning in refined["warnings"]),
      refined["warnings"])
check("refine_mesh marcou o objeto como modificado",
      data["object"] == "SN_Cara" and refined["changed"]["modified"] == ["SN_Cara"])
check("refine subiu a rev da cena", scene.rev() > rev, (rev, scene.rev()))

depois_res = tools.tool_analyze_mesh({"object": "SN_Cara"})
depois = depois_res["data"]
check("re-analisar não acha defeito nenhum", depois["issues"] == [], depois["issues"])
check("re-analisar não sugere nada", depois["redo"] == [], depois["redo"])
check("malha limpa no resumo", "malha limpa" in depois_res["summary"], depois_res["summary"])

segundo = tools.tool_refine_mesh({"object": "SN_Cara"})
check("segunda chamada não come malha",
      (segundo["data"]["before"]["verts"], segundo["data"]["after"]["verts"])
      == (51940, 51940), (segundo["data"]["before"]["verts"], segundo["data"]["after"]["verts"]))
check("segunda chamada não come face",
      segundo["data"]["after"]["faces"] == 51860, segundo["data"]["after"]["faces"])
check("ops pulados aparecem como nada a fazer",
      all("nada a fazer" in entry for entry in segundo["data"]["applied"]),
      segundo["data"]["applied"])
check("resumo diz que não havia o que fazer", "nada havia a fazer" in segundo["summary"],
      segundo["summary"])

# ---------------------------------------------------------------- a assinatura é exata
numpy_sig = tools._key_signature(face.data)
keep = tools._np
tools._np = None
python_sig = tools._key_signature(face.data)
tools._np = keep
check("assinatura tem as 11 chaves", len(numpy_sig) == 11, len(numpy_sig))
check("numpy e laço puro batem dígito por dígito", numpy_sig == python_sig,
      [k for k in numpy_sig if numpy_sig[k] != python_sig[k]])
check("Basis é zero nos dois caminhos",
      numpy_sig["Basis"] == (0.0, 0.0) and python_sig["Basis"] == (0.0, 0.0),
      (numpy_sig["Basis"], python_sig["Basis"]))
check("viseme_H tem deslocamento de verdade", numpy_sig["viseme_H"][0] > 1.0,
      numpy_sig["viseme_H"])

# ---------------------------------------------------------------- ops avulsos
suave = tools.tool_refine_mesh({"object": "SN_Cara", "ops": ["auto_smooth"]})
check("auto_smooth não move vértice",
      (suave["data"]["before"]["verts"], suave["data"]["after"]["faces"])
      == (51940, 51860) and suave["data"]["key_peak_delta_mm"] == 0.0,
      (suave["data"]["applied"], suave["data"]["key_peak_delta_mm"]))
check("auto_smooth não criou defeito", suave["data"]["created"] == [], suave["data"]["created"])
check("auto_smooth nomeia o que mudou no resumo",
      "arestas vivas por ângulo" in suave["summary"] and "nada mudou" not in suave["summary"],
      suave["summary"])

tools.tool_add_primitive({"name": "SN_Caixa", "type": "cube",
                          "dimensions_m": [0.3, 0.3, 0.3], "location_m": [3.0, 0.0, 0.15]})
box = bpy.data.objects["SN_Caixa"]
bm = bmesh.new()
bm.from_mesh(box.data)
for f in list(bm.faces):
    if f.calc_center_median().z > 0.14:
        bm.faces.remove(f)
bm.to_mesh(box.data)
bm.free()
box.data.update()
furada = ruler(box)
check("caixa sem tampa é buraco, não costura",
      furada["issues"] == ["4 bordas abertas (buraco, não costura)", "sem mapa UV"],
      furada["issues"])
fechado = tools.tool_refine_mesh({"object": "SN_Caixa", "ops": ["fill_holes"]})
check("fill_holes é aceito sem shape keys", fechado["data"]["after"]["faces"] == 6,
      fechado["data"]["applied"])
check("fill_holes fechou as 4 bordas", fechado["data"]["after"]["open_edges"] == 0,
      fechado["data"]["after"]["open_edges"])
check("caixa fechada não pede fill_holes de novo",
      ruler(box)["redo"] == [], ruler(box)["issues"])
check("o resumo de fill_holes conta o buraco fechado",
      "bordas abertas 4→0" in fechado["summary"], fechado["summary"])
check("fill_holes não anuncia uma mudança que não fez",
      "nada mudou" not in fechado["summary"], fechado["summary"])
alisada = tools.tool_refine_mesh({"object": "SN_Caixa", "ops": ["smooth"]})
check("smooth nomeia o efeito, não nega",
      "posições suavizadas" in alisada["summary"] and "nada mudou" not in alisada["summary"],
      alisada["summary"])
check("smooth não comeu a caixa",
      alisada["data"]["after"]["verts"] == 8 and alisada["data"]["after"]["faces"] == 6,
      alisada["data"]["applied"])

tools.tool_add_primitive({"name": "SN_Bolinha", "type": "sphere",
                          "dimensions_m": [0.2, 0.2, 0.2], "location_m": [3.0, 1.0, 0.1]})
bola = bpy.data.objects["SN_Bolinha"]
bpy.ops.object.select_all(action="DESELECT")
bpy.context.view_layer.objects.active = bola
bola.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.flip_normals()
bpy.ops.object.mode_set(mode="OBJECT")
avesso = ruler(bola)
check("normais para dentro são detectadas",
      avesso["inside_out"] is True and avesso["volume_m3"] < 0,
      (avesso["inside_out"], avesso["volume_m3"]))
check("volume negativo nomeia o defeito",
      any("normais para dentro" in issue for issue in avesso["issues"]), avesso["issues"])
check("recalc_normals entra no redo", "recalc_normals" in avesso["redo"], avesso["redo"])
virada = tools.tool_refine_mesh({"object": "SN_Bolinha", "ops": ["recalc_normals"]})
check("recalc_normals vira o volume",
      virada["data"]["after"]["volume_m3"] > 0
      and virada["data"]["after"]["inside_out"] is False,
      virada["data"]["after"]["volume_m3"])
check("resumo conta que virou", "normais viradas para fora" in virada["summary"],
      virada["summary"])
check("recalc não mexeu na contagem",
      (virada["data"]["after"]["verts"], virada["data"]["after"]["faces"])
      == (virada["data"]["before"]["verts"], virada["data"]["before"]["faces"]),
      (virada["data"]["after"]["verts"], virada["data"]["after"]["faces"]))
# tris_to_quads é a op da malha importada (foto→3D chega triangulada). Medido em tri2quad.log:
# a grade de triângulos coplanares perde os 32 tris a qualquer ângulo de 5° pra cima; a esfera
# UV não perde nenhum dos 64 do polo a 40° e a cara do addon perde 4 de 136 mesmo a 89°. O
# operador devolve {'FINISHED'} nos dois casos, então a conversão tem de aparecer na régua.
bm = bmesh.new()
bmesh.ops.create_grid(bm, x_segments=4, y_segments=4, size=0.5)
bmesh.ops.triangulate(bm, faces=list(bm.faces))
pano_me = bpy.data.meshes.new("SN_Pano")
bm.to_mesh(pano_me)
bm.free()
pano = bpy.data.objects.new("SN_Pano", pano_me)
scene.ensure_collection().objects.link(pano)
bpy.context.view_layer.update()  # sem isto o objeto novo não está no view layer (tools.py:574)
grade = ruler(pano)
check("malha 100% tri pede tris_to_quads no redo",
      grade["tris"] == 32 and grade["redo"] == ["tris_to_quads"],
      (grade["tris"], grade["redo"]))
junta = tools.tool_refine_mesh({"object": "SN_Pano", "ops": ["tris_to_quads"]})
check("tris_to_quads converte os pares coplanares",
      junta["data"]["before"]["tris"] == 32
      and junta["data"]["after"]["tris"] == 0
      and junta["data"]["after"]["faces"] == 16,
      (junta["data"]["before"]["tris"], junta["data"]["after"]["tris"],
       junta["data"]["after"]["faces"]))
check("o resultado conta a conversão", junta["data"]["applied"] == ["tris_to_quads: 32 → 0 triângulos"],
      junta["data"]["applied"])
check("tris_to_quads não criou não-manifold", junta["data"]["created"] == [],
      junta["data"]["created"])
check("grade convertida não pede mais nada", ruler(pano)["redo"] == [], ruler(pano)["issues"])
intactos = tools.tool_refine_mesh({"object": "SN_Bolinha", "ops": ["tris_to_quads"]})
check("no-op é dito no resultado, não escondido",
      intactos["data"]["after"]["tris"] == intactos["data"]["before"]["tris"]
      and "triângulos intactos" in intactos["data"]["applied"][0],
      intactos["data"]["applied"])
check("esfera de 12,5% tri não tem tris_to_quads no redo",
      "tris_to_quads" not in ruler(bola)["redo"], ruler(bola)["redo"])

solto = tools.tool_refine_mesh({"object": "SN_Bolinha", "ops": ["delete_loose"]})
check("delete_loose num mesh sem soltos não come nada",
      solto["data"]["after"]["verts"] == solto["data"]["before"]["verts"]
      and "delete_loose: nada a fazer" in solto["data"]["applied"],
      solto["data"]["applied"])

check("personagem continua de pé: corpo com as 3 cascas",
      ruler(bpy.data.objects["SN_Corpo"])["island_sizes"] == [1834, 1834, 802])
check("as 8 peças do rosto continuam filhas da cabeça",
      len(face.children) == 8 and all(child.parent is face for child in face.children),
      sorted(child.name for child in face.children))
check("refine não moveu a cabeça do pescoço",
      face.location[:] == encaixe and encaixe[2] > 1.0,
      (tuple(round(v, 3) for v in face.location), round(encaixe[2], 3)))

finished = True
print("RESULT", "PASS" if not failures else "FAIL", failures)
