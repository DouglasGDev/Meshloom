"""Prédio, monstro, casa em componentes, roupa vestida e troca de versão: o conjunto e cada peça se ajustam.

  blender --background --factory-startup --python blender/tests/test_sets.py [-- predios|monstros|resto]
"""

import json
import math
import os
import sys

import bpy
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "blender"))

from meshloom_addon import assembly, buildings, houses, modules as M, monsters, stage, surfaces, tools, wear

H = tools.HANDLERS
failures = []
only = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []


def check(label, condition, detail=""):
    print("PASS" if condition else "FAIL", label, detail, flush=True)
    if not condition:
        failures.append(label)


def refuses(label, tool, args, code="INVALID_PARAM"):
    count = len(bpy.data.objects)
    try:
        H[tool](args)
        check(label, False, "aceitou")
    except tools.ToolError as error:
        check(label, error.code == code and bool(error.hint) and len(bpy.data.objects) == count, f"{error.code} {error}")


def clean():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def obj(name):
    return bpy.data.objects[name]


def bounds(name):
    bpy.context.view_layer.update()
    b = assembly.bounds(obj(name))
    return b["min"], b["max"]


def color(name):
    return json.loads(obj(name)["meshloom_spec"]).get("color")


def section(name):
    return not only or name in only


schemas = {s["function"]["name"]: s["function"]["parameters"]["properties"] for s in tools.SCHEMAS}
for tool, keys in (("add_building", buildings.KEYS), ("add_monster", monsters.KEYS), ("wear_item", wear.KEYS), ("edit_house", houses.KEYS)):
    check(f"manual de {tool} não promete campo que não existe", set(schemas[tool]) - {"name", "object", "reset", "location_m", "rotation_deg", "attach"} <= set(keys), set(schemas[tool]) - set(keys))
check("manual lista prédios, monstros e peças de vestir", schemas["add_building"]["kind"]["enum"] == list(buildings.KINDS) and schemas["add_monster"]["kind"]["enum"] == list(monsters.KINDS) and schemas["wear_item"]["item"]["enum"] == list(wear.ITEMS), "rode blender/acervo/manual_pecas.py")

