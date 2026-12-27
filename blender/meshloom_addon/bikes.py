"""Motos modulares: quadro, motor, tanque, banco, direção e rodas são peças separadas.

A frente aponta para +X aqui dentro. A direção é uma peça com o eixo inclinado de verdade: girar em
Z vira guidão, garfo, farol, para-lama e roda juntos.
"""

import math

import numpy as np
from mathutils import Matrix, Vector

from .bodywork import curve
from .buildkit import Build, shift, turn
from .cars import AMBER, BLACK, CHROME, DARK, GLOSS, GLYPHS, LAMP, PLATE, RUBBER, STEEL, TAIL

LEATHER = ("couro", "#1A1A1C")
MODELS = {
    # wb entre-eixos; rake inclinação do garfo; seat altura do banco; tires largura (frente, trás)
    "moto": dict(wb=1.42, rake=24, R=0.310, Rf=0.310, tires=(0.120, 0.180), seat=0.80, bar=(0.36, 0.02, 0.10), wheel="esportiva", light="led", color="#C4161C", engine="linha", ground=0.17),
    "moto_esportiva": dict(wb=1.41, rake=23, R=0.312, Rf=0.310, tires=(0.120, 0.190), seat=0.82, bar=(0.30, -0.03, -0.02), wheel="esportiva", light="fino", color="#1646B8", engine="linha", ground=0.15),
    "moto_custom": dict(wb=1.66, rake=33, R=0.325, Rf=0.345, tires=(0.100, 0.200), seat=0.69, bar=(0.42, -0.16, 0.20), wheel="raiada", light="redondo", color="#15171A", engine="v", ground=0.13),
    "moto_trail": dict(wb=1.50, rake=27, R=0.335, Rf=0.350, tires=(0.090, 0.140), seat=0.90, bar=(0.42, -0.02, 0.16), wheel="raiada", light="quadrado", color="#E5531A", engine="um", ground=0.27),
    "scooter": dict(wb=1.32, rake=26, R=0.235, Rf=0.235, tires=(0.110, 0.130), seat=0.78, bar=(0.33, -0.05, 0.06), wheel="esportiva", light="led", color="#3FA7A0", engine="scooter", ground=0.14),
}
EXTRAS = {
    "bau": "baú atrás", "alforje": "bolsas laterais", "para_brisa": "bolha alta", "protetor_motor": "barras laterais",
    "sissy_bar": "encosto do garupa", "protetor_mao": "proteção das mãos", "listras": "faixa no tanque",
}


def loft(b, stations, mat, seg=36, steps=5, caps=True):
    """Volume macio ao longo de X. stations: (x, z, meia largura, meia altura, quina 2..8)."""
    st = sorted(stations, key=lambda s: s[0])
    xs = [s[0] for s in st]
    at = [curve([(s[0], s[k]) for s in st]) for k in range(1, 5)]
    if b.low:
        seg, steps = min(seg, 8), 1
    path = sorted({float(q) for x0, x1 in zip(xs, xs[1:]) for q in np.linspace(x0, x1, steps + 1)})
    pts, faces = [], []
    for x in path:
        z, w, h, n = (float(f(x)) for f in at)
        for k in range(seg):
            t = 2 * math.pi * k / seg
            c, s = math.cos(t), math.sin(t)
            pts.append((x, w * math.copysign(abs(c) ** (2 / n), c), z + h * math.copysign(abs(s) ** (2 / n), s)))
    for i in range(len(path) - 1):
        for k in range(seg):
            j = (k + 1) % seg
            faces.append((i * seg + k, i * seg + j, (i + 1) * seg + j, (i + 1) * seg + k))
    if caps:
        faces += [tuple(range(seg))[::-1], tuple(range((len(path) - 1) * seg, len(path) * seg))]
    b.add(pts, faces, mat, smooth=True)


