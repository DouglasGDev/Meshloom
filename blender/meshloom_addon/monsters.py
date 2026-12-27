"""Monstros prontos e livres: junta as peças de modules_monster num corpo só, e as anima."""

import math

import bpy

from . import assembly, modules, modules_monster as M, scene, surfaces, tools
from .assembly import Piece

NONE = "nenhum"
SIZES = lambda kind, style: (M.STYLES.get((kind, style)) or (None,))[0] or M.KINDS[kind][1]
STYLES = lambda kind: M.KINDS["monstro_" + kind][2]

# Onde cada peça se prende, nas medidas do desenho (x é o lado +X). legs/arms: (x, y, z, giro em Z).
BODY = {
    "bipede": {"neck": (0, -0.02, 0.95), "arms": [(0.33, 0.0, 0.84, 0), (0.24, 0.02, 0.6, 0)], "legs": [(0.11, 0.0, 0.08, 0)], "tail": (0, 0.1, 0.1), "wing": (0.1, 0.13, 0.78), "back": ((0, 0.15, 0.56), 0.85, -84)},
    "gordo": {"neck": (0, -0.03, 0.94), "arms": [(0.35, 0.0, 0.8, 0), (0.32, -0.02, 0.55, 0)], "legs": [(0.18, 0.02, 0.08, 0)], "tail": (0, 0.2, 0.1), "wing": (0.12, 0.2, 0.75), "back": ((0, 0.24, 0.55), 0.8, -84)},
    "magro": {"neck": (0, -0.03, 0.96), "arms": [(0.26, 0.02, 0.86, 0), (0.17, 0.02, 0.66, 0)], "legs": [(0.09, 0.02, 0.07, 0)], "tail": (0, 0.09, 0.08), "wing": (0.07, 0.11, 0.8), "back": ((0, 0.12, 0.55), 0.8, -88)},
    "esqueleto": {"neck": (0, 0.0, 0.99), "arms": [(0.255, 0.03, 0.86, 0), (0.18, 0.02, 0.62, 0)], "legs": [(0.145, 0.0, 0.03, 0)], "tail": (0, 0.05, 0.04), "wing": (0.05, 0.1, 0.8), "back": ((0, 0.11, 0.5), 0.8, -88)},
    "quadrupede": {"neck": (0, -0.84, 0.72), "arms": [(0.2, -0.6, 0.5, 0)], "legs": [(0.15, -0.46, 0.33, 0), (0.14, 0.56, 0.36, 0), (0.16, 0.05, 0.3, 0)], "tail": (0, 0.86, 0.48), "wing": (0.13, -0.38, 0.55), "back": ((0, 0.08, 0.585), 1.25, 0), "shell": ((0, 0.05, 0.42), 1.0)},
    "raptor": {"neck": (0, -0.6, 0.72), "arms": [(0.13, -0.42, 0.36, 0)], "legs": [(0.14, 0.14, 0.32, 0)], "tail": (0, 0.53, 0.45), "wing": (0.12, -0.2, 0.52), "back": ((0, 0.0, 0.575), 0.95, 2), "shell": ((0, 0.0, 0.42), 0.8)},
    "serpente": {"neck": (0, -0.16, 1.28), "arms": [(0.1, 0.02, 1.02, 0)], "legs": [], "tail": (0, 0.55, 0.12), "wing": (0.06, 0.12, 0.95), "back": ((0, 0.15, 0.9), 0.55, -80)},
    "aracnideo": {"neck": (0, -0.42, 0.2), "arms": [(0.16, -0.4, 0.2, 0)], "legs": [(0.19, -0.36, 0.17, -48), (0.21, -0.26, 0.17, -16), (0.21, -0.16, 0.17, 14), (0.19, -0.07, 0.17, 46), (0.2, 0.05, 0.18, 62)], "tail": (0, 0.68, 0.32), "wing": (0.07, -0.08, 0.32), "back": ((0, 0.36, 0.56), 0.6, 0)},
    "crustaceo": {"neck": (0, -0.3, 0.24), "arms": [(0.38, -0.2, 0.2, 18)], "legs": [(0.4, -0.1, 0.16, -28), (0.42, 0.0, 0.16, -4), (0.4, 0.1, 0.16, 20), (0.36, 0.2, 0.16, 44)], "tail": (0, 0.33, 0.2), "wing": (0.1, 0.1, 0.35), "back": ((0, 0.05, 0.36), 0.55, 0), "eyes": [(0.12, -0.27, 0.26, 0.05)]},
    "gosma": {"neck": (0, -0.05, 0.78), "arms": [(0.3, -0.05, 0.6, 0)], "legs": [], "tail": (0, 0.35, 0.2), "wing": (0.1, 0.15, 0.6), "back": ((0, 0.1, 0.78), 0.4, 0), "eyes": [(0.115, -0.3, 0.6, 0.06)]},
    "fantasma": {"neck": (0, 0.0, 1.0), "arms": [(0.26, -0.03, 0.66, 0)], "legs": [], "tail": (0, 0.2, 0.3), "wing": (0.08, 0.14, 0.75), "back": ((0, 0.15, 0.7), 0.5, -84), "eyes": [(0.068, -0.155, 0.94, 0.03)]},
    "pedra": {"neck": (0, -0.03, 0.96), "arms": [(0.36, 0.0, 0.88, 0)], "legs": [(0.15, 0.0, 0.1, 0)], "tail": (0, 0.12, 0.12), "wing": (0.12, 0.2, 0.8), "back": ((0, 0.22, 0.66), 0.7, -84)},
    "verme": {"neck": (0, -0.33, 0.78), "arms": [(0.15, -0.2, 0.55, 0)], "legs": [], "tail": (0, 0.66, 0.16), "wing": (0.1, 0.0, 0.5), "back": ((0, 0.12, 0.42), 0.8, -28)},
    "esfera": {"neck": (0, 0.0, 0.86), "arms": [(0.4, 0.0, 0.45, 0)], "legs": [(0.2, 0.0, 0.1, 0)], "tail": (0, 0.4, 0.35), "wing": (0.3, 0.2, 0.6), "back": ((0, 0.1, 0.86), 0.5, 0), "eyes": [(0.0, -0.35, 0.56, 0.16)]},
    "polvo": {"neck": (0, 0.0, 0.8), "arms": [(0.2, -0.05, 0.25, 0)], "legs": [], "tail": (0, 0.2, 0.2), "wing": (0.15, 0.2, 0.5), "back": ((0, 0.2, 0.75), 0.5, -30), "eyes": [(0.165, -0.24, 0.31, 0.05)]},
    "caule": {"neck": (0, -0.1, 0.98), "arms": [(0.05, 0.08, 0.5, 0)], "legs": [], "tail": (0, 0.2, 0.1), "wing": (0.05, 0.1, 0.6), "back": ((0, 0.14, 0.5), 0.6, -84)},
}
# olhos [(x, y, z, raio)], mandíbula (estilo, posição, escala), chifre e orelha.
HEAD = {
    "dragao": {"eyes": [(0.122, -0.225, 0.165, 0.03)], "jaw": ("dragao", (0, -0.12, 0.02), 1.0), "horn": (0.09, 0.05, 0.22), "ear": (0.13, 0.02, 0.13), "top": 0.26},
    "ogro": {"eyes": [(0.074, -0.178, 0.193, 0.027)], "jaw": ("ogro", (0, -0.02, 0.03), 1.0), "horn": (0.09, -0.06, 0.34), "ear": (0.155, 0.01, 0.2), "top": 0.39},
    "ciclope": {"eyes": [(0.0, -0.16, 0.235, 0.066)], "jaw": ("ogro", (0, -0.02, 0.03), 1.0), "horn": (0.09, -0.02, 0.35), "ear": (0.155, 0.01, 0.2), "top": 0.39},
    "lobo": {"eyes": [(0.068, -0.178, 0.176, 0.021)], "jaw": ("lobo", (0, -0.08, 0.03), 1.0), "horn": (0.07, -0.02, 0.25), "ear": (0.075, 0.0, 0.25), "top": 0.28},
    "caveira": {"eyes": [(0.045, -0.115, 0.155, 0.012)], "jaw": ("caveira", (0, -0.02, 0.045), 1.0), "horn": (0.07, -0.03, 0.29), "ear": (0.1, 0.0, 0.17), "top": 0.31},
    "zumbi": {"eyes": [(0.045, -0.112, 0.155, 0.023)], "jaw": ("caveira", (0, -0.02, 0.045), 1.0), "horn": (0.07, -0.03, 0.29), "ear": (0.1, 0.0, 0.17), "top": 0.31},
    "inseto": {"eyes": [(0.09, -0.11, 0.09, 0.055)], "jaw": None, "horn": (0.05, -0.04, 0.14), "ear": (0.1, 0.0, 0.08), "top": 0.15},
    "aranha": {"eyes": [(0.034, -0.195, 0.09, 0.027), (0.085, -0.155, 0.095, 0.018), (0.045, -0.165, 0.128, 0.014), (0.095, -0.11, 0.118, 0.012)], "jaw": None, "horn": (0.05, -0.04, 0.14), "ear": (0.1, 0.0, 0.08), "top": 0.15},
    "touro": {"eyes": [(0.104, -0.152, 0.2, 0.026)], "jaw": ("touro", (0, -0.09, 0.0), 1.0), "horn": (0.11, 0.0, 0.29), "ear": (0.14, 0.03, 0.22), "top": 0.33},
    "polvo": {"eyes": [(0.094, -0.146, 0.18, 0.027)], "jaw": None, "horn": (0.1, 0.0, 0.4), "ear": (0.15, 0.02, 0.2), "top": 0.49},
    "demonio": {"eyes": [(0.047, -0.122, 0.163, 0.021)], "jaw": ("demonio", (0, -0.015, 0.05), 1.0), "horn": (0.07, -0.05, 0.285), "ear": (0.105, 0.0, 0.17), "top": 0.32},
    "goblin": {"eyes": [(0.047, -0.122, 0.163, 0.022)], "jaw": ("demonio", (0, -0.015, 0.05), 1.0), "horn": (0.07, -0.05, 0.285), "ear": (0.105, 0.0, 0.17), "top": 0.32},
    "reptil": {"eyes": [(0.115, -0.205, 0.197, 0.026)], "jaw": ("reptil", (0, -0.12, 0.005), 1.05), "horn": (0.09, -0.02, 0.26), "ear": (0.13, 0.05, 0.15), "top": 0.28},
    "alien": {"eyes": [(0.064, -0.112, 0.19, 0.042)], "jaw": None, "horn": (0.09, 0.0, 0.38), "ear": (0.13, 0.03, 0.25), "top": 0.41},
    "ave": {"eyes": [(0.075, -0.107, 0.172, 0.024)], "jaw": ("ave", (0, -0.12, 0.095), 1.0), "horn": (0.06, 0.0, 0.25), "ear": (0.08, 0.02, 0.22), "top": 0.27},
    "cobra": {"eyes": [(0.079, -0.158, 0.078, 0.021)], "jaw": ("lobo", (0, -0.05, -0.005), 0.72), "horn": (0.06, -0.02, 0.12), "ear": (0.1, 0.0, 0.06), "top": 0.14},
    "abobora": {"eyes": [], "jaw": None, "horn": (0.08, -0.05, 0.32), "ear": (0.18, -0.05, 0.2), "top": 0.36},
    "planta": {"eyes": [], "jaw": ("planta", (0, -0.0, -0.02), 1.0), "horn": (0.1, -0.1, 0.18), "ear": (0.2, -0.1, 0.06), "top": 0.2},
    "verme": {"eyes": [], "jaw": None, "horn": (0.1, 0.0, 0.16), "ear": (0.17, 0.0, 0.0), "top": 0.24},
    "pedra": {"eyes": [(0.06, -0.148, 0.145, 0.024)], "jaw": None, "horn": (0.09, -0.03, 0.25), "ear": (0.12, 0.0, 0.14), "top": 0.27},
}
BASE = {
    "body": "bipede", "head": "demonio", "heads": 1, "neck": NONE, "eyes": "fenda", "eye_color": "#E8B21C", "horns": NONE, "horn_color": "#8E7B62", "ears": NONE, "arms": "musculoso", "arm_pairs": 1,
    "legs": "bipede", "leg_pairs": 1, "wings": NONE, "tail": NONE, "back": NONE, "shell": NONE, "tentacles": 0, "skin": "pele_monstro", "color": "#6E8A5A", "second_color": None, "claw_color": "#E8DFC8", "back_color": None,
    "height_m": 2.0, "head_size": 1.0, "arm_size": 1.0, "leg_size": 1.0, "wing_size": 1.0, "mouth_open_deg": 12.0, "low_poly": False,
}
KINDS = {
    "dragao": ("dragão alado", {"body": "quadrupede", "neck": "longo", "head": "dragao", "horns": "curvo", "ears": "barbatana", "arms": NONE, "legs": "digitigrada", "leg_pairs": 2, "wings": "morcego", "tail": "espinhos", "back": "espinhos", "skin": "escama", "color": "#8E2A1E", "second_color": "#D9A45A", "height_m": 5.0, "head_size": 1.1, "wing_size": 1.35, "mouth_open_deg": 22}),
    "serpe": ("dragão de duas patas", {"body": "raptor", "neck": "longo", "head": "dragao", "horns": "reto", "arms": NONE, "legs": "digitigrada", "wings": "rasgada", "tail": "seta", "back": "barbatana", "skin": "escama", "color": "#3E5E4A", "second_color": "#A8B08A", "height_m": 4.0, "wing_size": 1.4, "mouth_open_deg": 20}),
    "hidra": ("hidra de cinco cabeças", {"body": "quadrupede", "neck": "longo", "heads": 5, "head": "dragao", "arms": NONE, "legs": "pata", "leg_pairs": 2, "tail": "reptil", "back": "barbatana", "skin": "escama", "color": "#2F6B5A", "second_color": "#C9C27A", "height_m": 5.0, "head_size": 0.8, "mouth_open_deg": 24}),
    "cerbero": ("cão de três cabeças", {"body": "quadrupede", "neck": "curto", "heads": 3, "head": "lobo", "ears": "lobo", "arms": NONE, "legs": "digitigrada", "leg_pairs": 2, "tail": "lobo", "back": "juba", "skin": "pelo", "color": "#2A2422", "eyes": "brilhante", "eye_color": "#FF3524", "height_m": 2.2, "head_size": 1.1, "mouth_open_deg": 20}),
    "grifo": ("grifo", {"body": "quadrupede", "neck": "curto", "head": "ave", "ears": "lobo", "arms": NONE, "legs": "digitigrada", "leg_pairs": 2, "wings": "penas", "tail": "lobo", "skin": "pelo", "color": "#A9793F", "second_color": "#EDE3CE", "height_m": 2.4, "head_size": 1.4, "wing_size": 1.2, "eyes": "redondo"}),
    "tiranossauro": ("dinossauro carnívoro", {"body": "raptor", "head": "reptil", "arms": "magro", "arm_size": 0.42, "legs": "digitigrada", "leg_size": 1.15, "tail": "reptil", "skin": "escama", "color": "#6B6A3A", "second_color": "#CFC79A", "height_m": 5.0, "head_size": 1.35, "mouth_open_deg": 24}),
    "tartaruga_titan": ("tartaruga gigante", {"body": "quadrupede", "head": "reptil", "horns": "reto", "arms": NONE, "legs": "pata", "leg_pairs": 2, "leg_size": 0.72, "tail": "espinhos", "shell": "espinhosa", "skin": "escama", "color": "#5F7440", "second_color": "#C7BE84", "height_m": 4.0}),
    "ogro": ("ogro barrigudo", {"body": "gordo", "head": "ogro", "ears": "pontuda", "skin": "pele_monstro", "color": "#7C9A58", "second_color": "#A9B67E", "height_m": 2.8, "eyes": "redondo", "eye_color": "#B8741C"}),
    "troll": ("troll", {"body": "bipede", "head": "ogro", "ears": "morcego", "back": "juba", "back_color": "#C8642A", "arm_size": 1.22, "color": "#6E8796", "second_color": "#93A6AE", "height_m": 3.2, "head_size": 1.1, "eyes": "redondo"}),
    "goblin": ("goblin", {"body": "magro", "head": "goblin", "ears": "pontuda", "arms": "magro", "legs": "magra", "leg_size": 0.72, "color": "#6F9A3E", "second_color": "#9DB66A", "height_m": 1.2, "head_size": 1.7}),
    "ciclope": ("ciclope", {"body": "bipede", "head": "ciclope", "horns": "reto", "color": "#C08A66", "second_color": "#D9AE8C", "height_m": 5.0, "eyes": "redondo", "eye_color": "#3F7FB5"}),
    "minotauro": ("minotauro", {"body": "bipede", "head": "touro", "horns": "touro", "ears": "touro", "legs": "casco", "tail": "lobo", "skin": "pelo", "color": "#5B3B28", "second_color": "#7A5236", "height_m": 2.6, "head_size": 1.15, "eyes": "redondo", "eye_color": "#A8321C"}),
    "demonio": ("demônio alado", {"body": "bipede", "head": "demonio", "horns": "carneiro", "ears": "pontuda", "wings": "morcego", "tail": "seta", "legs": "casco", "color": "#9A2A22", "second_color": "#7A1F1C", "height_m": 2.6, "head_size": 1.2, "eyes": "brilhante", "eye_color": "#FFC23A"}),
    "gargula": ("gárgula de pedra", {"body": "bipede", "head": "demonio", "horns": "curvo", "ears": "morcego", "wings": "morcego", "tail": "seta", "legs": "digitigrada", "skin": "rocha", "color": "#7E7F80", "horn_color": "#6A6B6C", "claw_color": "#5C5D5E", "height_m": 2.2, "head_size": 1.2, "eyes": "brilhante", "eye_color": "#FF7A2A"}),
    "lobisomem": ("lobisomem", {"body": "bipede", "head": "lobo", "ears": "lobo", "legs": "digitigrada", "tail": "lobo", "back": "juba", "skin": "pelo", "color": "#4A4038", "second_color": "#7A6C5C", "height_m": 2.4, "head_size": 1.25, "arm_size": 1.1, "mouth_open_deg": 18}),
    "yeti": ("yeti", {"body": "bipede", "head": "ogro", "back": "juba", "back_color": "#E8EEF2", "skin": "pelo", "color": "#DCE4E8", "second_color": "#9FB3BE", "height_m": 3.0, "arm_size": 1.2, "eyes": "redondo", "eye_color": "#3F9FD0"}),
    "zumbi": ("zumbi", {"body": "magro", "head": "zumbi", "arms": "magro", "legs": "magra", "skin": "podre", "color": "#7E8F6A", "height_m": 1.75, "eyes": "redondo", "eye_color": "#D9DCC8", "mouth_open_deg": 16}),
    "esqueleto": ("esqueleto", {"body": "esqueleto", "head": "caveira", "arms": "osso", "legs": "osso", "skin": "osso", "color": "#E8DFC8", "height_m": 1.75, "eyes": "brilhante", "eye_color": "#FF3524", "mouth_open_deg": 8}),
    "golem": ("golem de pedra", {"body": "pedra", "head": "pedra", "arms": "pedra", "legs": "pedra", "skin": "rocha", "color": "#8B8780", "height_m": 3.5, "eyes": "brilhante", "eye_color": "#FF7A1E", "leg_size": 0.8}),
    "slime": ("gosma viva", {"body": "gosma", "head": NONE, "arms": NONE, "legs": NONE, "skin": "gosma", "color": "#5FD35A", "height_m": 1.0, "eyes": "redondo", "eye_color": "#1C3A1E"}),
    "fantasma": ("fantasma", {"body": "fantasma", "head": NONE, "arms": NONE, "legs": NONE, "skin": "gosma", "color": "#DCEBF2", "height_m": 1.9, "eyes": "brilhante", "eye_color": "#8FE6FF"}),
    "aranha": ("aranha gigante", {"body": "aracnideo", "head": "aranha", "arms": NONE, "legs": "inseto", "leg_pairs": 4, "skin": "pelo", "color": "#33291F", "second_color": "#B5482F", "claw_color": "#17181A", "height_m": 1.6, "eyes": "brilhante", "eye_color": "#D02020"}),
    "escorpiao": ("escorpião gigante", {"body": "aracnideo", "head": "aranha", "arms": "pinca", "legs": "inseto", "leg_pairs": 4, "tail": "escorpiao", "skin": "escama", "color": "#6B4A26", "second_color": "#8E6A3A", "claw_color": "#1E1A17", "height_m": 1.8, "eyes": "brilhante", "eye_color": "#1A1A1A"}),
    "caranguejo": ("caranguejo gigante", {"body": "crustaceo", "head": NONE, "arms": "pinca", "arm_size": 1.15, "legs": "inseto", "leg_pairs": 4, "skin": "escama", "color": "#B5482F", "second_color": "#E8C9A0", "height_m": 1.4, "eyes": "pedunculo", "eye_color": "#17181A"}),
    "inseto_gigante": ("inseto com lâminas", {"body": "aracnideo", "head": "inseto", "arms": "lamina", "arm_size": 0.6, "legs": "inseto", "leg_pairs": 3, "wings": "inseto", "skin": "escama", "color": "#4E7A2E", "second_color": "#A8C060", "claw_color": "#D9E0B8", "height_m": 1.8, "eyes": "composto", "eye_color": "#7A1414"}),
    "naga": ("serpente com braços", {"body": "serpente", "head": "cobra", "arms": "magro", "legs": NONE, "skin": "escama", "color": "#3F6E4E", "second_color": "#D3C98A", "height_m": 2.6, "arm_size": 0.8, "mouth_open_deg": 22}),
    "basilisco": ("serpente gigante", {"body": "serpente", "head": "cobra", "arms": NONE, "legs": NONE, "back": "barbatana", "horns": "reto", "skin": "escama", "color": "#4A5A24", "second_color": "#D9C76A", "height_m": 3.4, "mouth_open_deg": 26}),
    "verme_gigante": ("verme de areia", {"body": "verme", "head": "verme", "arms": NONE, "legs": NONE, "color": "#A07A5A", "second_color": "#7A2430", "height_m": 4.0}),
    "kraken": ("polvo colossal", {"body": "polvo", "head": NONE, "arms": NONE, "legs": NONE, "tentacles": 8, "color": "#8A3A4A", "second_color": "#E0AFA6", "height_m": 5.0, "eyes": "fenda"}),
    "horror_abissal": ("deus antigo com cara de polvo", {"body": "gordo", "head": "polvo", "wings": "morcego", "tail": "reptil", "legs": "digitigrada", "color": "#4A6E66", "second_color": "#7C9A86", "height_m": 6.0, "head_size": 1.35, "eyes": "brilhante", "eye_color": "#FFD23A"}),
    "criatura_do_pantano": ("homem-peixe", {"body": "bipede", "head": "reptil", "ears": "barbatana", "back": "barbatana", "tail": "peixe", "skin": "escama", "color": "#4F7A5E", "second_color": "#B9C99A", "height_m": 2.1, "head_size": 0.85}),
    "alienigena": ("alienígena cinza", {"body": "magro", "head": "alien", "arms": "magro", "legs": "magra", "color": "#8FA39A", "height_m": 1.4, "head_size": 1.35, "eyes": "brilhante", "eye_color": "#0B0C0E", "claw_color": "#7E9088"}),
    "planta_carnivora": ("planta carnívora", {"body": "caule", "head": "planta", "arms": NONE, "legs": NONE, "tentacles": 4, "skin": "folha", "color": "#4E7F33", "second_color": "#B8304A", "claw_color": "#EFE9C8", "height_m": 2.0, "head_size": 1.3, "mouth_open_deg": 30}),
    "espantalho": ("espantalho com cabeça de abóbora", {"body": "magro", "head": "abobora", "arms": "magro", "legs": "magra", "skin": "tecido", "color": "#7A5A3A", "claw_color": "#3A2A1C", "height_m": 2.0, "head_size": 1.1}),
    "observador": ("olho flutuante com tentáculos", {"body": "esfera", "head": NONE, "arms": NONE, "legs": NONE, "color": "#7A4A8A", "second_color": "#7A2430", "height_m": 2.0, "eyes": "redondo", "eye_color": "#3FBF6A"}),
    "aberracao": ("mistura grotesca", {"body": "gordo", "head": "verme", "arms": "tentaculo", "arm_pairs": 2, "legs": "pata", "back": "cristais", "skin": "podre", "color": "#8A7A7E", "second_color": "#7A2430", "height_m": 2.6, "head_size": 0.9}),
    "livre": ("escolha cada peça", {}),
}
KEYS = {"kind", *BASE}
SKINS = ("pele_monstro", "escama", "pelo", "osso", "podre", "rocha", "gosma", "lava", "folha", "casca", "metal", "metal_escuro", "cromado", "tecido", "couro", "vidro", "neve", "plastico", "lataria", "ferrugem", "marmore")


