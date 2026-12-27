"""Carros, utilitários, ônibus e caminhão: tabela de modelos e as peças que cada um recebe.

Cada peça sai num Build próprio, com o eixo no lugar em que ela gira (dobradiça, cubo da roda).
Aqui dentro a frente aponta para +X; vehicles.py vira tudo para -Y.
"""

import math

import numpy as np
from mathutils import Matrix, Vector

from .bodywork import BELT, D, RAIL, SIDE, UF, UR, Y, Z, Shell, inside, poly
from .buildkit import LOW, Build, shift, turn

BLACK, GLOSS, CHROME = ("plastico_preto", None), ("preto_brilhante", None), ("cromado", None)
RUBBER, STEEL, DARK = ("borracha", None), ("metal", None), ("metal_escuro", None)
GLASS, LENS, LAMP = ("vidro_escuro", None), ("vidro", "#E9F1F5"), ("farol", None)
TAIL, AMBER = ("lanterna", "#7A060B"), ("lanterna", "#D9730D")
PLATE = ("plastico", "#EDEDEA")


def _car(**k):
    base = {
        "roof": 0.66, "peak": 2.6, "doors": 4, "seats": 2, "light": "led", "grille": "colmeia", "wheel": "esportiva", "tire": 0.225,
        "trim": GLOSS, "cladding": False, "glass_back": "",  "color": "#B3121D", "front_light_z": 0.0,
    }
    base.update(k)
    return base


# d é medido do para-choque dianteiro para trás. top: linha do meio; belt: base dos vidros.
MODELS = {
    "sedan": _car(
        L=4.68, W=1.83, H=1.44, axles=(0.90, 3.62), R=0.335,
        top=[(0, 0.69), (0.3, 0.775), (0.6, 0.85), (1.0, 0.925), (1.38, 0.985), (1.8, 1.22), (2.2, 1.385), (2.6, 1.44), (3.0, 1.43), (3.4, 1.345), (3.8, 1.18), (4.12, 1.075), (4.45, 1.06), (4.68, 1.02)],
        belt=[(0, 0.66), (0.3, 0.74), (0.6, 0.80), (1.0, 0.865), (1.4, 0.905), (2.4, 0.935), (3.5, 0.985), (4.1, 1.005), (4.68, 0.95)],
        low=[(0, 0.21), (0.6, 0.19), (4.0, 0.20), (4.68, 0.27)],
        wide=[(0, 0.90), (0.35, 0.965), (0.9, 1), (3.7, 1), (4.3, 0.965), (4.68, 0.91)],
        cowl=1.38, roof_front=2.26, roof_rear=3.06, deck=4.06, front_door=1.62, pillar_b=2.62, rear_door=3.55, trunk=4.02,
        front={"edge": 0.30, "profile": [(0.18, 0.18), (0.32, 0.27), (0.48, 0.29), (0.62, 0.25), (0.74, 0.16), (0.9, 0.10)]},
        rear={"edge": 0.22, "profile": [(0.2, 0.10), (0.36, 0.19), (0.55, 0.20), (0.75, 0.16), (0.95, 0.17), (1.05, 0.14)]},
    ),
    "hatch": _car(
        L=4.05, W=1.77, H=1.48, axles=(0.80, 3.37), R=0.32, color="#1F5FA8",
        top=[(0, 0.735), (0.27, 0.82), (0.5, 0.885), (0.9, 0.97), (1.14, 1.02), (1.55, 1.26), (1.95, 1.43), (2.4, 1.48), (2.9, 1.465), (3.4, 1.40), (3.68, 1.31), (3.88, 1.12), (4.05, 0.98)],
        belt=[(0, 0.70), (0.27, 0.785), (0.5, 0.835), (1.0, 0.90), (1.3, 0.93), (2.4, 0.965), (3.3, 1.02), (3.85, 1.04), (4.05, 0.96)],
        low=[(0, 0.21), (0.5, 0.19), (3.5, 0.20), (4.05, 0.27)],
        wide=[(0, 0.90), (0.35, 0.965), (0.85, 1), (3.3, 1), (3.8, 0.96), (4.05, 0.91)],
        cowl=1.14, roof_front=1.98, roof_rear=3.42, deck=3.90, front_door=1.36, pillar_b=2.34, rear_door=3.12, trunk=3.42,
        front={"edge": 0.27, "profile": [(0.18, 0.16), (0.32, 0.24), (0.5, 0.26), (0.66, 0.22), (0.78, 0.13), (0.95, 0.09)]},
        rear={"edge": 0.17, "profile": [(0.2, 0.09), (0.36, 0.16), (0.6, 0.165), (0.8, 0.14), (1.0, 0.10), (1.4, 0.06)]},
    ),
    "suv": _car(
        L=4.62, W=1.92, H=1.75, axles=(0.90, 3.62), R=0.385, tire=0.25, cladding=True, color="#E6E7E8", extras=["rack"],
        top=[(0, 0.98), (0.27, 1.07), (0.6, 1.14), (1.0, 1.185), (1.36, 1.22), (1.75, 1.47), (2.1, 1.66), (2.6, 1.75), (3.3, 1.75), (4.0, 1.71), (4.30, 1.60), (4.46, 1.40), (4.62, 1.18)],
        belt=[(0, 0.93), (0.27, 1.02), (0.6, 1.07), (1.0, 1.11), (1.4, 1.13), (2.5, 1.15), (3.6, 1.19), (4.35, 1.23), (4.62, 1.13)],
        low=[(0, 0.28), (0.5, 0.25), (4.0, 0.26), (4.62, 0.34)],
        wide=[(0, 0.93), (0.35, 0.98), (0.9, 1), (3.7, 1), (4.3, 0.98), (4.62, 0.94)], roof=0.71,
        cowl=1.36, roof_front=2.14, roof_rear=4.06, deck=4.48, front_door=1.60, pillar_b=2.60, rear_door=3.50, trunk=4.06,
        front={"edge": 0.24, "round": 3.4, "profile": [(0.24, 0.14), (0.4, 0.20), (0.6, 0.23), (0.85, 0.21), (1.0, 0.13), (1.15, 0.08)]},
        rear={"edge": 0.16, "round": 3.4, "profile": [(0.26, 0.09), (0.42, 0.15), (0.7, 0.15), (0.95, 0.135), (1.15, 0.11), (1.65, 0.06)]},
    ),
    "esportivo": _car(
        L=4.48, W=1.94, H=1.24, axles=(0.94, 3.46), R=0.335, tire=0.265, doors=2, seats=1, roof=0.60, peak=2.2, light="fino", color="#D31B1B",
        top=[(0, 0.56), (0.4, 0.69), (0.94, 0.805), (1.42, 0.85), (1.85, 1.03), (2.25, 1.185), (2.6, 1.24), (2.95, 1.225), (3.4, 1.12), (3.8, 0.99), (4.15, 0.93), (4.48, 0.90)],
        belt=[(0, 0.53), (0.4, 0.68), (0.94, 0.80), (1.5, 0.775), (2.3, 0.79), (3.0, 0.875), (3.5, 0.905), (4.1, 0.885), (4.48, 0.84)],
        low=[(0, 0.13), (0.6, 0.12), (3.9, 0.13), (4.48, 0.24)],
        wide=[(0, 0.88), (0.35, 0.955), (0.9, 0.985), (2.1, 0.95), (3.4, 1), (4.1, 0.985), (4.48, 0.93)],
        side=[(0, 0.88), (0.03, 0.915), (0.12, 0.935), (0.3, 0.945), (0.55, 0.98), (0.74, 1.0), (0.84, 0.985), (0.92, 0.95), (0.97, 0.91), (1, 0.87)],
        cowl=1.42, roof_front=2.30, roof_rear=2.78, deck=3.86, front_door=1.66, pillar_b=2.92, rear_door=None, trunk=3.88,
        front={"edge": 0.36, "profile": [(0.1, 0.26), (0.22, 0.35), (0.38, 0.35), (0.5, 0.28), (0.62, 0.17), (0.8, 0.10)]},
        rear={"edge": 0.20, "profile": [(0.12, 0.06), (0.3, 0.15), (0.55, 0.18), (0.75, 0.17), (0.86, 0.19), (0.95, 0.15)]},
        extras=["escapamento_duplo"],
    ),
    "picape": _car(
        L=5.30, W=1.92, H=1.82, axles=(1.00, 4.12), R=0.39, tire=0.255, cladding=True, roof=0.70, peak=3.0, light="quadrado", grille="barras", wheel="offroad", color="#5E6469",
        top=[(0, 1.05), (0.5, 1.13), (1.0, 1.18), (1.42, 1.215), (1.8, 1.50), (2.14, 1.73), (2.6, 1.82), (3.2, 1.81), (3.42, 1.76), (3.52, 1.62), (3.60, 1.28), (3.66, 1.205), (5.0, 1.205), (5.30, 1.18)],
        belt=[(0, 0.95), (0.5, 1.05), (1.0, 1.10), (1.5, 1.135), (3.5, 1.17), (3.66, 1.18), (5.30, 1.165)],
        low=[(0, 0.33), (0.6, 0.31), (4.6, 0.33), (5.30, 0.45)],
        wide=[(0, 0.92), (0.35, 0.975), (1.0, 1), (4.6, 1), (5.30, 0.97)],
        marks=[3.42, 3.52, 3.60, 3.66],
        cowl=1.42, roof_front=2.18, roof_rear=3.40, deck=3.58, front_door=1.62, pillar_b=2.58, rear_door=3.46, trunk=None, bed=(3.74, 5.16),
        front={"edge": 0.22, "round": 3.6, "profile": [(0.3, 0.11), (0.45, 0.19), (0.65, 0.21), (0.9, 0.19), (1.05, 0.13), (1.2, 0.08)]},
        rear={"edge": 0.10, "round": 5.0, "profile": [(0.4, 0.08), (0.6, 0.095), (0.9, 0.07), (1.2, 0.06)]},
    ),
    "jipe": _car(
        L=4.10, W=1.84, H=1.84, axles=(0.72, 3.22), R=0.41, tire=0.27, cladding=True, roof=0.80, peak=6.0, light="redondo", grille="vertical", wheel="offroad", color="#5B6B3A", crown=0.03,
        extras=["estepe", "estribo"],
        top=[(0, 1.12), (0.5, 1.17), (1.1, 1.20), (1.22, 1.22), (1.42, 1.62), (1.56, 1.80), (1.9, 1.84), (3.6, 1.83), (3.9, 1.80), (4.10, 1.76)],
        belt=[(0, 1.03), (0.5, 1.10), (1.2, 1.15), (4.10, 1.17)],
        low=[(0, 0.46), (0.5, 0.40), (3.6, 0.42), (4.10, 0.48)],
        wide=[(0, 0.93), (0.35, 0.97), (0.8, 1), (3.6, 1), (4.10, 0.985)],
        side=[(0, 0.93), (0.05, 0.96), (0.2, 0.975), (0.5, 0.99), (0.8, 1.0), (0.93, 0.99), (0.98, 0.97), (1, 0.955)],
        marks=[1.22, 1.42, 1.56],
        cowl=1.22, roof_front=1.56, roof_rear=3.86, deck=4.10, front_door=1.32, pillar_b=2.22, rear_door=2.98, trunk=3.98, glass_back="face",
        front={"edge": 0.12, "round": 5.0, "profile": [(0.45, 0.10), (0.6, 0.115), (0.9, 0.08), (1.05, 0.06), (1.2, 0.05)]},
        rear={"edge": 0.09, "round": 6.0, "profile": [(0.45, 0.07), (0.65, 0.085), (1.0, 0.07), (1.8, 0.05)]},
    ),
    "classico": _car(
        L=4.55, W=1.80, H=1.38, axles=(0.88, 3.55), R=0.335, tire=0.205, doors=2, light="redondo", grille="barras", wheel="classica", trim=CHROME, color="#2A8C8C", roof=0.68, peak=3.0,
        top=[(0, 0.88), (0.5, 0.92), (1.2, 0.95), (1.50, 0.97), (1.82, 1.20), (2.10, 1.345), (2.5, 1.38), (2.85, 1.36), (3.2, 1.24), (3.5, 1.03), (3.62, 0.985), (4.3, 0.95), (4.55, 0.91)],
        belt=[(0, 0.84), (0.5, 0.875), (1.4, 0.90), (2.6, 0.905), (3.0, 0.925), (3.5, 0.955), (4.1, 0.935), (4.55, 0.89)],
        low=[(0, 0.30), (0.5, 0.24), (4.0, 0.25), (4.55, 0.33)],
        wide=[(0, 0.94), (0.35, 0.975), (0.9, 1), (3.6, 1), (4.2, 0.98), (4.55, 0.94)],
        side=[(0, 0.86), (0.05, 0.90), (0.2, 0.94), (0.45, 0.975), (0.66, 0.985), (0.74, 1.0), (0.80, 0.985), (0.92, 0.965), (0.97, 0.945), (1, 0.92)],
        cowl=1.50, roof_front=2.12, roof_rear=2.86, deck=3.50, front_door=1.66, pillar_b=2.80, rear_door=None, trunk=3.60,
        front={"edge": 0.13, "round": 4.5, "profile": [(0.3, 0.08), (0.45, 0.10), (0.65, 0.085), (0.8, 0.10), (0.95, 0.09)]},
        rear={"edge": 0.13, "round": 4.5, "profile": [(0.3, 0.08), (0.5, 0.11), (0.7, 0.10), (0.9, 0.08)]},
        extras=["parachoque_cromado"],
    ),
    "van": _car(
        L=5.10, W=1.96, H=2.20, axles=(0.92, 4.02), R=0.34, tire=0.225, doors=2, seats=1, roof=0.80, peak=5.0, light="quadrado", grille="barras", wheel="aco", color="#EDEEEE", trim=BLACK, crown=0.06,
        top=[(0, 1.02), (0.4, 1.16), (0.72, 1.27), (1.05, 1.60), (1.40, 1.98), (1.75, 2.15), (2.3, 2.20), (4.7, 2.19), (5.10, 2.13)],
        belt=[(0, 0.92), (0.4, 1.05), (0.8, 1.14), (1.4, 1.17), (5.10, 1.20)],
        low=[(0, 0.25), (0.5, 0.23), (4.5, 0.26), (5.10, 0.36)],
        wide=[(0, 0.90), (0.35, 0.96), (0.9, 1), (4.7, 1), (5.10, 0.98)],
        side=[(0, 0.92), (0.04, 0.95), (0.15, 0.97), (0.5, 0.995), (0.8, 1.0), (0.93, 0.995), (1, 0.985)],
        cowl=0.72, roof_front=1.52, roof_rear=4.9, deck=5.10, front_door=1.10, pillar_b=2.06, rear_door=None, trunk=4.98, glass_back="face", panel_sides=True,
        front={"edge": 0.24, "profile": [(0.25, 0.14), (0.4, 0.22), (0.6, 0.23), (0.85, 0.18), (1.0, 0.12), (1.2, 0.08)]},
        rear={"edge": 0.08, "round": 7.0, "profile": [(0.3, 0.06), (0.5, 0.075), (1.0, 0.06), (2.2, 0.04)]},
    ),
    "onibus": _car(
        L=11.5, W=2.55, H=3.15, axles=(2.65, 8.45), R=0.48, tire=0.29, doors=0, seats=9, roof=0.86, peak=6.0, light="led", grille="sem", wheel="aco", color="#E8B21E", trim=GLOSS, crown=0.10,
        step=0.09, top=[(0, 3.08), (0.5, 3.15), (11.0, 3.15), (11.5, 3.08)], belt=[(0, 1.28), (11.5, 1.28)], low=[(0, 0.34), (11.5, 0.36)], wide=[(0, 0.97), (0.6, 1), (11, 1), (11.5, 0.98)],
        side=[(0, 0.95), (0.03, 0.97), (0.1, 0.985), (0.5, 1.0), (1, 1.0)], glass_rows=22,
        cowl=None, roof_front=None, roof_rear=None, deck=None, front_door=None, pillar_b=None, rear_door=None, trunk=None, bus=True, glass_back="face",
        front={"edge": 0.22, "round": 4.5, "profile": [(0.3, 0.14), (0.6, 0.20), (1.2, 0.19), (2.2, 0.15), (3.0, 0.08)]},
        rear={"edge": 0.14, "round": 6.0, "profile": [(0.3, 0.10), (0.8, 0.13), (2.0, 0.11), (3.0, 0.06)]},
    ),
    "caminhao": _car(
        L=2.25, W=2.42, H=2.95, axles=(1.25, 5.35), R=0.49, tire=0.29, doors=2, seats=1, roof=0.84, peak=6.0, light="quadrado", grille="barras", wheel="aco", color="#C9302C", trim=BLACK, crown=0.10,
        step=0.045, top=[(0, 2.86), (0.4, 2.95), (1.9, 2.95), (2.25, 2.88)], belt=[(0, 1.72), (2.25, 1.72)], low=[(0, 0.42), (0.5, 0.45), (2.25, 0.80)], wide=[(0, 0.96), (0.4, 1), (2.25, 0.99)],
        side=[(0, 0.95), (0.03, 0.97), (0.1, 0.985), (0.5, 1.0), (1, 1.0)], glass_rows=22,
        cowl=None, roof_front=None, roof_rear=None, deck=None, front_door=0.55, pillar_b=1.60, rear_door=None, trunk=None, bus=True, glass_back="sem", cargo=(2.42, 7.6),
        front={"edge": 0.20, "round": 4.0, "profile": [(0.4, 0.15), (0.7, 0.19), (1.4, 0.18), (2.2, 0.13), (2.9, 0.07)]},
        rear={"edge": 0.08, "round": 7.0, "profile": [(0.4, 0.05), (1.0, 0.07), (2.9, 0.05)]},
    ),
}
# Letra da placa em 3 × 5 pontos.
GLYPHS = dict(zip("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ", (
    (7, 5, 5, 5, 7), (2, 6, 2, 2, 7), (7, 1, 7, 4, 7), (7, 1, 7, 1, 7), (5, 5, 7, 1, 1), (7, 4, 7, 1, 7), (7, 4, 7, 5, 7), (7, 1, 1, 2, 2), (7, 5, 7, 5, 7), (7, 5, 7, 1, 7),
    (7, 5, 7, 5, 5), (6, 5, 6, 5, 6), (7, 4, 4, 4, 7), (6, 5, 5, 5, 6), (7, 4, 6, 4, 7), (7, 4, 6, 4, 4), (7, 4, 5, 5, 7), (5, 5, 7, 5, 5), (7, 2, 2, 2, 7), (1, 1, 1, 5, 7),
    (5, 5, 6, 5, 5), (4, 4, 4, 4, 7), (5, 7, 7, 5, 5), (7, 5, 5, 5, 5), (7, 5, 5, 5, 7), (7, 5, 7, 4, 4), (7, 5, 5, 7, 1), (7, 5, 6, 5, 5), (7, 4, 7, 1, 7), (7, 2, 2, 2, 2),
    (5, 5, 5, 5, 7), (5, 5, 5, 5, 2), (5, 5, 7, 7, 5), (5, 5, 2, 5, 5), (5, 5, 2, 2, 2), (7, 1, 2, 4, 7),
)))
LIGHTS = ("led", "fino", "redondo", "quadrado")
GRILLES = ("colmeia", "barras", "vertical", "sem")
WHEELS = ("esportiva", "raiada", "classica", "aco", "offroad")
EXTRAS = {
    "rack": "bagageiro no teto", "aerofolio": "lábio na traseira", "asa": "asa de corrida", "estribo": "degrau lateral",
    "sirene": "barra de luz da polícia", "taxi": "luminoso de táxi", "farol_milha": "faróis de milha no teto", "santantonio": "arco da caçamba",
    "estepe": "estepe atrás", "quebra_mato": "protetor dianteiro", "escapamento_duplo": "duas ponteiras", "parachoque_cromado": "lâminas cromadas",
    "listras": "duas faixas no capô e no teto", "capota": "tampa da caçamba", "snorkel": "tomada de ar alta",
}


