"""Kits de peças prontas: acha por palavra em português e põe na cena na escala certa.

Fontes: os kits do acervo (KayKit, CC0) e a pasta ~/.meshloom/kits, onde o usuário solta o que
baixou (pasta ou .zip com .glb, .gltf, .fbx ou .obj). Nada daqui executa arquivo do kit.
"""

import json
import os
import re
import shutil
import unicodedata
import zipfile

import bpy
from mathutils import Matrix, Vector

from . import modules, scene, tools

FORMATS = (".glb", ".gltf", ".fbx", ".obj")
MAX_FILES, MAX_ZIP = 6000, 600 * 1024 * 1024
_index = {}
_loaded = {}

# Português → pedaços de nome em inglês, que é como os kits batizam os arquivos.
WORDS = {
    "abobora": "pumpkin", "agua": "water", "ameia": "battlement", "andaime": "scaffold", "arbusto": "bush",
    "arco": "arch", "arma": "sword weapon axe bow", "armario": "cabinet cupboard wardrobe", "arvore": "tree",
    "balcao": "counter", "balde": "bucket", "banco": "bench", "bandeira": "flag banner", "banqueta": "stool",
    "barraca": "tent stall market", "barril": "barrel keg", "base": "base basemodule", "bau": "chest trunk", "bola": "ball",
    "cabana": "hut home cabin", "cadeira": "chair", "caixa": "box crate", "caixao": "coffin", "caixote": "crate",
    "caldeirao": "cauldron", "cama": "bed", "caminhao": "truck", "carga": "cargo", "carro": "car taxi police vehicle hatchback stationwagon",
    "casa": "house home building", "castelo": "castle", "cemiterio": "grave crypt coffin", "cerca": "fence", "chao": "floor ground tile",
    "chave": "key", "colina": "hill", "coluna": "column pillar", "comida": "food", "cogumelo": "mushroom", "cozinha": "kitchen counter stove fridge",
    "escada": "stairs ladder", "escudo": "shield", "espada": "sword", "esqueleto": "bone skull skeleton", "estante": "shelf shelves bookcase",
    "estrada": "road", "fazenda": "farm windmill grain", "ferreiro": "blacksmith", "flor": "flower", "fogao": "stove oven", "foguete": "rocket lander",
    "frigideira": "pan", "garrafa": "bottle", "geladeira": "fridge", "grade": "bars fence grate", "hamburguer": "burger", "hexagono": "hex",
    "hidrante": "hydrant", "igreja": "church", "jaula": "cage", "janela": "window", "lampada": "lamp light", "lanterna": "lantern",
    "lapide": "grave", "lixeira": "trash dumpster", "lixo": "trash dumpster", "livro": "book", "lua": "moon", "luminaria": "lamp", "mesa": "table",
    "mina": "mine", "moeda": "coin", "moinho": "mill windmill", "montanha": "mountain", "muralha": "wall", "nuvem": "cloud", "osso": "bone",
    "ouro": "gold coin", "panela": "pot", "parede": "wall", "pedra": "rock stone", "pilar": "pillar column", "pizza": "pizza", "placa": "sign",
    "planta": "plant cactus", "poco": "well", "poltrona": "armchair", "ponte": "bridge", "porta": "door", "portao": "gate", "poste": "streetlight lamp post",
    "prato": "plate", "predio": "building", "quadro": "picture frame", "queijo": "cheese", "rio": "river", "rocha": "rock", "rua": "road", "semaforo": "trafficlight",
    "sofa": "couch sofa", "solar": "solar", "tapete": "rug", "telhado": "roof", "terreno": "terrain", "tijolo": "brick", "tocha": "torch", "tomate": "tomato",
    "torre": "tower", "tumulo": "grave tomb crypt", "tunel": "tunnel", "vaso": "vase pot", "vela": "candle", "veiculo": "car truck vehicle", "vidro": "glass",
    "pao": "bun bread", "carne": "ham meat steak", "alface": "lettuce", "cebola": "onion", "cenoura": "carrot", "batata": "potato", "sorvete": "icecream",
    "tigela": "bowl", "faca": "knife", "copo": "mug cup", "caneca": "mug", "manequim": "dummy", "alvo": "target", "sacola": "bag", "saco": "sack bag",
    "vermelho": "red", "azul": "blue", "verde": "green", "amarelo": "yellow", "pequeno": "small", "grande": "big large", "quebrado": "broken", "decorado": "decorated",
}
THEMES = {
    "kaykit_city": "cidade rua urbano predio carro city",
    "kaykit_dungeon": "masmorra calabouco castelo medieval rpg dungeon",
    "kaykit_furniture": "movel moveis casa quarto sala furniture",
    "kaykit_halloween": "halloween terror assombrado cemiterio",
    "kaykit_hexagon": "medieval vila tabuleiro estrategia hexagono ilha hexagon",
    "kaykit_prototype": "prototipo teste fase plataforma jogo prototype",
    "kaykit_restaurant": "restaurante cozinha lanchonete comida restaurant",
    "kaykit_space": "espaco espacial base lua marte colonia space scifi",
}


