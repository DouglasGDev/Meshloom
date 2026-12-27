"""Gente realista: corpo, rosto, pele, cabelo, roupa, esqueleto e bocas de fala.

O corpo vem do acervo (dados CC0 do MakeHuman, gerado por blender/acervo/gente.py), que o app
baixa em ~/.meshloom/programas/acervo. Aqui só há numpy e malha: nenhum plugin é carregado.

As contas correm no espaço do MakeHuman (decímetros, Y para cima, rosto para +Z) e viram
metros do Blender (Z para cima, rosto para -Y) só no fim. O esqueleto tem os nomes e os eixos de
add_armature, com os braços soltos ao lado do corpo, então caminhada, gesto e lip-sync já
existentes servem sem mudança.
"""

import json
import math
import os
import re

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from . import hair as strands
from . import scene, tools

DEFAULT_HEIGHT = {"female": 1.64, "male": 1.76}
SKINS = {"clara": "caucasian", "morena": "morena", "parda": "parda", "negra": "african", "asiatica": "asian"}
HAIR_COLORS = {
    "preto": "#17120F", "castanho_escuro": "#2E1C12", "castanho": "#4A2E1C", "castanho_claro": "#7A5230",
    "loiro": "#C19A5B", "ruivo": "#8E3B1B", "grisalho": "#8B8782", "branco": "#D8D4CC",
}
# Cada traço é um par de alvos (menos, mais); valor de -1 a 1.
FEATURES = {
    # cabeça
    "rosto_largura": ("head-scale-horiz-decr", "head-scale-horiz-incr"), "rosto_altura": ("head-scale-vert-decr", "head-scale-vert-incr"),
    "rosto_gordura": ("head-fat-decr", "head-fat-incr"), "testa_altura": ("forehead-scale-vert-decr", "forehead-scale-vert-incr"),
    "testa_projecao": ("forehead-trans-backward", "forehead-trans-forward"), "temporas": ("forehead-temple-decr", "forehead-temple-incr"),
    "nuca": ("head-back-scale-depth-decr", "head-back-scale-depth-incr"),
    # olhos e sobrancelha
    "olhos_tamanho": ("eye-scale-decr", "eye-scale-incr"), "olhos_distancia": ("eye-push1-in", "eye-push1-out"),
    "olhos_altura": ("eye-trans-down", "eye-trans-up"), "olhos_abertura": ("eye-height2-decr", "eye-height2-incr"),
    "olhos_canto_externo": ("eye-corner1-down", "eye-corner1-up"), "olhos_canto_interno": ("eye-corner2-down", "eye-corner2-up"),
    "palpebra": ("eye-eyefold-up", "eye-eyefold-down"), "olheiras": ("eye-bag-decr", "eye-bag-incr"),
    "sobrancelha_altura": ("eyebrows-trans-down", "eyebrows-trans-up"), "sobrancelha_angulo": ("eyebrows-angle-down", "eyebrows-angle-up"),
    "sobrancelha_projecao": ("eyebrows-trans-backward", "eyebrows-trans-forward"),
    # nariz
    "nariz_largura": ("nose-scale-horiz-decr", "nose-scale-horiz-incr"), "nariz_comprimento": ("nose-scale-vert-decr", "nose-scale-vert-incr"),
    "nariz_projecao": ("nose-scale-depth-decr", "nose-scale-depth-incr"), "nariz_tamanho": ("nose-volume-decr", "nose-volume-incr"),
    "nariz_curva": ("nose-curve-concave", "nose-curve-convex"), "nariz_osso": ("nose-hump-decr", "nose-hump-incr"),
    "nariz_ponta": ("nose-point-down", "nose-point-up"), "nariz_ponta_largura": ("nose-point-width-decr", "nose-point-width-incr"),
    "nariz_ponte": ("nose-width1-decr", "nose-width1-incr"), "narinas": ("nose-nostrils-width-decr", "nose-nostrils-width-incr"),
    "nariz_abas": ("nose-flaring-decr", "nose-flaring-incr"),
    # boca
    "boca_largura": ("mouth-scale-horiz-decr", "mouth-scale-horiz-incr"), "boca_altura": ("mouth-trans-down", "mouth-trans-up"),
    "boca_cantos": ("mouth-angles-down", "mouth-angles-up"), "boca_projecao": ("mouth-trans-backward", "mouth-trans-forward"),
    "labio_superior": ("mouth-upperlip-volume-decr", "mouth-upperlip-volume-incr"), "labio_inferior": ("mouth-lowerlip-volume-decr", "mouth-lowerlip-volume-incr"),
    "labio_superior_altura": ("mouth-upperlip-height-decr", "mouth-upperlip-height-incr"), "labio_inferior_altura": ("mouth-lowerlip-height-decr", "mouth-lowerlip-height-incr"),
    "arco_do_cupido": ("mouth-cupidsbow-decr", "mouth-cupidsbow-incr"), "covinhas": ("mouth-dimples-out", "mouth-dimples-in"),
    "linhas_de_expressao": ("mouth-laugh-lines-out", "mouth-laugh-lines-in"),
    # queixo e face
    "queixo_largura": ("chin-width-decr", "chin-width-incr"), "queixo_altura": ("chin-height-decr", "chin-height-incr"),
    "queixo_projecao": ("chin-prominent-decr", "chin-prominent-incr"), "queixo_furo": ("chin-cleft-decr", "chin-cleft-incr"),
    "mandibula": ("chin-bones-decr", "chin-bones-incr"), "mandibula_queda": ("chin-jaw-drop-decr", "chin-jaw-drop-incr"),
    "macas_do_rosto": ("cheek-bones-decr", "cheek-bones-incr"), "macas_altura": ("cheek-trans-down", "cheek-trans-up"),
    "bochechas": ("cheek-volume-decr", "cheek-volume-incr"), "bochechas_fundas": ("cheek-inner-incr", "cheek-inner-decr"),
    # orelhas
    "orelhas": ("ear-scale-decr", "ear-scale-incr"), "orelhas_abertas": ("ear-wing-decr", "ear-wing-incr"), "lobulo": ("ear-lobe-decr", "ear-lobe-incr"),
}
FACE_SHAPES = {
    "oval": "head-oval", "redondo": "head-round", "quadrado": "head-square", "retangular": "head-rectangular",
    "triangular": "head-triangular", "coracao": "head-invertedtriangular", "diamante": "head-diamond",
}
ANCESTRY = {"europeia": "caucasian", "africana": "african", "asiatica": "asian"}
BEARDS = ("nenhuma", "por_fazer", "curta", "cheia", "longa", "bigode", "cavanhaque")
# Média de cada sexo; o sorteio anda em volta dela.
BIAS = {
    "female": {"mandibula": -0.35, "queixo_largura": -0.3, "olhos_tamanho": 0.3, "labio_superior": 0.25, "labio_inferior": 0.25, "nariz_tamanho": -0.25, "sobrancelha_altura": 0.3},
    "male": {"sobrancelha_altura": 0.2},
}
# Quanto o sorteio do rosto pode andar em cada traço, em desvio padrão.
FACE_SPREAD = 0.28
_L, _R = "eye-left-", "eye-right-"
SHAPES = {
    "blink": {_L + "closure": 1.0, _R + "closure": 1.0},
    "viseme_A": {"mouth-compression": 0.55},
    "viseme_B": {"mouth-open": 0.16, "mouth-retraction": 0.3},
    "viseme_C": {"mouth-open": 0.36, "mouth-retraction": 0.15},
    "viseme_D": {"mouth-open": 0.72},
    "viseme_E": {"mouth-open": 0.36, "mouth-protusion": 0.45},
    "viseme_F": {"mouth-open": 0.1, "mouth-pursing": 0.75},
    "viseme_G": {"mouth-open": 0.08, "mouth-compression": 0.5, "mouth-upward-retraction": 0.3},
    "viseme_H": {"mouth-open": 0.46},
    "viseme_X": {},
    "sorriso": {"mouth-corner-puller": 0.75, _L + "slit": 0.16, _R + "slit": 0.16},
    "riso": {"mouth-corner-puller": 0.9, "mouth-open": 0.34, _L + "slit": 0.4, _R + "slit": 0.4},
    "tristeza": {"mouth-depression": 0.7, "eyebrows-left-inner-up": 0.9, "eyebrows-right-inner-up": 0.9, _L + "slit": 0.2, _R + "slit": 0.2},
    "raiva": {"eyebrows-left-down": 1.0, "eyebrows-right-down": 1.0, "mouth-compression": 0.6, "nose-left-elevation": 0.4, "nose-right-elevation": 0.4},
    "surpresa": {"eyebrows-left-up": 1.0, "eyebrows-right-up": 1.0, _L + "opened-up": 0.8, _R + "opened-up": 0.8, "mouth-open": 0.4},
}
# O corpo-base descansa de cara fechada; isto entra no rosto antes de tudo.
RELAXED = {"mouth-corner-puller": 0.16, "eyebrows-left-inner-up": 0.35, "eyebrows-right-inner-up": 0.35, "eyebrows-left-up": 0.2, "eyebrows-right-up": 0.2, _L + "opened-up": 0.12, _R + "opened-up": 0.12}
EXPRESSIONS = ("sorriso", "riso", "tristeza", "raiva", "surpresa")
# osso do Meshloom: (pai, cubo da cabeça, cubo da cauda, ossos de origem dos pesos)
_FINGERS = {"thumb": 1, "index": 2, "middle": 3, "ring": 4, "pinky": 5}