def check(args):
    kind = args.get("kind", "livre")
    if kind not in KINDS:
        raise modules._error(f"kind não tem {kind!r}.", f"Monstros: {', '.join(KINDS)}. Outro qualquer: livre, escolhendo as peças.")
    base = {**BASE, **KINDS[kind][1]}
    out = {"kind": kind}
    for key, table in (("body", STYLES("corpo")), ("head", (*STYLES("cabeca"), NONE)), ("neck", (*STYLES("pescoco"), NONE)), ("eyes", (*STYLES("olho"), NONE)), ("horns", (*STYLES("chifre"), NONE)), ("ears", (*STYLES("orelha"), NONE)), ("arms", (*STYLES("braco"), NONE)), ("legs", (*STYLES("perna"), NONE)), ("wings", (*STYLES("asa"), NONE)), ("tail", (*STYLES("cauda"), NONE)), ("back", (*STYLES("dorso"), NONE)), ("shell", (*STYLES("casco"), NONE)), ("skin", SKINS)):
        out[key] = assembly.choice(args, key, table, base[key])
    for key in ("eye_color", "horn_color", "color", "second_color", "claw_color", "back_color"):
        out[key] = assembly.color(args, key, base[key])
    if "skin" in args and "color" not in args and args["skin"] != base["skin"]:
        out["color"] = surfaces.SURFACES[out["skin"]][2]
    for key, low, high in (("heads", 0, 9), ("arm_pairs", 0, 3), ("leg_pairs", 0, 5), ("tentacles", 0, 12)):
        out[key] = tools._int(args.get(key, base[key]), key, low, high)
    for key, low, high in (("height_m", 0.05, 200.0), ("head_size", 0.3, 4.0), ("arm_size", 0.2, 3.0), ("leg_size", 0.3, 2.5), ("wing_size", 0.3, 4.0), ("mouth_open_deg", 0.0, 45.0)):
        out[key] = assembly.number(args, key, low, high, base[key])
    out["low_poly"] = bool(args.get("low_poly", base["low_poly"]))
    if out["legs"] != NONE and not BODY[out["body"]]["legs"]:
        if args.get("legs") not in (None, NONE):
            raise modules._error(f"O corpo {out['body']} não tem quadril para pernas.", "Use body bipede, gordo, magro, quadrupede, raptor ou aracnideo.")
        out["legs"] = NONE
    if out["legs"] == "inseto" and "leg_pairs" not in args and out["body"] not in ("aracnideo", "crustaceo"):
        out["leg_pairs"] = min(3, len(BODY[out["body"]]["legs"]))
    return out


