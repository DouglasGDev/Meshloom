"""Monta a coleção de animais do acervo a partir de modelos CC0 e CC-BY do Objaverse.

    blender --background --factory-startup --python bichos.py -- <pasta com sel.json, glb/ e glb2/> <saída> [parte] [partes]

Cada animal sai normalizado: tamanho real em metros, olhando para -Y, pés (ou centro, para quem voa e
nada) na origem, sem chão de estúdio, com clipes de nome claro e o crédito do autor em bichos.json.
"""

import json
import math
import os
import re
import sys
import tempfile

import bpy
import numpy as np
from mathutils import Matrix, Vector

SOURCE, OUT = sys.argv[sys.argv.index("--") + 1 :][:2]
PART, PARTS = [int(x) for x in (sys.argv[sys.argv.index("--") + 3 :] or [0, 1])][:2]
TEMP = tempfile.mkdtemp()
# Têm esqueleto e vieram sem andar: o passo é nosso (andar.py).
WALKERS = {"cachorro", "cavalo", "vaca", "elefante", "porco", "onca", "rato"}
MAX_TRIS, MAX_TEXTURE = 40000, 1024

# slug: (id, nome, termos, medida "a" altura / "c" maior lado no chão, metros, giro em graus, extras)
ANIMALS = {
    "cachorro": (0, "Cachorro shiba", "cão cao dog shiba filhote", "a", 0.50, 0, {"pose": "standing", "clips": {"standing": "parado", "sitting": "sentado", "shake": "da_a_pata", "rollover": "rola", "play_dead": "finge_de_morto"}}),
    "gato": (12, "Gato preto", "cat felino gatinho", "a", 0.45, 0, {"clips": {"": "rabo"}}),
    "cavalo": (19, "Cavalo", "horse egua pangaré", "a", 1.95, 0, {"clips": {"": "parado"}}),
    "cavalo_galope": (1164, "Cavalo galopando", "horse run galope correndo", "a", 1.95, -90, {"clips": {"": "galope"}, "floor": True}),
    "vaca": (27, "Vaca", "cow boi gado", "a", 1.55, 90, {"clips": {"": "parado"}}),
    "vaca_malhada": (1064, "Vaca malhada", "cow boi gado leiteira", "a", 1.50, 0, {}),
    "coelho": (36, "Coelho", "rabbit lebre", "a", 0.32, 0, {}),
    "beija_flor": (40, "Beija-flor", "hummingbird colibri ave passaro", "c", 0.12, 0, {"clips": {"": "voo"}, "air": True}),
    "gaivota": (41, "Gaivota", "seagull ave passaro", "c", 1.20, 90, {"clips": {"": "voo"}, "air": True}),
    "galinha": (44, "Galinha", "chicken hen ave", "a", 0.42, -90, {"clips": {"": "anda"}}),
    "galo": (1149, "Galo", "rooster cock ave", "a", 0.60, 0, {"clips": {"": "parado"}}),
    "peixe_dourado": (48, "Peixe-dourado", "goldfish kinguio peixe", "a", 0.12, 90, {"clips": {"": "nada"}, "air": True}),
    "peixe_palhaco": (1138, "Peixe-palhaço", "clownfish nemo peixe", "c", 0.10, 0, {"air": True}),
    "cavalo_marinho": (1135, "Cavalo-marinho", "seahorse", "a", 0.15, 0, {"clips": {"": "nada"}, "air": True}),
    "lagarto": (57, "Lagarto", "lizard skink reptil", "c", 0.22, 0, {"drop": "^Plane_"}),
    "dragao_de_komodo": (60, "Dragão-de-komodo", "komodo lizard reptil", "c", 2.60, -90, {}),
    "joaninha": (87, "Joaninha", "ladybug besouro inseto beetle", "c", 0.006, -90, {}),
    "borboleta": (95, "Borboleta azul", "butterfly inseto", "c", 0.11, 0, {"clips": {"": "voo"}, "air": True}),
    "camelo": (101, "Dromedário", "camel dromedario", "a", 2.20, 0, {}),
    "caranguejo": (107, "Caranguejo", "crab siri crustaceo", "c", 0.16, 0, {}),
    "veado": (121, "Veado", "deer cervo alce rena", "a", 1.95, 0, {}),
    "golfinho": (123, "Golfinho", "dolphin", "c", 2.60, 0, {"clips": {"": "nada"}, "air": True}),
    "tubarao": (264, "Tubarão", "shark", "c", 4.20, 0, {"clips": {"": "nada"}, "air": True}),
    "elefante": (142, "Elefante", "elephant", "a", 3.10, -90, {"clips": {"": "parado"}}),
    "sapo": (153, "Sapo", "frog ra perereca anfibio", "c", 0.13, -90, {"clips": {"": "parado"}}),
    "girafa": (159, "Girafa", "giraffe", "a", 5.00, 0, {"clips": {"": "anda"}}),
    "cabra": (167, "Cabra", "goat bode", "a", 0.95, 0, {}),
    "porco": (184, "Porco", "pig hog suino", "a", 0.85, 0, {"clips": {"": "parado"}}),
    "coruja": (222, "Coruja-das-torres", "owl suindara ave", "a", 0.45, 0, {}),
    "coruja_das_neves": (219, "Coruja-das-neves", "snowy owl ave", "c", 1.40, 0, {"clips": {"": "voo"}, "air": True}),
    "quetzal": (225, "Quetzal", "ave passaro tropical", "c", 0.90, 0, {"clips": {"": "voo"}, "air": True}),
    "arara": (230, "Arara-vermelha", "macaw papagaio parrot ave", "a", 0.85, 0, {}),
    "pinguim_imperador": (235, "Pinguim-imperador", "penguin", "a", 1.15, 0, {"clips": {"": "bate_asas"}}),
    "pinguim": (1159, "Pinguim-azul", "penguin", "a", 0.33, 180, {}),
    "urso_polar": (244, "Urso-polar", "polar bear", "a", 1.45, 90, {"clips": {"": "anda"}}),
    "urso": (1059, "Urso-pardo", "bear grizzly", "a", 1.35, 0, {"opaque": True}),
    "rinoceronte": (250, "Rinoceronte", "rhino", "a", 1.80, 180, {"clips": {"0": "anda"}}),
    "ovelha": (267, "Ovelha", "sheep carneiro", "a", 0.85, 0, {}),
    "cobra": (273, "Cobra", "snake serpente", "c", 1.40, 0, {"clips": {"": "rasteja"}}),
    "aranha": (280, "Aranha", "spider", "c", 0.12, 0, {"clips": {"idle": "parado", "walk": "anda", "run": "corre", "attack": "ataca", "die": "morre"}}),
    "estrela_do_mar": (293, "Estrela-do-mar", "starfish", "c", 0.18, 0, {"lay": True}),
    "jabuti": (303, "Jabuti", "tortoise tartaruga", "c", 0.60, 0, {"clips": {"": "anda"}}),
    "lobo": (1044, "Lobo", "wolf", "a", 0.90, 0, {"clips": {"Idle": "parado", "Walk": "anda", "Run": "corre", "creep": "espreita", "seat": "senta"}}),
    "leoa": (1008, "Leoa", "lion leao felino", "a", 1.10, 0, {"clips": {"": "parado"}, "ranges": {"parado": (0, 32), "ataca": (33, 84), "ruge": (88, 150), "anda": (262, 286), "corre": (290, 316)}}),
    "onca": (1026, "Onça-pintada", "jaguar leopardo leopard felino onça", "a", 0.75, 0, {"clips": {"": "parado"}, "ranges": {"parado": (0, 60)}}),
    "raposa": (1035, "Raposa", "fox", "c", 1.15, 0, {"clips": {"": "acorda"}}),
    "rato": (1084, "Rato", "rat mouse camundongo", "c", 0.36, 180, {"drop": "mouth inner", "clips": {"": "parado"}}),
    "crocodilo": (1092, "Crocodilo", "crocodile", "c", 3.60, 0, {"clips": {"": "parado"}}),
    "jacare": (1097, "Jacaré", "alligator", "c", 2.60, -90, {}),
    "baleia_azul": (1105, "Baleia-azul", "blue whale", "c", 25.0, 0, {"clips": {"": "nada"}, "air": True}),
    "baleia_jubarte": (1107, "Baleia-jubarte", "humpback whale", "c", 14.0, 90, {"clips": {"": "nada"}, "air": True}),
    "orca": (1108, "Orca", "killer whale baleia", "c", 7.0, 0, {"clips": {"": "nada"}, "air": True}),
    "raia_manta": (1112, "Raia-manta", "manta ray arraia", "c", 4.5, 0, {"clips": {"": "nada"}, "air": True}),
    "agua_viva": (1126, "Água-viva", "jellyfish medusa", "a", 0.30, 0, {"clips": {"": "nada"}, "air": True}),
    "abelha": (1141, "Abelha", "bee inseto", "c", 0.02, 0, {"clips": {"": "voo_e_pouso"}}),
    "escorpiao": (1142, "Escorpião", "scorpion", "c", 0.11, 0, {"clips": {"Idle": "parado", "Walk": "anda", "Area Attack": "ataca", "Defend": "defende", "Death": "morre"}}),
    "pavao": (1152, "Pavão", "peacock ave", "c", 2.0, 180, {}),
    "corvo": (1156, "Corvo", "crow raven ave passaro", "a", 0.32, 0, {}),
    "morcego": (1176, "Morcego", "bat", "c", 0.40, 0, {"clips": {"": "voo"}, "air": True}),
    "tiranossauro": (1169, "Tiranossauro rex", "t-rex trex dinossauro dinosaur", "c", 12.0, 0, {"clips": {"idle": "parado", "run": "corre", "bite": "morde", "roar": "ruge", "attack": "rabada"}}),
    "pterodactilo": (1170, "Pterodáctilo", "pteranodon dinossauro", "c", 6.0, 0, {"clips": {"": "voo"}, "air": True}),
}