def plain(text):
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _library():
    base = os.environ.get("MESHLOOM_PROGRAMS_DIR") or os.path.join(os.path.expanduser("~"), ".meshloom", "programas")
    return os.environ.get("MESHLOOM_PECAS_DIR") or os.path.join(base, "pecas")


def user_dir():
    return os.path.join(os.environ.get("MESHLOOM_STATE_DIR") or os.path.join(os.path.expanduser("~"), ".meshloom"), "kits")


def _unzip(path, target):
    """Abre o .zip do usuário só com malha e textura, sem sair da pasta."""
    keep = FORMATS + (".bin", ".png", ".jpg", ".jpeg", ".mtl", ".txt")
    part = target + ".parte"
    shutil.rmtree(part, ignore_errors=True)
    root = os.path.realpath(part)
    with zipfile.ZipFile(path) as z:
        items = [i for i in z.infolist() if not i.is_dir() and i.filename.lower().endswith(keep)]
        if len(items) > MAX_FILES or sum(i.file_size for i in items) > MAX_ZIP:
            raise modules._error(f"{os.path.basename(path)} é grande demais.", "Extraia só as peças que você quer.")
        for item in items:
            out = os.path.realpath(os.path.join(part, item.filename))
            if not out.startswith(root + os.sep):
                continue
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with z.open(item) as src, open(out, "wb") as dst:
                shutil.copyfileobj(src, dst)
    os.makedirs(part, exist_ok=True)
    os.replace(part, target)


def _user_parts():
    home = user_dir()
    if not os.path.isdir(home):
        return []
    for entry in sorted(os.listdir(home)):
        full = os.path.join(home, entry)
        target = os.path.splitext(full)[0]
        if entry.lower().endswith(".zip") and not os.path.isdir(target):
            try:
                _unzip(full, target)
            except (OSError, zipfile.BadZipFile, RuntimeError):
                continue
    found = {}
    for base, dirs, files in os.walk(home):
        dirs[:] = [d for d in sorted(dirs) if not d.endswith(".parte")]
        for f in sorted(files):
            stem, ext = os.path.splitext(f)
            if ext.lower() not in FORMATS or len(found) > MAX_FILES:
                continue
            rel = os.path.relpath(base, home).replace("\\", "/")
            kit = plain(rel.split("/")[0] if rel != "." else "meus").replace(" ", "_") or "meus"
            key = f"{kit}/{stem}"
            # O mesmo modelo costuma vir em vários formatos: fica o GLB.
            rank = FORMATS.index(ext.lower())
            if key not in found or rank < found[key][0]:
                found[key] = (rank, {"id": key, "kit": kit, "file": os.path.join(base, f), "scale": 1.0, "user": True})
    return [item for _, item in found.values()]


def catalog():
    home = _library()
    if home not in _index:
        items = []
        path = os.path.join(home, "pecas.json")
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                for kit, info in json.load(fh)["kits"].items():
                    for name, (file, size) in info["pecas"].items():
                        items.append({"id": f"{kit}/{name}", "kit": kit, "file": os.path.join(home, kit, file), "scale": info["escala"], "size": size})
        _index[home] = items
    return _index[home] + _user_parts()