FOOT = {"inseto": 0.25}


def _measure(s):
    """(altura das pernas acima do quadril, altura total) no tamanho do desenho."""
    body = BODY[s["body"]]
    lift = 0.0
    if s["legs"] != NONE and s["leg_pairs"]:
        lift = FOOT.get(s["legs"], 0.85) * s["leg_size"] - body["legs"][0][2]
    elif s["tentacles"] and s["body"] != "caule":
        lift = 0.12
    if s["body"] == "esfera" and s["legs"] == NONE:
        lift = 0.55
    if s["body"] == "caule":
        lift = 0.1
    if s["body"] == "fantasma":
        lift = 0.12
    top = lift + SIZES("monstro_corpo", s["body"])[2] * 0.97
    if s["head"] != NONE and s["heads"]:
        neck = M.NECK_END[s["neck"]][2] if s["neck"] != NONE else 0.0
        top = max(top, lift + body["neck"][2] + neck + HEAD[s["head"]]["top"] * s["head_size"])
    return lift, top


def lift(s):
    low, top = _measure(s)
    return round(low * s["height_m"] / top, 5)


def plan(s):
    S = s["height_m"] / _measure(s)[1]
    body, low = BODY[s["body"]], s["low_poly"] or None
    skin, nails = {"material": s["skin"], "color": s["color"]}, {"detail_material": "osso", "detail_color": s["claw_color"]}
    out = []

    def put(name, part, style, at, turn=(0, 0, 0), k=1.0, mother="", look=None, mirror=False, **extra):
        kind = "monstro_" + part
        size = SIZES(kind, style)
        spec = {"kind": kind, "style": style, "height_m": round(size[2] * S * k, 5), "low_poly": low, **(skin if look is None else look), **extra}
        at = tuple(round(v * S, 5) for v in at)
        out.append(Piece(name, spec, (-at[0], at[1], at[2]) if mirror else at, (turn[0], -turn[1], -turn[2]) if mirror else turn, mother, (-1, 1, 1) if mirror else (1, 1, 1)))

    def pair(name, part, style, at, turn=(0, 0, 0), k=1.0, mother="", look=None, **extra):
        if abs(at[0]) < 1e-6:
            put(name, part, style, at, turn, k, mother, look, **extra)
            return
        for side, mirror in (("E", False), ("D", True)):
            put(name + side, part, style, at, turn, k, mother, look, mirror, **extra)

    second = {"second_material": s["skin"] if s["skin"] in ("escama", "pelo", "pele_monstro", "podre") else None, "second_color": s["second_color"]} if s["second_color"] else {}
    mouth = {"second_material": "pele_monstro", "second_color": "#7A2430"}
    horn = {"material": "luz_azul" if s["horns"] == "cristal" else "osso", "color": None if s["horns"] == "cristal" else s["horn_color"]}
    glow = {"material": "olho", "color": None}
    iris = {"detail_material": "luz" if s["eyes"] == "brilhante" and s["eye_color"] not in ("#0B0C0E", "#1A1A1A", "#17181A") else "preto_brilhante" if s["eyes"] == "brilhante" else "plastico", "detail_color": s["eye_color"]}
    if s["eyes"] == "composto":
        glow = {"material": "preto_brilhante", "color": s["eye_color"]}
    put("", "corpo", s["body"], (0, 0, 0), **(second if s["body"] not in ("esfera", "pedra") else {"second_color": s["second_color"], "second_material": "pele_monstro"} if s["body"] == "esfera" else {}), **nails)

    def eyes(spots, mother, k, prefix=""):
        if s["eyes"] == NONE:
            return
        for i, (x, y, z, r) in enumerate(spots):
            size = r / 0.05
            stalk = s["eyes"] == "pedunculo"
            lean = (0, 0, math.degrees(math.atan2(x, -y)) * 0.55) if not stalk else (0, 12, 0)
            pair(f"{prefix}Olho{i + 1 if len(spots) > 1 else ''}", "olho", s["eyes"], (x * k, y * k, z * k), lean, size * k, mother, glow, **iris, **({"second_material": s["skin"], "second_color": s["color"]} if stalk else {}))

    if s["head"] != NONE and s["heads"]:
        info, k, n = HEAD[s["head"]], s["head_size"], s["heads"]
        for i in range(n):
            tag = str(i + 1) if n > 1 else ""
            u = 0.0 if n == 1 else -1 + 2 * i / (n - 1)
            nx, ny, nz = body["neck"]
            spin = (0, u * (46 if n > 3 else 26), u * (30 if s["neck"] == "longo" else 34))
            if s["neck"] != NONE:
                sway = 1.0 - 0.12 * (i % 2)
                put(f"Pescoco{tag}", "pescoco", s["neck"], (nx + u * 0.1, ny + 0.08, nz - 0.02), spin, sway, "", **second)
                end = M.NECK_END[s["neck"]]
                put(f"Cabeca{tag}", "cabeca", s["head"], tuple(v * sway for v in end), (8, -spin[1] * 0.8, -spin[2] * 0.4), k, f"Pescoco{tag}", **({} if s["head"] == "planta" else second), **nails)
            else:
                look = {"material": "plastico", "color": "#DE7A1C"} if s["head"] == "abobora" else None
                put(f"Cabeca{tag}", "cabeca", s["head"], (nx + u * 0.16 * k, ny, nz), (0, u * 14, u * 32), k, "", look, **(second if s["head"] not in ("abobora",) else {}), **nails)
            head = f"Cabeca{tag}"
            eyes(info["eyes"], head, k, tag)
            if info["jaw"]:
                style, at, size = info["jaw"]
                put(f"Mandibula{tag}", "mandibula", style, tuple(v * k for v in at), (s["mouth_open_deg"], 0, 0), size * k, head, **mouth, **({"detail_material": "plastico", "detail_color": "#D89A2B"} if style == "ave" else nails))
            if s["horns"] != NONE:
                pair(f"{tag}Chifre", "chifre", s["horns"], tuple(v * k for v in info["horn"]), (0, 0, 0), k, head, horn)
            if s["ears"] != NONE:
                pair(f"{tag}Orelha", "orelha", s["ears"], tuple(v * k for v in info["ear"]), (0, 0, 0), k, head, **mouth, **nails)
    if s["head"] == NONE or body.get("eyes") and s["body"] in ("crustaceo", "gosma", "fantasma", "esfera", "polvo"):
        if body.get("eyes") and (s["head"] == NONE or not s["heads"]):
            eyes(body["eyes"], "", 1.0)
        if s["body"] == "esfera" and s["head"] == NONE:
            for i in range(7):
                g = math.radians(-78 + 26 * i)
                put(f"Haste{i + 1}", "olho", "pedunculo", (0.34 * math.sin(g), 0.05, 0.46 + 0.36 * math.cos(g)), (0, math.degrees(g), 0), 1.05, "", glow, detail_color=s["eye_color"], second_material=s["skin"], second_color=s["color"])
    if s["arms"] != NONE:
        for i, (x, y, z, spin) in enumerate(body["arms"][: s["arm_pairs"]]):
            turn = {"pinca": (0, 0, spin), "lamina": (0, 0, 0), "tentaculo": (0, -12, 10)}.get(s["arms"], (6 - 10 * i, -10, 0))
            extra = {"second_color": s["second_color"], "second_material": "pele_monstro"} if s["arms"] == "tentaculo" and s["second_color"] else {}
            pair(f"Braco{i + 1 if s['arm_pairs'] > 1 else ''}", "braco", s["arms"], (x, y, z), turn, s["arm_size"], "", **nails, **extra)
    if s["legs"] != NONE:
        many = min(s["leg_pairs"], len(body["legs"]))
        for i, (x, y, z, spin) in enumerate(body["legs"][:many]):
            size = s["leg_size"]
            if s["legs"] != "inseto":  # o pé de trás também chega ao chão
                size *= (0.85 * s["leg_size"] + z - body["legs"][0][2]) / (0.85 * s["leg_size"])
            else:
                size *= 1.0 + 0.1 * (i in (0, many - 1))
            pair(f"Perna{i + 1 if many > 1 else ''}", "perna", s["legs"], (x, y, z), (0, 0, spin), size, "", **nails)
    if s["wings"] != NONE:
        wing = {"material": "plastico", "color": s["second_color"] or "#EDE8DC"} if s["wings"] == "penas" else None
        extra = {"second_material": s["skin"] if s["skin"] in ("escama", "pele_monstro", "rocha", "podre") else "pele_monstro", "second_color": s["second_color"] or s["color"]} if s["wings"] in ("morcego", "rasgada") else {}
        pair("Asa", "asa", s["wings"], body["wing"], (0, -4, 18), s["wing_size"], "", wing, **nails, **extra)
    if s["tail"] != NONE:
        put("Cauda", "cauda", s["tail"], body["tail"], (0, 0, 0), {"quadrupede": 1.1, "raptor": 1.15}.get(s["body"], 0.8 if s["tail"] != "escorpiao" else 1.0), "", **nails)
    if s["shell"] != NONE:
        at, k = body.get("shell", ((0, 0.12, 0.4), 0.8))
        turn = (0, 0, 0) if "shell" in body else (-90, 0, 0)
        put("Casco", "casco", s["shell"], at, turn, k, "", {"material": "escama", "color": "#5E5A36"}, **nails, second_color="#8A7A4A", second_material="osso")
    if s["back"] != NONE:
        at, length, lean = body["back"]
        k = length / 1.0
        if s["shell"] == NONE:
            look = {"material": {"juba": "pelo", "cristais": "luz_azul", "barbatana": s["skin"], "placas": "escama"}.get(s["back"], "osso"), "color": s["back_color"] or ({"cristais": None, "barbatana": s["second_color"] or s["color"], "juba": "#2E2620", "placas": "#B5743A"}.get(s["back"], s["horn_color"]))}
            put("Dorso", "dorso", s["back"], at, (lean, 0, 0), k, "", look, detail_material="osso", detail_color=s["claw_color"])
    for i in range(s["tentacles"]):
        g = 360 * (i + 0.5) / s["tentacles"]
        r = 0.17 if s["body"] != "caule" else 0.05
        up = i % 3 == 1 and s["body"] == "polvo"
        z = 0.1 if s["body"] == "polvo" else 0.08 if s["body"] != "caule" else 0.3
        style = "erguido" if up else "chao"
        put(f"Tentaculo{i + 1}", "tentaculo", style, (r * math.cos(math.radians(g)), r * math.sin(math.radians(g)), z), (0, 24 if up else 0, g), (1.0 + 0.15 * (i % 2)) if s["body"] == "polvo" else 0.55, "", second_material="pele_monstro", second_color=s["second_color"])
    return out


