"""Pessoas, cabelo em fios e animais. Precisa do acervo (MESHLOOM_ACERVO_DIR ou ~/.meshloom/programas/acervo).

  blender --background --factory-startup --python blender/tests/test_living.py -- [pessoas] [fisica] [penteados1] [penteados2] [andar] [animais]
"""

import json
import os
import sys
import tempfile

import bpy
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "blender"))
STATE = os.environ["MESHLOOM_STATE_DIR"] = tempfile.mkdtemp(prefix="meshloom-test-")

from meshloom_addon import animals, hair, people, scene, tools

ONLY = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
failures, passed = [], 0


def check(label, condition, detail=""):
    global passed
    print("PASS" if condition else "FAIL", label, detail, flush=True)
    passed += bool(condition)
    if not condition:
        failures.append(label)


def call(tool, **args):
    return tools.HANDLERS[tool](args)


def refuse(label, code, tool, **args):
    before = set(bpy.data.objects.keys())
    try:
        call(tool, **args)
        check(label, False, "aceitou")
    except tools.ToolError as error:
        check(label, error.code == code and bool(error.hint) and set(bpy.data.objects.keys()) == before, f"{error.code}: {error}")


def cloud(name):
    obj = bpy.data.objects[name].evaluated_get(bpy.context.evaluated_depsgraph_get())
    data = obj.data
    items, key = (data.points, "position") if obj.type == "CURVES" else (data.vertices, "co")
    out = np.empty(len(items) * 3, np.float32)
    items.foreach_get(key, out)
    m = np.array(obj.matrix_world)
    return out.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]