# ------------------------------------------------------------------ roda

def tire(b, r, w, offroad=False):
    """Pneu e nada mais; eixo em Z, face de fora para +Z."""
    rim = r * (0.60 if offroad else 0.685)
    if b.low:
        b.lathe([(rim, -w * 0.45), (r * 0.94, -w / 2), (r, -w * 0.36), (r, w * 0.36), (r * 0.94, w / 2), (rim, w * 0.45)], RUBBER, 12)
        return rim
    p = [(rim, -w * 0.40), (rim * 1.03, -w * 0.47), (r * 0.80 if not offroad else r * 0.74, -w * 0.52), (r * 0.90, -w * 0.505), (r * 0.965, -w * 0.45), (r * 0.99, -w * 0.38)]
    for k in range(-2, 3):  # sulcos de verdade na banda
        c = k * w * 0.145
        p += [(r, c - w * 0.055), (r, c + w * 0.055)]
        if k < 2:
            p += [(r * 0.975, c + w * 0.062), (r * 0.975, c + w * 0.083)]
    p += [(r * 0.99, w * 0.38), (r * 0.965, w * 0.45), (r * 0.90, w * 0.505), (r * 0.80 if not offroad else r * 0.74, w * 0.52), (rim * 1.03, w * 0.47), (rim, w * 0.40)]
    b.lathe(p, RUBBER, 72)
    blocks = 26 if offroad else 0
    for k in range(blocks):
        with b.at(turn(360 * k / blocks)):
            for s in (-1, 1):
                b.box(r * 0.95, r * 1.03, -r * 0.075, r * 0.045, s * w * 0.16, s * w * 0.50, RUBBER, 0.004)
    return rim