def summary(root, s, names):
    text = f"{root.name}: {KINDS[s['kind']][0] if s['kind'] != 'livre' else 'monstro montado'}, {s['height_m']:g} m de altura, frente para -Y local. Anime com animate_monster (parado, andar, voar, atacar, rugir)."
    return text, {"kind": s["kind"]}


def fields(s, field):
    pick = lambda key, label, part: field(key, label, "enum", s[key], options=[*STYLES(part), NONE])
    num = lambda key, label, low, high, step=0.05, unit="×": field(key, label, "number", s[key], min=low, max=high, step=step, unit=unit)
    return [
        field("kind", "Monstro", "enum", s["kind"], options=list(KINDS)), num("height_m", "Altura", 0.1, 30, 0.1, "m"),
        field("skin", "Pele", "enum", s["skin"], options=list(SKINS)), field("color", "Cor", "color", s["color"]), field("second_color", "Barriga", "color", s["second_color"] or s["color"]),
        field("body", "Corpo", "enum", s["body"], options=list(STYLES("corpo"))), pick("head", "Cabeça", "cabeca"), field("heads", "Cabeças", "integer", s["heads"], min=0, max=9, step=1), num("head_size", "Tamanho da cabeça", 0.3, 3), pick("neck", "Pescoço", "pescoco"),
        num("mouth_open_deg", "Boca aberta", 0, 45, 1, "°"), pick("eyes", "Olhos", "olho"), field("eye_color", "Cor dos olhos", "color", s["eye_color"]), pick("horns", "Chifres", "chifre"), field("horn_color", "Cor dos chifres", "color", s["horn_color"]), pick("ears", "Orelhas", "orelha"),
        pick("arms", "Braços", "braco"), field("arm_pairs", "Pares de braços", "integer", s["arm_pairs"], min=0, max=3, step=1), num("arm_size", "Tamanho dos braços", 0.2, 2.5), pick("legs", "Pernas", "perna"), field("leg_pairs", "Pares de pernas", "integer", s["leg_pairs"], min=0, max=5, step=1), num("leg_size", "Tamanho das pernas", 0.3, 2),
        pick("wings", "Asas", "asa"), num("wing_size", "Tamanho das asas", 0.3, 3), pick("tail", "Cauda", "cauda"), pick("back", "Costas", "dorso"), pick("shell", "Casco", "casco"), field("tentacles", "Tentáculos", "integer", s["tentacles"], min=0, max=12, step=1),
        field("claw_color", "Garras e dentes", "color", s["claw_color"]), field("low_poly", "Low poly", "bool", s["low_poly"]),
    ]