def _bones():
    out = {
        "root": (None, None, None, ()),
        "hips": ("root", "joint-pelvis", "joint-spine-4", ("pelvis", "Root")),
        "spine": ("hips", "joint-spine-4", "joint-spine-2", ("spine_01", "spine_02")),
        "chest": ("spine", "joint-spine-2", "joint-neck", ("spine_03",)),
        "neck": ("chest", "joint-neck", "joint-head", ("neck_01",)),
        "head": ("neck", "joint-head", "joint-head-2", ("head",)),
    }
    for s, l in (("L", "l"), ("R", "r")):
        j = f"joint-{l}-"
        out[f"shoulder.{s}"] = ("chest", j + "clavicle", j + "shoulder", (f"clavicle_{l}",))
        out[f"upper_arm.{s}"] = (f"shoulder.{s}", j + "shoulder", j + "elbow", (f"upperarm_{l}",))
        out[f"forearm.{s}"] = (f"upper_arm.{s}", j + "elbow", j + "hand", (f"lowerarm_{l}",))
        out[f"hand.{s}"] = (f"forearm.{s}", j + "hand", j + "hand-3", (f"hand_{l}",))
        for finger, n in _FINGERS.items():
            for k in (1, 2, 3):
                parent = f"{finger}_{k - 1}.{s}" if k > 1 else f"hand.{s}"
                out[f"{finger}_{k}.{s}"] = (parent, f"{j}finger-{n}-{k}", f"{j}finger-{n}-{k + 1}", (f"{finger}_0{k}_{l}",))
        out[f"thigh.{s}"] = ("hips", j + "upper-leg", j + "knee", (f"thigh_{l}",))
        out[f"shin.{s}"] = (f"thigh.{s}", j + "knee", j + "ankle", (f"calf_{l}",))
        out[f"foot.{s}"] = (f"shin.{s}", j + "ankle", j + "foot-1", (f"foot_{l}",))
        out[f"toe.{s}"] = (f"foot.{s}", j + "foot-1", j + "toe-2-4", (f"ball_{l}",))
        out[f"eye.{s}"] = ("head", j + "eye", None, ())
    return out


BONES = _bones()
BONE_INDEX = {name: i for i, name in enumerate(BONES)}
_cache = {}


def _error(message, hint="", code="INVALID_PARAM"):
    return tools.ToolError(code, message, hint)


def library_dir():
    base = os.environ.get("MESHLOOM_PROGRAMS_DIR") or os.path.join(os.path.expanduser("~"), ".meshloom", "programas")
    return os.environ.get("MESHLOOM_ACERVO_DIR") or os.path.join(base, "acervo")


def library_path(*parts):
    path = os.path.join(library_dir(), *parts)
    if not os.path.exists(path):
        raise _error(
            "O acervo de pessoas e animais não está instalado nesta máquina.",
            "Peça ao usuário para clicar em Instalar o básico, no topo do app (baixa o item "
            "Pessoas e animais), e chame de novo. Não monte gente com primitivas no lugar.",
            "LIBRARY_MISSING",
        )
    return path


def catalog():
    if "catalog" not in _cache:
        with open(library_path("gente", "gente.json"), encoding="utf-8") as fh:
            _cache["catalog"] = json.load(fh)
    return _cache["catalog"]


def _body():
    if "body" not in _cache:
        with np.load(library_path("gente", "corpo.npz")) as z:
            data = {key: z[key] for key in z.files}
        cat = catalog()
        weights = np.zeros((len(data["v"]), len(BONES)), np.float32)
        source = {name: i for i, name in enumerate(cat["ossos"])}
        table = np.zeros((len(data["v"]), len(source)), np.float32)
        table[data["w"][:, 0].astype(int), data["w"][:, 1].astype(int)] = data["w"][:, 2]
        for name, (_p, _h, _t, origins) in BONES.items():
            for origin in origins:
                if origin in source:
                    weights[:, BONE_INDEX[name]] += table[:, source[origin]]
        # spine_02 fica no meio: metade acompanha o peito, senão a cintura dobra num vinco.
        half = table[:, source["spine_02"]] * 0.5
        weights[:, BONE_INDEX["spine"]] -= half
        weights[:, BONE_INDEX["chest"]] += half
        empty = weights.sum(1) < 1e-4
        weights[empty, BONE_INDEX["hips"]] = 1.0
        data["w"] = weights / weights.sum(1, keepdims=True)
        data["target"] = {name: i for i, name in enumerate(cat["alvos"])}
        _cache["body"] = data
    return _cache["body"]


def _add_target(out, name, weight):
    body = _body()
    i = body["target"].get(name)
    if i is None or abs(weight) < 1e-4:
        return i is not None
    a, b = body["t_start"][i], body["t_start"][i + 1]
    out[body["t_idx"][a:b].astype(int)] += body["t_delta"][a:b].astype(np.float32) * float(weight)
    return True


def _mix(kind, value):
    parts = []
    for part in catalog()["macro"]["macrotargets"][kind]["parts"]:
        low, high = part["lowest"], part["highest"]
        if low < value < high:
            k = (value - low) / (high - low)
            parts += [(part["low"], 1 - k), (part["high"], k)]
    return [(name, w) for name, w in parts if name and w > 0.005]


def age_to_macro(years):
    """1 ano = 0; 10 = 0,1875; 25 = 0,5; 90 = 1: as idades em que o corpo-base foi esculpido."""
    marks = ((1, 0.0), (10, 0.1875), (25, 0.5), (90, 1.0))
    years = min(90.0, max(1.0, years))
    for (y0, a0), (y1, a1) in zip(marks, marks[1:]):
        if years <= y1:
            return a0 + (a1 - a0) * (years - y0) / (y1 - y0)
    return 1.0


def _macro(out, male, age, muscle, weight, race):
    genders = [("female", 1 - male), ("male", male)]
    ages, muscles, weights = _mix("age", age), _mix("muscle", muscle), _mix("weight", weight)
    for r, kr in race.items():
        for g, kg in genders:
            for a, ka in ages:
                _add_target(out, f"macrodetails/{r}-{g}-{a}", kr * kg * ka)
    ideal = _mix("proportions", 0.72)
    for g, kg in genders:
        for a, ka in ages:
            for m, km in muscles:
                for w, kw in weights:
                    k = kg * ka * km * kw
                    if k < 0.005:
                        continue
                    _add_target(out, f"macrodetails/universal-{g}-{a}-{m}-{w}", k)
                    for p, kp in ideal:
                        _add_target(out, f"macrodetails/proportions/{g}-{a}-{m}-{w}-{p}", k * kp)


def _face_pair(out, pair, value):
    name = pair[1] if value >= 0 else pair[0]
    done = _add_target(out, "rosto/" + name, abs(value))
    for side in ("l-", "r-"):
        done = _add_target(out, "rosto/" + side + name, abs(value)) or done
    return done