def search(query, kit=None):
    words = [w for w in plain(query).split() if len(w) > 1 and w not in {"de", "da", "do", "para", "com", "um", "uma"}]
    out = []
    for item in catalog():
        if kit and plain(kit) not in plain(item["kit"]):
            continue
        name = plain(re.sub(r"([a-z])([A-Z])", r"\1 \2", item["id"].split("/")[1]))
        theme = plain(item["kit"]) + " " + THEMES.get(item["kit"], "")
        score = 0
        for w in words:
            single = w[:-1] if w.endswith("s") and w[:-1] in WORDS else w
            terms = [w, *WORDS.get(single, "").split()]
            if any(t in name.split() for t in terms):
                score += 5
            elif any(len(t) > 2 and t in name.replace(" ", "") for t in terms):
                score += 3
            elif w in theme.split():
                score += 1
        if score or not words:
            out.append((-score, len(name), item["id"], item))
    out.sort(key=lambda r: r[:3])
    return [r[3] for r in out]


def tool_find_part(args):
    args = {k: v for k, v in args.items() if v is not None}
    tools._reject_unknown(args, {"query", "kit", "limit"}, 'Ex.: {"query":"barril"}.')
    query = args.get("query", "")
    if not isinstance(query, str) or len(query) > 120:
        raise modules._error("query é um texto curto.", '"baú", "carro de polícia", "parede masmorra"')
    limit = tools._int(args.get("limit", 20), "limit", 1, 60)
    everything = catalog()
    kits = {}
    for item in everything:
        kits[item["kit"]] = kits.get(item["kit"], 0) + 1
    if not everything:
        raise modules._error(
            "Os kits de peças não estão nesta máquina.",
            "Peça ao usuário o botão Instalar o que falta, ou use add_module, que não depende de kit.",
            "MISSING_LIBRARY",
        )
    found = search(query, args.get("kit"))
    rows = [{"id": i["id"], "size_m": i.get("size")} for i in found[:limit]]
    text = "; ".join(r["id"] + (" (" + " × ".join(f"{v:g}" for v in r["size_m"]) + " m)" if r["size_m"] else "") for r in rows)
    listed = ", ".join(f"{k} {n}" for k, n in sorted(kits.items()))
    summary = f"{len(found)} peças para {query!r}: {text}." if rows else f"Nada para {query!r}."
    summary += f" Kits: {listed}. Estilo dos kits kaykit: desenho simples de jogo; para aspecto realista, add_module ou find_model."
    return {"summary": summary, "data": {"parts": rows, "total": len(found), "kits": kits, "user_folder": user_dir()}, "changed": []}


def forget():
    """Malhas guardadas morrem quando o Blender recarrega a cena (desfazer)."""
    _loaded.clear()


def mesh_of(part):
    """Malha única da peça, com materiais, compartilhada entre as cópias."""
    item = next((i for i in catalog() if i["id"] == part), None)
    if item is None:
        near = [i["id"] for i in search(str(part).split("/")[-1])[:5]]
        raise modules._error(f"Não há peça {part!r}.", f"Use o id do find_part. Parecidas: {', '.join(near) or 'nenhuma'}.", "MODEL_NOT_FOUND")
    kept = _loaded.get(part)
    if kept is not None:
        try:
            if kept[0].name in bpy.data.meshes and kept[0].users > 0:
                return kept
        except ReferenceError:
            pass
    path = item["file"]
    if not os.path.isfile(path) or os.path.getsize(path) > tools.MAX_MODEL_BYTES:
        raise modules._error(f"Arquivo da peça {part} ausente ou grande demais.", "Escolha outra.", "MODEL_NOT_FOUND")
    existing = {k: set(getattr(bpy.data, k)) for k in ("objects", "materials", "images", "actions", "armatures", "collections")}
    selected, active = list(bpy.context.selected_objects), bpy.context.view_layer.objects.active
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext in (".glb", ".gltf"):
            bpy.ops.import_scene.gltf(filepath=path)
        elif ext == ".fbx":
            bpy.ops.import_scene.fbx(filepath=path)
        else:
            bpy.ops.wm.obj_import(filepath=path)
    except Exception as exc:
        raise modules._error(f"O Blender não abriu {part}: {str(exc)[:160]}", "Escolha outra peça.", "IMPORT_FAILED")
    new = [o for o in bpy.data.objects if o not in existing["objects"]]
    try:
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        import bmesh

        bm, slots = bmesh.new(), []
        for obj in [o for o in new if o.type == "MESH" and not o.name.startswith("Icosphere")]:
            piece = bpy.data.meshes.new_from_object(obj.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
            piece.transform(Matrix.Scale(item["scale"], 4) @ obj.matrix_world)
            table = []
            for mat in piece.materials:
                if mat not in slots:
                    slots.append(mat)
                table.append(slots.index(mat))
            for poly in piece.polygons:
                poly.material_index = table[poly.material_index] if table else 0
            # As UVs só se juntam quando a camada tem o mesmo nome.
            if piece.uv_layers:
                piece.uv_layers[0].name = "UVMap"
            bm.from_mesh(piece)
            bpy.data.meshes.remove(piece)
        if not bm.verts:
            bm.free()
            raise modules._error(f"{part} não tem malha.", "Escolha outra peça.", "IMPORT_FAILED")
        mesh = bpy.data.meshes.new(part.split("/")[-1])
        bm.to_mesh(mesh)
        bm.free()
        # O mesmo kit usa um atlas só: aproveita o material já importado em vez de duplicar.
        for mat in slots:
            mesh.materials.append(_shared(mat, item["kit"], existing["materials"]))
    finally:
        for obj in new:
            data = obj.data
            bpy.data.objects.remove(obj)
            if data is not None and data.users == 0 and isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)
        for kind in ("collections", "armatures", "actions", "materials", "images"):
            pool = getattr(bpy.data, kind)
            for block in list(pool):
                if block not in existing[kind] and block.users == 0:
                    pool.remove(block)
        scene.deselect_all()
        for obj in selected:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = active
    _loaded[part] = (mesh, Matrix.Identity(4))
    return _loaded[part]