def bounds(objects):
    deps = bpy.context.evaluated_depsgraph_get()
    points = []
    for obj in objects:
        ev = obj.evaluated_get(deps)
        mesh = ev.to_mesh()
        co = np.empty(len(mesh.vertices) * 3, np.float32)
        mesh.vertices.foreach_get("co", co)
        m = np.array(ev.matrix_world)
        co = co.reshape(-1, 3)[:: max(1, len(mesh.vertices) // 4000)] @ m[:3, :3].T + m[:3, 3]
        points.append(co)
        ev.to_mesh_clear()
    points = np.concatenate(points)
    return points.min(0), points.max(0)


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from andar import GAITS, add_walk


def measure(meshes, clip, seconds, height):
    """Do clipe: altura da sola e velocidade do chão sob a pata apoiada, a do percurso em que o pé não patina."""
    sc = bpy.context.scene
    owners = [o for o in bpy.data.objects if o.animation_data and any(t.name == clip for t in o.animation_data.nla_tracks)]
    tracks = [(t, t.mute) for o in owners for t in o.animation_data.nla_tracks]
    for track, _ in tracks:
        track.mute = track.name != clip
    count = max(8, min(40, round(seconds * sc.render.fps)))
    shots = []
    for i in range(count):
        at = 1 + i * seconds * sc.render.fps / count
        sc.frame_set(int(at), subframe=at % 1)
        graph = bpy.context.evaluated_depsgraph_get()
        cloud = []
        for obj in meshes:
            ev = obj.evaluated_get(graph)
            mesh = ev.to_mesh()
            co = np.empty(len(mesh.vertices) * 3, np.float32)
            mesh.vertices.foreach_get("co", co)
            m = np.array(ev.matrix_world)
            cloud.append(co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3])
            ev.to_mesh_clear()
        shots.append(np.concatenate(cloud))
    for track, mute in tracks:
        track.mute = mute
    sc.frame_set(1)
    step, found = seconds / count, []
    for a, b in zip(shots, shots[1:]):
        floor = min(a[:, 2].min(), b[:, 2].min()) + 0.02 * height
        flat = (a[:, 2] < floor) & (b[:, 2] < floor)
        if flat.sum() > 5:
            found.append(float(np.median(b[flat, 1] - a[flat, 1])) / step)
    speed = float(np.median(found)) if found else 0.0
    ground = float(np.percentile([s[:, 2].min() for s in shots], 10))
    return ground, speed if speed > 0.15 * height else None


def build(slug, spec, info):
    number, label, words, axis, size, turn, extra = spec
    bpy.ops.wm.read_factory_settings(use_empty=True)
    path = os.path.join(SOURCE, "glb2" if number >= 1000 else "glb", f"{number}.glb")
    bpy.ops.import_scene.gltf(filepath=path)
    for obj in list(bpy.data.objects):
        if obj.type in {"CAMERA", "LIGHT"} or obj.name.startswith("Icosphere"):
            bpy.data.objects.remove(obj)
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    if extra.get("drop"):
        for obj in list(meshes):
            names = obj.name + " ".join(m.name for m in obj.data.materials if m)
            if re.search(extra["drop"], names, re.I):
                meshes.remove(obj)
                bpy.data.objects.remove(obj)
    if extra.get("floor"):
        for obj in list(meshes):
            low, high = bounds([obj])
            if high[2] - low[2] < 0.03 * max(high[0] - low[0], high[1] - low[1]):
                meshes.remove(obj)
                bpy.data.objects.remove(obj)
    # Clipe: nome da ação original contém a chave. Os outros saem.
    clips, chosen = extra.get("clips", {}), {}
    owners = [o for o in bpy.data.objects if o.animation_data] + [o.data.shape_keys for o in meshes if o.data.shape_keys and o.data.shape_keys.animation_data]
    names = sorted({t.name for o in owners for t in o.animation_data.nla_tracks} | {a.name for a in bpy.data.actions if not any(o.animation_data.nla_tracks for o in owners)})
    for key, new in clips.items():
        match = [n for n in names if key.lower() in n.lower() and n not in chosen]
        if match:
            chosen[min(match, key=len)] = new
    lengths = {}
    for owner in owners:
        data = owner.animation_data
        data.action = None
        for track in list(data.nla_tracks):
            if track.name in chosen:
                strip = track.strips[0]
                new = chosen[track.name]
                lengths[new] = max(lengths.get(new, 0), (strip.action_frame_end - strip.action_frame_start) / bpy.context.scene.render.fps)
                track.name = strip.name = new
                for part, (a, b) in extra.get("ranges", {}).items():
                    # Um vídeo só com tudo dentro: cada trecho vira um clipe.
                    lengths[part] = (b - a) / bpy.context.scene.render.fps
                    if part == new:
                        strip.action_frame_start, strip.action_frame_end = a, b
                        continue
                    other = data.nla_tracks.new()
                    piece = other.strips.new(part, 1, strip.action)
                    if hasattr(strip, "action_slot"):
                        piece.action_slot = strip.action_slot
                    piece.action_frame_start, piece.action_frame_end = a, b
                    other.name = piece.name = part
                    other.mute = True
                track.mute = new != (clips.get(extra.get("pose", ""), None) or list(chosen.values())[0])
            else:
                data.nla_tracks.remove(track)
    bpy.context.scene.frame_set(1)
    total = sum(len(p.vertices) - 2 for o in meshes for p in o.data.polygons)
    if total > MAX_TRIS:
        for obj in meshes:
            if obj.data.shape_keys:
                continue
            bpy.context.view_layer.objects.active = obj
            mod = obj.modifiers.new("Reduz", "DECIMATE")
            mod.ratio = MAX_TRIS / total
            while obj.modifiers[0] != mod:
                bpy.ops.object.modifier_move_up(modifier=mod.name)
            bpy.ops.object.modifier_apply(modifier=mod.name)
    for image in bpy.data.images:
        if max(image.size) > MAX_TEXTURE:
            k = MAX_TEXTURE / max(image.size)
            image.scale(max(1, round(image.size[0] * k)), max(1, round(image.size[1] * k)))
    see = extra.get("opaque")
    for mat in bpy.data.materials:
        bsdf = mat.node_tree and next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf and see:
            for link in list(bsdf.inputs["Alpha"].links):
                mat.node_tree.links.remove(link)
            bsdf.inputs["Alpha"].default_value = 1.0
    bpy.context.view_layer.update()
    low, high = bounds(meshes)
    span = high - low
    root = bpy.data.objects.new("raiz", None)
    bpy.context.scene.collection.objects.link(root)
    scale = size / float(span[2] if axis == "a" else max(span[0], span[1]))
    center = Vector(((low[0] + high[0]) / 2, (low[1] + high[1]) / 2, (low[2] + high[2]) / 2 if extra.get("air") else low[2]))
    for obj in list(bpy.data.objects):
        if obj.parent is None and obj != root:
            obj.parent = root
    lay = Matrix.Rotation(math.radians(-90), 4, "Y") if extra.get("lay") else Matrix()
    if extra.get("lay"):
        center = Vector([float(x) for x in (low + high) / 2])
    root.matrix_world = lay @ Matrix.Rotation(math.radians(turn), 4, "Z") @ Matrix.Scale(scale, 4) @ Matrix.Translation(-center)
    bpy.context.view_layer.update()
    low, high = bounds(meshes)
    pace = {}
    if slug in WALKERS:
        rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
        first = {b.name: b.matrix_basis.copy() for b in rig.pose.bones}
        for gait in GAITS:
            lengths[gait], pace[gait] = add_walk(rig, meshes, float(high[2] - low[2]), gait)
            for b in rig.pose.bones:
                b.matrix_basis = first[b.name]
    base = [(b, b.matrix_basis.copy()) for o in bpy.data.objects if o.type == "ARMATURE" for b in o.pose.bones]

    def rest():
        # Clipe que não grava um osso herda o do clipe anterior: todos partem da mesma pose.
        for b, pose in base:
            b.matrix_basis = pose

    ground = {}
    for clip in lengths if not extra.get("air") else ():
        rest()
        ground[clip], speed = measure(meshes, clip, lengths[clip], float(high[2] - low[2]))
        if speed and clip in ("anda", "corre", "galope"):
            pace.setdefault(clip, speed)
    rest()
    # Guarda em .blend: a volta por GLB torcia o esqueleto de oito modelos.
    see_through = {n.image for m in bpy.data.materials if m.node_tree for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image and n.outputs["Alpha"].is_linked}
    for i, image in enumerate(list(bpy.data.images)):
        if not image.size[0]:
            continue
        kind = "PNG" if image in see_through else "JPEG"
        file = os.path.join(TEMP, f"{slug}_{i}.{kind.lower()}")
        space = image.colorspace_settings.name
        image.file_format, image.filepath_raw = kind, file
        image.save(quality=84)
        light = bpy.data.images.load(file)
        light.colorspace_settings.name = space
        light.pack()
        image.user_remap(light)
        light.name = f"{slug}_{i}"
        bpy.data.images.remove(image)
        os.remove(file)
    coll = bpy.data.collections.new(slug)
    for obj in bpy.data.objects:
        coll.objects.link(obj)
    bpy.data.libraries.write(os.path.join(OUT, slug + ".blend"), {coll}, compress=True)
    row = {
        "nome": label, "termos": words, "arquivo": slug + ".blend", "medidas_m": [round(float(x), 4) for x in high - low], "flutua": bool(extra.get("air")),
        "clipes": {k: round(v, 2) for k, v in lengths.items()}, "tris": sum(len(p.vertices) - 2 for o in meshes for p in o.data.polygons), "esqueleto": any(o.type == "ARMATURE" for o in bpy.data.objects),
        "sola_m": {k: round(v, 4) for k, v in ground.items()},
        "passo_m_s": {k: round(v, 2) for k, v in pace.items()},
        "obra": info["name"], "autor": info.get("author") or info.get("user"), "licenca": {"by": "CC BY 4.0", "cc0": "CC0"}[info["lic"]], "fonte": info["url"],
    }
    return row


os.makedirs(OUT, exist_ok=True)
rows = {}
sources = [json.load(open(os.path.join(SOURCE, n), encoding="utf-8")) for n in ("sel.json", "sel2.json")]
only = set(filter(None, os.environ.get("SO", "").split(",")))
for i, (slug, spec) in enumerate(ANIMALS.items()):
    if i % PARTS != PART or only and slug not in only:
        continue
    info = sources[spec[0] >= 1000][spec[0] % 1000]
    if info["lic"] not in ("by", "cc0"):
        print("LICENCA", slug, info["lic"])
        continue
    try:
        rows[slug] = build(slug, spec, info)
        print("OK", slug, rows[slug]["medidas_m"], rows[slug]["clipes"], rows[slug]["tris"], round(os.path.getsize(os.path.join(OUT, slug + ".blend")) / 1e6, 1), flush=True)
    except Exception as exc:
        import traceback

        traceback.print_exc()
        print("FALHA", slug, repr(exc)[:200], flush=True)
if PARTS == 1:
    # Junta as partes de uma montagem em paralelo e escreve o catálogo e os créditos.
    done = {}
    for name in sorted(os.listdir(OUT), key=lambda n: "x" in n):
        if name.startswith("_parte"):
            done.update(json.load(open(os.path.join(OUT, name), encoding="utf-8")))
    done.update(rows)
    done = {k: done[k] for k in ANIMALS if k in done and os.path.exists(os.path.join(OUT, k + ".blend"))}
    json.dump(done, open(os.path.join(OUT, "bichos.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, "CREDITOS.md"), "w", encoding="utf-8") as fh:
        fh.write("# Créditos dos animais\n\nAjustes nossos em todos: escala, orientação, nome dos clipes, textura até 1024 px e menos polígonos nos pesados.\n\n")
        fh.writelines(f"- **{r['nome']}**: \"{r['obra']}\", de {r['autor']}, {r['licenca']}, {r['fonte']}\n" for r in done.values())
else:
    path = os.path.join(OUT, f"_parte{PART}{'x' if only else ''}.json")
    if only and os.path.exists(path):  # refazer alguns não esquece os refeitos antes
        rows = {**json.load(open(path, encoding="utf-8")), **rows}
    json.dump(rows, open(path, "w", encoding="utf-8"), ensure_ascii=False)