# ------------------------------------------------------------------ prédios
if section("predios"):
    for kind in buildings.KINDS:
        clean()
        out = H["add_building"]({"name": "SN_Predio", "kind": kind, "low_poly": kind == "arranha_ceu"})
        spec = assembly.read(obj("SN_Predio"))[1]
        lo, hi = bounds("SN_Predio")
        top = spec["ground_height_m"] + (spec["floors"] - 1) * spec["floor_height_m"]
        names = out["data"]["objects"]
        fine = all(np.isfinite([c for v in o.data.vertices for c in v.co]).all() and "meshloom_spec" in o for o in map(obj, names))
        check(f"prédio {kind}", len(names) >= 5 and fine and -0.2 < lo[2] <= 0.01 and top * 0.9 < hi[2] < top * 2.4 + 12 and len(set(names)) == len(names), f"{len(names)} peças, {[round(b - a, 1) for a, b in zip(lo, hi)]}")

    clean()
    H["add_building"]({"name": "SN_Predio", "kind": "predio_classico", "location_m": [5, 2, 0], "rotation_deg": 90})
    front = obj("SN_Predio_AndaresFrente")
    bpy.context.view_layer.update()
    check("frente acompanha o giro", front.matrix_world.translation.x > 5 + 4, front.matrix_world.translation[:])
    H["edit_module"]({"object": "SN_Predio_AndaresFrente", "color": "#AA3344"})
    H["set_transform"]({"object": "SN_Predio_Cobertura", "location_m": [5, 2, 30]})
    H["edit_building"]({"object": "SN_Predio_TerreoFrente", "floors": 9, "color": "#88AACC"})
    check("a peça que mudei guarda a cor quando o prédio muda", color("SN_Predio_AndaresFrente") == "#AA3344" and color("SN_Predio_AndaresFundo") == "#88AACC")
    check("a peça mudada ainda cresce com o prédio", json.loads(front["meshloom_spec"])["floors"] == 8, front["meshloom_spec"])
    bpy.context.view_layer.update()
    check("a peça que movi fica onde pus", abs(obj("SN_Predio_Cobertura").matrix_world.translation.z - 30) < 1e-3)
    H["edit_building"]({"object": "SN_Predio", "reset": True})
    check("reset volta tudo ao molde", color("SN_Predio_AndaresFrente") == "#88AACC" and obj("SN_Predio_Cobertura").matrix_world.translation.z != 30)
    H["edit_building"]({"object": "SN_Predio", "extras": []})
    check("acessório tirado sai da cena", "SN_Predio_Toldo1" not in bpy.data.objects and "SN_Predio_Calcada" not in bpy.data.objects)
    H["edit_building"]({"object": "SN_Predio", "split_floors": True, "floors": 4})
    check("andar por andar vira peça própria", "SN_Predio_Andar3Frente" in bpy.data.objects and "SN_Predio_AndaresFrente" not in bpy.data.objects)
    form = stage.tool_object_form({"object": "SN_Predio"})["data"]
    check("painel mostra os campos do prédio", form["tool"] == "edit_building" and {"floors", "facade", "extras", "sign"} <= {f["key"] for f in form["fields"]})
    form = stage.tool_object_form({"object": "SN_Predio_Andar3Frente"})["data"]
    check("painel mostra os campos da peça", form["tool"] == "edit_module" and {"style", "count", "floors", "color"} <= {f["key"] for f in form["fields"]})
    count = len(bpy.data.objects)
    out = H["duplicate_object"]({"object": "SN_Predio", "mode": "linear", "count": 2, "offset_m": [30, 0, 0]})
    check("copiar leva todas as peças", len(bpy.data.objects) >= count * 2, f"{count} → {len(bpy.data.objects)}")
    twin = next(o for o in bpy.data.objects if assembly.TAG in o and o.name != "SN_Predio")
    H["edit_building"]({"object": twin.name, "color": "#112233"})
    check("a cópia muda sozinha", color("SN_Predio_Andar3Frente") == "#88AACC" and color(twin.name + "_Andar3Frente") == "#112233", twin.name)
    H["delete_object"]({"object": "SN_Predio"})
    check("apagar leva as peças", not [o for o in bpy.data.objects if o.name.startswith("SN_Predio_Andar")] and twin.name in bpy.data.objects)
    refuses("tipo de prédio desconhecido", "add_building", {"name": "SN_Outro", "kind": "piramide"})
    refuses("fachada desconhecida", "add_building", {"name": "SN_Outro", "kind": "hotel", "facade": "gelo"})
    refuses("prédio absurdo", "add_building", {"name": "SN_Outro", "kind": "hotel", "floors": 80, "width_m": 200})
    refuses("nome repetido", "add_building", {"name": twin.name, "kind": "hotel"}, "OBJECT_EXISTS")