def panel(b, outline, y, bulge, mat, thick=0.008, rings=6, seg=48, lean=0.0, both=True):
    """Chapa curva de carenagem: contorno (x, z) fechado e macio, a y do meio, com barriga."""
    if b.low:
        rings, seg = 1, len(outline)
    pts2 = [Vector((*p, 0)) for p in outline]
    n = len(pts2)
    smooth = []
    for i in range(n):  # Catmull-Rom fechado
        p0, p1, p2, p3 = pts2[i - 1], pts2[i], pts2[(i + 1) % n], pts2[(i + 2) % n]
        for k in range(seg // n + 1):
            t = k / (seg // n + 1)
            smooth.append(0.5 * ((2 * p1) + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (3 * p1 - p0 - 3 * p2 + p3) * t**3))
    area = sum(a.x * c.y - c.x * a.y for a, c in zip(smooth, smooth[1:] + smooth[:1]))
    if area < 0:
        smooth.reverse()
    mid = sum(smooth, Vector()) / len(smooth)
    m = len(smooth)
    pts, faces = [], []
    for r in range(rings + 1):
        s = 1 - r / rings
        for p in smooth:
            q = mid + (p - mid) * s
            pts.append((q.x, y + bulge * (1 - s * s) + lean * (q.y - mid.y), q.y))
    for r in range(rings):
        for i in range(m):
            j = (i + 1) % m
            faces.append((r * m + i, (r + 1) * m + i, (r + 1) * m + j, r * m + j))
    base = len(pts)
    pts += [(p[0], p[1] - thick, p[2]) for p in pts[:m]]
    faces += [(i, (i + 1) % m, base + (i + 1) % m, base + i) for i in range(m)]
    faces.append(tuple(range(base, base + m)))
    for sign in (1, -1) if both else (1,):
        with b.at(Matrix.Scale(sign, 4, (0, 1, 0))):
            b.add(pts, faces, mat, smooth=True)


def bike_wheel(b, r, w, style, metal, knobby=False, discs=1):
    """Eixo em Z, centro na origem."""
    rim = r * (0.70 if not knobby else 0.72)
    h = w / 2
    crown = [(rim, -h * 0.62), (rim + (r - rim) * 0.35, -h * 0.93), (rim + (r - rim) * 0.62, -h)]
    for t in np.linspace(-1.35, 1.35, 31):  # três sulcos finos na coroa
        cut = 0.0035 if not knobby and min(abs(abs(t) - 0.42), abs(t)) < 0.03 else 0
        crown.append((r - (r - rim) * 0.38 * (1 - math.cos(t)) ** 0.9 - cut, h * math.sin(t)))
    crown += [(rim + (r - rim) * 0.62, h), (rim + (r - rim) * 0.35, h * 0.93), (rim, h * 0.62)]
    if b.low:
        b.lathe([(rim * 0.9, -h * 0.7), (r * 0.92, -h), (r, 0), (r * 0.92, h), (rim * 0.9, h * 0.7)], RUBBER, 12)
        b.cyl((0, 0, -h * 0.9), (0, 0, h * 0.9), 0.045, metal)
        for k in range(5):
            t = 2 * math.pi * k / 5
            b.cyl((0, 0, 0), (rim * 0.93 * math.cos(t), rim * 0.93 * math.sin(t), 0), 0.016, metal, seg=4)
        return
    b.lathe(crown, RUBBER, 80)
    if knobby:
        for k in range(34):
            with b.at(turn(360 * k / 34)):
                for z0, z1, d in ((-0.24, 0.24, 0.0), (0.42, 0.82, -0.018), (-0.82, -0.42, -0.018)):
                    b.box(r - 0.012 + d, r + 0.010 + d, -r * 0.045, r * 0.045, z0 * h, z1 * h, RUBBER, 0.002)
    b.lathe([(rim - 0.014, -h * 0.60), (rim + 0.006, -h * 0.70), (rim + 0.006, -h * 0.58), (rim - 0.012, -h * 0.40), (rim - 0.016, 0), (rim - 0.012, h * 0.40), (rim + 0.006, h * 0.58), (rim + 0.006, h * 0.70), (rim - 0.014, h * 0.60), (rim - 0.024, 0)], metal, 72, close=True)
    b.cyl((0, 0, -h * 1.0), (0, 0, h * 1.0), 0.030, metal, seg=28)
    if style == "raiada":
        for s in (-1, 1):
            b.cyl((0, 0, s * h * 0.70), (0, 0, s * h * 0.85), 0.052, metal, seg=28)
        n = 36
        for k in range(n):
            t = 2 * math.pi * k / n
            s = 1 if k % 2 else -1
            lead = 0.85 if (k // 2) % 2 else -0.85
            b.cyl((0.046 * math.cos(t + lead), 0.046 * math.sin(t + lead), s * h * 0.77), ((rim - 0.012) * math.cos(t), (rim - 0.012) * math.sin(t), s * h * 0.12), 0.0021, CHROME, seg=6)
    else:
        n = 5
        for k in range(n):
            with b.at(turn(360 * k / n)):
                for s in (-1, 1):
                    a0, a1 = s * 0.22, s * 0.16
                    p0 = Vector((0.026 * math.cos(a0), 0.026 * math.sin(a0) * 2, 0))
                    p1 = Vector(((rim - 0.010) * math.cos(a1), (rim - 0.010) * math.sin(a1), 0))
                    d = (p1 - p0).normalized()
                    q = Vector((-d.y, d.x, 0))
                    pts = [p + q * u * (0.013 if p is p0 else 0.009) + Vector((0, 0, z * (h * 0.5 if p is p0 else h * 0.30))) for p in (p0, p1) for u, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                    b.add(pts, [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], metal)
    for s in ((-1, 1) if discs == 2 else (1,)):
        z = s * h * 0.98
        rad = r * 0.50 if discs == 2 else r * 0.40
        b.lathe([(rad * 0.76, z - 0.0025), (rad, z - 0.0025), (rad, z + 0.0025), (rad * 0.76, z + 0.0025)], STEEL, 64, close=True, smooth=False)
        for k in range(6):
            t = 2 * math.pi * k / 6
            b.cyl((0.028 * math.cos(t), 0.028 * math.sin(t), z), (rad * 0.80 * math.cos(t + 0.3), rad * 0.80 * math.sin(t + 0.3), z), 0.005, GLOSS, seg=6)
        for k in range(24):
            for q, off in ((0.84, 0), (0.93, 0.13)):
                t = 2 * math.pi * k / 24 + off
                b.cyl((rad * q * math.cos(t), rad * q * math.sin(t), z - 0.003), (rad * q * math.cos(t), rad * q * math.sin(t), z + 0.003), 0.0036, BLACK, seg=6)


class Bike:
    def __init__(self, opt):
        self.o = opt
        m = self.m = dict(MODELS[opt["kind"]], kind=opt["kind"])
        self.color = ("lataria", opt["color"] or m["color"])
        self.accent = ("lataria", opt["second"]) if opt.get("second") else GLOSS
        self.extras = opt["extras"]
        self.parts = {}
        self.xf, self.xr = m["wb"] / 2, -m["wb"] / 2
        a = math.radians(m["rake"])
        self.axis = Vector((-math.sin(a), 0, math.cos(a)))
        self.front = Vector((self.xf, 0, m["Rf"]))
        off = Vector((math.cos(a), 0, math.sin(a))) * -0.035
        reach = {"moto_trail": 0.68, "moto_custom": 0.62, "scooter": 0.70}.get(m["kind"], 0.60)
        self.head = self.front + off + self.axis * reach
        self.steer = Matrix.Translation(self.head) @ turn(-m["rake"], "Y")
        self.quadro = self.piece("Quadro")
        getattr(self, "scooter" if m["kind"] == "scooter" else "motorcycle")()
        self.steering()
        self.wheels()
        for e in self.extras:
            getattr(self, "x_" + e)()
        self.parts = {k: v for k, v in self.parts.items() if v[0].faces}

    def piece(self, name, frame=None, mother=None):
        if name not in self.parts:
            self.parts[name] = (Build(), frame or Matrix.Identity(4), mother)
        return self.parts[name][0]

    # -- comum

    def wheels(self):
        m = self.m
        style = self.o["wheel"] or m["wheel"]
        style = "raiada" if style in ("raiada", "classica") else "esportiva"
        metal = ("metal", self.o["wheel_color"]) if self.o["wheel_color"] else CHROME if m["kind"] == "moto_custom" else GLOSS if style == "esportiva" else STEEL
        for name, r, w, x, mother, discs in (("RodaD", m["Rf"], m["tires"][0], self.xf, "Direcao", 2 if m["kind"] in ("moto", "moto_esportiva") else 1), ("RodaT", m["R"], m["tires"][1], self.xr, None, 1)):
            b = self.piece(name, Matrix.Translation((x, 0, r)), mother)
            with b.at(Matrix.Translation((x, 0, r)) @ turn(90, "X")):
                bike_wheel(b, r, w, style, metal, m["kind"] == "moto_trail", discs)

    def steering(self):
        """Garfo, mesas, guidão, painel, farol e para-lama, tudo no eixo inclinado."""
        m, k = self.m, self.m["kind"]
        b = self.piece("Direcao", self.steer)
        w = m["tires"][0] / 2 + 0.035
        up = self.axis
        ahead = Vector((up.z, 0, -up.x))  # para a frente, perpendicular ao garfo
        foot, head = self.front, self.head
        tall = (head - foot).dot(up)
        inverted = k in ("moto", "moto_esportiva", "moto_trail")
        for s in (-1, 1):
            q = Vector((0, s * w, 0))
            b.cyl(foot + q - up * 0.02, foot + q + up * tall * 0.52, 0.0205 if inverted else 0.031, ("metal", "#C9A24B") if k in ("moto", "moto_esportiva") else CHROME if inverted else STEEL, seg=24)
            b.cyl(foot + q + up * tall * (0.45 if inverted else 0.42), foot + q + up * (tall + (0.03 if k != "scooter" else -0.05)), 0.030 if inverted else 0.021, (("metal", "#C9A24B") if k == "moto_esportiva" else GLOSS) if inverted else CHROME, seg=24)
            b.box(foot.x - 0.03, foot.x + 0.03, s * w - 0.022, s * w + 0.022, foot.z - 0.035, foot.z + 0.04, STEEL if k != "moto" else GLOSS, 0.008)
            if k != "scooter":  # pinça
                with b.at(Matrix.Translation(foot + Vector((-0.085, s * (m["tires"][0] / 2 + 0.004), 0.085)))):
                    b.box(-0.045, 0.030, -0.024, 0.024, -0.028, 0.045, DARK if k != "moto_esportiva" else ("lataria", "#C8102E"), 0.010)
        b.cyl(foot + Vector((0, -w - 0.03, 0)), foot + Vector((0, w + 0.03, 0)), 0.011, STEEL, seg=16)
        if k != "scooter":
            for d in (-0.17, 0.015):  # mesas
                c = foot + up * (tall + d)
                with b.at(Matrix.Translation(c) @ turn(-m["rake"], "Y")):
                    b.box(-0.055, 0.035, -w - 0.036, w + 0.036, -0.014, 0.014, GLOSS if k != "moto_custom" else CHROME, 0.010)
            b.cyl(head + up * -0.20 + ahead * -0.005, head + up * 0.03 + ahead * -0.005, 0.026, DARK, seg=20)
        # Guidão
        half, back, rise = m["bar"]
        top = head + up * 0.05
        metal = CHROME if k == "moto_custom" else GLOSS
        if k == "moto_esportiva":
            for s in (-1, 1):
                b.cyl(top + Vector((0.0, s * w, -0.06)), top + Vector((-0.10, s * half, -0.09)), 0.0125, metal, seg=16)
        else:
            path = [Vector((-0.02, -0.07, 0.0)), Vector((-0.02, 0.07, 0.0))]
            left = [Vector((-0.02 + back * 0.35, -half * 0.52, rise * 0.92)), Vector((back - 0.06, -half, rise))]
            pts = [top + p for p in (left[1], left[0], path[0], path[1], Vector((left[0].x, -left[0].y, left[0].z)), Vector((left[1].x, half, left[1].z)))]
            b.tube(pts, 0.0125, metal, 16)
        tip = top + (Vector((back - 0.06, 0, rise)) if k != "moto_esportiva" else Vector((-0.10, 0, -0.09)))
        for s in (-1, 1):
            a = tip + Vector((0.028, s * (half - 0.13), 0)) if k != "moto_esportiva" else tip + Vector((0.03, s * (half - 0.12), 0.008))
            c = Vector((tip.x, s * half, tip.z))
            d = (c - a).normalized()
            b.cyl(c - d * 0.125, c + d * 0.005, 0.0185, RUBBER, seg=20)
            b.cyl(c + d * 0.005, c + d * 0.030, 0.0195, metal, seg=20)
            b.box(a.x - 0.018, a.x + 0.022, a.y - 0.022, a.y + 0.022, a.z - 0.02, a.z + 0.022, BLACK, 0.006)
            b.tube([a + Vector((0.035, 0, 0.005)), a + Vector((0.062, s * 0.03, 0.0)), c + Vector((0.045, -s * 0.005, -0.006))], 0.0055, metal, 10)
            if k != "moto_esportiva":  # retrovisor
                e = a + Vector((-0.02, s * 0.03, 0.15 if k != "moto_custom" else 0.12))
                b.tube([a + Vector((0, 0, 0.02)), a + Vector((0.01, s * 0.02, 0.09)), e], 0.005, metal, 10)
                with b.at(Matrix.Translation(e + Vector((0, s * 0.03, 0.025))) @ turn(-90, "Y")):
                    b.lathe([(0, -0.026), (0.03, -0.022), (0.052, -0.006), (0.054, 0.008), (0.050, 0.009)], metal, 28)
                    b.cyl((0, 0, 0.0065), (0, 0, 0.0075), 0.050, ("cromado", "#C9D3DA"), seg=28)
        # Painel de instrumentos
        with b.at(Matrix.Translation(top + Vector((0.035, 0, 0.045))) @ turn(-m["rake"] - 22, "Y")):
            if k == "moto_custom":
                b.lathe([(0, -0.05), (0.04, -0.045), (0.052, -0.01), (0.052, 0.008), (0.046, 0.010)], CHROME, 32)
                b.cyl((0, 0, 0.004), (0, 0, 0.006), 0.046, ("plastico", "#EDE8DA"), seg=32)
            elif k != "scooter":
                b.box(-0.045, 0.045, -0.075, 0.075, -0.012, 0.010, BLACK, 0.008)
                b.box(-0.036, 0.036, -0.064, 0.064, 0.009, 0.0115, ("luz_azul", "#16324A"))
        self.headlight(b, top, up, ahead)
        # Para-lama
        r = m["Rf"] + (0.022 if k != "moto_trail" else 0.16)
        arc = {"moto_custom": (35, 172), "scooter": (28, 165), "moto_trail": (48, 128)}.get(k, (38, 150))
        self.fender(b, foot if k != "moto_trail" else foot + Vector((0.02, 0, 0.0)), r, m["tires"][0] * (0.68 if k != "moto_trail" else 0.62), arc, self.color)
        if k != "moto_trail":
            for s in (-1, 1):
                b.cyl(foot + Vector((0.0, s * w, 0.09)), foot + Vector((0.0, s * m["tires"][0] * 0.64, m["Rf"] * 0.90)), 0.007, GLOSS, seg=10)

    def fender(self, b, centre, r, half, arc, mat, thick=0.006):
        """Para-lama: calha em arco, com borda virada; ângulos a partir da frente."""
        pts, faces = [], []
        rows, cols = (6, 3) if b.low else (28, 13)
        for i in range(rows):
            t = math.radians(arc[0] + (arc[1] - arc[0]) * i / (rows - 1))
            edge = 1 - 0.55 * abs(2 * i / (rows - 1) - 1) ** 7
            for side in (0, 1):
                for j in range(cols):
                    u = -1 + 2 * j / (cols - 1)
                    rad = r + 0.018 - 0.042 * abs(u) ** 3.2 - side * thick
                    pts.append((centre.x + rad * math.cos(t), centre.y + u * half * edge, centre.z + rad * math.sin(t)))
        w = 2 * cols
        for i in range(rows - 1):
            for j in range(cols - 1):
                a = i * w + j
                faces.append((a, a + w, a + w + 1, a + 1))
                a += cols
                faces.append((a, a + 1, a + w + 1, a + w))
            for j, f in ((0, 1), (cols - 1, 0)):
                a, c = i * w + j, i * w + j + cols
                q = (a, c, c + w, a + w)
                faces.append(q if f else q[::-1])
        for i in (0, rows - 1):
            for j in range(cols - 1):
                a = i * w + j
                q = (a, a + 1, a + 1 + cols, a + cols)
                faces.append(q if i == 0 else q[::-1])
        b.add(pts, faces, mat, smooth=True)

    def headlight(self, b, top, up, ahead):
        k, light = self.m["kind"], self.o["light"] or self.m["light"]
        if k in ("moto_esportiva", "scooter"):
            return
        c = top + ahead * 0.135 - up * (0.09 if k != "moto_trail" else 0.03) if k != "moto_custom" else top + ahead * 0.15 - up * 0.12
        with b.at(Matrix.Translation(c) @ turn(90 - 4, "Y")):
            if light == "redondo":
                rad = 0.092
                b.lathe([(0, -0.13), (0.04, -0.12), (rad * 0.86, -0.05), (rad, 0.0), (rad, 0.012), (rad * 0.93, 0.014)], CHROME if k == "moto_custom" else GLOSS, 44)
                b.lathe([(rad * 0.93, 0.006), (rad * 0.6, 0.016), (0, 0.020)], ("vidro", "#EEF4F7"), 44)
                b.lathe([(rad * 0.90, 0.0), (rad * 0.55, -0.03), (0.02, -0.045), (0, -0.045)][::-1], CHROME, 36)
                b.ball((0, 0, -0.02), 0.022, LAMP, seg=16)
            else:
                wide, high = (0.085, 0.058) if light != "fino" else (0.10, 0.034)
                stations = [(-0.10, 0, wide * 0.45, high * 0.45, 3), (-0.04, 0, wide * 0.95, high * 1.05, 3.2), (0.0, 0, wide * 1.12, high * 1.2, 3.6), (0.012, 0, wide * 1.08, high * 1.16, 3.6)]
                with b.at(turn(-90, "Y")):
                    loft(b, stations, GLOSS if k != "moto_trail" else self.color)
                    for s in (-1, 1):
                        b.box(0.010, 0.017, s * wide * 0.12, s * wide * 0.92, -high * 0.55, high * 0.45, LAMP, 0.004)
                    b.box(0.010, 0.0155, -wide * 0.98, wide * 0.98, high * 0.66, high * 0.82, LAMP, 0.002)
        if k == "moto_trail":  # máscara e bico
            with b.at(Matrix.Translation(c)):
                loft(b, [(-0.02, 0.055, 0.10, 0.045, 3), (0.10, 0.03, 0.075, 0.030, 3), (0.25, -0.02, 0.040, 0.012, 3), (0.29, -0.035, 0.012, 0.005, 3)], self.color)
                panel(b, [(-0.10, 0.02), (-0.04, 0.16), (0.01, 0.20), (0.035, 0.09), (0.02, 0.02)], 0.045, 0.03, ("vidro_escuro", None), 0.004, lean=-0.10)
        elif k == "moto":  # defletor curto
            with b.at(Matrix.Translation(c + Vector((-0.02, 0, 0.10)))):
                loft(b, [(-0.05, 0.035, 0.07, 0.010, 2.6), (0.0, 0.015, 0.085, 0.022, 2.8), (0.05, -0.030, 0.06, 0.012, 2.6)], self.color)
        for s in (-1, 1):
            e = c + Vector((-0.05, s * 0.10, -0.01))
            b.cyl(e, e + Vector((0, s * 0.045, 0)), 0.006, BLACK, seg=10)
            with b.at(Matrix.Translation(e + Vector((0, s * 0.075, 0)))):
                loft(b, [(-0.035, 0, 0.008, 0.007, 2), (-0.01, 0, 0.026, 0.017, 2.6), (0.018, 0, 0.022, 0.014, 2.6), (0.024, 0, 0.016, 0.010, 2.4)], AMBER, 20, 3)

    def plate(self, b, x, z, tilt=18):
        with b.at(shift(x, 0, z) @ turn(tilt, "Y")):
            b.box(-0.003, 0.003, -0.085, 0.085, -0.075, 0.075, PLATE, 0.002)
            b.box(-0.0038, -0.0030, -0.082, 0.082, 0.050, 0.072, ("plastico", "#1C3F95"))
            for line, text in () if b.low else ((0, "MSH"), (1, "3D26")):
                for i, g in enumerate(text):
                    for row, bits in enumerate(GLYPHS[g]):
                        for col in range(3):
                            if bits >> (2 - col) & 1:
                                y = (len(text) - 1) * 0.018 - 0.036 * i + 0.009 - 0.009 * col
                                zz = 0.036 - 0.054 * line - 0.0085 * row
                                b.box(-0.0042, -0.003, y - 0.0046, y + 0.0046, zz - 0.0085, zz, ("plastico_preto", "#1B1C20"))

    # -- motocicletas

    def motorcycle(self):
        m, k = self.m, self.m["kind"]
        q, head = self.quadro, self.head
        seat = m["seat"]
        pivot = Vector((self.xr + 0.47, 0, 0.42 if k != "moto_trail" else 0.48))
        frame = DARK if k != "moto_esportiva" else STEEL
        spine = Vector((-0.28, 0, seat - 0.06))
        neck = head - self.axis * 0.09
        # Quadro: trave dupla da coluna ao eixo da balança, berço e rabeta.
        for s in (-1, 1):
            y = s * 0.105
            if k in ("moto", "moto_esportiva"):
                loftish = [neck + Vector((0, s * 0.045, 0)), Vector((neck.x - 0.16, y * 1.25, neck.z - 0.08)), Vector((-0.10, y * 1.25, seat - 0.16)), pivot + Vector((0.02, y, 0.03))]
                for a, c in zip(loftish, loftish[1:]):
                    q.cyl(a, c, 0.030, frame, seg=16)
                for p in loftish[1:-1]:
                    q.ball(p, 0.030, frame, seg=16)
            else:
                q.tube([neck + Vector((0, s * 0.03, 0)), Vector((0.05, y * 0.7, neck.z - 0.10)), Vector((-0.20, y, seat - 0.12)), pivot + Vector((0, y, 0.0))], 0.017, frame, 14)
                q.tube([neck + Vector((0, s * 0.02, -0.07)), Vector((neck.x - 0.10, y, m["ground"] + 0.16)), Vector((neck.x - 0.22, y, m["ground"] + 0.05)), Vector((pivot.x + 0.02, y, m["ground"] + 0.05)), pivot + Vector((0, y, 0))], 0.015, frame, 14)
            tail = Vector((self.xr + (0.02 if k != "moto_custom" else 0.10), s * 0.075, seat + (0.05 if k == "moto_esportiva" else -0.03 if k != "moto_custom" else -0.05)))
            q.tube([Vector((-0.18, y, seat - 0.13)), tail], 0.013, frame, 12)
            q.tube([pivot + Vector((0.0, y * 0.9, 0.05)), Vector((self.xr + 0.22, s * 0.08, tail.z - 0.03))], 0.012, frame, 12)
            # Pedaleira
            px = pivot.x + (0.02 if k != "moto_custom" else 0.62)
            pz = pivot.z - (0.06 if k != "moto_custom" else 0.14)
            q.cyl((px, s * 0.13, pz), (px, s * 0.235, pz), 0.011, STEEL, seg=12)
            q.cyl((px, s * 0.16, pz), (px, s * 0.235, pz), 0.015, RUBBER, seg=12)
            q.box(px - 0.02, px + 0.02, s * 0.115, s * 0.135, pz - 0.03, pz + 0.09, frame, 0.006)
        q.cyl(neck - self.axis * 0.07, neck + self.axis * 0.07, 0.034, frame, seg=24)
        q.cyl(pivot + Vector((0, -0.13, 0)), pivot + Vector((0, 0.13, 0)), 0.022, STEEL, seg=20)
        q.tube([Vector((pivot.x - 0.03, 0.12, m["ground"] + 0.10)), Vector((pivot.x - 0.22, 0.20, 0.03))], 0.011, BLACK, 12)  # descanso
        self.swingarm(pivot, spine)
        self.engine(pivot)
        self.exhaust(pivot)
        self.tank(seat)
        self.seat(seat)
        self.rear(seat)
        if k == "moto_esportiva":
            self.fairing()

    def swingarm(self, pivot, spine):
        m, k = self.m, self.m["kind"]
        b = self.piece("Balanca", Matrix.Translation(pivot))
        axle = Vector((self.xr, 0, m["R"]))
        w = m["tires"][1] / 2 + 0.045
        for s in (-1, 1):
            a, c = pivot + Vector((-0.01, s * 0.10, 0)), axle + Vector((-0.03, s * w, 0))
            d = (c - a)
            with b.at(Matrix.Translation(a) @ d.to_track_quat("X", "Z").to_matrix().to_4x4()):
                b.box(0, d.length, -0.014, 0.014, -0.030, 0.026, STEEL if k != "moto_custom" else GLOSS, 0.009)
            b.cyl(axle + Vector((0, s * (w - 0.02), 0)), axle + Vector((0, s * (w + 0.025), 0)), 0.017, STEEL, seg=18)
            if k == "moto_custom":  # dois amortecedores
                self.shock(b, axle + Vector((0.05, s * (w + 0.03), 0.05)), Vector((self.xr + 0.18, s * (w + 0.03), m["seat"] - 0.08)))
        b.box(pivot.x - 0.16, pivot.x - 0.12, -0.10, 0.10, pivot.z - 0.03, pivot.z + 0.02, STEEL, 0.01)
        if k != "moto_custom":
            self.shock(b, pivot + Vector((-0.10, 0, 0.02)), Vector((spine.x + 0.02, 0, spine.z - 0.04)))
        b.box(axle.x + 0.06, axle.x + 0.13, w * 0.55, w - 0.01, axle.z + 0.06, axle.z + 0.13, DARK, 0.01)
        # Corrente e coroa, do lado esquerdo
        y = m["tires"][1] / 2 + 0.018
        r0, r1 = 0.036, 0.095
        front = Vector((pivot.x + 0.10, y, pivot.z + 0.0))
        with b.at(Matrix.Translation(axle + Vector((0, y, 0))) @ turn(90, "X")):
            b.cyl((0, 0, -0.003), (0, 0, 0.003), r1, STEEL, seg=44)
            for i in range(44):
                t = 2 * math.pi * i / 44
                b.box(r1 * math.cos(t) - 0.004, r1 * math.cos(t) + 0.004, r1 * math.sin(t) - 0.004, r1 * math.sin(t) + 0.004, -0.0028, 0.0028, STEEL)
        with b.at(Matrix.Translation(front) @ turn(90, "X")):
            b.cyl((0, 0, -0.004), (0, 0, 0.004), r0, STEEL, seg=20)
        for sz in (1, -1):
            a, c = front + Vector((0, 0, sz * (r0 + 0.004))), axle + Vector((0, y, sz * (r1 + 0.004)))
            n = 1 if b.low else int((c - a).length / 0.0159)
            d = (c - a) / n
            turnm = (c - a).to_track_quat("X", "Z").to_matrix().to_4x4()
            for i in range(n):
                p = a + d * (i + 0.5)
                off = 0.004 if i % 2 else 0.0065
                with b.at(Matrix.Translation(p) @ turnm):
                    b.box(-d.length / 2 if b.low else -0.0095, d.length / 2 if b.low else 0.0095, -off, off, -0.0045, 0.0045, DARK)

    def shock(self, b, a, c):
        """Amortecedor com mola."""
        d = (c - a)
        with b.at(Matrix.Translation(a) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4()):
            n = d.length
            b.cyl((0, 0, 0), (0, 0, n), 0.012, STEEL, seg=16)
            b.cyl((0, 0, n * 0.55), (0, 0, n * 0.95), 0.022, GLOSS, seg=20)
            turns = 0 if b.low else 7
            if b.low:
                b.cyl((0, 0, n * 0.12), (0, 0, n * 0.86), 0.034, ("plastico", "#D9A21B"))
            path = [Vector((0.031 * math.cos(t), 0.031 * math.sin(t), n * (0.12 + 0.74 * i / 84))) for i, t in enumerate(np.linspace(0, 2 * math.pi * turns, 85 if turns else 1))]
            for p, e in zip(path, path[1:]):
                b.cyl(p, e, 0.0055, ("metal_pintado", "#D9A21B") if self.m["kind"] != "moto_custom" else CHROME, seg=8, caps=False)

    def engine(self, pivot):
        m, k = self.m, self.m["kind"]
        b = self.piece("Motor")
        g = m["ground"]
        x = pivot.x + 0.27
        base = CHROME if k == "moto_custom" else DARK
        with b.at(shift(x, 0, 0)):
            # Cárter
            loft(b, [(-0.24, g + 0.21, 0.10, 0.09, 4), (-0.18, g + 0.19, 0.135, 0.125, 4.5), (0.05, g + 0.17, 0.145, 0.125, 4.5), (0.17, g + 0.16, 0.13, 0.11, 4.5), (0.22, g + 0.17, 0.10, 0.07, 4)], DARK)
            for s in (-1, 1):  # tampas da embreagem e do alternador
                for cx, rad in ((-0.10, 0.088), (0.08, 0.078)):
                    with b.at(shift(cx, s * 0.135, g + 0.18) @ turn(-90 * s, "X")):
                        b.lathe([(rad * 1.06, -0.01), (rad * 1.06, 0.012), (rad, 0.026), (rad * 0.55, 0.034), (0, 0.035)], base, 40)
                        for i in range(8):
                            t = 2 * math.pi * i / 8
                            b.cyl((rad * 0.94 * math.cos(t), rad * 0.94 * math.sin(t), 0.02), (rad * 0.94 * math.cos(t), rad * 0.94 * math.sin(t), 0.033), 0.005, STEEL, seg=6)
            self.ports = []
            if k == "moto_custom":  # V de 45 graus, aletado
                for lean in (-24, 24):
                    with b.at(shift(0.02, 0, g + 0.25) @ turn(lean, "Y")):
                        for i in range(13):
                            z = 0.03 + i * 0.0145
                            b.cyl((0, 0, z), (0, 0, z + 0.0065), 0.078, STEEL if i % 2 else DARK, seg=36)
                        b.cyl((0, 0, 0), (0, 0, 0.23), 0.058, DARK, seg=28)
                        for i in range(4):
                            b.box(-0.075, 0.075, -0.070, 0.070, 0.222 + i * 0.016, 0.230 + i * 0.016, STEEL, 0.004)
                        b.box(-0.066, 0.066, -0.062, 0.062, 0.215, 0.295, DARK, 0.012)
                        b.box(-0.060, 0.060, -0.056, 0.056, 0.290, 0.330, CHROME, 0.016)
                    top = Vector((x + 0.02 + math.sin(math.radians(lean)) * 0.25, -0.08, g + 0.25 + 0.23))
                    self.ports.append(top)
                with b.at(shift(0.02, -0.17, g + 0.45) @ turn(90, "X")):  # filtro de ar redondo
                    b.lathe([(0, 0.05), (0.07, 0.048), (0.085, 0.035), (0.088, -0.02), (0.05, -0.05)][::-1], CHROME, 40)
            else:
                n = 1 if k == "moto_trail" else 4
                wide = 0.085 if n == 1 else 0.175
                with b.at(shift(0.08, 0, g + 0.25) @ turn(22, "Y")):
                    for i in range(9):
                        z = 0.02 + i * 0.014
                        b.box(-0.075, 0.075, -wide, wide, z, z + 0.006, DARK if n > 1 else STEEL, 0.002)
                    b.box(-0.062, 0.062, -wide * 0.93, wide * 0.93, 0, 0.16, DARK, 0.008)
                    b.box(-0.080, 0.080, -wide * 1.02, wide * 1.02, 0.150, 0.215, STEEL if n == 1 else DARK, 0.014)
                    b.box(-0.072, 0.072, -wide * 0.98, wide * 0.98, 0.215, 0.268, GLOSS, 0.020)
                for i in range(n):
                    y = 0 if n == 1 else -0.132 + 0.088 * i
                    self.ports.append(Vector((x + 0.215, y, g + 0.385)))
                # Radiador
                c = self.head - self.axis * 0.30 + Vector((-0.075, 0, 0))
                rw = 0.165 if n > 1 else 0.11
                with b.at(shift(-x, 0, 0) @ Matrix.Translation(c) @ turn(-m["rake"] + 6, "Y")):
                    b.box(-0.016, 0.016, -rw, rw, -0.20, 0.06, BLACK, 0.006)
                    for i in range(20):
                        z = -0.185 + i * 0.012
                        b.box(0.015, 0.020, -rw * 0.92, rw * 0.92, z, z + 0.003, STEEL)

    def exhaust(self, pivot):
        m, k = self.m, self.m["kind"]
        b = self.piece("Escapamento")
        g = m["ground"]
        side = -1  # lado direito
        if k == "moto_custom":
            for i, p in enumerate(self.ports):
                z = g + 0.13 + i * 0.105
                y = side * (0.185 + i * 0.01)
                b.tube([p, p + Vector((0.05, side * 0.075, -0.02)), Vector((p.x + 0.09 - i * 0.05, y, z + 0.13)), Vector((p.x - 0.02, y, z)), Vector((pivot.x - 0.05, y, z))], 0.021, CHROME, 20)
                with b.at(shift(pivot.x - 0.05, y, z) @ turn(-90, "Y")):
                    b.lathe([(0.021, 0), (0.040, 0.10), (0.044, 0.14), (0.044, 0.66), (0.036, 0.69), (0.030, 0.69), (0.030, 0.60)], CHROME, 36)
            return
        low = g + 0.035
        joint = Vector((pivot.x + 0.16, side * 0.05, low))
        metal = ("metal", "#9C8F80") if k != "moto_trail" else STEEL
        for i, p in enumerate(self.ports):
            y = p.y if len(self.ports) > 1 else side * 0.05
            b.tube([p + Vector((-0.03, 0, 0)), p + Vector((0.035, 0, -0.03)), Vector((p.x + 0.035, y * 0.85, low + 0.12)), Vector((p.x - 0.03, y * 0.6 + side * 0.012, low)), joint + Vector((0.02, 0, 0))], 0.0185, metal, 16)
        if k == "moto_trail":
            path = [joint, Vector((pivot.x + 0.05, side * 0.15, pivot.z)), Vector((pivot.x - 0.05, side * 0.155, m["seat"] - 0.22)), Vector((pivot.x - 0.14, side * 0.16, m["seat"] - 0.17))]
            tip, tilt, size, length = path[-1], 8, 0.055, 0.42
        else:
            b.box(joint.x - 0.20, joint.x + 0.03, -0.10, 0.06, low - 0.045, low + 0.045, metal, 0.02)
            path = [Vector((joint.x - 0.18, side * 0.06, low + 0.01)), Vector((pivot.x - 0.05, side * 0.15, low + 0.06)), Vector((pivot.x - 0.10, side * 0.165, low + 0.09))]
            tip, tilt, size, length = path[-1], 22 if k == "moto" else 26, 0.058, 0.40
        b.tube(path, 0.024, metal, 18)
        with b.at(Matrix.Translation(tip) @ turn(-90 + tilt, "Y")):
            b.lathe([(0.024, -0.01), (size * 0.92, 0.05), (size, 0.07), (size, length - 0.04), (size * 0.86, length), (size * 0.62, length + 0.004), (size * 0.62, length - 0.06), (0, length - 0.06)], STEEL if k != "moto_esportiva" else GLOSS, 40)
            b.cyl((0, 0, length - 0.07), (0, 0, length - 0.045), size * 1.03, GLOSS, seg=40)
            b.cyl((0, 0, 0.09), (0, 0, 0.12), size * 1.03, GLOSS, seg=40)

    def tank(self, seat):
        k = self.m["kind"]
        b = self.piece("Tanque")
        x1 = self.head.x - (0.075 if k != "moto_custom" else 0.10)
        top = {"moto": seat + 0.215, "moto_esportiva": seat + 0.20, "moto_custom": seat + 0.235, "moto_trail": seat + 0.13}[k]
        if k == "moto_custom":  # gota
            st = [(x1 - 0.60, top - 0.155, 0.030, 0.030, 2.2), (x1 - 0.55, top - 0.145, 0.075, 0.060, 2.2), (x1 - 0.38, top - 0.115, 0.135, 0.095, 2.3), (x1 - 0.18, top - 0.100, 0.158, 0.110, 2.4), (x1 - 0.06, top - 0.105, 0.135, 0.098, 2.4), (x1 + 0.0, top - 0.115, 0.07, 0.055, 2.2), (x1 + 0.012, top - 0.118, 0.03, 0.022, 2)]
        elif k == "moto_trail":
            st = [(x1 - 0.42, top - 0.13, 0.055, 0.05, 2.6), (x1 - 0.36, top - 0.12, 0.085, 0.085, 2.8), (x1 - 0.18, top - 0.115, 0.145, 0.120, 2.8), (x1 - 0.05, top - 0.12, 0.14, 0.11, 2.8), (x1 + 0.01, top - 0.13, 0.09, 0.07, 2.6)]
        else:  # musculoso, com encaixe dos joelhos
            st = [(x1 - 0.50, top - 0.180, 0.065, 0.045, 2.8), (x1 - 0.45, top - 0.165, 0.090, 0.080, 2.8), (x1 - 0.32, top - 0.135, 0.120, 0.120, 2.9), (x1 - 0.20, top - 0.125, 0.170, 0.125, 2.7), (x1 - 0.08, top - 0.130, 0.178, 0.115, 2.7), (x1 + 0.00, top - 0.145, 0.135, 0.085, 2.6), (x1 + 0.03, top - 0.155, 0.080, 0.045, 2.4)]
        loft(b, st, self.color, 48, 7)
        self.tank_top = top
        if k != "moto_custom":  # caixa do filtro, entre o tanque e o motor
            loft(b, [(x1 - 0.50, seat - 0.115, 0.07, 0.05, 4), (x1 - 0.42, seat - 0.125, 0.10, 0.085, 4), (x1 - 0.10, seat - 0.085, 0.105, 0.10, 4), (x1 - 0.02, seat - 0.05, 0.075, 0.06, 4)], BLACK)
        cap = Vector((x1 - 0.20, 0, top - (0.0 if k != "moto_custom" else -0.004)))
        b.cyl(cap + Vector((0, 0, -0.03)), cap + Vector((0, 0, 0.006)), 0.034, STEEL if k != "moto_custom" else CHROME, seg=32)
        for i in range(6):
            t = 2 * math.pi * i / 6
            b.cyl(cap + Vector((0.026 * math.cos(t), 0.026 * math.sin(t), 0.004)), cap + Vector((0.026 * math.cos(t), 0.026 * math.sin(t), 0.009)), 0.0035, DARK, seg=6)
        if k in ("moto", "moto_trail"):  # abas laterais do radiador
            z = top - 0.16
            wing = [(x1 - 0.20, z + 0.03), (x1 + 0.02, z + 0.06), (x1 + 0.12, z - 0.02), (x1 + 0.02, z - 0.14), (x1 - 0.12, z - 0.10)]
            panel(b, wing, 0.165 if k == "moto" else 0.14, 0.028, self.accent if k == "moto" else self.color)
        if "listras" in self.extras or self.o.get("second") and k != "moto":
            for s in (-1, 1):
                panel(b, [(x1 - 0.42, top - 0.15), (x1 - 0.22, top - 0.105), (x1 - 0.05, top - 0.11), (x1 - 0.06, top - 0.15), (x1 - 0.22, top - 0.155)], 0.158 if k != "moto_trail" else 0.142, 0.022, ("lataria", self.o.get("second") or "#F2F2EE"), 0.004, both=False) if s > 0 else None
            with b.at(Matrix.Scale(-1, 4, (0, 1, 0))):
                panel(b, [(x1 - 0.42, top - 0.15), (x1 - 0.22, top - 0.105), (x1 - 0.05, top - 0.11), (x1 - 0.06, top - 0.15), (x1 - 0.22, top - 0.155)], 0.158 if k != "moto_trail" else 0.142, 0.022, ("lataria", self.o.get("second") or "#F2F2EE"), 0.004, both=False)

    def seat(self, seat):
        k = self.m["kind"]
        b = self.piece("Banco")
        x1 = self.head.x - (0.48 if k != "moto_custom" else 0.62)
        xr = self.xr
        if k == "moto_custom":
            st = [(xr + 0.16, seat + 0.085, 0.085, 0.030, 3), (xr + 0.24, seat + 0.075, 0.125, 0.045, 3), (xr + 0.40, seat + 0.060, 0.135, 0.050, 3), (xr + 0.47, seat + 0.010, 0.155, 0.050, 3), (xr + 0.62, seat - 0.015, 0.170, 0.048, 3), (x1 - 0.06, seat + 0.005, 0.120, 0.050, 3), (x1 + 0.04, seat + 0.030, 0.060, 0.030, 2.6)]
        elif k == "moto_trail":
            st = [(xr + 0.02, seat + 0.045, 0.060, 0.018, 3), (xr + 0.12, seat + 0.035, 0.095, 0.035, 3), (xr + 0.50, seat - 0.005, 0.105, 0.045, 3), (x1 - 0.10, seat + 0.000, 0.085, 0.045, 3), (x1 + 0.10, seat + 0.055, 0.060, 0.030, 2.8)]
        elif k == "moto_esportiva":
            st = [(xr + 0.44, seat + 0.030, 0.10, 0.018, 3), (xr + 0.50, seat - 0.010, 0.145, 0.032, 3), (x1 - 0.14, seat - 0.015, 0.135, 0.034, 3), (x1 + 0.02, seat + 0.002, 0.075, 0.026, 2.8)]
        else:
            st = [(xr + 0.10, seat + 0.085, 0.060, 0.016, 3), (xr + 0.18, seat + 0.080, 0.110, 0.028, 3), (xr + 0.42, seat + 0.050, 0.130, 0.036, 3), (xr + 0.48, seat - 0.002, 0.150, 0.040, 3), (x1 - 0.12, seat - 0.010, 0.125, 0.040, 3), (x1 + 0.03, seat + 0.010, 0.070, 0.028, 2.8)]
        loft(b, st, LEATHER, 40, 6)

    def rear(self, seat):
        """Rabeta, lanterna, setas e placa."""
        m, k = self.m, self.m["kind"]
        b = self.piece("Rabeta")
        xr = self.xr
        if k == "moto_custom":
            self.fender(b, Vector((xr, 0, m["R"] + 0.02)), m["R"] + 0.045, m["tires"][1] * 0.66, (32, 178), self.color)
            end, z = xr - 0.30, m["R"] + 0.17
            with b.at(shift(end - 0.035, 0, z + 0.07)):
                loft(b, [(-0.03, 0, 0.035, 0.025, 3), (0.01, 0, 0.05, 0.036, 3), (0.05, 0.005, 0.045, 0.03, 3)], TAIL)
            self.plate(b, end - 0.045, z - 0.055, -14)
        else:
            lift = {"moto": 0.045, "moto_esportiva": 0.085, "moto_trail": 0.0}[k]
            tip = xr - (0.06 if k != "moto_trail" else 0.16)
            st = [(tip, seat + lift + 0.035, 0.028, 0.012, 2.8), (tip + 0.05, seat + lift + 0.022, 0.060, 0.030, 2.8), (xr + 0.20, seat + lift - 0.005, 0.105, 0.052, 3), (xr + 0.42, seat - 0.055 + lift * 0.4, 0.125, 0.058, 3), (xr + 0.56, seat - 0.085, 0.105, 0.045, 3)]
            loft(b, st, self.color, 40, 6)
            if k == "moto_esportiva":
                loft(b, [(xr + 0.10, seat + 0.115, 0.05, 0.012, 3), (xr + 0.24, seat + 0.105, 0.09, 0.030, 3), (xr + 0.42, seat + 0.080, 0.105, 0.035, 3), (xr + 0.47, seat + 0.055, 0.09, 0.02, 3)], self.accent if self.o.get("second") else LEATHER)
            with b.at(shift(tip + 0.004, 0, seat + lift + 0.030)):
                b.box(-0.012, 0.03, -0.045, 0.045, -0.010, 0.012, TAIL, 0.006)
                b.box(-0.014, 0.0, -0.036, 0.036, -0.002, 0.004, ("luz_vermelha", None))
            for s in (-1, 1):
                q = [Vector((tip + 0.09, s * 0.03, seat + lift - 0.02)), Vector((tip - 0.03, s * 0.03, seat + lift - 0.17))]
                b.cyl(*q, 0.008, BLACK, seg=10)
            self.plate(b, tip - 0.045, seat + lift - 0.20, -22)
            end, z = tip - 0.01, seat + lift - 0.115
            self.fender(b, Vector((xr, 0, m["R"])), m["R"] + 0.03, m["tires"][1] * 0.52, (62, 128), BLACK)
        for s in (-1, 1):
            e = Vector((end + 0.02, s * 0.04, z))
            b.cyl(e, e + Vector((0, s * 0.075, 0)), 0.006, BLACK, seg=10)
            with b.at(Matrix.Translation(e + Vector((0, s * 0.10, 0)))):
                loft(b, [(-0.024, 0, 0.016, 0.010, 2.4), (-0.018, 0, 0.022, 0.014, 2.6), (0.01, 0, 0.026, 0.017, 2.6), (0.035, 0, 0.008, 0.007, 2)], AMBER, 20, 3)

    def fairing(self):
        m = self.m
        b = self.piece("Carenagem")
        h = self.head
        # Bico, com as duas entradas de luz
        loft(b, [(h.x - 0.02, h.z - 0.035, 0.205, 0.090, 3), (h.x + 0.12, h.z - 0.045, 0.200, 0.115, 2.9), (h.x + 0.24, h.z - 0.075, 0.150, 0.095, 2.7), (h.x + 0.33, h.z - 0.110, 0.080, 0.055, 2.5), (h.x + 0.365, h.z - 0.128, 0.025, 0.018, 2.2)], self.color, 48, 6)
        for s in (1, -1):
            with b.at(Matrix.Scale(s, 4, (0, 1, 0))):
                eye = [(0.225, 0.118, -0.055), (0.300, 0.065, -0.088), (0.318, 0.045, -0.112), (0.255, 0.112, -0.098)]
                pts = [h + Vector((x + 0.012, y + 0.030, z)) for x, y, z in eye]
                b.add(pts, [(0, 1, 2, 3), (3, 2, 1, 0)], GLOSS)
                for a, c in ((0, 1), (1, 2)):
                    b.cyl(pts[a] + Vector((0.004, 0.003, -0.004)), pts[c] + Vector((0.004, 0.003, -0.004)), 0.007, LAMP, seg=8)
                e = h + Vector((0.10, 0.19, 0.02))  # retrovisor preso à carenagem
                b.tube([e, e + Vector((0.02, 0.07, 0.07))], 0.007, BLACK, 10)
                with b.at(Matrix.Translation(e + Vector((0.01, 0.12, 0.085)))):
                    loft(b, [(-0.03, 0, 0.055, 0.024, 3), (0.0, 0, 0.058, 0.026, 3), (0.05, -0.004, 0.03, 0.012, 2.6)], self.color, 28, 4)
                    b.box(-0.033, -0.030, -0.048, 0.048, -0.018, 0.018, ("cromado", "#C9D3DA"))
        # Bolha
        rows, cols = (3, 5) if b.low else (10, 21)
        pts, faces = [], []
        for i in range(rows):
            t = i / (rows - 1)
            x = h.x + 0.22 - 0.24 * t
            z = h.z + 0.02 + 0.175 * math.sin(t * math.pi / 2) * 0.95
            w = 0.120 + 0.030 * t - 0.055 * t**4
            for j in range(cols):
                u = -1 + 2 * j / (cols - 1)
                pts.append((x - 0.16 * abs(u) ** 2.4 * (0.6 + 0.4 * t), w * u * 1.15, z - 0.045 * abs(u) ** 2.2 - 0.02))
        for i in range(rows - 1):
            for j in range(cols - 1):
                a = i * cols + j
                faces += [(a, a + 1, a + cols + 1, a + cols)]
        b.add(pts, faces, ("vidro_escuro", None), smooth=True)
        # Laterais e quilha
        g, x = m["ground"], h.x
        side = [(x + 0.13, h.z - 0.05), (x + 0.15, h.z - 0.20), (x + 0.07, h.z - 0.36), (x + 0.0, g + 0.24), (x - 0.06, g + 0.08), (x - 0.28, g + 0.045), (x - 0.50, g + 0.055), (x - 0.57, g + 0.12), (x - 0.47, g + 0.25), (x - 0.37, h.z - 0.36), (x - 0.31, h.z - 0.19), (x - 0.12, h.z - 0.07)]
        panel(b, side, 0.180, 0.034, self.color, seg=120, rings=8)
        panel(b, [(x - 0.10, h.z - 0.24), (x + 0.0, h.z - 0.27), (x - 0.06, h.z - 0.40), (x - 0.18, h.z - 0.42), (x - 0.20, h.z - 0.33)], 0.209, 0.010, GLOSS)
        panel(b, [(x - 0.20, h.z - 0.44), (x - 0.10, h.z - 0.43), (x - 0.16, g + 0.16), (x - 0.34, g + 0.13), (x - 0.30, h.z - 0.52)], 0.209, 0.008, self.accent if self.o.get("second") else GLOSS)
        loft(b, [(x - 0.56, g + 0.045, 0.10, 0.020, 3), (x - 0.40, g + 0.035, 0.15, 0.035, 3), (x - 0.10, g + 0.055, 0.17, 0.045, 3), (x + 0.0, g + 0.11, 0.13, 0.045, 3), (x + 0.03, g + 0.14, 0.06, 0.02, 2.6)], self.accent, 36, 5)

    # -- scooter

    def scooter(self):
        m = self.m
        q, h, seat, g = self.quadro, self.head, m["seat"], m["ground"]
        xr = self.xr
        c = self.color
        q.cyl(h - self.axis * 0.32, h + self.axis * 0.02, 0.036, DARK, seg=24)
        q.tube([h - self.axis * 0.28, Vector((h.x - 0.10, 0, g + 0.09)), Vector((xr + 0.40, 0, g + 0.09)), Vector((xr + 0.10, 0, seat - 0.16))], 0.030, DARK, 16)
        # Escudo frontal: passa na frente do garfo e recua embaixo, para a roda caber
        b = self.piece("Escudo")
        tilt = math.tan(math.radians(m["rake"]))
        fork = lambda z: self.xf - (z - m["Rf"]) * tilt
        low, high = g + 0.10, h.z + 0.03
        line = curve([(low, fork(0.9) + 0.04), (0.36, self.xf - 0.29), (0.45, self.xf - 0.205), (0.53, fork(0.53) + 0.075), (0.68, fork(0.68) + 0.095), (high, fork(high) + 0.075)])
        wide = curve([(low, 0.150), (0.40, 0.165), (0.62, 0.215), (0.80, 0.215), (high, 0.150)])
        at = lambda y, z: Vector((float(line(z)) - 0.115 * min(1, abs(y) / float(wide(z))) ** 2.3, y, z))
        rows, cols = (7, 5) if b.low else (30, 25)
        pts, faces = [], []
        for i in range(rows):
            z = low + (high - low) * i / (rows - 1)
            for j in range(cols):
                pts.append(tuple(at(float(wide(z)) * (-1 + 2 * j / (cols - 1)), z)))
        n = len(pts)
        back = float(line(low)) - 0.10
        pts += [(min(p[0] - 0.02, max(back - (p[2] - low) * tilt * 0.85, p[0] - 0.24)), p[1] * 0.965, p[2]) for p in pts]
        for i in range(rows - 1):
            for j in range(cols - 1):
                a = i * cols + j
                faces += [(a, a + 1, a + cols + 1, a + cols), (n + a, n + a + cols, n + a + cols + 1, n + a + 1)]
            for j, f in ((0, 1), (cols - 1, 0)):
                a = i * cols + j
                w = (a, a + cols, n + a + cols, n + a)
                faces.append(w if f else w[::-1])
        for i, f in ((0, 1), (rows - 1, 0)):
            for j in range(cols - 1):
                a = i * cols + j
                w = (a, n + a, n + a + 1, a + 1)
                faces.append(w if f else w[::-1])
        b.add(pts, faces, c, smooth=True)
        for s in (1, -1):
            for y0, y1, mat in ((0.030, 0.135, LAMP), (0.142, 0.180, AMBER)):
                grid = [at(s * (y0 + (y1 - y0) * a / 6), h.z - 0.215 + 0.052 * e + 0.018 * a / 6) + Vector((0.006, 0, 0)) for e in (0, 1) for a in range(7)]
                b.add(grid, [q for a in range(6) for q in ((a, a + 1, a + 8, a + 7), (a + 7, a + 8, a + 1, a))], mat)
        with b.at(Matrix.Translation(at(1e-4, h.z - 0.09) + Vector((0.004, 0, 0))) @ turn(90, "Y")):
            b.cyl((0, 0, -0.01), (0, 0, 0.005), 0.026, CHROME, seg=28)
        # Assoalho com friso
        f = self.piece("Assoalho")
        loft(f, [(xr + 0.42, g + 0.10, 0.12, 0.05, 5), (xr + 0.50, g + 0.10, 0.165, 0.055, 5), (h.x - 0.10, g + 0.10, 0.165, 0.055, 5), (h.x + 0.04, g + 0.11, 0.145, 0.05, 5)], c)
        f.box(xr + 0.52, h.x - 0.10, -0.150, 0.150, g + 0.150, g + 0.162, RUBBER, 0.004)
        for i in range(6):
            y = -0.115 + 0.046 * i
            f.box(xr + 0.53, h.x - 0.11, y - 0.008, y + 0.008, g + 0.160, g + 0.167, RUBBER, 0.002)
        # Corpo traseiro e banco
        t = self.piece("Corpo")
        loft(t, [(xr - 0.24, seat - 0.075, 0.035, 0.022, 2.6), (xr - 0.18, seat - 0.095, 0.095, 0.060, 2.7), (xr + 0.05, seat - 0.150, 0.160, 0.115, 2.8), (xr + 0.30, seat - 0.230, 0.165, 0.190, 3.0), (xr + 0.45, seat - 0.300, 0.135, 0.260, 3.2), (xr + 0.52, seat - 0.340, 0.085, 0.250, 3.2)], c, 48, 7)
        with t.at(shift(xr - 0.235, 0, seat - 0.075)):
            t.box(-0.02, 0.05, -0.065, 0.065, -0.018, 0.022, TAIL, 0.012)
            t.box(-0.022, -0.01, -0.05, 0.05, 0.0, 0.006, ("luz_vermelha", None))
        self.plate(t, xr - 0.285, seat - 0.23, -16)
        t.box(xr - 0.28, xr - 0.10, -0.012, 0.012, seat - 0.20, seat - 0.12, BLACK, 0.004)
        for s in (-1, 1):
            t.tube([Vector((xr + 0.12, s * 0.14, seat - 0.03)), Vector((xr - 0.20, s * 0.13, seat + 0.03)), Vector((xr - 0.26, s * 0.05, seat + 0.04))], 0.012, STEEL, 14)
        t.cyl((xr - 0.26, -0.05, seat + 0.04), (xr - 0.26, 0.05, seat + 0.04), 0.012, STEEL)
        z = self.piece("Banco")
        loft(z, [(xr - 0.16, seat + 0.020, 0.075, 0.022, 3), (xr - 0.08, seat + 0.028, 0.125, 0.042, 3), (xr + 0.14, seat + 0.012, 0.145, 0.046, 3), (xr + 0.24, seat - 0.018, 0.150, 0.046, 3), (xr + 0.42, seat - 0.030, 0.125, 0.042, 3), (xr + 0.50, seat - 0.035, 0.070, 0.026, 2.8)], LEATHER, 40, 6)
        # Motor na balança
        e = self.piece("Motor", Matrix.Translation((xr + 0.30, 0, m["R"] + 0.02)))
        loft(e, [(xr - 0.07, m["R"], 0.035, 0.055, 3), (xr + 0.0, m["R"], 0.040, 0.072, 3), (xr + 0.26, m["R"] + 0.01, 0.045, 0.080, 3), (xr + 0.38, m["R"] + 0.02, 0.040, 0.055, 3)], DARK)
        e.verts = [v + Vector((0, 0.125, 0)) for v in e.verts]
        for i in range(9):
            e.box(xr + 0.20 + i * 0.013, xr + 0.206 + i * 0.013, -0.07, 0.08, m["R"] - 0.05, m["R"] + 0.09, STEEL)
        self.shock(e, Vector((xr, 0.14, m["R"] + 0.05)), Vector((xr + 0.05, 0.13, seat - 0.16)))
        e.tube([Vector((xr + 0.26, -0.05, m["R"] - 0.02)), Vector((xr + 0.20, -0.12, m["R"] - 0.06)), Vector((xr + 0.12, -0.13, m["R"] + 0.0))], 0.016, STEEL, 14)
        with e.at(shift(xr + 0.14, -0.135, m["R"] + 0.005) @ turn(-90 + 10, "Y")):
            e.lathe([(0.016, -0.01), (0.048, 0.02), (0.052, 0.05), (0.052, 0.30), (0.042, 0.33), (0.022, 0.332), (0.022, 0.30)], GLOSS, 32)
            e.box(-0.053, 0.0, -0.056, -0.044, 0.05, 0.27, CHROME, 0.004)
        # Capa do guidão
        d = self.piece("Direcao", self.steer)
        top = h + self.axis * 0.06
        with d.at(Matrix.Translation(top)):
            loft(d, [(-0.10, 0.055, 0.10, 0.030, 3), (-0.03, 0.050, 0.150, 0.050, 3), (0.05, 0.030, 0.120, 0.050, 2.8), (0.10, 0.010, 0.050, 0.022, 2.4)], c, 40, 5)
            with d.at(shift(-0.055, 0, 0.098) @ turn(-24, "Y")):
                d.box(-0.045, 0.045, -0.07, 0.07, -0.01, 0.004, GLOSS, 0.008)
                d.box(-0.034, 0.034, -0.055, 0.055, 0.003, 0.0055, ("luz_azul", "#16324A"))
        self.fender(self.piece("Paralama"), Vector((xr, 0, m["R"])), m["R"] + 0.025, m["tires"][1] * 0.6, (75, 172), BLACK)

    # -- acessórios

    def x_bau(self):
        b = self.piece("Bau")
        x, z = self.xr - 0.13, self.m["seat"] + (0.15 if self.m["kind"] != "moto_custom" else 0.16)
        b.box(x - 0.10, x + 0.16, -0.10, 0.10, z - 0.05, z - 0.03, DARK, 0.006)
        loft(b, [(x - 0.20, z + 0.12, 0.17, 0.10, 5), (x - 0.16, z + 0.12, 0.215, 0.145, 5), (x + 0.12, z + 0.12, 0.215, 0.145, 5), (x + 0.17, z + 0.12, 0.17, 0.10, 5)], GLOSS)
        b.box(x - 0.205, x - 0.185, -0.12, 0.12, z + 0.10, z + 0.14, TAIL, 0.006)
        for y in (-0.08, 0.08):
            b.tube([(x + 0.10, y, z - 0.04), (self.xr + 0.25, y, self.m["seat"] - 0.02)], 0.009, DARK, 10)

    def x_alforje(self):
        b = self.piece("Alforjes")
        x, z = self.xr + 0.04, self.m["R"] + 0.20
        for s in (-1, 1):
            y = s * (self.m["tires"][1] / 2 + 0.20)
            b.box(x - 0.21, x + 0.21, y - 0.075, y + 0.075, z - 0.13, z + 0.12, LEATHER, 0.035)
            b.box(x - 0.215, x + 0.215, y - 0.082, y + 0.082, z + 0.06, z + 0.14, LEATHER, 0.03)
            for dx in (-0.11, 0.11):
                b.box(x + dx - 0.014, x + dx + 0.014, y + s * 0.070, y + s * 0.086, z - 0.05, z + 0.12, ("couro", "#3A2618"), 0.004)
                b.box(x + dx - 0.02, x + dx + 0.02, y + s * 0.084, y + s * 0.092, z - 0.005, z + 0.025, CHROME, 0.003)

    def x_para_brisa(self):
        b = self.piece("ParaBrisa", self.steer, "Direcao")
        top = self.head + self.axis * 0.10
        rows, cols, pts, faces = 9, 19, [], []
        for i in range(rows):
            t = i / (rows - 1)
            w = 0.19 * (1 - 0.35 * t**3)
            for j in range(cols):
                u = -1 + 2 * j / (cols - 1)
                pts.append((top.x + 0.17 - 0.16 * t - 0.09 * u * u, w * u, top.z + 0.40 * t - 0.05 * abs(u) ** 3))
        for i in range(rows - 1):
            for j in range(cols - 1):
                a = i * cols + j
                faces.append((a, a + 1, a + cols + 1, a + cols))
        b.add(pts, faces, ("vidro", None), smooth=True)

    def x_protetor_motor(self):
        b = self.piece("ProtetorMotor")
        x, g = self.head.x - 0.12, self.m["ground"]
        for s in (-1, 1):
            b.tube([(x, s * 0.06, self.head.z - 0.22), (x + 0.05, s * 0.29, self.head.z - 0.30), (x + 0.02, s * 0.29, g + 0.22), (x - 0.05, s * 0.10, g + 0.10)], 0.014, CHROME if self.m["kind"] == "moto_custom" else BLACK, 16)

    def x_sissy_bar(self):
        b = self.piece("SissyBar")
        x, z = self.xr + 0.12, self.m["seat"]
        b.tube([(x + 0.03, -0.10, z - 0.05), (x - 0.08, -0.09, z + 0.42), (x - 0.08, 0.09, z + 0.42), (x + 0.03, 0.10, z - 0.05)], 0.011, CHROME, 16)
        with b.at(shift(x - 0.045, 0, z + 0.30) @ turn(-13, "Y")):
            b.box(-0.02, 0.03, -0.085, 0.085, -0.08, 0.08, LEATHER, 0.02)

    def x_protetor_mao(self):
        b = self.piece("ProtetorMao", self.steer, "Direcao")
        half, back, rise = self.m["bar"]
        c = self.head + self.axis * 0.05 + Vector((back - 0.06, 0, rise))
        panel(b, [(c.x + 0.03, c.z + 0.045), (c.x + 0.10, c.z + 0.02), (c.x + 0.10, c.z - 0.03), (c.x + 0.03, c.z - 0.06)], half - 0.06, 0.02, self.color)
        for s in (-1, 1):
            with b.at(shift(c.x + 0.075, s * (half - 0.09), c.z) @ turn(0, "Y")):
                loft(b, [(-0.012, 0, 0.085, 0.045, 3.5), (0.006, 0.0, 0.10, 0.055, 3.5), (0.014, 0, 0.07, 0.035, 3)], self.color, 32, 4)

    def x_listras(self):
        pass  # vai junto com o tanque