def _expression_deltas():
    if "shapes" not in _cache:
        out = {}
        for key, mix in SHAPES.items():
            delta = np.zeros_like(_body()["v"])
            for name, weight in mix.items():
                if not _add_target(delta, "expressao/" + name, weight):
                    raise _error(f"O acervo não tem a expressão {name}.", "Reinstale o acervo.", "LIBRARY_BROKEN")
            out[key] = delta
        _cache["shapes"] = out
    return _cache["shapes"]


def _joint(v, cube):
    ranges = catalog()["grupos"][cube]
    return np.concatenate([v[a : b + 1] for a, b in ranges]).mean(0)


def _turn(axis, angle, pivot):
    """Matriz 4×4 no espaço do MakeHuman: gira em torno de um eixo que passa por pivot."""
    r = np.array(Matrix.Rotation(angle, 3, axis), np.float64)
    m = np.eye(4)
    m[:3, :3] = r
    m[:3, 3] = pivot - r @ pivot
    return m


def _rest_pose(v, arm_out):
    """Da pose em A do acervo para a de descanso do Meshloom: braço solto e perna reta."""
    pose = {name: np.eye(4) for name in BONES}
    for side, sign in (("L", 1.0), ("R", -1.0)):
        l = side.lower()
        shoulder, wrist, clavicle = (_joint(v, f"joint-{l}-{j}") for j in ("shoulder", "hand", "clavicle"))
        now = math.atan2(sign * (wrist[0] - shoulder[0]), shoulder[1] - wrist[1])
        turn = now - arm_out
        # A clavícula leva um quarto do giro: sem isso o deltoide afunda.
        collar = _turn("Z", -sign * turn * 0.22, clavicle)
        arm = collar @ _turn("Z", -sign * turn * 0.78, shoulder)
        pose[f"shoulder.{side}"] = collar
        for name in BONES:
            if name.endswith("." + side) and name.split("_")[0].split(".")[0] in ("upper", "forearm", "hand", "thumb", "index", "middle", "ring", "pinky"):
                pose[name] = arm
        # A mão acompanhava o antebraço e abria para fora; aqui ela pende.
        tip = _joint(v, f"joint-{l}-hand-3")
        wrist, tip = (arm[:3, :3] @ p + arm[:3, 3] for p in (wrist, tip))
        flare = math.atan2(sign * (tip[0] - wrist[0]), wrist[1] - tip[1])
        hand = _turn("Z", -sign * (flare - math.radians(2.0)) * 0.7, wrist) @ arm
        for name in BONES:
            if name.endswith("." + side) and name.split("_")[0].split(".")[0] in ("hand", "thumb", "index", "middle", "ring", "pinky"):
                pose[name] = hand
        hip, ankle = _joint(v, f"joint-{l}-upper-leg"), _joint(v, f"joint-{l}-ankle")
        lean = math.atan2(sign * (ankle[0] - hip[0]), hip[1] - ankle[1]) - math.radians(1.0)
        leg = _turn("Z", -sign * lean, hip)
        moved = leg[:3, :3] @ ankle + leg[:3, 3]
        pose[f"thigh.{side}"] = pose[f"shin.{side}"] = leg
        # O pé volta a apontar reto para o chão.
        pose[f"foot.{side}"] = pose[f"toe.{side}"] = _turn("Z", sign * lean, moved) @ leg
    return np.stack([pose[name] for name in BONES])


def _skin(points, weights, pose):
    m = np.einsum("vb,bij->vij", weights, pose)
    return (np.einsum("vij,vj->vi", m[:, :3, :3], points) + m[:, :3, 3]).astype(np.float32)


def _piece(slug):
    key = "piece:" + slug
    if key not in _cache:
        with np.load(library_path("gente", "pecas", slug + ".npz")) as z:
            _cache[key] = {name: z[name] for name in z.files}
    return _cache[key]


def _fit(piece, v):
    refs = piece["refs"].astype(int)
    out = (v[refs] * piece["weights"][:, :, None]).sum(1)
    scale = np.array(
        [abs(v[int(a)][axis] - v[int(b)][axis]) / d for axis, (a, b, d) in enumerate(piece["scale"])]
    )
    scale[scale < 1e-6] = 1.0
    return (out + piece["offsets"] * scale).astype(np.float32)


def _piece_weights(piece, weights):
    w = np.clip(piece["weights"], 0.0, None)
    w = w / np.maximum(w.sum(1, keepdims=True), 1e-6)
    out = np.einsum("vr,vrb->vb", w, weights[piece["refs"].astype(int)])
    total = out.sum(1, keepdims=True)
    return out / np.maximum(total, 1e-6)


def _triangles(faces):
    quads = faces[faces[:, 3] >= 0]
    tris = faces[faces[:, 3] < 0][:, :3]
    return np.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]], tris])


def _normals(v, faces):
    tri = _triangles(faces)
    n = np.cross(v[tri[:, 1]] - v[tri[:, 0]], v[tri[:, 2]] - v[tri[:, 0]])
    out = np.zeros_like(v)
    for k in range(3):
        np.add.at(out, tri[:, k], n)
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


def _limb(weights):
    """0 tronco, 1 braço, 2 mão, 3 perna: a roupa de um membro não esconde outro."""
    kind = np.zeros(len(BONES), int)
    for name, i in BONE_INDEX.items():
        part = name.split(".")[0].split("_")[0]
        if part in ("upper", "forearm"):
            kind[i] = 1
        elif part in ("hand", "thumb", "index", "middle", "ring", "pinky"):
            kind[i] = 2
        elif part in ("thigh", "shin", "foot", "toe"):
            kind[i] = 3
    return kind[weights.argmax(1)]


def _hide_under(v, faces, weights, garments):
    """Marca a pele coberta e afunda a que ainda furaria a borda da roupa. Metros."""
    normal = _normals(v, faces)
    limb = _limb(weights)
    used = np.unique(faces[faces >= 0])
    covered = np.zeros(len(v), bool)
    for piece in garments:
        points = piece["v"]
        tri = _triangles(piece["faces"])
        tree = BVHTree.FromPolygons(points.tolist(), tri.tolist())
        cloth_limb = _limb(piece["w"])[tri[:, 0]]
        low, high = points.min(0) - 0.03, points.max(0) + 0.03
        inside = used[((v[used] > low) & (v[used] < high)).all(1)]
        for i in inside:
            if limb[i] == 2:
                continue
            p, n = Vector(v[i]), Vector(normal[i])
            reach = 0.30 if limb[i] == 3 else 0.05
            hit, _, face, dist = tree.ray_cast(p + n * 0.0005, n, reach)
            same = face is not None and (limb[i] != 1 or cloth_limb[face] == 1 or dist < 0.02)
            if hit is not None and same:
                covered[i] = True
                continue
            hit, _, face, dist = tree.ray_cast(p, -n, 0.022)
            if hit is not None and (limb[i] != 1 or cloth_limb[face] == 1):
                covered[i] = True
                v[i] = np.array(hit - n * 0.004, np.float32)
        covered[piece["delete"].astype(int)] = True
    edges = np.concatenate([faces[:, [a, b]] for a, b in ((0, 1), (1, 2))] + [faces[faces[:, 3] >= 0][:, [a, b]] for a, b in ((2, 3), (3, 0))] + [faces[faces[:, 3] < 0][:, [2, 0]]])
    hidden = covered.copy()
    # Dois anéis de pele ficam por baixo da barra: sem eles aparece um vão entre pele e roupa.
    for _ in range(2):
        open_edge = ~hidden[edges[:, 0]] | ~hidden[edges[:, 1]]
        hidden[edges[open_edge].ravel()] = False
    return hidden


def _tuck(inner, outer):
    """Empurra para dentro o que a peça de baixo põe para fora da de cima (meia, cós)."""
    tree = BVHTree.FromPolygons(outer["v"].tolist(), _triangles(outer["faces"]).tolist())
    normal = _normals(inner["v"], inner["faces"])
    low, high = outer["v"].min(0) - 0.03, outer["v"].max(0) + 0.03
    for i in np.nonzero(((inner["v"] > low) & (inner["v"] < high)).all(1))[0]:
        n = Vector(normal[i])
        hit, _, _, _ = tree.ray_cast(Vector(inner["v"][i]) + n * 0.001, -n, 0.035)
        if hit is not None:
            inner["v"][i] = np.array(hit - n * 0.004, np.float32)