# ------------------------------------------------------------------ monstros
if section("monstros"):
    for kind in monsters.KINDS:
        clean()
        out = H["add_monster"]({"name": "SN_Bicho", "kind": kind, "location_m": [3, 1, 0]})
        s = assembly.read(obj("SN_Bicho"))[1]
        lo, hi = bounds("SN_Bicho")
        tall = hi[2] - lo[2]
        fine = all(np.isfinite([c for v in o.data.vertices for c in v.co]).all() for o in map(obj, out["data"]["objects"]))
        check(f"monstro {kind}", fine and abs(lo[2]) < 0.09 * s["height_m"] + (0.4 * s["height_m"] if s["body"] in ("esfera", "polvo", "fantasma") else 0) and 0.7 * s["height_m"] < tall < 2.1 * s["height_m"], f"{len(out['data']['objects'])} peças, {tall:.2f} de {s['height_m']} m, chão {lo[2]:.3f}")
    for part, table in (("body", monsters.STYLES("corpo")), ("head", monsters.STYLES("cabeca")), ("arms", monsters.STYLES("braco")), ("wings", monsters.STYLES("asa")), ("tail", monsters.STYLES("cauda"))):
        clean()
        H["add_monster"]({"name": "SN_Bicho", "low_poly": True})
        for style in table:
            H["edit_monster"]({"object": "SN_Bicho", part: style})
        check(f"troca de {part} no mesmo monstro", assembly.read(obj("SN_Bicho"))[1][part] == table[-1] and len([o for o in bpy.data.objects if o.name.startswith("SN_Bicho")]) == len(monsters.plan(assembly.read(obj("SN_Bicho"))[1])))
    clean()
    H["add_monster"]({"name": "SN_Hidra", "kind": "hidra"})
    check("cinco cabeças, cinco mandíbulas", all(f"SN_Hidra_{p}{i}" in bpy.data.objects for p in ("Cabeca", "Mandibula", "Pescoco") for i in range(1, 6)))
    check("mandíbula presa à cabeça certa", obj("SN_Hidra_Mandibula3").parent == obj("SN_Hidra_Cabeca3") and obj("SN_Hidra_Cabeca3").parent == obj("SN_Hidra_Pescoco3"))
    H["edit_monster"]({"object": "SN_Hidra", "heads": 2})
    check("tirar cabeças tira as peças delas", "SN_Hidra_Cabeca3" not in bpy.data.objects and "SN_Hidra_3OlhoE" not in bpy.data.objects)
    clean()
    H["add_monster"]({"name": "SN_Dragao", "kind": "dragao"})
    e, d = obj("SN_Dragao_AsaE"), obj("SN_Dragao_AsaD")
    check("asas espelhadas", abs(e.location.x + d.location.x) < 1e-4 and d.scale.x == -1 and e.data == d.data)
    H["edit_module"]({"object": "SN_Dragao_ChifreE", "style": "galhada"})
    H["edit_monster"]({"object": "SN_Dragao", "color": "#224488", "height_m": 8})
    check("chifre trocado à mão fica", json.loads(obj("SN_Dragao_ChifreE")["meshloom_spec"])["style"] == "galhada" and json.loads(obj("SN_Dragao_ChifreD")["meshloom_spec"])["style"] == "curvo")
    lo, _ = bounds("SN_Dragao")
    check("crescer não afunda no chão", abs(lo[2]) < 0.5, lo[2])
    rest = {o.name: tuple(o.rotation_euler) for o in obj("SN_Dragao").children_recursive}
    for action in monsters.ACTIONS:
        out = H["animate_monster"]({"object": "SN_Dragao", "action": action, "frame_start": 1, "cycle_frames": 24, "frame_end": 49})
        sc = bpy.context.scene
        poses = []
        for f in (1, 7, 25):
            sc.frame_set(f)
            bpy.context.view_layer.update()
            poses.append(np.array([v for o in obj("SN_Dragao").children_recursive for v in o.rotation_euler]))
        moved = action in ("andar", "voar") or np.abs(poses[1] - poses[0]).max() > 0.01
        check(f"animação {action} mexe e fecha o ciclo", moved and np.abs(poses[1] - poses[0]).max() > 0.005 and np.abs(poses[2] - poses[0]).max() < 0.02, f"{np.abs(poses[1] - poses[0]).max():.3f} {np.abs(poses[2] - poses[0]).max():.3f}")
    actions = len(bpy.data.actions)
    H["animate_monster"]({"object": "SN_Dragao", "action": "parado"})
    check("animar de novo não acumula ação velha", len(bpy.data.actions) <= actions, f"{actions} → {len(bpy.data.actions)}")
    H["edit_monster"]({"object": "SN_Dragao", "color": "#882222"})
    check("mudar a cor não perde a animação", obj("SN_Dragao_AsaE").animation_data is not None)
    refuses("perna em corpo sem quadril", "add_monster", {"name": "SN_Outro", "kind": "slime", "legs": "ave"})
    refuses("cabeça que não existe", "add_monster", {"name": "SN_Outro", "head": "unicornio"})
    refuses("animar o que não é monstro", "animate_monster", {"object": (H["add_module"]({"name": "SN_Mesa", "kind": "mesa"}), "SN_Mesa")[1], "action": "andar"})
    H["add_monster"]({"name": "SN_Ogro", "kind": "ogro", "location_m": [20, 0, 0]})
    out = H["wear_item"]({"object": "SN_Ogro_Cabeca", "item": "viking"})
    lo, hi = bounds("SN_Ogro")
    hat = tools._bbox_world(obj(out["data"]["objects"][0]))
    check("elmo fica no alto da cabeça do ogro", hat["max"][2] > hi[2] - 1e-3 and abs((hat["min"][0] + hat["max"][0]) / 2 - 20) < 0.1 and hat["min"][2] > 2.0, hat)
    out = H["wear_item"]({"object": "SN_Ogro", "item": "ombreira"})
    check("ombreira vem em par", len(out["data"]["objects"]) == 2)
    H["wear_item"]({"object": "SN_Ogro", "item": "viking", "color": "#334455"})
    check("vestir de novo troca, não empilha", len([o for o in bpy.data.objects if "Viking" in o.name]) == 1)
    H["edit_monster"]({"object": "SN_Ogro", "color": "#556677"})
    check("mudar o monstro mantém o que ele veste", "SN_Ogro_Viking" in bpy.data.objects)
    refuses("peça sem lugar no corpo", "wear_item", {"object": (H["add_monster"]({"name": "SN_Slime", "kind": "slime"}), "SN_Slime")[1], "item": "ombreira"})
    refuses("peça de vestir desconhecida", "wear_item", {"object": "SN_Ogro", "item": "sapato_de_ferro"})