# Perna que combina quando só o corpo é trocado.
LEGS_OF = {"quadrupede": ("digitigrada", 2), "raptor": ("digitigrada", 1), "aracnideo": ("inseto", 4), "crustaceo": ("inseto", 4), "esfera": (NONE, 1), "pedra": ("pedra", 1), "esqueleto": ("osso", 1)}


def tool_edit_monster(args):
    root = assembly.root_of(tools._lookup(args.get("object")))
    body = args.get("body")
    if root is not None and assembly.read(root)[0] is FAMILY and body in BODY and args.get("legs") is None and body != assembly.read(root)[1]["body"]:
        legs, pairs = LEGS_OF.get(body, ("bipede", 1)) if BODY[body]["legs"] else (NONE, 1)
        args = {**args, "legs": legs, "leg_pairs": args.get("leg_pairs", pairs)}
    return assembly.edit(FAMILY, args)


FAMILY = assembly.Family("monstro", "edit_monster", KEYS, check, plan, fields, summary, lift)
ACTIONS = ("parado", "andar", "voar", "atacar", "rugir")


def tool_animate_monster(args):
    """Quadros-chave nas juntas; cada peça volta ao repouso no fim do ciclo, então repete sem salto."""
    args = {k: v for k, v in args.items() if v is not None}
    tools._reject_unknown(args, {"object", "action", "frame_start", "frame_end", "cycle_frames", "distance_m", "strength"}, 'Ex.: {"object":"SN_Dragao","action":"voar"}.')
    root = assembly.root_of(tools._lookup(args.get("object")))
    if root is None or assembly.read(root)[0] is not FAMILY:
        raise modules._error("Isso não é um monstro do add_monster.", "Pessoa: animate_human. Animal: animate_animal. Outro objeto: keyframe_object.")
    action = assembly.choice(args, "action", ACTIONS, "parado")
    spec = assembly.read(root)[1]
    sc = bpy.context.scene
    fps = sc.render.fps / sc.render.fps_base
    pace = {"parado": 2.6, "andar": 1.15, "voar": 1.0, "atacar": 1.3, "rugir": 2.6}[action] * max(0.7, min(2.2, (spec["height_m"] / 2.0) ** 0.4))
    cycle = tools._int(args.get("cycle_frames", round(fps * pace)), "cycle_frames", 6, 600)
    start = tools._int(args.get("frame_start", 1), "frame_start", 0, 100000)
    end = tools._int(args.get("frame_end", start + cycle * (4 if action in ("andar", "voar") else 2)), "frame_end", start + 6, 100000)
    force = assembly.number(args, "strength", 0.1, 2.0, 1.0)
    before = scene.snapshot_state()
    size = spec["height_m"]
    pieces = {o.name[len(root.name) + 1 :]: o for o in root.children_recursive if o.get("meshloom_part_of") == root.name}
    legs = max(1, len([n for n in pieces if n.startswith("Perna")]) // 2)
    sin = lambda t, phase=0.0: math.sin(2 * math.pi * (t + phase))

    def pose(name, t):
        """Graus somados ao repouso em X, Y e Z."""
        side = 1 if name.endswith("E") else -1
        if name.startswith("Perna"):
            i = int(name[5]) - 1 if name[5].isdigit() else 0
            phase = (0.0 if side > 0 else 0.5) + (0.5 if legs == 2 and i else 0.25 * i if legs > 2 else 0.0)
            if action == "andar":
                return (0, -14 * max(0.0, sin(t, phase + 0.25)), 16 * sin(t, phase)) if spec["legs"] == "inseto" else (26 * sin(t, phase), 0, 0)
            return (22 + 4 * sin(t), 0, 0) if action == "voar" and spec["legs"] != "inseto" else (0, 0, 0)
        if name.startswith("Braco"):
            if action == "andar":
                return (-20 * sin(t, 0.0 if side > 0 else 0.5), 0, 0)
            if action == "atacar":
                blow = math.sin(math.pi * min(1.0, max(0.0, (t - (0.0 if side > 0 else 0.4)) / 0.6))) ** 1.5
                return (-95 * blow, 0, side * -14 * blow)
            if action == "rugir":
                return (-18 * math.sin(math.pi * t), -26 * side * math.sin(math.pi * t), 0)
            return (3 * sin(t), -2 * side * sin(t, 0.1), 0)
        if name.startswith("Asa"):
            flap = 34 if action == "voar" else 5 if action in ("parado", "andar") else 16
            return (4 * sin(t, 0.25), side * -flap * sin(t), 0)
        if "Mandibula" in name:
            if action == "rugir":
                return (22 * math.sin(math.pi * t) ** 0.6 + 2 * sin(t * 6) * math.sin(math.pi * t), 0, 0)
            if action == "atacar":
                return (18 * math.sin(math.pi * t) ** 2, 0, 0)
            return (2.5 * sin(t), 0, 0)
        if name.startswith(("Cabeca", "Pescoco")):
            i = int(name[-1]) if name[-1].isdigit() else 0
            if action == "rugir":
                return (-16 * math.sin(math.pi * t), 0, 5 * sin(t * 3) * math.sin(math.pi * t))
            if action == "atacar":
                return (14 * math.sin(math.pi * t) ** 2, 0, 0)
            return (3.5 * sin(t, 0.13 * i), 0, 5 * sin(t, 0.25 + 0.17 * i))
        if name == "Cauda":
            return (3 * sin(t, 0.2), 0, (16 if action != "parado" else 9) * sin(t, 0.4))
        if name.startswith("Tentaculo") or name.startswith("Haste"):
            i = int(name[-1])
            return (7 * sin(t, 0.13 * i), 6 * sin(t, 0.21 * i), 9 * sin(t, 0.3 * i))
        return None

    for obj in (root, *pieces.values()):
        tools_clear(obj)
    step = max(1, cycle // 12)
    ticks = list(range(start, end + 1, step))
    if ticks[-1] != end:
        ticks.append(end)
    moved = []
    for name, obj in pieces.items():
        rest = obj.rotation_euler.copy()
        if pose(name, 0.0) is None:
            continue
        for f in ticks:
            t = ((f - start) / cycle) % 1.0
            turn = pose(name, t)
            obj.rotation_euler = [rest[i] + math.radians(turn[i]) * force for i in range(3)]
            obj.keyframe_insert("rotation_euler", frame=f)
        obj.rotation_euler = rest
        obj["meshloom_rest"] = assembly._rest(obj)
        moved.append(name)
    place = root.location.copy()
    walk = assembly.number(args, "distance_m", -500.0, 500.0, 0.0)
    if action == "andar" and "distance_m" not in args:
        walk = size * 0.55 * (end - start) / cycle
    forward = root.rotation_euler.to_matrix() @ tools.Vector((0, -1, 0))
    squash = spec["body"] in ("gosma",)
    for f in ticks:
        t, u = (f - start) / cycle, (f - start) / max(1, end - start)
        bob = {"parado": 0.004, "andar": 0.012, "voar": 0.05, "atacar": 0.008, "rugir": 0.006}[action] * size * force
        if spec["body"] in ("fantasma", "esfera"):
            bob = max(bob, 0.04 * size)
        root.location = place + forward * walk * u + tools.Vector((0, 0, bob * sin(t * (2 if action == "andar" else 1)) + (bob if not squash else 0)))
        root.keyframe_insert("location", frame=f)
        if squash:
            k = 0.09 * sin(t) * force
            root.scale = (1 - k * 0.6, 1 - k * 0.6, 1 + k)
            root.keyframe_insert("scale", frame=f)
    root.location = place
    if squash:
        root.scale = (1, 1, 1)
    sc.frame_start = min(sc.frame_start, start)
    sc.frame_end = end if sc.frame_end in (250, 96) or end > sc.frame_end else sc.frame_end
    sc.frame_set(start)
    text = f"{root.name}: {action}, quadros {start} a {end}, ciclo de {cycle}" + (f", anda {walk:g} m para a frente" if walk else "") + f". Peças animadas: {', '.join(moved[:12])}. Som: find_sound (rugido, passos, asas) e add_sound."
    result = modules._finish(before, [root], text, {"name": root.name, "action": action, "frame_start": start, "frame_end": end, "cycle_frames": cycle})
    result["data"]["bbox_world"] = assembly.bounds(root)
    return result


def tools_clear(obj):
    """Animação nova troca a antiga, sem deixar a ação velha no arquivo."""
    if obj.animation_data and obj.animation_data.action:
        act = obj.animation_data.action
        bpy.context.scene.frame_set(bpy.context.scene.frame_start)
        obj.animation_data_clear()
        if "meshloom_rest" in obj:
            rest = obj["meshloom_rest"]
            obj.location, obj.rotation_euler, obj.scale = rest[:3], rest[3:6], rest[6:]
        if act.users == 0:
            bpy.data.actions.remove(act)


HANDLERS = {"add_monster": lambda args: assembly.add(FAMILY, args), "edit_monster": tool_edit_monster, "animate_monster": tool_animate_monster}
MUTATING = set(HANDLERS)
SCHEMAS = []