def _shared(mat, kit, existing):
    if mat is None:
        return None
    base = "SN_Kit_" + kit + "_" + re.sub(r"\.\d+$", "", mat.name)
    found = bpy.data.materials.get(base[:60])
    if found is not None and found in existing:
        return found
    if found is None:
        mat.name = base[:60]
        paint = next((n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE"), None) if mat.node_tree else None
        if paint is not None:
            mat.node_tree.nodes.active = paint
            if paint.image is not None and not paint.image.packed_file:
                paint.image.pack()
        return mat
    return found


def tool_add_part(args):
    args = {k: v for k, v in args.items() if v is not None}
    tools._reject_unknown(args, {"name", "part", "location_m", "rotation_deg", "scale", "height_m", "attach"}, 'Ex.: {"name":"SN_Bau","part":"kaykit_dungeon/chest"}.')
    name = modules._free(args.get("name"))
    if not isinstance(args.get("part"), str):
        raise modules._error("Falta part, o id que o find_part devolve.")
    location = tools._vec(args.get("location_m", [0, 0, 0]), "location_m")
    rotation = modules._turn(args.get("rotation_deg"))
    scale = tools._num(args.get("scale"), "scale", 0.001, 1000.0, 1.0)
    height = tools._num(args["height_m"], "height_m", 0.001, 300.0) if "height_m" in args else None
    if isinstance(args.get("attach"), dict):
        tools._lookup(args["attach"].get("to"))
    before = scene.snapshot_state()
    mesh, _ = mesh_of(args["part"])
    pts = [v.co for v in mesh.vertices]
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    if height is not None:
        scale = height / max(hi.z - lo.z, 1e-6)
    # Cada peça avulsa leva a sua malha, com a origem no centro da base e a escala já aplicada.
    mesh = mesh.copy()
    mesh.transform(Matrix.Scale(scale, 4) @ Matrix.Translation(-Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))))
    mesh.name = name
    obj = bpy.data.objects.new(name, mesh)
    scene.ensure_collection().objects.link(obj)
    obj.location, obj.rotation_euler = location, [v * 0.017453292519943295 for v in rotation]
    obj["meshloom_module"] = args["part"]
    if "attach" in args:
        try:
            modules._snap(obj, args["attach"])
        except tools.ToolError:
            bpy.data.objects.remove(obj)
            bpy.data.meshes.remove(mesh)
            raise
    bpy.context.view_layer.update()
    where = [round(v, 3) for v in obj.matrix_world.translation]
    return modules._finish(before, [obj], f"{name}: {args['part']}, {modules._size_text(obj)}, base em {where}, {scene.triangles(obj)} tris.", {"name": name, "part": args["part"]})


HANDLERS = {"find_part": tool_find_part, "add_part": tool_add_part}
MUTATING = {"add_part"}