def wheel(b, r, w, style, metal, caliper=None):
    """Roda completa: pneu, aro, raios, disco e pinça. Eixo em Z, face para +Z, centro na origem."""
    rim = tire(b, r, w, style == "offroad")
    if b.low:
        b.lathe([(0, w * 0.24), (rim * 1.02, w * 0.30)], ("plastico", "#3A3D42"), 12)
        for k in range(5):
            with b.at(turn(72 * k)):
                b.prism([(0, -rim * 0.13), (rim * 0.95, -rim * 0.10), (rim * 0.95, rim * 0.10), (0, rim * 0.13)], w * 0.26, w * 0.40, metal)
        b.cyl((0, 0, w * 0.3), (0, 0, w * 0.46), rim * 0.24, metal)
        b.lathe([(rim * 0.90, w * 0.30), (rim * 1.03, w * 0.46), (rim * 1.03, w * 0.40)], metal, 12)
        b.lathe([(0, -w * 0.4), (rim * 1.02, -w * 0.42)][::-1], RUBBER, 12)
        return
    lip = w * 0.44
    b.lathe([(rim * 0.955, -lip), (rim * 1.035, -lip * 1.03), (rim * 1.035, -lip * 0.9), (rim * 0.99, -lip * 0.8), (rim * 0.965, 0), (rim * 0.99, lip * 0.85), (rim * 1.035, lip * 0.95), (rim * 1.035, lip * 1.05), (rim * 0.985, lip * 1.05), (rim * 0.94, lip * 0.8), (rim * 0.925, 0)], metal, 72, close=True)
    face = lip * 0.80
    hub = rim * 0.20
    if style in ("esportiva", "raiada"):
        n = 5 if style == "esportiva" else 10
        for k in range(n):
            with b.at(turn(360 * k / n)):
                for s in (-1, 1) if style == "esportiva" else (0,):
                    a0, a1 = s * 0.16, s * 0.27
                    wide0, wide1 = (rim * 0.085, rim * 0.062) if style == "esportiva" else (rim * 0.075, rim * 0.05)
                    pts, faces = [], []
                    for t in np.linspace(0, 1, 7):
                        rad = hub * 0.7 + (rim * 0.965 - hub * 0.7) * t
                        ang = a0 + (a1 - a0) * t if s else 0
                        half = wide0 + (wide1 - wide0) * t
                        z = face + w * 0.05 * math.sin(math.pi * min(1, t * 1.15)) - w * 0.03 * t
                        c, q = math.cos(ang), math.sin(ang)
                        for u, dz in ((-half, -w * 0.10), (-half * 0.72, 0), (half * 0.72, 0), (half, -w * 0.10)):
                            pts.append((rad * c - u * q, rad * q + u * c, z + dz))
                    for i in range(6):
                        for j in range(3):
                            o = i * 4 + j
                            faces.append((o, o + 4, o + 5, o + 1))
                    b.add(pts, faces, metal, smooth=False)
        b.lathe([(0, face * 0.4), (hub * 1.35, face * 0.4), (hub * 1.35, face + w * 0.02), (hub * 1.1, face + w * 0.055), (hub * 0.5, face + w * 0.06), (hub * 0.46, face + w * 0.045), (0, face + w * 0.045)][::1], metal, 40, smooth=False)
        b.cyl((0, 0, face + w * 0.03), (0, 0, face + w * 0.062), hub * 0.40, GLOSS, seg=28)
    elif style == "classica":
        b.lathe([(0, face + w * 0.16), (rim * 0.10, face + w * 0.155), (rim * 0.30, face + w * 0.10), (rim * 0.36, face + w * 0.03), (rim * 0.42, face + w * 0.05), (rim * 0.80, face + w * 0.03), (rim * 0.94, face - w * 0.06)][::-1], CHROME, 64)
        b.lathe([(r * 0.735, w * 0.50), (r * 0.79, w * 0.527), (r * 0.86, w * 0.518)], ("borracha", "#ECE8DE"), 72)
    else:  # aço e offroad: disco estampado com janelas
        n = 8 if style == "aco" else 6
        b.lathe([(rim * 0.50, face * 0.86), (rim * 0.46, face * 1.06), (rim * 0.24, face * 1.02), (0, face * 0.98)], metal, 48)
        for k in range(n):
            with b.at(turn(360 * k / n)):
                half = rim * (0.115 if style == "aco" else 0.10)
                b.prism([(rim * 0.44, -half), (rim * 0.965, -half * 1.35), (rim * 0.965, half * 1.35), (rim * 0.44, half)], face * 0.55, face * 0.92, metal)
        b.lathe([(rim * 0.80, face * 0.55), (rim * 0.80, face * 0.90), (rim * 0.97, face * 0.80), (rim * 0.97, face * 0.55)], metal, 64)
        b.cyl((0, 0, face * 0.9), (0, 0, face * 1.25), rim * 0.17, DARK if style == "offroad" else metal, seg=32)
    bolts = 5 if style in ("esportiva", "offroad") else 0 if style == "classica" else 6
    for k in range(bolts):
        t = 2 * math.pi * k / bolts + 0.31
        rad = rim * (0.145 if style == "esportiva" else 0.30)
        b.cyl((rad * math.cos(t), rad * math.sin(t), face), (rad * math.cos(t), rad * math.sin(t), face + w * 0.075), rim * 0.026, DARK, seg=6)
    b.cyl((0, 0, -w * 0.16), (0, 0, -w * 0.08), rim * 0.74, ("metal", "#7E8288"), seg=56)  # disco
    b.cyl((0, 0, -w * 0.30), (0, 0, 0), rim * 0.40, DARK, seg=36)
    b.cyl((0, 0, -w * 0.36), (0, 0, -w * 0.34), rim * 0.96, GLOSS, seg=48)
    if caliper:
        b.prism([(rim * 0.52 * math.cos(t), rim * 0.52 * math.sin(t)) for t in np.linspace(2.5, 3.5, 7)] + [(rim * 0.82 * math.cos(t), rim * 0.82 * math.sin(t)) for t in np.linspace(3.5, 2.5, 7)], -w * 0.20, w * 0.04, caliper)


# ------------------------------------------------------------------ carroceria

def _seat(b, x, y, z, w=0.50, mat=("couro", "#222326"), tall=0.62):
    b.box(x - 0.24, x + 0.27, y - w / 2, y + w / 2, z, z + 0.16, mat, 0.045)
    with b.at(shift(x - 0.23, y, z + 0.10) @ turn(-14, "Y")):
        b.box(-0.07, 0.06, -w / 2, w / 2, 0, tall, mat, 0.045)
        b.box(-0.05, 0.05, -0.13, 0.13, tall + 0.03, tall + 0.21, mat, 0.045)
        for s in (-1, 1):
            b.cyl((0, s * 0.06, tall - 0.02), (0, s * 0.06, tall + 0.06), 0.007, STEEL, seg=8)