def _scalp():
    """Onde nasce cabelo: a pele que o corte raspado do acervo cobre, medida no corpo-base."""
    if "scalp" not in _cache:
        body = _body()
        v = np.zeros_like(body["v"]) + body["v"]
        _macro(v, 0.5, 0.5, 0.5, 0.5, {"caucasian": 1.0})
        end = catalog()["grupos"]["body"][0][1] + 1
        faces = body["faces"][(body["faces"] < end).all(1)]
        normal = _normals(v, faces)
        out = np.zeros(len(v), np.float32)
        head = np.nonzero(body["w"][:end, BONE_INDEX["head"]] + body["w"][:end, BONE_INDEX["neck"]] > 0.5)[0]
        for slug in ("cabelo_raspado",):
            piece = _piece(slug)
            tree = BVHTree.FromPolygons(_fit(piece, v).tolist(), _triangles(piece["faces"]).tolist())
            for i in head:
                n = Vector(normal[i])
                if tree.ray_cast(Vector(v[i]) - n * 0.05, n, 0.6)[0] is not None:
                    out[i] = 1.0
        # Suaviza na malha: a linha do cabelo deixa de seguir o dente dos polígonos.
        quads = faces[faces[:, 3] >= 0]
        edges = np.concatenate([quads[:, [a, b]] for a, b in ((0, 1), (1, 2), (2, 3), (3, 0))])
        count = np.bincount(edges.ravel(), minlength=len(v)).astype(np.float32)
        for _ in range(2):
            total = np.bincount(edges[:, 0], out[edges[:, 1]], len(v)) + np.bincount(edges[:, 1], out[edges[:, 0]], len(v))
            out = np.where(count > 0, out * 0.5 + 0.5 * total / np.maximum(count, 1), out).astype(np.float32)
        _cache["scalp"] = out
    return _cache["scalp"]


def _head(v, points, faces, scale, lift, pose):
    """O que o penteado precisa saber da cabeça, em metros."""
    def at(cube, bone="head"):
        m = pose[BONE_INDEX[bone]]
        return _to_blender((m[:3, :3] @ _joint(v, cube) + m[:3, 3] + lift).astype(np.float32)[None], scale)[0]

    scalp = _scalp()
    top = points[: len(scalp)][scalp > 0.5]
    eye = at("joint-l-eye")
    # O cubo joint-mouth fica dentro do crânio; a boca de verdade é onde os lábios se mexem.
    mouth = points[: len(scalp)][_moved_by("mouth-upperlip-volume-incr", "mouth-lowerlip-volume-incr")[: len(points)] > 0.5].mean(0).astype(float)
    low = np.array([top[:, 0].min(), top[:, 1].min(), eye[2] - 0.01], float)
    high = top.max(0).astype(float)
    return {
        "v": points.astype(np.float64), "tris": _triangles(faces), "n": _normals(points, faces).astype(np.float64), "scalp": scalp,
        "center": (low + high) / 2 * np.array([0, 1, 1]) + np.array([0, 0, -0.01]), "radius": np.maximum((high - low) / 2, 0.02) + np.array([0, 0, 0.01]),
        "mouth": mouth, "face": (_body()["w"][: len(points), BONE_INDEX["head"]] > 0.5).astype(float), "eye": float(eye[2]), "chin": float(mouth[2]) - 0.42 * scale, "shoulder": float(at("joint-l-shoulder", "shoulder.L")[2]),
    }


def _to_blender(v, scale):
    out = np.empty_like(v)
    out[:, 0], out[:, 1], out[:, 2] = v[:, 0], -v[:, 2], v[:, 1]
    return out * scale


def _hex(value, table, label):
    value = table.get(value, value)
    if not isinstance(value, str) or not re.match(r"^#[0-9A-Fa-f]{6}$", value):
        raise _error(f"{label} inválida: {value!r}.", f"Use {', '.join(table) or 'hex'} ou hex #RRGGBB.")
    return value


def _image(file, tint=None, data=False, contrast=0.8, boxes=None):
    """Imagem do acervo; com tint, uma cópia recolorida que mantém fio, dobra e sombra."""
    path = library_path("gente", "texturas", file)
    label = f"SN_{os.path.splitext(file)[0]}" + (tint or "")
    image = bpy.data.images.get(label)
    if image is not None:
        return image
    image = bpy.data.images.load(path, check_existing=False)
    if data:
        image.colorspace_settings.name = "Non-Color"
    if tint:
        w, h = image.size
        px = np.empty(w * h * 4, np.float32)
        image.pixels.foreach_get(px)
        px = px.reshape(-1, 4)
        light = px[:, :3] @ np.array([0.3, 0.59, 0.11], np.float32)
        solid = px[:, 3] > 0.5
        if boxes:
            # Coordenada de imagem: o pixel 0 do Blender é o canto de baixo.
            area = np.zeros((h, w), bool)
            for x0, y0, x1, y1 in boxes:
                area[round((1 - y1) * h) : round((1 - y0) * h), round(x0 * w) : round(x1 * w)] = True
            solid &= area.ravel()
        light = light / max(1e-3, float(light[solid].mean() if solid.any() else light.mean()))
        rgb = np.array([int(tint[i : i + 2], 16) / 255 for i in (1, 3, 5)], np.float32)
        painted = np.clip(rgb * np.clip(light, 0.2, 2.2)[:, None] ** contrast, 0, 1)
        where = solid if boxes else slice(None)
        px[where, :3] = painted[where]
        painted = bpy.data.images.new(label, w, h, alpha=True)
        painted.pixels.foreach_set(px.ravel())
        painted.update()
        bpy.data.images.remove(image)
        image = painted
    image.name = label
    image.pack()
    return image


def _paint_uv(values, size):
    """Mapa do valor de cada vértice da pele na textura (triângulo a triângulo)."""
    body = _body()
    out = np.zeros((size, size), np.float32)
    end = catalog()["grupos"]["body"][0][1] + 1
    mine = (body["faces"] < end).all(1) & (np.where(body["faces"] >= 0, values[body["faces"]], 0).max(1) > 0.05)
    for face, uv in zip(body["faces"][mine], body["uv"][mine]):
        for tri in ((0, 1, 2), (0, 2, 3)):
            if face[tri[2]] < 0:
                continue
            p, w = uv[list(tri)] * size, values[face[list(tri)]]
            x0, y0 = np.floor(p.min(0)).astype(int)
            x1, y1 = np.ceil(p.max(0)).astype(int) + 1
            gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
            det = (p[1, 1] - p[2, 1]) * (p[0, 0] - p[2, 0]) + (p[2, 0] - p[1, 0]) * (p[0, 1] - p[2, 1])
            if abs(det) < 1e-9:
                continue
            a = ((p[1, 1] - p[2, 1]) * (gx - p[2, 0]) + (p[2, 0] - p[1, 0]) * (gy - p[2, 1])) / det
            b = ((p[2, 1] - p[0, 1]) * (gx - p[2, 0]) + (p[0, 0] - p[2, 0]) * (gy - p[2, 1])) / det
            c = 1 - a - b
            inside = (a >= -0.02) & (b >= -0.02) & (c >= -0.02) & (gx < size) & (gy < size) & (gx >= 0) & (gy >= 0)
            iy, ix = gy[inside].astype(int), gx[inside].astype(int)
            out[iy, ix] = np.maximum(out[iy, ix], (a * w[0] + b * w[1] + c * w[2])[inside])
    return out


def _moved_by(*targets):
    delta = np.zeros_like(_body()["v"])
    for name in targets:
        _add_target(delta, "rosto/" + name, 1.0)
    size = np.linalg.norm(delta, axis=1)
    return size / max(float(size.max()), 1e-6)