def test_people():
    r = call("add_human", name="SN_Ana", gender="female", age=30, face_seed=1, location_m=[1, 0, 0])
    body = cloud("SN_Ana")
    check("altura padrão de mulher", abs(body[:, 2].max() - 1.64) < 0.05, f"{body[:, 2].max():.3f}")
    low = min(cloud(n)[:, 2].min() for n in r["data"]["parts"] if bpy.data.objects[n].type == "MESH")
    check("sola no chão", abs(low) < 0.005, f"{low:.4f}")
    check("nasce no lugar pedido", abs(np.median(body[:, 0]) - 1) < 0.05)
    rig = bpy.data.objects["SN_Ana_Rig"]
    missing = [b for b in ("root", "hips", "spine", "chest", "neck", "head", "upper_arm.L", "forearm.R", "hand.L", "thigh.R", "shin.L", "foot.R") if b not in rig.data.bones]
    check("ossos de add_armature presentes", not missing, str(missing))
    arm = rig.data.bones["upper_arm.L"]
    check("braço solto ao lado do corpo", (arm.tail_local - arm.head_local).normalized().z < -0.95)
    keys = bpy.data.objects["SN_Ana"].data.shape_keys.key_blocks
    check("bocas e expressões", all(k in keys for k in ("blink", "viseme_A", "viseme_X", *people.EXPRESSIONS)))
    faces = {}
    for seed in (1, 2, 3):
        v = people._shape({}, "female", 30, {"weight": 0.5, "muscle": 0.5}, "morena", seed, {})
        faces[seed] = v[people._body()["w"][:, people.BONE_INDEX["head"]] > 0.9]
    check("cada face_seed é outro rosto", all(np.abs(faces[a] - faces[b]).max() > 0.01 for a, b in ((1, 2), (2, 3), (1, 3))))
    base = people._shape({}, "female", 30, {"weight": 0.5, "muscle": 0.5}, "morena", 0, {})
    dead = [f for f in people.FEATURES for sign in (-1, 1) if np.abs(people._shape({}, "female", 30, {"weight": 0.5, "muscle": 0.5}, "morena", 0, {f: sign}) - base).max() < 1e-3]
    check(f"os {len(people.FEATURES)} traços mudam o rosto nos dois sentidos", not dead, str(dead))
    schema = next(s["function"] for s in tools.SCHEMAS if s["function"]["name"] == "add_human")["parameters"]["properties"]
    check("schema e código têm os mesmos argumentos", set(schema) == people.HUMAN_KEYS, str(set(schema) ^ people.HUMAN_KEYS))
    check("schema lista todos os penteados", set(schema["hair"]["enum"]) == {*hair.STYLES, "careca"})
    check("schema cita todas as roupas", all(slug in json.dumps(schema) for slug in people.catalog()["roupas"]), str([s for s in people.catalog()["roupas"] if s not in json.dumps(schema)]))

    call("pose_bone", armature="SN_Ana_Rig", action_name="SN_Vira", poses=[{"bone": "head", "frame": 1, "rotation_deg": [0, 0, 0]}, {"bone": "head", "frame": 10, "rotation_deg": [0, 50, 0]}])
    call("set_face_pose", object="SN_Ana", blink=1.0)
    old = cloud("SN_Ana")
    r = call("edit_human", object="SN_Ana", hair="chanel", hair_color="ruivo", eyes="#3366AA", face={"nariz_largura": 0.8}, lips_color="#AA2233", freckles=0.5)
    rig = bpy.data.objects["SN_Ana_Rig"]
    check("edit_human muda o rosto", len(cloud("SN_Ana")) != len(old) or np.abs(cloud("SN_Ana") - old).max() > 1e-3)
    check("edit_human mantém a animação", rig.animation_data and rig.animation_data.action.name == "SN_Vira")
    check("edit_human mantém lugar e piscada", abs(rig.location.x - 1) < 1e-5 and bpy.data.objects["SN_Ana"].data.shape_keys.key_blocks["blink"].value == 1.0)
    check("edit_human não deixa sobra", not [o.name for o in bpy.data.objects if "Troca" in o.name or ".0" in o.name])
    check("resumo da cena não mostra a física", not [n for n in scene.snapshot_state() if "Guias" in str(n) or "Colisor" in str(n)])
    out = call("export_model", objects=["SN_Ana"], format="glb")
    check("GLB leva corpo, roupa e cabelo em fitas", out["data"]["verified"]["tris"] > 60000 and "fitas" in out["summary"], out["summary"][:120])
    check("exportar não deixa sobra", not [o.name for o in bpy.data.objects if "Fitas" in o.name])
    call("add_human", name="SN_Rui", gender="male", age=8, beard="nenhuma", hair="careca", outfit="jeans_camiseta_m")
    tall = cloud("SN_Rui")[:, 2].max()
    check("criança tem altura de criança", 1.1 < tall < 1.45, f"{tall:.2f}")
    refuse("nome repetido", "OBJECT_EXISTS", "add_human", name="SN_Ana", gender="female")
    refuse("penteado inventado", "INVALID_PARAM", "add_human", name="SN_Eva", gender="female", hair="topetudo")
    refuse("traço inventado", "INVALID_PARAM", "add_human", name="SN_Eva", gender="female", face={"nariz_azul": 1})
    refuse("roupa de homem em mulher", "INVALID_PARAM", "add_human", name="SN_Eva", gender="female", outfit="terno_m")
    refuse("edição com erro não apaga a pessoa", "INVALID_PARAM", "edit_human", object="SN_Ana", hair="xx")
    call("add_primitive", type="cube", name="SN_Cubo", dimensions_m=[1, 1, 1])
    refuse("edit_human em cubo", "NOT_A_HUMAN", "edit_human", object="SN_Cubo", hair="curto")
    call("delete_object", object="SN_Ana")
    call("delete_object", object="SN_Rui_Rig")
    check("apagar leva tudo junto", [o.name for o in bpy.data.objects if o.name.startswith("SN_")] == ["SN_Cubo"], str([o.name for o in bpy.data.objects]))
    keep = os.environ.get("MESHLOOM_ACERVO_DIR")
    os.environ["MESHLOOM_ACERVO_DIR"] = os.path.join(STATE, "vazio")
    people._cache.clear()
    refuse("sem acervo, manda instalar", "LIBRARY_MISSING", "add_human", name="SN_Eva", gender="female")
    del os.environ["MESHLOOM_ACERVO_DIR"]
    if keep:
        os.environ["MESHLOOM_ACERVO_DIR"] = keep


def test_hair():
    call("add_human", name="SN_Lia", gender="female", age=25, hair="longo")
    sc = bpy.context.scene
    rig = bpy.data.objects["SN_Lia_Rig"]
    call("pose_bone", armature="SN_Lia_Rig", action_name="SN_Vira", poses=[{"bone": "head", "frame": f, "rotation_deg": [0, a, 0]} for f, a in ((1, 0), (8, -60), (16, 60), (24, 0))])
    strands = bpy.data.objects["SN_Lia_Cabelo"]
    k = len(strands.data.curves[0].points)
    rest = np.empty(len(strands.data.points) * 3, np.float32)
    strands.data.points.foreach_get("position", rest)
    rest = rest.reshape(-1, k, 3)
    lag, root = 0, 0
    for frame in range(1, 25):
        sc.frame_set(frame)
        if frame in (1, 12, 16, 20):
            ev = strands.evaluated_get(bpy.context.evaluated_depsgraph_get())
            now = np.empty(len(ev.data.points) * 3, np.float32)
            ev.data.points.foreach_get("position", now)
            move = np.linalg.norm(now.reshape(-1, k, 3) - rest, axis=2)
            root = max(root, move[:, 0].max())
            lag = max(lag, np.median(move[:, -1])) if frame > 1 else lag
            if frame == 1:
                check("parada, o penteado fica como nasceu", np.median(move) < 0.004, f"{np.median(move):.4f}")
            check(f"quadro {frame}: fios finitos e perto da cabeça", np.isfinite(now).all() and np.abs(now).max() < 3)
    check("a ponta atrasa quando a cabeça vira", lag > 0.02, f"{lag:.3f} m")
    check("a raiz não descola", root < 0.004, f"{root:.4f} m")
    sc.frame_set(1)