# ------------------------------------------------------------------ casa em componentes, versões, pessoa vestida
if section("resto"):
    clean()
    plan = {"plan": ["QQQQBBB", "QQQQHHH", "SSSSHCC", "SSSSSCC", "SSSSSVV"], "cell_m": 1.2}
    whole = H["build_house"]({"name": "SN_Casa", **plan})["data"]
    parts = H["build_house"]({"name": "SN_Pecas", "version": "componentes", **plan})["data"]
    a, b = bounds("SN_Casa"), bounds("SN_Pecas")
    check("a casa picotada ocupa o mesmo lugar da inteira", max(abs(p - q) for u, v in zip(a, b) for p, q in zip(u, v)) < 0.06, f"{a} {b}")
    kinds = [json.loads(obj(n)["meshloom_spec"])["kind"] for n in parts["objects"]]
    check("parede, janela, porta, piso e telhado soltos", {"parede", "janela", "porta", "piso", "telhado", "guarda_corpo"} <= set(kinds) and kinds.count("porta") == len(whole["doors"]), str({k: kinds.count(k) for k in set(kinds)}))
    window = next(n for n in parts["objects"] if "Janela" in n)
    H["edit_module"]({"object": window, "style": "quadriculada"})
    H["edit_house"]({"object": "SN_Pecas", "wall_color": "#C8D8C0", "floors": 2})
    check("mudar a casa mantém a janela que troquei", json.loads(obj(window)["meshloom_spec"])["style"] == "quadriculada" and any("Andar2" in o.name for o in bpy.data.objects))
    refuses("planta ruim é recusada antes de mexer na cena", "edit_house", {"object": "SN_Pecas", "plan": []})
    count = len([o for o in obj("SN_Pecas").children_recursive]) + 1
    one = H["make_version"]({"object": "SN_Pecas", "version": "inteira", "name": "SN_Junta"})["data"]
    check("versão inteira é uma malha só, e a picotada continua", one["pieces"] == count and not obj("SN_Junta").children and "SN_Pecas" in bpy.data.objects)
    size = lambda n: [q - p for p, q in zip(*bounds(n))]
    check("juntar não muda a medida", max(abs(p - q) for p, q in zip(size("SN_Junta"), size("SN_Pecas"))) < 1e-3)
    again = H["make_version"]({"object": "SN_Junta", "version": "componentes", "name": "SN_Solta", "keep_original": False})["data"]
    check("picotar devolve as mesmas peças e troca a original", len(again["objects"]) == count and "SN_Junta" not in bpy.data.objects and any("Parede03" in n for n in again["objects"]), len(again["objects"]))
    check("picotar não muda a medida", max(abs(p - q) for p, q in zip(size("SN_Solta"), size("SN_Pecas"))) < 1e-3)
    H["add_module"]({"name": "SN_Mesa", "kind": "mesa"})
    out = H["make_version"]({"object": "SN_Mesa", "version": "componentes"})["data"]
    check("peça comum também se separa em partes", len(out["objects"]) >= 2, out["objects"])
    refuses("juntar o que já é um só", "make_version", {"object": "SN_Mesa", "version": "inteira"})
    refuses("picotar o que já está em peças", "make_version", {"object": "SN_Pecas", "version": "componentes"})
    refuses("versão desconhecida", "make_version", {"object": "SN_Mesa", "version": "meia"})

    H["add_module"]({"name": "SN_Letreiro", "kind": "letreiro", "text": "Pão & Cia"})
    first = obj("SN_Letreiro").dimensions.x
    H["edit_module"]({"object": "SN_Letreiro", "text": "Padaria São João"})
    check("texto do letreiro muda com acento", obj("SN_Letreiro").dimensions.x <= 3.0 + 1e-3 and json.loads(obj("SN_Letreiro")["meshloom_spec"])["text"] == "Padaria São João" and first > 0.5)
    H["add_module"]({"name": "SN_Garagem", "kind": "portao_garagem"})
    closed = obj("SN_Garagem").dimensions.y
    H["edit_module"]({"object": "SN_Garagem", "open_deg": 90})
    check("portão seccional recolhe para o teto", obj("SN_Garagem").dimensions.y > closed + 1.5, obj("SN_Garagem").dimensions[:])

    from meshloom_addon import people

    if os.path.isfile(os.path.join(people.library_dir(), "gente", "gente.json")):
        for years, item in ((30, "cowboy"), (7, "cowboy")):
            clean()
            H["add_human"]({"name": "SN_Ana", "age": years, "location_m": [2, 0, 0], "rotation_deg": 40})
            out = H["wear_item"]({"object": "SN_Ana", "item": item})["data"]["objects"][0]
            bpy.context.view_layer.update()
            rig = obj("SN_Ana_Rig")
            head = rig.matrix_world @ rig.pose.bones["head"].tail
            box = tools._bbox_world(obj(out))
            middle = [(p + q) / 2 for p, q in zip(box["min"], box["max"])]
            check(f"chapéu na cabeça de quem tem {years} anos", math.dist(middle[:2], head[:2]) < 0.09 and abs(middle[2] - head.z) < 0.17, f"{middle} {head[:]}")
        check("chapéu esconde o cabelo", obj("SN_Ana_Cabelo").hide_render)
        before = obj(out).matrix_world.translation.copy()
        bone = obj("SN_Ana_Rig").pose.bones["head"]
        bone.rotation_mode = "XYZ"
        bone.rotation_euler = (math.radians(35), 0, 0)
        bpy.context.view_layer.update()
        check("o chapéu acompanha a cabeça", (obj(out).matrix_world.translation - before).length > 0.02)
        H["edit_module"]({"object": out, "color": "#223344"})
        H["edit_human"]({"object": "SN_Ana", "skin": "negra"})
        check("trocar a aparência mantém o chapéu e a cor dele", out in bpy.data.objects and color(out) == "#223344" and obj(out).parent == obj("SN_Ana_Rig"))
    else:
        print("SKIP pessoas vestidas: acervo não instalado")

print("RESULT", "PASS" if not failures else "FAIL", failures)