def _skin_image(file, skin_color=None, lips=None, freckles=0.0, seed=1, roots=None, hair_color=None):
    """Textura da pele com tom, batom e sardas pintados na própria imagem, para valer no GLB."""
    if roots is None and not (skin_color or lips or freckles):
        return _image(file)
    label = "SN_Pele_" + str(len(bpy.data.images)) if roots is not None else f"SN_{os.path.splitext(file)[0]}{skin_color or ''}{lips or ''}_{round(freckles * 100)}_{seed if freckles else 0}"
    if bpy.data.images.get(label) is not None:
        return bpy.data.images[label]
    source = bpy.data.images.load(library_path("gente", "texturas", file), check_existing=False)
    size = source.size[0]
    px = np.empty(size * source.size[1] * 4, np.float32)
    source.pixels.foreach_get(px)
    bpy.data.images.remove(source)
    px = px.reshape(-1, size, 4)
    rgb = lambda value: np.array([int(value[i : i + 2], 16) / 255 for i in (1, 3, 5)], np.float32)
    if skin_color:
        # Razão entre a cor pedida e a cor média do rosto: poro, veia e sombra continuam.
        face = _paint_uv(_moved_by("l-cheek-volume-incr", "r-cheek-volume-incr"), size) > 0.3
        px[:, :, :3] = np.clip(px[:, :, :3] * (rgb(skin_color) / np.maximum(px[face][:, :3].mean(0), 0.02)), 0, 1)
    if freckles:
        cheek = _paint_uv(np.maximum(_moved_by("l-cheek-volume-incr", "r-cheek-volume-incr"), 0.8 * _moved_by("nose-volume-incr")), size)
        ys, xs = np.nonzero(cheek > 0.12)
        dice = np.random.default_rng(seed)
        for i in dice.choice(len(ys), min(len(ys), int(420 * freckles)), replace=False):
            y, x, r = ys[i], xs[i], size / 2048 * (1.2 + 2.6 * dice.random() ** 2)
            k = int(r * 2) + 1
            box = px[max(0, y - k) : y + k + 1, max(0, x - k) : x + k + 1, :3]
            gy, gx = np.mgrid[max(0, y - k) - y : max(0, y - k) - y + box.shape[0], max(0, x - k) - x : max(0, x - k) - x + box.shape[1]]
            box *= 1 - (np.exp(-(gx**2 + gy**2) / r**2) * (0.25 + 0.3 * dice.random()))[..., None] * np.array([0.55, 0.85, 1.0])
    if lips:
        mask = _paint_uv(_moved_by("mouth-upperlip-volume-incr", "mouth-lowerlip-volume-incr"), size)
        alpha = np.clip((mask - 0.16) / 0.25, 0, 1)[..., None] * 0.8
        light = px[:, :, :3].mean(2, keepdims=True)
        light = light / max(1e-3, float(light[mask > 0.4].mean()))
        px[:, :, :3] = px[:, :, :3] * (1 - alpha) + np.clip(rgb(lips) * light, 0, 1) * alpha
    if roots is not None:
        full = np.zeros(len(_body()["v"]), np.float32)
        full[: len(roots)] = roots
        alpha = np.clip(_paint_uv(full, size), 0, 1)[..., None] * 0.72
        px[:, :, :3] = px[:, :, :3] * (1 - alpha) + rgb(hair_color) * 0.75 * alpha
    image = bpy.data.images.new(label, size, px.shape[0])
    image.pixels.foreach_set(px.ravel())
    image.update()
    image.name = label
    image.pack()
    return image


def _iris_image(color):
    """Íris em qualquer cor: parte da cinza e troca só o anel em volta da pupila."""
    label = "SN_olho" + color
    if bpy.data.images.get(label) is not None:
        return bpy.data.images[label]
    image = bpy.data.images.load(library_path("gente", "texturas", catalog()["olhos"]["cinza"]), check_existing=False)
    w, h = image.size
    px = np.empty(w * h * 4, np.float32)
    image.pixels.foreach_get(px)
    bpy.data.images.remove(image)
    px = px.reshape(h, w, 4)
    light = px[:, :, :3].mean(2)
    ys, xs = np.nonzero(light < 0.08)
    cy, cx = np.median(ys), np.median(xs)
    gy, gx = np.mgrid[:h, :w]
    far = np.hypot(gy - cy, gx - cx)
    pupil = math.sqrt(max(1.0, (light[far < w * 0.2] < 0.08).sum() / math.pi))
    ring = [float(light[(far >= a) & (far < a + 3)].mean()) for a in range(int(pupil * 1.2), int(w * 0.45), 3)]
    edge = pupil * 1.2 + 3 * int(np.argmax(np.diff(ring)))
    alpha = np.clip((edge * 1.02 - far) / (w * 0.01), 0, 1)[..., None]
    rgb = np.array([int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)], np.float32)
    iris = (far < edge) & (far > pupil * 1.3)
    tinted = np.clip(rgb * (light / max(1e-3, float(light[iris].mean())))[..., None], 0, 1)
    px[:, :, :3] = px[:, :, :3] * (1 - alpha) + tinted * alpha
    image = bpy.data.images.new(label, w, h, alpha=True)
    image.pixels.foreach_set(px.ravel())
    image.update()
    image.name = label
    image.pack()
    return image


def _material(label, image, normal=None, roughness=0.6, alpha=False, skin=False, specular=0.4, normal_strength=1.0):
    name = label
    index = 2
    while bpy.data.materials.get(name) is not None:
        name = f"{label}_{index}"
        index += 1
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    bsdf = tree.nodes.get("Principled BSDF")
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tex.location = (-520, 260)
    tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = roughness
    tools._set_node_input(bsdf, ("Specular IOR Level", "Specular"), specular)
    if alpha:
        tree.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "DITHERED"
    if normal is not None:
        ntex = tree.nodes.new("ShaderNodeTexImage")
        ntex.image = normal
        ntex.location = (-820, -240)
        nmap = tree.nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = normal_strength
        nmap.location = (-420, -240)
        tree.links.new(ntex.outputs["Color"], nmap.inputs["Color"])
        tree.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    if skin:
        # Luz atravessa a pele e volta avermelhada; o poro quebra o brilho de plástico.
        tools._set_node_input(bsdf, ("Subsurface Weight", "Subsurface"), 0.18)
        tools._set_node_input(bsdf, ("Subsurface Radius",), (0.012, 0.0045, 0.0025))
        tools._set_node_input(bsdf, ("Subsurface Scale",), 1.0)
        coord = tree.nodes.new("ShaderNodeTexCoord")
        noise = tree.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 650.0
        noise.inputs["Detail"].default_value = 3.0
        bump = tree.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.16
        bump.inputs["Distance"].default_value = 0.0008
        tree.links.new(coord.outputs["Object"], noise.inputs["Vector"])
        tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mat["meshloom_preset"] = "skin" if skin else "custom"
    mat["meshloom_texture"] = "image"
    mat["meshloom_roughness"] = roughness
    return mat


def _mesh(name, points, faces, uv, slots, materials):
    keep = faces >= 0
    count = keep.sum(1)
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(points))
    mesh.vertices.foreach_set("co", points.astype(np.float32).ravel())
    mesh.loops.add(int(count.sum()))
    mesh.loops.foreach_set("vertex_index", faces[keep].astype(np.int32))
    mesh.polygons.add(len(faces))
    mesh.polygons.foreach_set("loop_start", np.concatenate([[0], np.cumsum(count)[:-1]]).astype(np.int32))
    mesh.polygons.foreach_set("material_index", slots.astype(np.int32))
    mesh.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    layer = mesh.uv_layers.new(name="UVMap")
    layer.data.foreach_set("uv", uv[keep].astype(np.float32).ravel())
    for mat in materials:
        mesh.materials.append(mat)
    mesh.update(calc_edges=True)
    mesh.validate()
    return mesh


def _compact(points, faces, uv, weights, drop=None):
    if drop is not None:
        hide = np.where(faces >= 0, drop[faces], True).all(1)
        faces, uv = faces[~hide], uv[~hide]
    used = np.unique(faces[faces >= 0])
    remap = np.full(len(points) + 1, -1, np.int64)
    remap[used] = np.arange(len(used))
    return points[used], remap[faces], uv, weights[used], used


def _groups(obj, weights):
    names = list(BONES)
    for b in np.nonzero(weights.max(0) > 0.01)[0]:
        group = obj.vertex_groups.new(name=names[b])
        column = weights[:, b]
        hit = np.nonzero(column > 0.01)[0]
        level = np.round(column[hit] * 50) / 50
        for value in np.unique(level):
            if value > 0:
                group.add(hit[level == value].tolist(), float(value), "REPLACE")