def test_styles(half):
    call("add_human", name="SN_Lia", gender="female", age=25, hair="longo")
    for style in list(hair.STYLES)[half::2]:
        call("edit_human", object="SN_Lia", hair=style, hair_physics=False)
        p = cloud("SN_Lia_Cabelo")
        check(f"penteado {style}", np.isfinite(p).all() and len(p) > 20000 and p[:, 2].max() < 1.85 and np.abs(p[:, 0]).max() < 0.35, f"{len(p)} pontos, topo {p[:, 2].max():.2f}")
    call("edit_human", object="SN_Lia", gender="male", hair="curto")
    lia = bpy.data.objects["SN_Lia"]
    slot = next(i for i, m in enumerate(lia.data.materials) if "Olhos" in m.name)
    ball = [(lia.matrix_world @ lia.data.vertices[i].co).z for f in lia.data.polygons if f.material_index == slot for i in f.vertices]
    eyes = (min(ball) + max(ball)) / 2
    for kind in people.BEARDS[1:][half::2]:
        call("edit_human", object="SN_Lia", beard=kind)
        p = cloud("SN_Lia_Barba")
        check(f"barba {kind}", len(p) > 3000 and p[:, 2].max() < eyes and p[:, 1].mean() < bpy.data.objects["SN_Lia_Rig"].pose.bones["head"].head.y, f"{len(p)} pontos, {(eyes - p[:, 2].max()) * 100:.1f} cm abaixo dos olhos, y {p[:, 1].mean():.3f}")


def test_walk():
    import re

    text = open(os.path.join(ROOT, "app", "skills", "animar-caminhada", "SKILL.md"), encoding="utf-8").read()
    code = re.search(r"```python\n(.*?)```", text, re.S)[1].replace("SN_Rig", "SN_Ana_Rig")
    call("add_human", name="SN_Ana", gender="female", age=28, hair="rabo_de_cavalo")
    call("python_exec", code=code, description="caminhada da receita")
    sc, rig, strands = bpy.context.scene, bpy.data.objects["SN_Ana_Rig"], bpy.data.objects["SN_Ana_Cabelo"]
    k = len(strands.data.curves[0].points)
    seg = lambda p: np.linalg.norm(np.diff(p.reshape(-1, k, 3), axis=1), axis=2).sum(1)
    rest, lows, stretch, back = None, [], [], []
    for frame in [*range(1, 34), 45, 60, 75]:  # em sequência e depois pulando
        sc.frame_set(frame)
        hair_now = cloud("SN_Ana_Cabelo")
        rest = seg(hair_now) if rest is None else rest
        stretch.append(np.percentile(seg(hair_now) / rest, 99))
        back.append(hair_now[:, 1].max() - rig.location.y)
        if frame % 4 == 1:
            lows.append(min(cloud(o.name)[:, 2].min() for o in rig.children_recursive if o.type == "MESH" and not o.hide_render))
    check("andando, o pé fica no chão", max(map(abs, lows)) < 0.04, f"{min(lows):.3f} a {max(lows):.3f}")
    check("andando, o cabelo não estica", max(stretch) < 1.2, f"{max(stretch):.2f}×")
    check("andando, o cabelo fica junto da cabeça", max(back) < 0.35, f"{max(back):.2f} m atrás")