class Car:
    """Monta as peças de um carro. parts: nome -> (Build, eixo em mundo local, mãe)."""

    def __init__(self, opt):
        self.o = opt
        m = self.m = dict(MODELS[opt["kind"]])
        self.color = ("lataria", opt["color"] or m["color"])
        self.trim = m["trim"]
        self.extras = opt["extras"]
        self.parts = {}
        m["roof_z"] = m["H"]
        m["belt_z"] = float(np.interp(m["L"] * 0.55, *zip(*m["belt"])))
        if LOW[0]:
            m.update(step=0.62, rows=3, glass_rows=2, caps=3, crown_rows=3, coarse=True)
        self.s = Shell(m)
        self.L, self.half = m["L"], m["W"] / 2
        self.build()

    def piece(self, name, pivot=(0, 0, 0)):
        if name not in self.parts:
            self.parts[name] = (Build(), tuple(pivot))
        return self.parts[name][0]

    # -- campos de recorte

    def arch_r(self):
        return self.m["R"] * (1.13 if not self.m["cladding"] else 1.17)

    def fields(self):
        m, half, L = self.m, self.half, self.L
        F = self.F = {}
        side = lambda v: v[:, SIDE]
        r = self.arch_r()
        axles = [a for a in m["axles"] if a < L]
        for k, a in enumerate(axles):
            F[f"arch{k}"] = lambda v, a=a: np.maximum(np.hypot(v[:, D] - a, v[:, Z] - m["R"]) - r, half - m["tire"] * 1.55 - v[:, Y])
        glass = m["belt_z"]
        gap = 0.028
        pillar = m.get("pillar", 0.055)
        window = lambda v, x0, x1, lean0=0.0, lean1=0.0: inside(
            v[:, Z] - v[:, BELT] - gap, v[:, RAIL] - pillar, (v[:, D] - x0 - lean0 * (v[:, Z] - glass)), (x1 + lean1 * (v[:, Z] - glass) - v[:, D]),
        )
        windows = self.windows = []
        front, rear = m["front"]["edge"], L - m["rear"]["edge"]
        if m.get("bus"):
            if m["kind"] == "onibus":
                n = 7
                a, b = 1.55, L - 0.55
                for i in range(n):
                    x0, x1 = a + (b - a) * i / n + 0.03, a + (b - a) * (i + 1) / n - 0.03
                    windows.append(lambda v, x0=x0, x1=x1: window(v, x0, x1))
                windows.append(lambda v: window(v, front + 0.10, 1.35))
            else:
                windows.append(lambda v: window(v, m["front_door"] - 0.02, m["pillar_b"] - 0.10))
            top = m["H"] - 0.38
            low = m["belt_z"] - (0.22 if m["kind"] == "onibus" else 0.12)
            F["shield"] = lambda v: np.where(v[:, D] < front + 0.02, poly(v[:, Y], v[:, Z], [(-half * 0.93, low), (half * 0.93, low), (half * 0.90, top), (-half * 0.90, top)], 0.12), -1)
            if m["glass_back"] == "face":
                F["back"] = lambda v: np.where(v[:, D] > rear - 0.02, poly(v[:, Y], v[:, Z], [(-half * 0.78, low + 0.45), (half * 0.78, low + 0.45), (half * 0.76, top), (-half * 0.76, top)], 0.1), -1)
        else:
            b = m["pillar_b"]
            c = m["roof_rear"]
            windows.append(lambda v, b=b: window(v, m["cowl"], b - 0.035))
            slope = (m["deck"] - c) * 0.62 / max(0.2, m["H"] - glass)
            if m.get("panel_sides"):
                pass
            elif m["rear_door"]:
                windows.append(lambda v, b=b: window(v, b + 0.035, min(m["rear_door"] + 0.02, m["deck"] - 0.16), lean1=-0.25 * slope))
                if m["deck"] - m["rear_door"] > 0.75:
                    windows.append(lambda v: window(v, m["rear_door"] + 0.09, m["deck"] - 0.20 if m["glass_back"] != "face" else rear - 0.12, lean0=-0.25 * slope, lean1=-0.7 * slope if m["glass_back"] != "face" else 0))
            else:
                windows.append(lambda v, b=b: window(v, b + 0.05, m["deck"] - (0.42 if m["kind"] == "esportivo" else 0.30), lean1=-slope * 0.9))
            roofy = lambda v: -v[:, RAIL]
            F["shield"] = lambda v: np.where(side(v) > 2, inside(v[:, D] - m["cowl"] - 0.05 - 0.10 * (v[:, Y] / half) ** 2, m["roof_front"] - 0.02 - 0.05 * (v[:, Y] / half) ** 2 - v[:, D], roofy(v) - 0.045), -1)
            if m["glass_back"] == "face":
                z1 = m["H"] - 0.17
                F["back"] = lambda v: np.where(v[:, D] > rear - 0.02, poly(v[:, Y], v[:, Z], [(-half * 0.70, glass + 0.08), (half * 0.70, glass + 0.08), (half * 0.66, z1), (-half * 0.66, z1)], 0.08), -1)
            else:
                F["back"] = lambda v, c=c: np.where(side(v) > 2, inside(v[:, D] - c - 0.05, m["deck"] - 0.06 - v[:, D], roofy(v) - 0.05), -1)
        # Portas: retângulo na lateral, com a traseira contornando a caixa de roda.
        sill = float(np.interp(L * 0.5, *zip(*m["low"]))) + (0.13 if not m["cladding"] else 0.17)
        body = lambda v: np.where(side(v) == 9, -1, inside(v[:, Y] - half * 0.45, v[:, Z] - sill))
        arch = lambda v: np.minimum.reduce([np.hypot(v[:, D] - a, v[:, Z] - m["R"]) - r - 0.055 for a in axles]) if axles else np.full(len(v), 9.0)
        self.doors = []
        if m["front_door"] and m["doors"]:
            a, b = m["front_door"], m["pillar_b"]
            up = lambda v: np.where(v[:, SIDE] > 1.5, np.minimum(v[:, RAIL] - 0.012, 1), 1)
            lead = lambda v, a=a: v[:, D] - a if m.get("bus") else v[:, D] - np.where(v[:, Z] > v[:, BELT], m["cowl"] - 1.0, a)
            self.doors.append(("PortaD", lambda v, b=b: inside(body(v), lead(v), b - v[:, D], up(v), arch(v)), a))
            if m["rear_door"]:
                c2 = m["rear_door"]
                self.doors.append(("PortaT", lambda v, b=b, c2=c2: inside(body(v), v[:, D] - b, c2 + 0.05 - v[:, D], up(v), arch(v)), b))
        if m.get("panel_sides"):
            x0, x1 = m["pillar_b"] + 0.06, m["pillar_b"] + 1.30
            z1 = m["H"] - 0.30
            self.doors.append(("PortaC", lambda v: inside(body(v), v[:, D] - x0, x1 - v[:, D], z1 - v[:, Z], np.where(v[:, SIDE] > 2, -1, 1), arch(v)), x0))
        if m["cowl"]:
            F["hood"] = lambda v: inside(np.where(side(v) > 2, 1, -1), v[:, D] - m["front"]["edge"] * 0.62, m["cowl"] - 0.03 + 0.05 * (1 - (v[:, Y] / half) ** 2) - v[:, D], -v[:, RAIL] - 0.055)
        if m["trunk"]:
            t = m["trunk"]
            if m["glass_back"] == "face" or t < m["deck"] - 0.2:  # tampa inteira, com o vidro
                z0 = m["belt_z"] - 0.42
                F["trunk"] = lambda v: np.where((v[:, D] > t - 0.05) & (v[:, Z] > z0 - 0.1), inside(v[:, D] - t, half * 0.80 - v[:, Y], v[:, Z] - z0, np.where(side(v) > 2, -v[:, RAIL] - 0.02, 1)), -1)
            else:
                z0 = float(np.interp(L, *zip(*m["belt"]))) - 0.20
                F["trunk"] = lambda v: np.where((v[:, D] > t - 0.05) & (v[:, Z] > z0 - 0.1), inside(v[:, D] - t, half * 0.74 - v[:, Y], v[:, Z] - z0, np.where(side(v) > 2, -v[:, RAIL] - 0.05, 1)), -1)
        self.front_fields(F)
        if not m.get("bus") and m["kind"] != "classico":
            r0, a0, a1 = r + 0.004, axles[0], axles[1]
            zf, zb = self.lamp_z - 0.075, self.tail_z - (0.075 if m["kind"] in ("sedan", "hatch", "esportivo") else 0.24)
            F["bumper0"] = lambda v: np.where((side(v) <= 1.5) & (v[:, D] < a0), np.minimum(zf + 0.05 * (v[:, D] / a0) - v[:, Z], a0 - r0 * 0.72 - v[:, D]), -1)
            F["bumper1"] = lambda v: np.where((side(v) <= 1.5) & (v[:, D] > a1), np.minimum(zb - v[:, Z], v[:, D] - a1 - r0 * 0.72), -1)

    def front_fields(self, F):
        """Faróis, grade, tomada de ar e lanternas, em coordenadas desenroladas a partir do meio."""
        m, half = self.m, self.half
        light = self.o["light"] or m["light"]
        grille = self.o["grille"] or m["grille"]
        self.light, self.grille = light, grille
        lip = float(np.interp(m["front"]["edge"], *zip(*m["belt"])))
        low = m["low"][0][1]
        width = half * m["wide"][0][1]
        on = lambda v: (v[:, SIDE] <= 1.5) & (v[:, D] < m["front"]["edge"] + 0.55)
        z = lip - 0.10 if not m.get("bus") else low + 0.42
        w = width
        self.lamp_z = z
        shapes = {
            "led": [(w * 0.62, z - 0.045), (w * 1.12, z - 0.03), (w * 1.30, z + 0.05), (w * 0.66, z + 0.025)],
            "fino": [(w * 0.62, z - 0.03), (w * 1.05, z - 0.045), (w * 1.30, z + 0.045), (w * 0.95, z + 0.03)],
            "quadrado": [(w * 0.66, z - 0.085), (w * 1.10, z - 0.085), (w * 1.14, z + 0.055), (w * 0.66, z + 0.055)],
        }
        if light == "redondo":
            rad = 0.092
            F["lamp"] = lambda v: np.where(on(v), rad - np.hypot(v[:, UF] - w * 0.80, v[:, Z] - z + 0.02), -1)
        else:
            c = shapes[light]
            F["lamp"] = lambda v, c=c: np.where(on(v), poly(v[:, UF], v[:, Z], c, 0.035), -1)
        inner = w * 0.60
        if grille != "sem" and not m.get("bus"):
            g = {
                "colmeia": [(-inner * 0.95, z + 0.02), (-inner * 0.72, z - 0.13), (inner * 0.72, z - 0.13), (inner * 0.95, z + 0.02)],
                "barras": [(-inner, z + 0.045), (-inner, z - 0.12), (inner, z - 0.12), (inner, z + 0.045)],
                "vertical": [(-inner * 0.86, z + 0.09), (-inner * 0.86, z - 0.19), (inner * 0.86, z - 0.19), (inner * 0.86, z + 0.09)],
            }[grille]
            F["grille"] = lambda v: np.where(on(v), poly(v[:, UF], v[:, Z], g, 0.04), -1)
        elif grille != "sem":
            F["grille"] = lambda v: np.where(on(v), poly(v[:, UF], v[:, Z], [(-inner, z + 0.42), (-inner, z - 0.05), (inner, z - 0.05), (inner, z + 0.42)], 0.05), -1)
        if m["kind"] != "classico":
            a, c = low + 0.07, low + 0.07 + min(0.17, (z - low) * 0.42)
            F["intake"] = lambda v, a=a, c=c: np.where(on(v), poly(v[:, UF], v[:, Z], [(-w * 0.80, a), (w * 0.80, a), (w * 0.66, c), (-w * 0.66, c)], 0.03), -1)
        # Traseira
        zr = float(np.interp(self.L - m["rear"]["edge"], *zip(*m["belt"]))) - (0.13 if not m.get("bus") else 0.25)
        wr = half * m["wide"][-1][1]
        rear = lambda v: (v[:, SIDE] <= 1.5) & (v[:, D] > self.L - m["rear"]["edge"] - 0.45)
        self.tail_z = zr
        tall = m["kind"] in ("suv", "van", "jipe", "onibus", "picape")
        if tall:
            c = [(wr * 0.84, zr - 0.20), (wr * 1.09, zr - 0.20), (wr * 1.10, zr + 0.09), (wr * 0.84, zr + 0.09)]
        elif m["kind"] == "esportivo":
            c = [(wr * 0.10, zr + 0.012), (wr * 1.18, zr - 0.012), (wr * 1.22, zr + 0.035), (wr * 0.10, zr + 0.030)]
        elif m["kind"] == "classico":
            c = [(wr * 0.62, zr - 0.05), (wr * 1.0, zr - 0.05), (wr * 1.0, zr + 0.05), (wr * 0.62, zr + 0.05)]
        else:
            c = [(wr * 0.60, zr - 0.03), (wr * 1.18, zr - 0.05), (wr * 1.26, zr + 0.055), (wr * 0.60, zr + 0.055)]
        if m["glass_back"] != "sem":
            F["tail"] = lambda v, c=c: np.where(rear(v), poly(v[:, UR], v[:, Z], c, 0.03), -1)
        low_r = m["low"][-1][1]
        if not m.get("bus"):
            F["skirt"] = lambda v: np.where(rear(v), poly(v[:, UR], v[:, Z], [(-wr * 0.8, low_r - 0.1), (wr * 0.8, low_r - 0.1), (wr * 0.72, low_r + 0.10), (-wr * 0.72, low_r + 0.10)], 0.03), -1)

    # -- montagem

    def build(self):
        m, s = self.m, self.s
        m["kind"] = self.o["kind"]
        self.fields()
        F = self.F
        for k in ("arch0", "arch1"):
            if k in F:
                s.cut(F[k])
                s.drop(F[k])
        bed = m.get("bed")
        if bed:
            F["bed"] = lambda v: -inside(np.where(v[:, SIDE] > 1.5, 1, -1), v[:, D] - bed[0], bed[1] - v[:, D], self.half * 0.885 - v[:, Y])
            s.cut(F["bed"])
            s.drop(F["bed"])
        line = 0.0028
        frame = 0.011
        for w in self.windows:
            s.cut(w)
            if not LOW[0]:
                s.cut(lambda v, w=w: w(v) + frame)
        for k in ("shield", "back"):
            if k in F:
                s.cut(F[k])
                if not LOW[0]:
                    s.cut(lambda v, k=k: F[k](v) + frame)
        seams = [d[1] for d in self.doors] + [F[k] for k in ("hood", "trunk", "bumper0", "bumper1") if k in F]
        for f in seams:
            if LOW[0]:
                s.cut(f)
                continue
            s.cut(lambda v, f=f: f(v) + line)
            s.cut(lambda v, f=f: f(v) - line)
        for k in ("lamp", "tail"):
            if k in F:
                s.cut(F[k])
                if not LOW[0]:
                    s.cut(lambda v, k=k: F[k](v) + 0.008)
        for k in ("grille", "intake", "skirt"):
            if k in F:
                s.cut(F[k])
        clad = m["cladding"]
        edge = float(np.interp(self.L * 0.5, *zip(*m["low"]))) + (0.12 if clad else 0.035)
        r = self.arch_r()
        if clad:
            rim = lambda v: np.where(v[:, SIDE] <= 1.5, np.minimum(v[:, Z] - edge, np.minimum.reduce([np.hypot(v[:, D] - a, v[:, Z] - m["R"]) for a in m["axles"]]) - r - 0.05), 1)
            F["clad"] = rim
            s.cut(rim)
        else:
            F["clad"] = lambda v: v[:, Z] - edge
            s.cut(F["clad"])
        s.finish()
        self.sort_faces()
        self.fill_arches()
        if bed:
            self.fill_bed(bed)
        self.lights()
        self.details()
        self.cabin()
        self.wheels()
        for e in self.extras:
            getattr(self, "x_" + e)()
        if m.get("cargo"):
            self.cargo()

    def sort_faces(self):
        m, s, F = self.m, self.s, self.F
        c = s.centres()
        n = len(c)
        kind = np.full(n, "paint", object)
        kind[c[:, SIDE] == 0] = "under"
        kind[(F["clad"](c) < 0) & (kind == "paint")] = "black"
        if "listras" in self.extras:
            strip = (c[:, SIDE] > 2) & (c[:, Y] > 0.07) & (c[:, Y] < 0.29)
        else:
            strip = np.zeros(n, bool)
        seam = np.zeros(n, bool)
        owner = np.full(n, "Carroceria", object)
        for f, name in [(d[1], d[0]) for d in self.doors] + [(F[k], t) for k, t in (("hood", "Capo"), ("trunk", "PortaMalas")) if k in F]:
            v = f(c)
            owner[v > 0] = name
            seam |= np.abs(v) < 0.0028
        for k in ("bumper0", "bumper1"):
            if k in F:
                seam |= (np.abs(F[k](c)) < 0.0028) & (owner == "Carroceria")
        if LOW[0]:
            seam[:] = False
        glass = np.zeros(n, bool)
        frame = np.zeros(n, bool)
        for w in self.windows + [F[k] for k in ("shield", "back") if k in F]:
            v = w(c)
            glass |= v > 0
            frame |= (v <= 0) & (v > -0.011)
        for k, tag in (("grille", "grille"), ("intake", "intake"), ("skirt", "black"), ("lamp", "lamp"), ("tail", "tail")):
            if k in F:
                kind[(F[k](c) > 0) & (kind != "under")] = tag
        for k in ("lamp", "tail"):
            if k in F:
                v = F[k](c)
                kind[(v <= 0) & (v > -0.008) & (kind == "paint")] = "rim"
        kind[strip & (kind == "paint")] = "stripe"
        kind[frame & ~glass] = "trim"
        kind[glass] = "glass"
        # Coluna B preta: entre dois vidros não se vê lataria.
        if m["pillar_b"] and m["rear_door"]:
            post = (c[:, SIDE] == 2) & (np.abs(c[:, D] - m["pillar_b"]) < 0.05) & (c[:, RAIL] > 0.055) & (c[:, Z] > c[:, BELT] + 0.02)
            kind[post & (kind != "glass")] = "post"
        kind[seam & (kind != "glass")] = "seam"
        self.kind, self.owner = kind, owner
        mats = {
            "paint": self.color, "under": BLACK, "black": BLACK, "trim": self.trim, "glass": GLASS, "post": GLOSS, "seam": ("plastico_preto", "#050505"),
            "grille": ("plastico_preto", "#0A0A0B"), "intake": ("plastico_preto", "#0A0A0B"), "lamp": LENS, "tail": TAIL, "rim": GLOSS if self.trim != CHROME else CHROME, "stripe": ("lataria", self.o.get("second") or "#F4F4F2"),
        }
        roofed = self.o.get("second") and "listras" not in self.extras
        groups = {}
        for i, f in enumerate(s.f):
            k = kind[i]
            if roofed and k == "paint" and c[i, SIDE] > 2 and c[i, Z] > m["belt_z"] + 0.2:
                k = "stripe"
            groups.setdefault(owner[i], {}).setdefault(k, []).append(f)
        hinge = {d[0]: d[2] for d in self.doors}
        for name, tags in groups.items():
            flat = [f for fs in tags.values() for f in fs]
            where = [mats[k] for k, fs in tags.items() for _ in fs]
            pts, left, right = s.mirrored(flat)
            if name.startswith("Porta") and name != "PortaMalas":
                x = self.L / 2 - hinge[name]
                y = max(abs(p[1]) for p in pts)
                for faces, side in ((left, "E"), (right, "D")):  # E é o lado do motorista (esquerdo)
                    sub = {}
                    for f, mt in zip(faces, where):
                        sub.setdefault(mt, []).append(f)
                    self._skin(name + side, (x, (y - 0.05) * (1 if side == "E" else -1), 0), pts, sub)
            else:
                sub = {}
                for f, mt in zip(left + right, where + where):
                    sub.setdefault(mt, []).append(f)
                pivot = {"Capo": (self.L / 2 - (m["cowl"] or 0), 0, m["belt_z"]), "PortaMalas": (self.L / 2 - (m["trunk"] or 0), 0, float(s.top(m["trunk"] or 0)))}.get(name, (0, 0, 0))
                self._skin(name, pivot, pts, sub)
        # Forro por dentro: pela janela se vê acabamento, não o avesso da lataria.
        a = m["cowl"] or 0.35
        z = c[:, D]
        for name in groups:
            pick = [f for i, f in enumerate(s.f) if owner[i] == name and kind[i] in ("paint", "seam", "trim", "post", "stripe", "black") and a - 0.1 < z[i] and c[i, SIDE] >= 1 and (not m.get("bed") or z[i] < m["bed"][0])]
            if not pick or name == "Capo":
                continue
            pts, left, right = s.mirrored(pick, -0.028, True)
            lining = ("plastico_preto", "#26272A")
            if name.startswith("Porta") and name != "PortaMalas":
                self.parts[name + "E"][0].skin(pts, {lining: left})
                self.parts[name + "D"][0].skin(pts, {lining: right})
            else:
                self.parts[name][0].skin(pts, {lining: left + right})

    def _skin(self, name, pivot, pts, groups):
        """Só os vértices que esta peça usa."""
        used = sorted({i for fs in groups.values() for f in fs for i in f})
        at = {i: k for k, i in enumerate(used)}
        self.piece(name, pivot).skin([pts[i] for i in used], {m: [[at[i] for i in f] for f in fs] for m, fs in groups.items()})

    def fill_arches(self):
        m, s = self.m, self.s
        b = self.piece("Carroceria")
        r = self.arch_r()
        for a in m["axles"]:
            if a >= self.L:
                continue
            on = lambda v, a=a: np.abs(np.hypot(v[:, D] - a, v[:, Z] - m["R"]) - r) < 0.004
            deep = self.half - m["tire"] * 1.55
            loose = [e for e in s.border(on) if min(s.v[e[0], Y], s.v[e[1], Y]) > deep]
            pts, faces = [], []
            for i, j in loose:
                p, q = s.pts[i], s.pts[j]
                o = len(pts)
                pts += [tuple(p), tuple(q), (q[0], deep, q[2]), (p[0], deep, p[2])]
                faces.append((o + 1, o, o + 3, o + 2))
            x = self.L / 2 - a
            for sign in (1, -1):
                with b.at(Matrix.Scale(sign, 4, (0, 1, 0))):
                    b.add(pts, faces, BLACK, smooth=True)
                    sides = 12 if b.low else 32
                    floor = float(s.low(a)) + 0.01
                    ring = [(x + r * math.cos(t), deep, max(floor, m["R"] + r * math.sin(t))) for t in np.linspace(0, 2 * math.pi, sides + 1)[:-1]]
                    b.add(ring, [tuple(range(sides))], BLACK)

    def fill_bed(self, bed):
        b = self.piece("Carroceria")
        x0, x1 = self.L / 2 - bed[1], self.L / 2 - bed[0]
        y = self.half * 0.885
        top, low = float(self.s.top((bed[0] + bed[1]) / 2)), 0.68
        for args in ((x0, x1, y, y + 0.012), (x0, x1, -y - 0.012, -y), (x0 - 0.012, x0, -y, y), (x1, x1 + 0.012, -y, y)):
            b.box(*args, low, top - 0.004, BLACK)
        b.box(x0, x1, -y, y, low - 0.02, low, BLACK)
        for k in range(11):
            yy = -y * 0.88 + 2 * y * 0.88 * k / 10
            b.box(x0 + 0.03, x1 - 0.03, yy - 0.018, yy + 0.018, low, low + 0.012, BLACK, 0.004)
        r = self.arch_r()
        a = self.L / 2 - self.m["axles"][1]
        for s in (-1, 1):
            b.box(a - r, a + r, s * (self.half - self.m["tire"] * 1.55 - 0.02), s * y, low, self.m["R"] + r + 0.03, BLACK, 0.03)

    def probe(self, y, z, front=True):
        """Ponto da ponta do carro na altura z."""
        x = self.L if front else -self.L
        hit = self.s.touch((x, abs(y), z), (-1 if front else 1, 0, 0))
        if hit is None:
            return Vector((self.L / 2 * (1 if front else -1), y, z)), Vector((1 if front else -1, 0, 0))
        p, n = hit
        if y < 0:
            p, n = Vector((p.x, -p.y, p.z)), Vector((n.x, -n.y, n.z))
        return p, n

    def lights(self):
        s, m = self.s, self.m
        for tag, name in (("lamp", "Farois"), ("tail", "Lanternas")):
            faces = [f for f, k in zip(s.f, self.kind) if k == tag]
            if not faces:
                continue
            b = self.piece(name)
            pts, left, right = s.mirrored(faces, -0.05 if tag == "lamp" else -0.03)
            b.skin(pts, {("plastico_preto", "#0C0D0F") if tag == "lamp" else ("lanterna", "#5C0509"): left + right})
            # Borda: fecha a caixa entre a lente e o fundo.
            loose = {}
            for f in faces:
                for i, j in zip(f, f[1:] + f[:1]):
                    loose[(i, j)] = 1
            for i, j in [e for e in loose if (e[1], e[0]) not in loose]:
                p, q = Vector(s.pts[i]), Vector(s.pts[j])
                back = 0.05 if tag == "lamp" else 0.03
                p2, q2 = p - Vector(s.n[i]) * back, q - Vector(s.n[j]) * back
                quad = [p, q, q2, p2]
                for sign in (1, -1):
                    with b.at(Matrix.Scale(sign, 4, (0, 1, 0))):
                        b.add(quad, [(0, 1, 2, 3), (3, 2, 1, 0)], GLOSS)
        b = self.piece("Farois")
        w, z = self.half * m["wide"][0][1], self.lamp_z
        for sign in (1, -1):
            if self.light == "redondo":
                spots, size = [(0.80, -0.02)], 0.062
            elif self.light == "quadrado":
                spots, size = [(0.76, -0.015), (0.92, -0.015)], 0.046
            else:
                spots, size = [(0.75, -0.010), (0.86, -0.004), (0.96, 0.004)], 0.026
            for u, dz in spots:
                p, n = self.probe(sign * w * u, z + dz)
                d = (n + Vector((1.2, 0, 0))).normalized()
                back = p - n * 0.045
                with b.at(Matrix.Translation(back) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4()):
                    b.lathe([(0, 0.004), (size * 0.62, 0.006), (size * 0.95, 0.022), (size, 0.026), (size, -0.01)], CHROME, 28)
                    b.lathe([(size * 0.60, 0.007), (size * 0.45, 0.022), (0, 0.030)], LAMP, 24)
            if self.light in ("led", "fino") and not LOW[0]:  # assinatura diurna
                row = [self.probe(sign * w * u, z - 0.030 + 0.012 * k) for k, u in enumerate((0.70, 0.80, 0.90, 0.97))]
                path = [p - n * 0.012 for p, n in row]
                for a, c in zip(path, path[1:]):
                    b.cyl(a, c, 0.0055, LAMP, seg=8)
            if "tail" in self.F and not m.get("cargo"):
                wr, zr = self.half * m["wide"][-1][1], self.tail_z
                if m["kind"] in ("suv", "van", "jipe", "onibus", "picape"):
                    line = [(0.93, zr - 0.17), (0.93, zr - 0.05), (0.93, zr + 0.06)]
                elif m["kind"] == "esportivo":
                    line = [(u, zr + 0.017) for u in (0.12, 0.35, 0.6, 0.8, 0.94)]
                else:
                    line = [(u, zr + 0.012) for u in (0.64, 0.75, 0.86, 0.95)]
                g = self.piece("Lanternas")
                if m["kind"] == "esportivo":
                    g = self.piece("PortaMalas")
                row = [self.probe(sign * wr * min(u, 0.97), zz, False) for u, zz in line]
                path = [p + n * 0.002 for p, n in row]
                for a, c in zip(path, path[1:]):
                    g.cyl(a, c, 0.006, ("luz_vermelha", None), seg=8)
            if self.light == "redondo":
                p, n = self.probe(sign * w * 0.80, z - 0.02)
                with b.at(Matrix.Translation(p + n * 0.004) @ n.to_track_quat("Z", "Y").to_matrix().to_4x4()):
                    b.lathe([(0.088, -0.02), (0.090, 0.008), (0.099, 0.010), (0.104, -0.02)], CHROME, 40)

    def details(self):
        m = self.m
        b = self.piece("Grade")
        w, z = self.half * m["wide"][0][1], self.lamp_z
        inner = w * 0.60
        metal = CHROME if m["trim"] == CHROME or self.grille == "barras" else GLOSS

        def rail(y0, y1, zz, r, mat, out=0.004, count=13):
            pts = []
            for y in np.linspace(y0, y1, count):
                p, n = self.probe(float(y), zz)
                pts.append(p + n * out)
            for a, c in zip(pts, pts[1:]):
                b.cyl(a, c, r, mat, seg=8)

        if "grille" in self.F and not LOW[0]:
            bus = m.get("bus")
            if self.grille == "vertical":
                for y in np.linspace(-inner * 0.72, inner * 0.72, 8):
                    a, n1 = self.probe(float(y) + 1e-3, z + 0.075)
                    c, n2 = self.probe(float(y) + 1e-3, z - 0.175)
                    b.cyl(a + n1 * 0.006, c + n2 * 0.006, 0.022, self.color, seg=10)
            else:
                lo, hi, count = (z - 0.105, z + 0.03, 5) if self.grille == "barras" else (z - 0.115, z + 0.01, 7)
                if bus:
                    lo, hi, count = z, z + 0.38, 7
                for zz in np.linspace(lo, hi, count):
                    cut = 0.92 if self.grille == "barras" else 0.70 + 0.20 * (zz - lo) / (hi - lo)
                    rail(-inner * cut, inner * cut, float(zz), 0.006 if self.grille == "barras" else 0.003, metal)
                if self.grille == "colmeia":
                    for y in np.linspace(-inner * 0.70, inner * 0.70, 25):
                        a, n1 = self.probe(float(y) + 1e-3, lo)
                        c, n2 = self.probe(float(y) + 1e-3, hi)
                        b.cyl(a + n1 * 0.003, c + n2 * 0.003, 0.0025, metal, seg=6)
            p, n = self.probe(1e-3, z - 0.04 if not bus else z + 0.5)
            with b.at(Matrix.Translation(p + n * 0.008) @ n.to_track_quat("Z", "Y").to_matrix().to_4x4()):
                b.lathe([(0, 0.008), (0.034, 0.008), (0.036, 0.012), (0.044, 0.012), (0.046, 0)], CHROME, 32)
        # Placas
        for front in (True, False):
            if front:
                zz = m["low"][0][1] + 0.16 if not m.get("bus") else m["low"][0][1] + 0.12
            else:
                zz = self.tail_z - (0.17 if m["kind"] not in ("picape", "jipe", "onibus", "caminhao") else 0.42)
            if not front and m.get("cargo"):
                continue
            p, n = self.probe(1e-3, max(zz, 0.3), front)
            sx = 1 if front else -1
            on = self.piece("PortaMalas") if not front and "PortaMalas" in self.parts and m["kind"] != "jipe" else b
            with on.at(shift(p.x + sx * 0.012, 0, p.z)):
                on.box(-0.006, 0.006, -0.205, 0.205, -0.068, 0.068, BLACK, 0.003)
                on.box(sx * 0.004, sx * 0.0085, -0.198, 0.198, -0.062, 0.062, PLATE)
                on.box(sx * 0.0085, sx * 0.0095, -0.198, 0.198, 0.034, 0.062, ("plastico", "#1C3F95"))
                for k, glyph in enumerate("" if LOW[0] else self.o.get("plate") or "MSH3D26"):
                    for row, bits in enumerate(GLYPHS.get(glyph, (7, 5, 5, 5, 7))):
                        for col in range(3):
                            if bits >> (2 - col) & 1:
                                y = -sx * (0.166 - 0.050 * k - 0.0105 * col)  # lido de frente
                                on.box(sx * 0.0085, sx * 0.0098, y - 0.0053, y + 0.0053, 0.024 - 0.0145 * row - 0.0145, 0.024 - 0.0145 * row, ("plastico_preto", "#1B1C20"))
        # Retrovisores
        side = self.piece("Retrovisores")
        at = (m["front_door"] or 0.6) + (0.10 if not m.get("bus") else -0.35)
        for sign in (1, -1):
            zz = float(self.s.belt(at)) + (0.075 if not m.get("bus") else 0.75)
            hit = self.s.touch((self.L / 2 - at, 3, zz), (0, -1, 0))
            base = hit[0] if hit else Vector((self.L / 2 - at, self.half * 0.9, zz))
            big = 1.0 if not m.get("bus") else 1.6
            with side.at(Matrix.Scale(sign, 4, (0, 1, 0)) @ Matrix.Translation(base)):
                side.box(-0.03, 0.03, -0.03, 0.10 * big, -0.018, 0.012, BLACK, 0.008)
                self._pod(side, (0.0, 0.155 * big, 0.045 * big), (0.075 * big, 0.105 * big, 0.068 * (big if big == 1 else 2.4)))
        # Maçanetas
        for name, *_ in self.doors:
            x1 = {"PortaD": m["pillar_b"], "PortaT": m["rear_door"], "PortaC": m["pillar_b"] + 0.34}[name]
            xh = self.L / 2 - (x1 - 0.13)
            zh = float(self.s.belt(x1)) - (0.085 if not m.get("bus") else 0.35)
            hit = self.s.touch((xh, 3, zh), (0, -1, 0))
            if hit is None:
                continue
            for sign, tag in ((1, "E"), (-1, "D")):
                d = self.parts[name + tag][0]
                with d.at(Matrix.Scale(sign, 4, (0, 1, 0)) @ Matrix.Translation(hit[0])):
                    d.box(-0.10, 0.10, 0.016, 0.034, -0.013, 0.013, self.color if m["trim"] != CHROME else CHROME, 0.009)
                    for q in (-0.082, 0.082):
                        d.box(q - 0.014, q + 0.014, -0.01, 0.022, -0.012, 0.012, BLACK, 0.004)
        # Limpadores
        if m["cowl"] and not LOW[0]:
            g = self.piece("Carroceria")
            for y0, y1 in ((0.10, 0.62), (-0.50, 0.02)):
                pts = []
                for t in np.linspace(0, 1, 7):
                    y = y0 + (y1 - y0) * t
                    d = m["cowl"] + 0.10 + 0.09 * t + 0.10 * (y / self.half) ** 2
                    hit = self.s.touch((self.L / 2 - d, abs(y) + 1e-4, 4), (0, 0, -1))
                    if hit:
                        q = hit[0] + hit[1] * 0.012
                        pts.append(Vector((q.x, math.copysign(q.y, y), q.z)))
                for a, c in zip(pts, pts[1:]):
                    g.cyl(a, c, 0.006, BLACK, seg=6)
        if not m.get("bus") and m["kind"] not in ("jipe", "classico", "van"):  # antena
            hit = self.s.touch((self.L / 2 - (m["roof_rear"] - 0.08), 1e-3, 4), (0, 0, -1))
            g = self.piece("Carroceria")
            with g.at(Matrix.Translation((hit[0].x, 0, hit[0].z))):
                g.prism([(-0.055, -0.012), (0.075, -0.012), (0.015, 0.014), (-0.035, 0.038), (-0.052, 0.038)], -0.009, 0.009, self.color, axis="y")
        if m["kind"] == "onibus":
            g = self.piece("PortaPassageiros", (px := self.L / 2 - 0.92, -self.half, 0))
            for x in (px - 0.41, px + 0.01):
                g.box(x, x + 0.40, -self.half - 0.012, -self.half + 0.03, 0.40, 2.62, GLOSS, 0.006)
                g.box(x + 0.05, x + 0.35, -self.half - 0.017, -self.half - 0.010, 0.62, 2.52, GLASS)
                g.cyl((x + 0.20, -self.half - 0.04, 1.0), (x + 0.20, -self.half - 0.04, 1.5), 0.012, STEEL, seg=10)
            sign = self.piece("Letreiro")
            p, _ = self.probe(1e-3, m["H"] - 0.26)
            sign.box(p.x - 0.02, p.x + 0.02, -0.80, 0.80, m["H"] - 0.36, m["H"] - 0.17, GLOSS, 0.01)
            sign.box(p.x + 0.018, p.x + 0.024, -0.74, 0.74, m["H"] - 0.335, m["H"] - 0.195, ("luz", "#FFB020"))
        if "escapamento_duplo" not in self.extras and not m.get("bus"):
            self._pipe(self.half * 0.55, 1)

    def _pipe(self, y, count, mat=STEEL):
        b = self.piece("Escapamento")
        z = self.m["low"][-1][1] + 0.05
        p, _ = self.probe(y, z, False)
        for k in range(count):
            yy = y - 0.09 * k
            with b.at(Matrix.Translation((p.x + 0.10, yy, z)) @ turn(-90, "Y")):
                b.lathe([(0.030, 0.0), (0.034, 0.0), (0.036, 0.135), (0.030, 0.138), (0.027, 0.02)], mat, 24)
                b.lathe([(0, 0.05), (0.028, 0.05)], BLACK, 24)

    def _pod(self, b, centre, size):
        """Concha do retrovisor, com o espelho virado para trás."""
        cx, cy, cz = centre
        rows, seg = (2, 6) if b.low else (9, 20)
        pts, faces = [], []
        for i in range(rows + 1):
            t = i / rows
            x = size[0] * (1 - 1.55 * t)
            k = (1 - (1 - min(1, t * 1.0)) ** 2.4) ** (1 / 2.4) if t < 1 else 1
            for j in range(seg):
                a = 2 * math.pi * j / seg
                c, q = math.cos(a), math.sin(a)
                n = 2 / 3.2
                pts.append((cx + x, cy + size[1] * k * math.copysign(abs(c) ** n, c), cz + size[2] * k * math.copysign(abs(q) ** n, q)))
        for i in range(rows):
            for j in range(seg):
                o, j2 = i * seg, (j + 1) % seg
                faces.append((o + j, o + j2, o + seg + j2, o + seg + j))
        b.add(pts, [f[::-1] for f in faces], self.color, smooth=True)
        last = pts[-seg:]
        b.add(last, [tuple(range(seg))[::-1]], BLACK)
        inner = [(p[0] - 0.002, cy + (p[1] - cy) * 0.90, cz + (p[2] - cz) * 0.90) for p in last]
        b.add(inner, [tuple(range(seg))[::-1]], ("cromado", "#C9D3DA"))

    def cabin(self):
        m = self.m
        b = self.piece("Interior")
        L = self.L
        floor = float(np.interp(L / 2, *zip(*m["low"]))) + 0.10
        a = (m["cowl"] or 0.35) + 0.25
        end = m["deck"] or L - 0.25
        if m.get("bed"):
            end = m["roof_rear"] + 0.10
        y = self.half * 0.86
        if m.get("bus"):
            floor = 0.95 if m["kind"] == "onibus" else 1.15
        b.box(L / 2 - end, L / 2 - a + 0.2, -y, y, floor - 0.02, floor, ("tecido", "#202124"))
        belt = m["belt_z"]
        seat = max(floor + 0.07, belt - 0.62)
        tall = 0.62 if m.get("bus") else min(0.62, m["H"] - 0.13 - seat - 0.10 - 0.21)
        first = 0.95 if not m["pillar_b"] else m["pillar_b"] - 0.22 if m["rear_door"] or m.get("bus") else m["front_door"] + 0.74
        if m["kind"] == "onibus":
            for row in range(m["seats"]):
                for yy in (-0.95, -0.50, 0.50, 0.95):
                    _seat(b, L / 2 - 2.6 - row * 0.92, yy, floor + 0.28, 0.42, ("tecido", "#2D4A7A"), 0.60)
            _seat(b, L / 2 - 1.05, 0.62, floor + 0.32)
        else:
            for yy in (-1, 1):
                _seat(b, L / 2 - first, yy * self.half * 0.42, seat, tall=tall)
            if m["rear_door"] or m["doors"] == 2 and m["kind"] in ("classico",):
                x = L / 2 - (first + 0.86)
                b.box(x - 0.24, x + 0.26, -y * 0.80, y * 0.80, seat, seat + 0.16, ("couro", "#222326"), 0.05)
                with b.at(shift(x - 0.23, 0, seat + 0.10) @ turn(-16, "Y")):
                    b.box(-0.07, 0.06, -y * 0.80, y * 0.80, 0, min(0.56, tall - 0.04) if m["rear_door"] else 0.42, ("couro", "#222326"), 0.05)
        if m["cowl"]:  # aparece quando o capô abre
            e = self.piece("Motor")
            x0, x1 = L / 2 - m["cowl"] + 0.10, L / 2 - 0.42
            low, top, w = floor + 0.02, belt - 0.24, self.half * 0.52
            e.box(x0, x1, -w, w, low - 0.02, low, BLACK)
            mid = (x0 + x1) / 2
            e.box(mid - 0.20, mid + 0.18, -w * 0.72, w * 0.55, low, top - 0.10, DARK, 0.03)
            e.box(mid - 0.17, mid + 0.15, -w * 0.66, w * 0.48, top - 0.10, top - 0.02, GLOSS, 0.03)
            for k in range(4):
                e.box(mid - 0.12, mid + 0.10, -w * 0.52 + k * w * 0.27, -w * 0.52 + k * w * 0.27 + w * 0.10, top - 0.03, top - 0.005, ("metal", None), 0.01)
            e.box(mid - 0.16, mid + 0.12, w * 0.66, w * 0.98, low + 0.10, top - 0.08, BLACK, 0.015)
            for y in (w * 0.74, w * 0.90):
                e.cyl((mid - 0.08, y, top - 0.09), (mid - 0.08, y, top - 0.055), 0.016, ("metal", None), seg=12)
            e.box(x1 - 0.05, x1, -w, w, low, top - 0.04, DARK, 0.01)
            e.cyl((mid + 0.05, -w * 0.88, low + 0.1), (mid + 0.05, -w * 0.88, top - 0.05), 0.075, ("plastico", "#E8E4D2"), seg=20)
            e.cyl((mid + 0.05, -w * 0.88, top - 0.05), (mid + 0.05, -w * 0.88, top - 0.02), 0.030, ("plastico", "#1D5FBF"), seg=16)
        # Painel e volante, do lado esquerdo
        dash = L / 2 - ((m["cowl"] or 0.10) + 0.42 if not m.get("bus") else 0.62)
        b.box(dash - 0.10, dash + 0.32, -y * 0.94, y * 0.94, belt - 0.30, belt - 0.02, ("plastico_preto", "#1D1E21"), 0.05)
        b.box(dash - 0.115, dash - 0.09, -0.13, 0.13, belt - 0.16, belt + 0.02, ("luz_azul", "#1B2A3A"), 0.006)
        with b.at(shift(dash - 0.22, self.half * 0.42 if not m["kind"] == "onibus" else 0.62, belt - 0.10) @ turn(-66, "Y")):
            r, q = (0.185, 0.015) if not m.get("bus") else (0.23, 0.016)
            b.lathe([(r + q * math.cos(t), q * math.sin(t)) for t in [2 * math.pi * k / 10 for k in range(10)]], ("couro", "#17181A"), 40, close=True)
            for t in (0, 120, 240):
                with b.at(turn(t)):
                    b.box(0.03, r, -0.016, 0.016, -0.008, 0.006, BLACK, 0.004)
            b.cyl((0, 0, -0.03), (0, 0, 0.012), 0.055, BLACK, seg=24)
            b.cyl((0, 0, -0.30), (0, 0, -0.02), 0.022, BLACK, seg=12)

    def wheels(self):
        m = self.m
        style = self.o["wheel"] or m["wheel"]
        metal = ("metal", self.o["wheel_color"]) if self.o["wheel_color"] else STEEL if style != "offroad" else DARK
        cal = ("lataria", "#C8102E") if m["kind"] == "esportivo" else DARK
        r, w = m["R"], m["tire"]
        track = self.half - w * 0.56 - 0.012
        base = Build()
        wheel(base, r, w, style, metal, cal)
        self.wheel_mesh = base
        for a, tag in zip(m["axles"], ("D", "T")):
            for sign, side in ((1, "E"), (-1, "D")):
                name = f"Roda{tag}{side}"
                double = m.get("cargo") and tag == "T" or m["kind"] == "onibus" and tag == "T"
                self.parts[name] = (base, (self.L / 2 - a, sign * track, r), sign, double)

    # -- acessórios

    def roof_at(self, d, y=0.0):
        hit = self.s.touch((self.L / 2 - d, abs(y) + 1e-4, 9), (0, 0, -1))
        return hit[0].z if hit else self.m["H"]

    def x_rack(self):
        m, b = self.m, self.piece("Bagageiro")
        a, c = (m["roof_front"] or 1.0) + 0.12, (m["roof_rear"] or self.L - 1.0) - 0.05
        y = self.half * m["roof"] * 0.93
        for s in (-1, 1):
            pts = [(self.L / 2 - d, s * y, self.roof_at(d, y) + 0.055) for d in np.linspace(a, c, 9)]
            b.tube(pts, 0.013, STEEL, 10)
            for d in (a, (a + c) / 2, c):
                z = self.roof_at(d, y)
                b.box(self.L / 2 - d - 0.05, self.L / 2 - d + 0.05, s * y - 0.014, s * y + 0.014, z - 0.02, z + 0.06, BLACK, 0.008)

    def x_estribo(self):
        m, b = self.m, self.piece("Estribo")
        z = float(np.interp(self.L * 0.5, *zip(*m["low"]))) - 0.02
        x0, x1 = self.L / 2 - (m["axles"][1] - self.arch_r() - 0.06), self.L / 2 - (m["axles"][0] + self.arch_r() + 0.06)
        for s in (-1, 1):
            b.box(x0, x1, s * (self.half * 0.92), s * (self.half * 0.92 + 0.13), z - 0.02, z + 0.02, BLACK, 0.012)

    def x_aerofolio(self):
        m, b = self.m, self.piece("Aerofolio")
        tall = m["trunk"] and m["trunk"] < (m["deck"] or 0) - 0.2 or m.get("glass_back") == "face"
        d = (m["roof_rear"] + 0.06) if tall else self.L - 0.20
        w = self.half * (m["roof"] * 0.92 if tall else 0.80)
        rows = []
        for y in np.linspace(-w, w, 21):
            z = self.roof_at(d, y)
            rows.append((y, z))
        pts, faces = [], []
        for y, z in rows:
            pts += [(self.L / 2 - d + 0.13, y, z - 0.004), (self.L / 2 - d - 0.02, y, z + 0.034), (self.L / 2 - d - 0.13, y, z + 0.052), (self.L / 2 - d - 0.13, y, z + 0.040), (self.L / 2 - d + 0.02, y, z - 0.02)]
        for i in range(20):
            for j in range(5):
                k = (j + 1) % 5
                faces.append((i * 5 + j, (i + 1) * 5 + j, (i + 1) * 5 + k, i * 5 + k))
        faces += [(0, 1, 2, 3, 4), tuple(range(104, 99, -1))]
        b.add(pts, faces, self.color)

    def x_asa(self):
        b = self.piece("Asa")
        d = self.L - 0.26
        z = self.roof_at(d) + 0.24
        w = self.half * 0.88
        foil = [(-0.14, 0.030), (-0.06, 0.022), (0.06, 0.008), (0.14, -0.006), (0.15, 0.0), (0.06, 0.028), (-0.06, 0.040), (-0.14, 0.040)]
        with b.at(shift(self.L / 2 - d, 0, z)):
            b.prism([(x, q) for x, q in foil], -w, w, GLOSS, axis="y")
            for s in (-1, 1):
                b.box(-0.17, 0.17, s * w, s * (w + 0.012), -0.07, 0.07, GLOSS, 0.004)
                b.box(-0.05, 0.06, s * w * 0.55, s * (w * 0.55 + 0.02), -0.27, 0.02, BLACK, 0.006)

    def x_sirene(self):
        m, b = self.m, self.piece("Sirene")
        d = (m["roof_front"] or 0.8) + 0.35
        z = self.roof_at(d) + 0.01
        w = self.half * 0.62
        with b.at(shift(self.L / 2 - d, 0, z)):
            b.box(-0.13, 0.13, -w, w, 0, 0.03, BLACK, 0.008)
            b.box(-0.12, 0.12, -w, -0.08, 0.03, 0.105, ("luz_vermelha", None), 0.02)
            b.box(-0.12, 0.12, 0.08, w, 0.03, 0.105, ("luz_azul", None), 0.02)
            b.box(-0.12, 0.12, -0.08, 0.08, 0.03, 0.10, ("metal", None), 0.01)

    def x_taxi(self):
        m, b = self.m, self.piece("Luminoso")
        d = (m["roof_front"] or 0.8) + 0.40
        with b.at(shift(self.L / 2 - d, 0, self.roof_at(d))):
            b.box(-0.10, 0.10, -0.24, 0.24, 0, 0.02, BLACK, 0.006)
            b.prism([(-0.09, 0.02), (0.09, 0.02), (0.05, 0.15), (-0.05, 0.15)], -0.21, 0.21, ("luz", "#FFD23A"), axis="y")

    def x_farol_milha(self):
        m, b = self.m, self.piece("FarolMilha")
        d = (m["roof_front"] or 0.6) + 0.10
        y = self.half * m["roof"] * 0.72
        z = self.roof_at(d) + 0.075
        b.tube([(self.L / 2 - d, -y - 0.06, z - 0.06), (self.L / 2 - d, y + 0.06, z - 0.06)], 0.014, BLACK, 10)
        for t in (-1, -0.36, 0.36, 1):
            with b.at(shift(self.L / 2 - d, t * y, z + 0.01) @ turn(90, "Y")):
                b.lathe([(0, -0.06), (0.05, -0.05), (0.075, 0.0), (0.075, 0.035), (0.068, 0.035), (0.062, 0.02)], BLACK, 28)
                b.lathe([(0.064, 0.022), (0.03, 0.028), (0, 0.030)], LAMP, 28)

    def x_santantonio(self):
        m, b = self.m, self.piece("Santantonio")
        bed = m.get("bed")
        if not bed:
            return
        x, y, z = self.L / 2 - bed[0] - 0.12, self.half * 0.82, float(self.s.top(bed[0] + 0.3))
        for dx in (0, -0.16):
            b.tube([(x + dx, -y, z), (x + dx - 0.10, -y * 0.86, z + 0.50), (x + dx - 0.10, y * 0.86, z + 0.50), (x + dx, y, z)], 0.032, CHROME, 16)
        for s in (-1, 1):
            b.tube([(x - 0.26, s * y * 0.86, z + 0.50), (x - 0.95, s * y, z + 0.02)], 0.028, CHROME, 14)

    def x_capota(self):
        bed = self.m.get("bed")
        if not bed:
            return
        b = self.piece("Capota")
        z = float(self.s.top(bed[0] + 0.5))
        b.box(self.L / 2 - bed[1] - 0.02, self.L / 2 - bed[0] + 0.02, -self.half * 0.90, self.half * 0.90, z, z + 0.018, ("couro", "#17181A"), 0.006)

    def x_estepe(self):
        m, b = self.m, self.piece("Estepe")
        z = self.tail_z + 0.02
        p, _ = self.probe(1e-3, z, False)
        with b.at(shift(p.x - m["tire"] * 0.52, 0, z) @ turn(-90, "Y")):
            wheel(b, m["R"] * 0.96, m["tire"] * 0.9, self.o["wheel"] or m["wheel"], DARK)

    def x_quebra_mato(self):
        m, b = self.m, self.piece("QuebraMato")
        z = m["low"][0][1]
        x = self.L / 2 + 0.07
        w = self.half * 0.62
        top = self.lamp_z + 0.06
        b.tube([(x - 0.05, -w, z + 0.10), (x, -w, top), (x, w, top), (x - 0.05, w, z + 0.10)], 0.028, BLACK, 14)
        b.tube([(x - 0.03, -w, (z + top) / 2), (x - 0.03, w, (z + top) / 2)], 0.022, BLACK, 12)
        for y in (-0.22, 0.22):
            b.tube([(x - 0.04, y, z + 0.12), (x, y, top)], 0.018, BLACK, 12)
        b.box(x - 0.16, x - 0.02, -self.half * 0.9, self.half * 0.9, z + 0.02, z + 0.18, BLACK, 0.03)

    def x_escapamento_duplo(self):
        for y in (self.half * 0.66, -self.half * 0.66 + 0.09):
            self._pipe(y, 2, CHROME)

    def x_parachoque_cromado(self):
        m, b = self.m, self.piece("Parachoques")
        for front in (True, False):
            z = (m["low"][0][1] if front else m["low"][-1][1]) + 0.12
            sx = 1 if front else -1
            pts = []
            for t in np.linspace(-1, 1, 21):
                y = t * self.half * 0.985
                p, _ = self.probe(min(abs(y), self.half * 0.86) * (1 if y >= 0 else -1), z, front)
                x = p.x + sx * 0.055 - sx * 0.16 * max(0, abs(t) - 0.82) / 0.18
                pts.append((x, y, z))
            ring = [(0.030 * math.cos(a), 0.062 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 17)[:-1]]
            v, f = [], []
            for x, y, zz in pts:
                v += [(x + u, y, zz + q) for u, q in ring]
            for i in range(20):
                for j in range(16):
                    k = (j + 1) % 16
                    f.append((i * 16 + j, i * 16 + k, (i + 1) * 16 + k, (i + 1) * 16 + j))
            f += [tuple(range(16))[::-1], tuple(range(320, 336))]
            b.add(v, f, CHROME, smooth=True)

    def x_listras(self):
        pass  # vai na própria pele, em sort_faces

    def x_snorkel(self):
        m, b = self.m, self.piece("Snorkel")
        a = m["cowl"] or 1.0
        y = -self.half * 0.97
        z0, z1 = float(self.s.belt(a)) - 0.02, m["H"] + 0.06
        x0, x1 = self.L / 2 - a + 0.15, self.L / 2 - (m["roof_front"] or a + 0.5) + 0.02
        y1 = -self.half * m["roof"] - 0.10
        b.tube([(x0 + 0.05, y * 0.96, z0 - 0.10), (x0, y, z0 + 0.04), (x1, y1, z1 - 0.12), (x1, y1, z1)], 0.034, BLACK, 14)
        b.cyl((x1 + 0.08, y1, z1 + 0.04), (x1 - 0.05, y1, z1 + 0.02), 0.055, BLACK, seg=18)

    def cargo(self):
        """Caminhão: chassi, baú e para-lamas atrás da cabine."""
        m = self.m
        a, e = m["cargo"]
        h = self.half
        c = self.piece("Chassi")
        x0, x1 = self.L / 2 - e, self.L / 2 - 0.5
        for s in (-1, 1):
            c.box(x0 + 0.1, x1, s * 0.36, s * 0.46, 0.72, 0.96, DARK, 0.01)
        for k in range(7):
            x = x0 + 0.4 + (x1 - x0 - 0.8) * k / 6
            c.box(x - 0.05, x + 0.05, -0.40, 0.40, 0.76, 0.92, DARK)
        rear = self.L / 2 - m["axles"][1]
        c.cyl((rear, -h * 0.85, m["R"]), (rear, h * 0.85, m["R"]), 0.075, DARK)
        c.ball((rear, 0, m["R"]), 0.20, DARK)
        c.cyl((self.L / 2 - m["axles"][0], -h * 0.8, m["R"]), (self.L / 2 - m["axles"][0], h * 0.8, m["R"]), 0.06, DARK)
        for s in (-1, 1):
            c.cyl((self.L / 2 - 2.75, s * 0.86, 0.72), (self.L / 2 - 3.65, s * 0.86, 0.72), 0.27, STEEL, seg=36)
            c.box(rear - 0.75, rear - 0.72, s * h * 0.62, s * h * 0.98, 0.25, 0.95, RUBBER)
        c.box(x0 - 0.02, x0 + 0.08, -h * 0.95, h * 0.95, 0.50, 0.62, BLACK, 0.01)
        for s in (-1, 1):
            c.box(x0 - 0.03, x0 - 0.018, s * h * 0.62, s * h * 0.92, 0.70, 0.84, TAIL, 0.004)
        style = self.o.get("body") or "bau"
        b = self.piece("Carga")
        top = 3.55
        second = ("metal_pintado", self.o.get("second") or "#F2F3F4")
        if style == "bau":
            b.box(x0, self.L / 2 - a, -h, h, 1.0, top, second, 0.02)
            for s in (-1, 1):
                for x in np.arange(x0 + 0.05, self.L / 2 - a, 0.42):
                    b.box(x, x + 0.035, s * h, s * (h + 0.012), 1.06, top - 0.06, second)
                b.box(x0, self.L / 2 - a, s * h, s * (h + 0.018), 1.0, 1.10, STEEL)
            for s in (-1, 1):
                b.box(x0 - 0.02, x0, s * 0.02, s * (h - 0.06), 1.08, top - 0.08, second, 0.006)
                for y in (0.18, 0.62):
                    b.cyl((x0 - 0.045, s * y, 1.02), (x0 - 0.045, s * y, top - 0.05), 0.016, STEEL, seg=10)
        elif style == "cacamba":
            b.prism([(x0, 1.15), (self.L / 2 - a - 0.1, 1.05), (self.L / 2 - a, 2.35), (x0 - 0.15, 2.35), (x0 - 0.15, 1.8)], -h, h, self.color, axis="y")
            b.box(x0 + 0.02, self.L / 2 - a - 0.14, -h + 0.08, h - 0.08, 2.33, 2.36, ("terra", None))
            for x in np.arange(x0 + 0.4, self.L / 2 - a - 0.2, 0.75):
                for s in (-1, 1):
                    b.box(x, x + 0.09, s * h, s * (h + 0.06), 1.15, 2.33, self.color, 0.01)
        elif style == "tanque":
            with b.at(shift((x0 + self.L / 2 - a) / 2, 0, 2.05) @ turn(90, "Y")):
                half = (self.L / 2 - a - x0) / 2
                b.lathe([(0, -half), (0.7, -half + 0.03), (1.02, -half + 0.18), (1.08, -half + 0.30), (1.08, half - 0.30), (1.02, half - 0.18), (0.7, half - 0.03), (0, half)], STEEL, 56)
                for t in (-0.55, 0, 0.55):
                    b.cyl((0, 0, t * half - 0.03), (0, 0, t * half + 0.03), 1.10, DARK, seg=56)
            for t in (-0.6, 0.6):
                x = (x0 + self.L / 2 - a) / 2 + t * (self.L / 2 - a - x0) / 2
                b.box(x - 0.08, x + 0.08, -0.7, 0.7, 0.94, 1.25, DARK, 0.01)
        else:  # plataforma
            b.box(x0, self.L / 2 - a, -h, h, 0.98, 1.10, ("madeira_escura", None), 0.01)
            b.box(self.L / 2 - a - 0.06, self.L / 2 - a, -h, h, 1.10, 2.1, DARK, 0.01)