def _choice(args, key, table, default, label):
    value = args.get(key)
    if value is None:
        return default
    if not isinstance(value, str) or value not in table:
        raise _error(f"{key} não tem {value!r}.", f"{label}: {', '.join(table)}.")
    return value


def _outfit(args, gender, years):
    clothes = catalog()["roupas"]
    mark = "f" if gender == "female" else "m"
    fits = {k: v for k, v in clothes.items() if mark in v["para"]}
    by = lambda part: {k: v for k, v in fits.items() if v["parte"] == part}
    whole = _choice(args, "outfit", by("inteira"), None, "Roupas inteiras")
    top = _choice(args, "top", by("cima"), None, "Peças de cima")
    bottom = _choice(args, "bottom", by("baixo"), None, "Peças de baixo")
    if whole and (top or bottom):
        raise _error("outfit já veste o corpo inteiro.", "Use outfit sozinho, ou top com bottom.")
    if whole is None and top is None and bottom is None:
        whole = "jeans_camiseta_f" if mark == "f" else "jeans_camiseta_cinza_m"
    items = [whole] if whole else [top or "camiseta_justa", bottom or "calca_social"]
    shoes = _choice(args, "shoes", by("pes"), None, "Calçados")
    if shoes is None:
        formal = whole and re.match(r"terno|smoking|terninho|camisa_saia|vestido|quimono", whole)
        shoes = ("sapatilha_f" if mark == "f" else "sapato_preto") if formal else "tenis_branco"
    items.append(shoes)
    hat = _choice(args, "hat", by("cabeca"), None, "Chapéus")
    return items + ([hat] if hat else [])


def _measure(args):
    gender = _choice(args, "gender", ("female", "male"), "female", "gender")
    years = tools._num(args.get("age", 30), "age", 1, 90)
    child = years < 18
    fair = {k: tools._float_arg(args, k, 0.5) for k in ("weight", "muscle")}
    skin = _choice(args, "skin", SKINS, "morena", "Tons de pele")
    seed = args.get("face_seed", 1)
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 1000000:
        raise _error("face_seed precisa ser inteiro de 0 a 1000000.", "Cada número é um rosto diferente.")
    features = args.get("face") or {}
    if not isinstance(features, dict):
        raise _error("face precisa ser objeto {traço: -1 a 1}.", 'Ex.: {"nariz_largura": 0.4}.')
    for key, value in features.items():
        if key not in FEATURES:
            raise _error(f"face não tem o traço {key!r}.", f"Traços: {', '.join(FEATURES)}.")
        tools._float_arg(features, key, 0.0, -1.0, 1.0)
    _choice(args, "face_shape", FACE_SHAPES, None, "Formatos de rosto")
    mix = args.get("ancestry")
    if mix is not None:
        if not isinstance(mix, dict) or not mix or any(k not in ANCESTRY for k in mix):
            raise _error("ancestry precisa ser objeto com europeia, africana e asiatica.", 'Ex.: {"africana":0.6,"europeia":0.4}.')
        for key in mix:
            tools._float_arg(mix, key, 0.0)
        if sum(mix.values()) <= 0:
            raise _error("ancestry precisa somar mais que zero.", 'Ex.: {"asiatica":1}.')
    return gender, years, child, fair, skin, seed, features


def _shape(args, gender, years, fair, skin, seed, features):
    v = _body()["v"].copy()
    race = {
        "clara": {"caucasian": 1.0}, "asiatica": {"asian": 1.0}, "negra": {"african": 1.0},
        "morena": {"caucasian": 0.65, "african": 0.35}, "parda": {"caucasian": 0.35, "african": 0.65},
    }[skin]
    if args.get("ancestry"):
        total = sum(args["ancestry"].values())
        race = {ANCESTRY[k]: w / total for k, w in args["ancestry"].items()}
    _macro(v, 1.0 if gender == "male" else 0.0, age_to_macro(years), fair["muscle"], fair["weight"], race)
    dice = np.random.default_rng(seed)
    shape = args.get("face_shape") or list(FACE_SHAPES)[seed % len(FACE_SHAPES)]
    _add_target(v, "rosto/" + FACE_SHAPES[shape], 0.75 if args.get("face_shape") else 0.35 if seed else 0.0)
    for key, pair in FEATURES.items():
        value = BIAS[gender].get(key, 0.0) + (float(np.clip(dice.normal(0, FACE_SPREAD), -0.6, 0.6)) if seed else 0.0)
        _face_pair(v, pair, features.get(key, value))
        # Nenhum rosto é simétrico: um lado leva um tico a mais.
        if seed:
            for side in ("l-", "r-"):
                lean = float(dice.normal(0, 0.045))
                _add_target(v, "rosto/" + side + pair[1 if lean > 0 else 0], abs(lean))
    for name, weight in RELAXED.items():
        _add_target(v, "expressao/" + name, weight)
    return v


LOOK_KEYS = {
    "gender", "age", "height_m", "weight", "muscle", "skin", "skin_color", "ancestry", "face_seed", "face_shape", "face", "hair", "hair_texture",
    "hair_length", "hair_color", "hair_tips_color", "hair_physics", "beard", "eyes", "lips_color", "freckles", "outfit", "top", "bottom", "shoes", "hat", "clothes_color",
}
HUMAN_KEYS = LOOK_KEYS | {"name", "expression", "location_m", "rotation_deg"}