def test_animals():
    cat = animals.catalog()
    folder = os.path.join(people.library_dir(), "bichos")
    check("60 animais ou mais", len(cat) >= 60, str(len(cat)))
    check("todo animal tem arquivo, autor, licença e fonte", all(os.path.isfile(os.path.join(folder, r["arquivo"])) and r["autor"] and r["licenca"] in ("CC0", "CC BY 4.0") and r["fonte"].startswith("https://") for r in cat.values()))
    text = json.dumps(animals.SCHEMAS, ensure_ascii=False)
    check("schema lista todos", all(slug in text for slug in cat), str([s for s in cat if s not in text]))
    for words, slug in (("onça-pintada", "onca"), ("cachorros", "cachorro"), ("T-Rex", "tiranossauro"), ("beija flor", "beija_flor"), ("jaguar", "onca"), ("Leão", "leoa")):
        check(f"{words} vira {slug}", animals.find(words) == slug, animals.find(words))
    for slug, row in cat.items():
        r = call("add_animal", name="SN_Bicho", species=slug, duration_s=2)
        body = [n for n in r["data"]["parts"] if bpy.data.objects[n].type == "MESH"]
        ok = bool(body) and set(r["data"]["clips"]) == set(row["clipes"]) and r["data"]["tris"] > 500
        if not row["flutua"] and r["data"]["playing"]:
            low = min(cloud(n)[:, 2].min() for n in body)
            check(f"{slug}: pisa no chão", abs(low) < 0.06 * max(row["medidas_m"]), f"{low:.3f} m")
        gone = call("delete_object", object="SN_Bicho")["data"]["removed"]
        check(f"{slug}: abre e sai inteiro", ok and len(gone) == len(r["data"]["parts"]) + 1 and not [o for o in bpy.data.objects if o.name.startswith("SN_Bicho")], f"{r['data']['size_m']}")
    r = call("add_animal", name="SN_Lobo", species="lobo", animation="anda", duration_s=4, travel_m=4.8, size_m=2.6)
    sc = bpy.context.scene
    main = next(n for n in r["data"]["parts"] if n.endswith("_Corpo"))
    a = cloud(main)
    sc.frame_set(sc.frame_end)
    b = cloud(main)
    check("travel_m anda para a frente", abs((b - a)[:, 1].mean() + 4.8) < 0.4, f"{(b - a)[:, 1].mean():.2f}")
    sc.frame_set(9)
    c = cloud(main) - [0, bpy.data.objects["SN_Lobo"].location.y, 0]
    check("o passo acompanha o percurso", bpy.data.objects["SN_Lobo"]["meshloom_speed"] > 1.0, f"{bpy.data.objects['SN_Lobo']['meshloom_speed']:.2f}×")
    check("peça interna não polui o resumo", not [o["name"] for o in scene.digest()["objects"] if "_No" in o["name"] or "_Rig" in o["name"]])
    check("o clipe mexe as pernas", np.abs((c - a) - (c - a).mean(0)).max() > 0.05)
    call("animate_animal", object="SN_Lobo", animation="corre", travel_m=8)
    check("troca de clipe e percurso", call("animate_animal", object="SN_Lobo")["data"]["playing"] == "corre")
    refuse("clipe inventado", "INVALID_PARAM", "animate_animal", object="SN_Lobo", animation="voa")
    refuse("animal fora do acervo", "SPECIES_NOT_FOUND", "add_animal", name="SN_X_um", species="unicórnio")
    refuse("arquivo que não existe", "FILE_NOT_FOUND", "add_animal", name="SN_Xis", path="C:/nada.glb")
    refuse("animate_animal em outro objeto", "OBJECT_NOT_FOUND", "animate_animal", object="SN_Nada")
    check("apagar animal não deixa animação sobrando", len(bpy.data.actions) <= 8, f"{len(bpy.data.actions)} ações")
    call("add_animal", name="SN_Aranha", species="aranha")
    out = call("export_model", objects=["SN_Lobo"], format="glb")
    call("delete_object", object="SN_Lobo")
    r = call("add_animal", name="SN_Meu", path=out["data"]["path"], size_m=1.0)
    check("abre o .glb do usuário com a animação", bool(r["data"]["clips"]) and bool(r["data"]["armature"]), str(r["data"]["clips"]))
    check("o GLB do lobo não leva clipe da aranha", len(r["data"]["clips"]) <= 6, str(list(r["data"]["clips"])))


scene.clear_scene()
if not os.path.isdir(people.library_dir()):
    print("SKIP sem o acervo em", people.library_dir())
    sys.exit(0)
try:
    for name, test in (("pessoas", test_people), ("fisica", test_hair), ("penteados1", lambda: test_styles(0)), ("penteados2", lambda: test_styles(1)), ("andar", test_walk), ("animais", test_animals)):
        if not ONLY or name in ONLY:
            scene.clear_scene()  # as partes repetem nomes de pessoa e contam as animações
            for action in list(bpy.data.actions):
                bpy.data.actions.remove(action)
            test()
except Exception:
    import traceback

    traceback.print_exc()
    failures.append("exceção")
print(f"{passed} ok, {len(failures)} falhas: {failures}")
sys.stdout.flush()
os._exit(1 if failures else 0)