def tool_add_human(args):
    tools._reject_unknown(
        args,
        HUMAN_KEYS,
        'Ex.: {"name":"SN_Ana","gender":"female","age":32,"skin":"parda","hair":"longo","hair_texture":"ondulado"}.',
    )
    name = tools._check_name(args.get("name"))
    if len(name) > 40:
        raise _error("name longo demais para nomear as peças.", "Use até 40 caracteres.")
    cat = catalog()
    gender, years, child, fair, skin, seed, features = _measure(args)
    mark = "f" if gender == "female" else "m"
    curly = skin == "negra"
    default_hair = ("black_power" if curly else "longo") if mark == "f" else ("crespo_curto" if curly else "curto")
    hair = _choice(args, "hair", {**strands.STYLES, "careca": None}, default_hair, "Cabelos")
    texture = _choice(args, "hair_texture", strands.TEXTURES, None, "Texturas de cabelo")
    hair_length = tools._float_arg(args, "hair_length", 1.0, 0.4, 1.8)
    beard = _choice(args, "beard", BEARDS, "nenhuma", "Barbas")
    physics = args.get("hair_physics", True)
    if not isinstance(physics, bool):
        raise _error("hair_physics precisa ser true ou false.")
    skin_color, lips, tips = (_hex(args[k], HAIR_COLORS if k == "hair_tips_color" else {}, k) if args.get(k) is not None else None for k in ("skin_color", "lips_color", "hair_tips_color"))
    freckles = tools._float_arg(args, "freckles", 0.0)
    aged = "grisalho" if years >= 58 else {"clara": "castanho", "asiatica": "preto", "negra": "preto"}.get(skin, "castanho_escuro")
    hair_color = _hex(args.get("hair_color", aged), HAIR_COLORS, "hair_color")
    eyes = args.get("eyes", "castanho")
    if eyes not in cat["olhos"]:
        eyes = _hex(eyes, {k: k for k in cat["olhos"]}, "eyes")
    expression = _choice(args, "expression", EXPRESSIONS, None, "Expressões")
    wear = _outfit(args, gender, years)
    clothes_color = args.get("clothes_color")
    if clothes_color is not None:
        clothes_color = _hex(clothes_color, {}, "clothes_color")
    location = tools._vec(args.get("location_m", [0.0, 0.0, 0.0]), "location_m")
    rotation = tools._vec(args.get("rotation_deg", [0.0, 0.0, 0.0]), "rotation_deg")
    height = args.get("height_m")
    if height is not None:
        height = tools._num(height, "height_m", 0.4, 2.6)
    if scene.get_object(name) is not None or bpy.data.objects.get(name) is not None or bpy.data.objects.get(name + "_Rig") is not None:
        raise _error(f"Já existe {name}.", "Escolha outro name ou delete_object antes.", "OBJECT_EXISTS")

    body = _body()
    v = _shape(args, gender, years, fair, skin, seed, features)
    skin_faces = (body["faces"] < cat["grupos"]["body"][0][1] + 1).all(1)
    faces, uv = body["faces"][skin_faces], body["uv"][skin_faces]
    ground = v[: cat["grupos"]["body"][0][1] + 1, 1]
    natural = float(ground.max() - ground.min()) * 0.1
    if height is None:
        # O corpo-base adulto sai alto; a referência é a média brasileira. Criança fica como veio.
        height = natural if child else DEFAULT_HEIGHT[gender]
    scale = 0.1 * height / natural

    pose = _rest_pose(v, math.radians(7.0 + 9.0 * max(0.0, fair["weight"] - 0.5) * 2 + 4.0 * max(0.0, fair["muscle"] - 0.5) * 2))
    weights = body["w"]
    rested = _skin(v, weights, pose)

    lashes = "cilios_f" if mark == "f" and not child else "cilios"
    brow = "sobrancelha_" + str([1, 2, 4][seed % 3] if mark == "f" else [6, 8, 10][seed % 3])
    parts = [("olhos", None), ("dentes", None), ("lingua", None), (lashes, None), (brow, hair_color)]
    pieces = {}
    for slug, folder in [(p, "partes") for p, _ in parts] + [("roupa_" + w, "roupas") for w in wear]:
        piece = _piece(slug)
        w = _piece_weights(piece, weights)
        if slug == "olhos":
            w = np.zeros_like(w)
            side = _fit(piece, v)[:, 0] > 0
            w[side, BONE_INDEX["eye.L"]] = 1.0
            w[~side, BONE_INDEX["eye.R"]] = 1.0
        elif folder == "partes":
            w = np.zeros_like(w)
            w[:, BONE_INDEX["head"]] = 1.0
        pieces[slug] = {**piece, "w": w, "a": _fit(piece, v)}
        pieces[slug]["v"] = _skin(pieces[slug]["a"], w, pose)

    # O chão é a sola do calçado, não a do pé.
    floor = min(float(p["v"][:, 1].min()) for p in [pieces["roupa_" + w] for w in wear] + [{"v": rested[: len(ground)]}])
    lift = np.array([0.0, -floor, 0.0], np.float32)
    points = _to_blender(rested + lift, scale)
    for piece in pieces.values():
        piece["v"] = _to_blender(piece["v"] + lift, scale)

    layer = {"pes": 0, "baixo": 1, "inteira": 1, "cima": 2}
    stack = sorted((w for w in wear if cat["roupas"][w]["parte"] in layer), key=lambda w: layer[cat["roupas"][w]["parte"]])
    for i, under in enumerate(stack):
        for over in stack[i + 1 :]:
            _tuck(pieces["roupa_" + under], pieces["roupa_" + over])
    garments = [pieces["roupa_" + w] for w in wear if cat["roupas"][w]["parte"] != "cabeca"]
    hidden = _hide_under(points, faces, weights, garments)

    head = _head(v, points, faces, scale, lift, pose)
    before = scene.snapshot_state()
    coll = scene.ensure_collection()
    photo = cat["peles"][f"{'young' if years < 42 else 'middleage' if years < 62 else 'old'}_{SKINS[skin]}_{gender}"]
    stem = name[3:]
    materials = [_material(f"SN_Mat_{stem}_Pele", _skin_image(photo, skin_color, lips, freckles, seed, strands.scalp_mask(head) if hair != "careca" else None, hair_color), roughness=0.52, skin=True, specular=0.35)]
    p0, f0, uv0, w0, used = _compact(points, faces, uv, weights, hidden)
    all_p, all_f, all_uv, all_w, slots = [p0], [f0], [uv0], [w0], [np.zeros(len(f0), int)]
    sources = [("corpo", used)]
    start = len(p0)
    for slug, tint in parts:
        piece = pieces[slug]
        look = cat["partes"][slug]
        file = cat["olhos"].get(eyes, cat["olhos"]["cinza"]) if slug == "olhos" else look["cor"]
        wet = slug in ("olhos", "dentes", "lingua")
        materials.append(_material(
            f"SN_Mat_{stem}_{slug.split('_')[0].capitalize()}", _iris_image(eyes) if slug == "olhos" and eyes.startswith("#") else _image(file, tint), roughness=0.08 if slug == "olhos" else 0.3 if wet else 0.7,
            alpha=file.endswith(".png"), specular=0.5 if wet else 0.2,
        ))
        shifted = np.where(piece["faces"] >= 0, piece["faces"] + start, -1)
        all_p.append(piece["v"]); all_f.append(shifted); all_uv.append(piece["uv"]); all_w.append(piece["w"])
        slots.append(np.full(len(shifted), len(materials) - 1))
        sources.append((slug, piece))
        start += len(piece["v"])
    joined = np.concatenate(all_p)

    rig = _make_rig(name + "_Rig", v, pose, lift, scale, coll)
    made = [rig]
    mesh = _mesh(name, joined, np.concatenate(all_f), np.concatenate(all_uv), np.concatenate(slots), materials)
    person = bpy.data.objects.new(name, mesh)
    coll.objects.link(person)
    made.append(person)
    _groups(person, np.concatenate(all_w))
    _add_shapes(person, joined, sources, scale)
    for slug, piece in pieces.items():
        if not slug.startswith("roupa_"):
            continue
        look = cat["roupas"][slug.split("_", 1)[1]]
        suffix = {"inteira": "Roupa", "cima": "Blusa", "baixo": "Calca", "pes": "Calcado", "cabeca": "Chapeu"}[look["parte"]]
        tint = clothes_color if look["parte"] in ("inteira", "cima") else None
        mat = _material(
            f"SN_Mat_{stem}_{suffix}", _image(look["cor"], tint, boxes=look.get("tinge")), _image(look["normal"], data=True) if look.get("normal") else None,
            roughness=0.35 if look["parte"] == "pes" else 0.85, alpha=look["cor"].endswith(".png"), specular=0.25,
        )
        obj = bpy.data.objects.new(f"{name}_{suffix}", _mesh(f"{name}_{suffix}", piece["v"], piece["faces"], piece["uv"], np.zeros(len(piece["faces"]), int), [mat]))
        coll.objects.link(obj)
        _groups(obj, piece["w"])
        made.append(obj)
    for obj in made[1:]:
        obj.parent = rig
        modifier = obj.modifiers.new("Meshloom_Armature", "ARMATURE")
        modifier.object = rig
    moving = False
    if hair != "careca" or beard != "nenhuma":
        solid = [(p["v"].astype(np.float64), _triangles(p["faces"])) for p in garments]
        color = strands.material(f"SN_Mat_{stem}_Cabelo", hair_color, tips)
        if hair != "careca":
            groomed = strands.groom(hair, texture, head, solid, seed, hair_length)
            obj = strands.curves_object(f"{name}_Cabelo", groomed["curves"], groomed["radius"], color, coll)
            strands.attach(obj, rig)
            made.append(obj)
            if physics:
                moving = bool(strands.add_physics(obj, groomed, rig, head, solid, weights, _groups, scale / 0.1, name))
        if beard != "nenhuma":
            groomed = strands.beard(beard, head, seed)
            if groomed is not None:
                obj = strands.curves_object(f"{name}_Barba", groomed["curves"], groomed["radius"], color if not tips else strands.material(f"SN_Mat_{stem}_Barba", hair_color), coll)
                strands.attach(obj, rig)
                made.append(obj)
    look = {k: args[k] for k in LOOK_KEYS if args.get(k) is not None}
    rig["meshloom_look"] = json.dumps({**look, "gender": gender, "face_seed": seed}, ensure_ascii=False)
    person["meshloom_human"] = json.dumps({"gender": gender, "age": years, "skin": skin, "hair": hair, "wear": wear, "face_seed": seed}, ensure_ascii=False)
    if expression:
        mesh.shape_keys.key_blocks[expression].value = 1.0
    rig.location = location
    rig.rotation_euler = [math.radians(a) for a in rotation]
    bpy.context.view_layer.update()
    scene.select_only(person)
    changed = scene.diff_state(before, scene.snapshot_state())
    scene.bump()
    tris = sum(scene.triangles(o) for o in made[1:])
    return {
        "summary": (
            f"{name}: pessoa realista de {round(years)} anos, {tools._fmt(height)} m, pele {skin}, cabelo {hair}, veste {', '.join(wear)}. "
            f"Já vem com esqueleto {rig.name} (mesmos ossos de add_armature, mais dedos e olhos), expressões e bocas de fala; {tris} tris. "
            f"{'O cabelo tem física e balança quando a cabeça se move. ' if moving else ''}"
            f"Para mudar rosto, cabelo, cor ou roupa, edit_human. Para mover ou girar a pessoa use {rig.name}; para posar, pose_bone com armature {rig.name}. "
            f"Para falar, piscar ou sorrir, set_face_pose e lip_sync_face com object {name}. Não chame bind_armature nem add_hair nela."
        ),
        "data": {
            "name": name, "armature": rig.name, "parts": [o.name for o in made], "height_m": round(height, 3), "tris": tris,
            "bones": list(BONES), "expressions": list(EXPRESSIONS), "face_seed": seed, "wear": wear, "hair_physics": moving, "license": "CC0 (MakeHuman)",
        },
        "changed": changed,
    }


def _make_rig(name, v, pose, lift, scale, coll):
    def place(point, bone):
        m = pose[BONE_INDEX[bone]]
        moved = (m[:3, :3] @ point + m[:3, 3] + lift).astype(np.float32)
        return Vector(_to_blender(moved[None], scale)[0])

    data = bpy.data.armatures.new(name)
    rig = bpy.data.objects.new(name, data)
    coll.objects.link(rig)
    scene.select_only(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for bone, (parent, head, tail, _w) in BONES.items():
            edit = data.edit_bones.new(bone)
            if head is None:
                edit.head, edit.tail = (0, 0, 0), (0, 0, 0.1)
            else:
                edit.head = place(_joint(v, head), bone)
                edit.tail = place(_joint(v, tail), bone) if tail else edit.head + Vector((0, -0.03, 0))
            edit.roll = 0.0
            if parent:
                edit.parent = data.edit_bones[parent]
                edit.use_connect = (edit.parent.tail - edit.head).length < 1e-4
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    rig.show_in_front = True
    data.display_type = "STICK"
    return rig


def _add_shapes(obj, points, sources, scale):
    obj.shape_key_add(name="Basis", from_mix=False)
    basis = points.astype(np.float32)
    for key, delta in _expression_deltas().items():
        moved = []
        for slug, origin in sources:
            if slug == "corpo":
                moved.append(delta[origin])
            else:
                moved.append((delta[origin["refs"].astype(int)] * origin["weights"][:, :, None]).sum(1))
        shift = _to_blender(np.concatenate(moved).astype(np.float32), scale)
        block = obj.shape_key_add(name=key, from_mix=False)
        block.data.foreach_set("co", (basis + shift).ravel())
        block.value = 0.0


def person_rig(obj):
    """Esqueleto da pessoa a que o objeto pertence, ou None."""
    while obj is not None:
        if "meshloom_look" in obj:
            return obj
        obj = obj.parent
    return None


def remove_person(rig):
    """Apaga a pessoa inteira: corpo, roupa, cabelo e as peças escondidas da física."""
    names = []
    effectors = set()
    for obj in [*rig.children_recursive, rig]:
        effectors |= {c for c in obj.users_collection if c.name.endswith("_Colisor")}
        names.append(obj.name)
        data = obj.data
        for mat in [slot.material for slot in obj.material_slots if slot.material]:
            if mat.users <= 1:
                bpy.data.materials.remove(mat)
        bpy.data.objects.remove(obj, do_unlink=True)
        if data is not None and data.users == 0:
            {bpy.types.Mesh: bpy.data.meshes, bpy.types.Armature: bpy.data.armatures}.get(type(data), bpy.data.hair_curves).remove(data)
    for coll in effectors:
        if not coll.objects:
            bpy.data.collections.remove(coll)
    return names


def tool_edit_human(args):
    tools._reject_unknown(args, LOOK_KEYS | {"object", "expression"}, 'Ex.: {"object":"SN_Ana","hair":"chanel","face":{"nariz_largura":-0.3}}.')
    obj = tools._lookup(args.get("object"))
    rig = person_rig(obj)
    if rig is None:
        raise _error(f"{obj.name} não é uma pessoa do add_human.", "Só pessoas criadas por add_human guardam a receita para refazer.", "NOT_A_HUMAN")
    changes = {k: value for k, value in args.items() if k != "object"}
    if not changes:
        raise _error("Diga o que mudar.", 'Ex.: "hair":"curto" ou "face":{"mandibula":0.5}.')
    look = json.loads(rig["meshloom_look"])
    if "outfit" in changes:
        look = {k: v for k, v in look.items() if k not in ("top", "bottom")}
    if "top" in changes or "bottom" in changes:
        look.pop("outfit", None)
    if "gender" in changes and changes["gender"] != look["gender"]:
        look = {k: v for k, v in look.items() if k not in ("outfit", "top", "bottom", "shoes", "hair", "height_m", "lips_color", "beard")}
    look["face"] = {**look.get("face", {}), **(changes.pop("face", None) or {})}
    name = rig.name[: -len("_Rig")]
    person = bpy.data.objects.get(name)
    keys = person.data.shape_keys if person else None
    kept = {
        "matrix": rig.matrix_basis.copy(), "parent": rig.parent, "inverse": rig.matrix_parent_inverse.copy(),
        "action": rig.animation_data.action if rig.animation_data else None, "talk": keys.animation_data.action if keys and keys.animation_data else None,
        "values": {b.name: b.value for b in keys.key_blocks} if keys else {}, "pose": {b.name: b.matrix_basis.copy() for b in rig.pose.bones},
    }
    from . import wear

    worn = wear.undress(rig)
    before = scene.snapshot_state()
    # Constrói com outro nome primeiro: se um argumento estiver errado, a pessoa antiga continua.
    result = tool_add_human({**look, **changes, "name": "SN_Troca_" + name[3:][:30]})
    fresh = bpy.data.objects[result["data"]["armature"]]
    remove_person(rig)
    for piece in [*fresh.children_recursive, fresh]:
        piece.name = piece.name.replace("SN_Troca_" + name[3:][:30], name)
        if piece.data is not None:
            piece.data.name = piece.name
        for slot in piece.material_slots:
            if slot.material:
                slot.material.name = slot.material.name.replace("SN_Mat_Troca_", "SN_Mat_")
    fresh.parent, fresh.matrix_parent_inverse, fresh.matrix_basis = kept["parent"], kept["inverse"], kept["matrix"]
    for bone, matrix in kept["pose"].items():
        if bone in fresh.pose.bones:
            fresh.pose.bones[bone].matrix_basis = matrix
    person = bpy.data.objects[name]
    if "expression" not in changes:
        for key, value in kept["values"].items():
            if key in person.data.shape_keys.key_blocks:
                person.data.shape_keys.key_blocks[key].value = value
    for owner, action in ((fresh, kept["action"]), (person.data.shape_keys, kept["talk"])):
        if action is not None:
            owner.animation_data_create().action = action
            if hasattr(action, "slots") and len(action.slots):
                owner.animation_data.action_slot = action.slots[0]
    bpy.context.view_layer.update()
    for item in worn:
        wear.tool_wear_item({**item, "object": name})
    scene.select_only(person)
    changed = scene.diff_state(before, scene.snapshot_state())
    scene.bump()
    data = {**result["data"], "name": name, "armature": fresh.name, "parts": [o.name for o in [fresh, *fresh.children_recursive] if not o.hide_render]}
    return {
        "summary": f"{name} mudou: {', '.join(sorted(args.keys() - {'object'}))}. Lugar, pose, animação e fala continuam.",
        "data": data, "changed": changed,
    }


HANDLERS = {"add_human": tool_add_human, "edit_human": tool_edit_human}
MUTATING = {"add_human", "edit_human"}


def _load_schemas():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "people_schemas.json")
    with open(path, encoding="utf-8") as fh:
        return [{"type": "function", "function": item} for item in json.load(fh)]


SCHEMAS = _load_schemas()
