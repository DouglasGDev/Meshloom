"""Cabelo em fios de verdade (Curves), com penteados, texturas e física.

O penteado cresce a partir do couro cabeludo: algumas centenas de fios-guia seguem o pente, a
gravidade e a colisão com cabeça, ombro e roupa; milhares de fios copiam os guias vizinhos e
ganham mecha, onda ou cacho. Na física só os guias são simulados (Hair Dynamics, do próprio
Blender) e os fios acompanham, senão nenhum quadro andaria.
"""

import math
import os

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

GUIDE_POINTS = 14
# wave: amplitude (m), passo (m); clump: quanto a mecha fecha; frizz (m)
TEXTURES = {
    "liso": {"amp": 0.0014, "pitch": 0.16, "clump": 0.34, "size": 15, "frizz": 0.0008, "count": 15000},
    "ondulado": {"amp": 0.0085, "pitch": 0.085, "clump": 0.72, "size": 34, "frizz": 0.0014, "count": 14000},
    "cacheado": {"amp": 0.0110, "pitch": 0.040, "clump": 0.86, "size": 30, "frizz": 0.0020, "count": 9000},
    "crespo": {"amp": 0.0042, "pitch": 0.013, "clump": 0.60, "size": 9, "frizz": 0.0022, "count": 9000},
}
# cut: altura em que a ponta termina; len: comprimento (topo, lado, nuca) quando não há corte.
STYLES = {
    "raspado": {"len": (0.006, 0.004, 0.004), "lift": 1.0, "comb": "frente", "text": "liso"},
    "curto": {"len": (0.045, 0.022, 0.020), "lift": 0.55, "comb": "frente", "text": "liso"},
    "degrade": {"len": (0.055, 0.007, 0.005), "lift": 0.7, "comb": "frente", "text": "liso"},
    "social": {"len": (0.075, 0.030, 0.022), "lift": 0.45, "comb": "lado", "part": 0.035, "text": "liso"},
    "topete": {"len": (0.080, 0.020, 0.016), "lift": 1.0, "comb": "tras", "text": "liso", "hold": 0.45},
    "penteado_para_tras": {"len": (0.12, 0.07, 0.05), "lift": 0.35, "comb": "tras", "text": "liso"},
    "baguncado": {"len": (0.075, 0.045, 0.035), "lift": 0.8, "comb": "solto", "text": "ondulado"},
    "moicano": {"len": (0.10, 0.004, 0.004), "lift": 2.2, "comb": "cima", "text": "liso", "mohawk": True, "hold": 0.95},
    "black_power": {"len": (0.095, 0.085, 0.075), "lift": 4.0, "comb": "cima", "text": "crespo", "hold": 1.0},
    "crespo_curto": {"len": (0.030, 0.016, 0.014), "lift": 4.0, "comb": "cima", "text": "crespo", "hold": 1.0},
    "chanel": {"cut": "queixo", "part": 0.03, "lift": 0.45, "comb": "lados", "text": "liso"},
    "chanel_franja": {"cut": "queixo", "part": 0.0, "lift": 0.4, "comb": "lados", "bangs": True, "text": "liso"},
    "medio": {"cut": "ombro", "part": 0.03, "lift": 0.5, "comb": "lados", "text": "liso"},
    "longo": {"cut": "peito", "part": 0.0, "lift": 0.45, "comb": "lados", "text": "liso"},
    "longo_franja": {"cut": "peito", "part": 0.0, "lift": 0.45, "comb": "lados", "bangs": True, "text": "liso"},
    "muito_longo": {"cut": "cintura", "part": 0.03, "lift": 0.45, "comb": "lados", "text": "liso"},
    "dreads": {"cut": "peito", "part": 0.0, "lift": 0.7, "comb": "lados", "text": "crespo", "dread": True},
    "rabo_de_cavalo": {"tie": "alto", "tail": "solto", "tail_len": 0.36, "text": "liso"},
    "rabo_baixo": {"tie": "baixo", "tail": "solto", "tail_len": 0.30, "text": "liso"},
    "coque": {"tie": "coque", "tail": "coque", "text": "liso"},
    "tranca": {"tie": "baixo", "tail": "tranca", "tail_len": 0.42, "text": "liso"},
    "tranca_dupla": {"tie": "dupla", "tail": "tranca", "tail_len": 0.34, "text": "liso"},
}


def _smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


class Collider:
    """Distância com sinal até pele e roupa, com a normal de fora."""

    def __init__(self, meshes):
        points, tris, start = [], [], 0
        for p, t in meshes:
            points.append(p)
            tris.append(t + start)
            start += len(p)
        self.tree = BVHTree.FromPolygons(np.concatenate(points).tolist(), np.concatenate(tris).tolist())

    def nearest(self, points):
        find = self.tree.find_nearest
        loc, nor = np.empty_like(points), np.empty_like(points)
        for i, p in enumerate(points.tolist()):
            a, n, _, _ = find(p)
            loc[i], nor[i] = a, n
        return loc, nor, ((points - loc) * nor).sum(1)

    def push(self, points, margin):
        loc, nor, dist = self.nearest(points)
        inside = dist < margin
        points[inside] = loc[inside] + nor[inside] * np.broadcast_to(margin, dist.shape)[inside][:, None]
        return points


def _resample(curves, lengths, count):
    """Cada curva cortada em lengths e com count pontos espaçados por igual."""
    seg = np.linalg.norm(np.diff(curves, axis=1), axis=2)
    acc = np.concatenate([np.zeros((len(curves), 1)), np.cumsum(seg, 1)], 1)
    target = np.linspace(0, 1, count)[None] * np.minimum(lengths, acc[:, -1])[:, None]
    n = curves.shape[1]
    # np.searchsorted por linha, com as linhas empilhadas em faixas que não se cruzam.
    big = acc[:, -1].max() + 1.0
    shift = np.arange(len(curves))[:, None] * big
    k = np.searchsorted((acc + shift).ravel(), (target + shift).ravel(), side="right").reshape(target.shape)
    k = np.clip(k - np.arange(len(curves))[:, None] * n, 1, n - 1)
    row = np.arange(len(curves))[:, None]
    a, b = acc[row, k - 1], acc[row, k]
    f = np.clip((target - a) / np.maximum(b - a, 1e-9), 0, 1)[..., None]
    return curves[row, k - 1] * (1 - f) + curves[row, k] * f


def _hairline(head, points):
    """1 onde a cabeça tem cabelo: tira a costeleta comprida e a nuca baixa da máscara."""
    u = (points - head["center"]) / head["radius"]
    front = -u[:, 1]
    floor = np.where(front > 0.42, head["eye"] + 0.030, np.where(front > 0.12, head["eye"] - 0.012, np.where(front > -0.25, head["eye"] + 0.004, head["chin"] + 0.052)))
    return _smooth(points[:, 2], floor - 0.004, floor + 0.010)


def scalp_mask(head):
    """Quanto cada vértice da pele aparece por baixo do cabelo, para pintar a raiz."""
    return _smooth(head["scalp"], 0.45, 0.95) * _hairline(head, head["v"])


def _roots(head, count, rng):
    tri, v, weight = head["tris"], head["v"], head["scalp"]
    a, b, c = v[tri[:, 0]], v[tri[:, 1]], v[tri[:, 2]]
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1) * (weight[tri].max(1) > 0.02)
    pick = rng.choice(len(tri), int(count * 1.6), p=area / area.sum())
    r1, r2 = np.sqrt(rng.random(len(pick))), rng.random(len(pick))
    bary = np.stack([1 - r1, r1 * (1 - r2), r1 * r2], 1)
    t = tri[pick]
    root = (v[t] * bary[:, :, None]).sum(1)
    normal = _unit((head["n"][t] * bary[:, :, None]).sum(1))
    w = (weight[t] * bary).sum(1)
    w = w * _hairline(head, root)
    keep = w > 0.32 + rng.random(len(w)) * 0.36  # a linha do cabelo rareia, não corta reto
    return root[keep][:count], normal[keep][:count], w[keep][:count]


def _grow(root, normal, style, head, collider, rng, reach, steps):
    """Fios-guia soltos: pente perto da cabeça, gravidade longe dela."""
    c, r = head["center"], head["radius"]
    part = style.get("part", 0.0)
    side = np.where(root[:, 0] - part >= 0, 1.0, -1.0)
    u = (root - c) / r
    bangs = style.get("bangs") and True
    front = (u[:, 1] < -0.50) & (np.abs(u[:, 0]) < 0.62) & bool(bangs)
    kind = style["comb"]
    n = len(root)
    comb = np.zeros((n, 3))
    if kind == "frente":
        comb[:] = (0, -1.0, -0.25)
        comb[np.abs(u[:, 0]) > 0.62] = (0, 0.15, -1.0)
        comb[u[:, 1] > 0.35] = (0, 0.1, -1.0)
    elif kind == "tras":
        comb[:] = (0, 1.0, -0.1)
        comb[np.abs(u[:, 0]) > 0.7] = (0, 0.8, -0.8)
    elif kind == "lado":
        comb[:, 0], comb[:, 1], comb[:, 2] = -np.sign(part or 1.0) * 1.0, -0.15, -0.1
        comb[root[:, 0] * np.sign(part or 1.0) > abs(part), 0] *= -1
        comb[np.abs(u[:, 0]) > 0.7] = (0, 0.25, -1.0)
        comb[u[:, 1] > 0.45] = (0, 0.1, -1.0)
    elif kind == "solto":
        comb = _unit(rng.normal(0, 1, (n, 3)) + (0, -0.5, 0.1))
    elif kind == "lados":
        comb[:, 0], comb[:, 1], comb[:, 2] = side, 0.50, -0.35
        behind = _smooth(u[:, 1], -0.05, 0.45)[:, None]
        comb = comb * (1 - behind) + np.stack([u[:, 0] * 0.5, np.full(n, 0.25), np.full(n, -1.0)], 1) * behind
        comb[front] = (0, -1.0, -0.6)
    out = np.empty((n, steps, 3))
    out[:, 0] = root
    step = (reach / (steps - 1))[:, None]
    hold = style.get("hold", 0.0)
    volume = 0.004 + 0.012 * rng.random(n) * min(1.0, style["lift"])
    d = _unit(normal * style["lift"] + comb * (0.0 if kind == "cima" else 0.7))
    p = root.copy()
    for k in range(1, steps):
        loc, nor, dist = collider.nearest(p)
        near = np.exp(-np.maximum(dist, 0) / 0.035)[:, None]
        if kind == "cima":
            target = d
        else:
            if kind == "lados":
                # Passou da têmpora, o pente vira para baixo; senão o cabelo abre como tenda.
                low = _smooth(np.abs(p[:, 0] - c[0]) / r[0], 0.55, 0.95)[:, None]
                comb_now = comb * (1 - low) + np.stack([side * 0.05, np.full(n, 0.22), np.full(n, -1.0)], 1) * low
            else:
                comb_now = comb
            tangent = comb_now - nor * (comb_now * nor).sum(1, keepdims=True) * near
            pull = _smooth(np.full(n, k / steps), 0.0, 0.35)[:, None] * (1 - hold)
            target = _unit(tangent * near * 0.9 + np.array([0, 0, -1.0]) * (1.15 - near * 0.55) * pull + d * (0.25 + hold))
            if kind == "lados":
                # O que cai por dentro do rosto abre para o lado e para trás.
                target -= nor * (np.clip((dist - 0.012) / 0.05, 0, 1) * 0.55 * (1 - 0.6 * (nor[:, 2] > 0.5)))[:, None]
                # No ombro o cabelo escolhe costas ou peito; por cima do braço vira capa.
                wide = np.clip((np.abs(p[:, 0]) - 1.25 * r[0]) / (0.5 * r[0]), 0, 1) * _smooth(-p[:, 2], -head["shoulder"] - 0.10, -head["shoulder"] - 0.02)
                target[:, 0] -= np.sign(p[:, 0]) * wide * 1.3
                target[:, 1] += np.where(p[:, 1] > c[1] + 0.02, 0.5, -0.5) * wide
                q = (p - c) / r
                face = (q[:, 1] < -0.15) & (np.abs(q[:, 0]) < 0.95) & (q[:, 2] < 0.45) & (q[:, 2] > -4.0) & ~front
                target[face] += np.stack([side * 1.1, np.full(n, 0.75), np.zeros(n)], 1)[face]
                target = _unit(target)
        d = _unit(d * 0.55 + target * 0.45)
        p = p + d * step
        room = volume * min(1.0, k / 4)
        p = collider.push(p, room)
        out[:, k] = p
    return out, side, front


def _tail_axis(kind, tie, length, collider, steps, out_dir):
    """Linha central do rabo ou da trança: sai para fora e cai com peso."""
    d, p, line = _unit(np.array(out_dir, float)), np.array(tie, float), [np.array(tie, float)]
    for k in range(1, steps):
        d = _unit(d * 0.62 + np.array([0, 0.02, -1.0]) * 0.38)
        p = collider.push((p + d * length / (steps - 1))[None], 0.028)[0]
        line.append(p.copy())
    return np.array(line)


def _frames(line):
    tangent = _unit(np.gradient(line, axis=0))
    ref = np.array([1.0, 0, 0])
    a = _unit(ref - tangent * (tangent @ ref)[:, None])
    return tangent, a, np.cross(tangent, a)


def _tied(root, style, head, collider, rng):
    c, r = head["center"], head["radius"]
    spots = {
        "alto": [((0, 0.93, 0.62), (0, 1.0, 0.35))],
        "baixo": [((0, 1.0, -0.42), (0, 1.0, -0.4))],
        "coque": [((0, 0.93, 0.50), (0, 1.0, 0.4))],
        "dupla": [((0.86, 0.42, -0.55), (0.8, 0.5, -0.5)), ((-0.86, 0.42, -0.55), (-0.8, 0.5, -0.5))],
    }[style["tie"]]
    ties, outs = [], []
    for spot, out in spots:
        loc, nor, _ = collider.nearest((c + np.array(spot) * r * 1.02)[None])
        ties.append(loc[0] + nor[0] * 0.016)
        outs.append(_unit(nor[0] * 0.8 + np.array(out) * 0.5))
    which = np.zeros(len(root), int) if len(ties) == 1 else (root[:, 0] < 0).astype(int)
    tie = np.array(ties)[which]
    # Do couro até o elástico, colado na cabeça.
    lead = 12
    head_part = np.empty((len(root), lead, 3))
    height = 0.003 + 0.004 * rng.random(len(root))
    for k in range(lead):
        t = k / (lead - 1)
        p = root * (1 - t) + tie * t
        if 0 < k < lead - 1:
            bulge = _unit(p - c) * r
            p = collider.push(c + bulge * 1.25, 0.0) if k < lead - 2 else p
            loc, nor, _ = collider.nearest(p)
            p = loc + nor * (height * min(1.0, k / 2) + 0.012 * t**3)[:, None]
        head_part[:, k] = p
    # Suaviza: a projeção na cabeça deixa quinas.
    for _ in range(3):
        head_part[:, 1:-1] = head_part[:, 1:-1] * 0.5 + (head_part[:, :-2] + head_part[:, 2:]) * 0.25
    angle = rng.random(len(root)) * 2 * math.pi
    spread = np.sqrt(rng.random(len(root)))
    if style["tail"] == "coque":
        m = 46
        t = np.linspace(0, 1, m)[None]
        ball = np.array(ties[0]) + outs[0] * 0.030
        axis = outs[0]
        ax = _unit(np.cross(axis, [1.0, 0, 0]))
        ay = np.cross(axis, ax)
        ring = (0.034 - 0.012 * rng.random(len(root)))[:, None]
        tube = 0.014 * spread[:, None]
        turn = angle[:, None] + t * 2 * math.pi * 1.6
        minor = angle[:, None] * 3 + t * 2 * math.pi * 1.1
        rad = ring * (0.72 + 0.28 * np.sin(math.pi * np.clip(t * 1.1, 0, 1))) + tube * np.cos(minor)
        lift = tube * np.sin(minor) + 0.016 * np.sin(minor * 0.5)
        tail = ball + ax * (rad * np.cos(turn))[..., None] + ay * (rad * np.sin(turn))[..., None] + axis * lift[..., None]
        fade = _smooth(t, 0.0, 0.10)[..., None]
        tail = tie[:, None] * (1 - fade) + tail * fade
        return np.concatenate([head_part, tail[:, 1:]], 1), lead, None, which
    m = 40
    lines = [_tail_axis(style["tail"], q, style["tail_len"], collider, m, o) for q, o in zip(ties, outs)]
    frames = [_frames(line) for line in lines]
    t = np.linspace(0, 1, m)
    tail = np.empty((len(root), m, 3))
    for j, line in enumerate(lines):
        mine = which == j
        tan, a, b = frames[j]
        ang, spr = angle[mine][:, None], spread[mine][:, None]
        if style["tail"] == "tranca":
            strand = rng.integers(0, 3, mine.sum())[:, None]
            phase = t[None] * style["tail_len"] / 0.058 * 2 * math.pi + strand * 2 * math.pi / 3
            wide = 0.0150 * (1 - 0.45 * t)[None]
            x = wide * np.sin(phase) + wide * 0.62 * spr * np.cos(ang + phase * 0.5)
            y = wide * 0.55 * np.sin(2 * phase) + wide * 0.62 * spr * np.sin(ang + phase * 0.5)
            loose = _smooth(t, 0.90, 1.0)[None]
            x = x * (1 - loose) + 0.016 * spr * np.cos(ang) * loose * 1.3
            y = y * (1 - loose) + 0.016 * spr * np.sin(ang) * loose * 1.3
        else:
            body = (0.007 + 0.030 * _smooth(t, 0.0, 0.35) * (1 - 0.35 * _smooth(t, 0.6, 1.0)))[None]
            x, y = body * spr * np.cos(ang), body * spr * np.sin(ang) * 0.75
        start = _smooth(t, 0.0, 0.06)[None]
        tail[mine] = line[None] + a[None] * (x * start)[..., None] + b[None] * (y * start)[..., None]
    if style["tail"] == "solto":
        shorter = 1 - 0.22 * rng.random(len(root)) ** 2
        seg = np.linalg.norm(np.diff(tail, axis=1), axis=2).sum(1)
        tail = _resample(tail, seg * shorter, m)
    return np.concatenate([head_part, tail[:, 1:]], 1), lead, lines, which


def groom(style_name, texture, head, garments, seed, length=1.0):
    """Fios (N, K, 3) na pose de descanso, guias da física e quem segue quem. Tudo em metros."""
    style = STYLES[style_name]
    tex = TEXTURES[texture or style["text"]]
    if texture is None and style_name in ("raspado", "curto", "degrade", "social", "topete"):
        tex = {**tex, "size": 12}
    rng = np.random.default_rng(seed + 11)
    collider = Collider([(head["v"], head["tris"])] + garments)
    scale = head["radius"][0] / 0.078
    if style.get("tie"):
        root, normal, _ = _roots(head, tex["count"], rng)
        curves, lead, lines, which = _tied(root, {**style, "tail_len": style.get("tail_len", 0.3) * length * scale}, head, collider, rng)
        k = curves.shape[1]
        if lines is None:
            guides, index, weight, t, follow = None, None, None, None, None
        else:
            # Um feixe de guias por rabo, em volta da linha central.
            ring = [(0.0, 0.0)] + [(math.cos(a) * 0.010, math.sin(a) * 0.010) for a in np.linspace(0, 2 * math.pi, 6)[:-1]]
            pick = np.linspace(0, lines[0].shape[0] - 1, GUIDE_POINTS).round().astype(int)
            guides = []
            for line in lines:
                _, a, b = _frames(line)
                open_ = _smooth(np.linspace(0, 1, len(line)), 0, 0.2)[:, None]
                guides += [(line + (a * x + b * y) * open_)[pick] for x, y in ring]
            guides = np.array(guides)
            m = len(ring)
            tail0 = curves[:, -1]
            dist = np.linalg.norm(tail0[:, None] - guides[:, -1][None], axis=2)
            dist[np.arange(len(guides))[None] // m != which[:, None]] += 10
            index = np.argsort(dist, 1)[:, :3]
            near = 1 / (np.take_along_axis(dist, index, 1) + 0.004)
            weight = near / near.sum(1, keepdims=True)
            t = np.concatenate([np.zeros(lead), np.linspace(0, 1, k - lead + 1)[1:]])
        amp_at = np.concatenate([np.zeros(lead), np.linspace(0, 1, k - lead + 1)[1:] ** 0.6 * (0.12 if style["tail"] in ("tranca", "coque") else 1.0)])
        curves = _texture(curves, tex, rng, amp_at, clump=0.0 if style["tail"] != "solto" else 0.5)
        return _result(curves, guides, index, weight, t, tex, style)

    # Guias espalhados por igual no couro.
    candidates, cn, _ = _roots(head, 2600, rng)
    chosen = [int(np.argmax(candidates[:, 2]))]
    gap = np.linalg.norm(candidates - candidates[chosen[0]], axis=1)
    for _ in range(259):
        chosen.append(int(gap.argmax()))
        gap = np.minimum(gap, np.linalg.norm(candidates - candidates[chosen[-1]], axis=1))
    g_root, g_normal = candidates[chosen], cn[chosen]
    c, r = head["center"], head["radius"]
    u = (g_root - c) / r
    if "cut" in style:
        level = {"queixo": head["chin"] + 0.018, "ombro": head["shoulder"] + 0.045 * scale, "peito": head["shoulder"] - 0.13 * scale, "cintura": head["shoulder"] - 0.33 * scale}[style["cut"]]
        level -= (length - 1.0) * 0.25
        reach = np.full(len(g_root), (g_root[:, 2].max() - level) * 1.25 + 0.05)
    else:
        top, side, back = (x * scale * length for x in style["len"])
        up = _smooth(u[:, 2], 0.25, 0.68)
        reach = top * up + (1 - up) * np.where(u[:, 1] > 0.2, back, side)
        if style.get("mohawk"):
            up = (1 - _smooth(np.abs(u[:, 0]), 0.16, 0.30)) * _smooth(u[:, 2] + np.maximum(u[:, 1], 0) * 0.9, 0.2, 0.5)
            reach = top * up + (1 - up) * side
    steps = 30 if "cut" in style else 12
    curves, side, front = _grow(g_root, g_normal, style, head, collider, rng, reach, steps)
    if "cut" in style:
        limit = np.full(len(curves), level)
        limit[front] = head["eye"] + 0.026 * scale
        seg = np.concatenate([np.zeros((len(curves), 1)), np.cumsum(np.linalg.norm(np.diff(curves, axis=1), axis=2), 1)], 1)
        below = curves[:, :, 2] < limit[:, None]
        below[:, 0] = False
        first = np.where(below.any(1), below.argmax(1), curves.shape[1] - 1)
        reach = np.maximum(seg[np.arange(len(seg)), first], 0.03)
    guides = _resample(curves, reach, GUIDE_POINTS)
    g_len = np.minimum(reach, np.linalg.norm(np.diff(curves, axis=1), axis=2).sum(1))

    count = tex["count"]
    if style_name in ("raspado", "crespo_curto", "degrade", "moicano"):
        count = 20000
    root, normal, density = _roots(head, count, rng)
    # A risca do cabelo treme uns milímetros; reta demais parece costura.
    s = np.where(root[:, 0] - style.get("part", 0.0) + rng.normal(0, 0.0025, len(root)) >= 0, 1.0, -1.0)
    ru = (root - c) / r
    blur = rng.normal(0, 0.07, (2, len(root)))  # franja e laterais se misturam na divisa
    rf = (ru[:, 1] + blur[0] < -0.58) & (np.abs(ru[:, 0]) + blur[1] < 0.62) & bool(style.get("bangs"))
    dist = np.linalg.norm(root[:, None] - g_root[None], axis=2)
    if style["comb"] in ("lados", "lado"):
        dist[(s[:, None] != side[None]) & (ru[:, 1] < 0.15)[:, None]] += 0.05
    if style.get("bangs"):
        dist[rf[:, None] != front[None]] += 0.05
    index = np.argsort(dist, 1)[:, :3]
    near = 1 / (np.take_along_axis(dist, index, 1) + 0.002) ** 2
    weight = near / near.sum(1, keepdims=True)
    longest = float(np.quantile(g_len, 0.95))
    k = int(np.clip(longest / (tex["pitch"] / 7), 5 if longest < 0.02 else 9, 90))
    smooth = _resample(guides, g_len, k) - guides[:, :1]
    curves = root[:, None] + (smooth[index] * weight[:, :, None, None]).sum(1)
    ends = rng.random(len(curves)) ** 1.6
    trim = 1 - (0.10 if "cut" in style else 0.28) * ends
    seg = np.concatenate([np.zeros((len(curves), 1)), np.cumsum(np.linalg.norm(np.diff(curves, axis=1), axis=2), 1)], 1)
    total = seg[:, -1]
    if "cut" in style:
        # A tesoura passa em cada fio, não só nos guias.
        limit = np.where(rf, head["eye"] + 0.024 * scale, level) + 0.010 * rng.random(len(curves))
        below = curves[:, :, 2] < limit[:, None]
        below[:, 0] = False
        first = np.where(below.any(1), below.argmax(1), k - 1)
        total = np.maximum(seg[np.arange(len(seg)), first], 0.012)
    curves = _resample(curves, total * trim, k)
    curves = _texture(curves, tex, rng, np.minimum(1.0, np.linspace(0, 1, k) * max(1.0, longest / 0.05)), dread=style.get("dread"), clump=tex["clump"])
    if style["comb"] in ("lados", "lado", "tras"):
        # Fio que atravessa o rosto ou a frente do pescoço sai: são poucos e chamam a atenção.
        x, y, z = np.abs(curves[:, :, 0]), curves[:, :, 1], curves[:, :, 2]
        face = (x < 0.80 * r[0]) & (y < c[1] - 0.35 * r[1]) & (z < head["eye"] + 0.022 * scale) & (z > head["chin"])
        neck = (x < 0.050 * scale) & (y < c[1]) & (z <= head["chin"]) & (z > head["shoulder"] - 0.05)
        face &= (z < head["eye"] + 0.010 * scale) | ~rf[:, None]
        keep = ~(face | neck).any(1)
        curves, index, weight = curves[keep], index[keep], weight[keep]
    # A onda e a mecha enfiam fio na pele: devolve para fora.
    stride = max(1, k // 16)
    at = np.unique(np.append(np.arange(0, k, stride), k - 1))
    some = curves[:, at[1:]].reshape(-1, 3)
    low = np.tile(np.minimum(at[1:] / 3, 1.0) * 0.0025, len(curves))
    fix = np.zeros((len(curves), len(at), 3))
    fix[:, 1:] = (collider.push(some.copy(), low) - some).reshape(len(curves), len(at) - 1, 3)
    # Fio que ia por dentro do pescoço sairia na frente, um risco solto na pele: esse não volta.
    leap = np.linalg.norm(np.diff(fix, axis=1), axis=2).max(1)
    keep = leap < 0.02 * scale
    curves, index, weight, fix = curves[keep], index[keep], weight[keep], fix[keep]
    j = np.clip(np.searchsorted(at, np.arange(k), side="right") - 1, 0, len(at) - 2)
    f = ((np.arange(k) - at[j]) / (at[j + 1] - at[j]))[None, :, None]
    curves = curves + fix[:, j] * (1 - f) + fix[:, j + 1] * f
    return _result(curves, guides, index, weight, np.linspace(0, 1, k), tex, style, longest)


def _texture(curves, tex, rng, amp_at, dread=False, clump=0.5):
    n, k, _ = curves.shape
    clumps = max(1, n // (170 if dread else tex["size"]))
    centers = rng.choice(n, clumps, replace=False)
    # Mecha = centro mais próximo na raiz, por blocos para não estourar a memória.
    own = np.empty(n, int)
    base = curves[centers, 0]
    for a in range(0, n, 2000):
        own[a : a + 2000] = np.linalg.norm(curves[a : a + 2000, 0][:, None] - base[None], axis=2).argmin(1)
    middle = curves[centers][own]
    t = np.linspace(0, 1, k)[None, :, None]
    if dread:
        pull = _smooth(t, 0.0, 0.08)
        fat = 0.0055 * np.sqrt(rng.random(n))[:, None, None]
        spin = (rng.random(n) * 2 * math.pi)[:, None] + np.linspace(0, 1, k)[None] * 40
        around = np.stack([np.cos(spin), np.sin(spin), np.zeros_like(spin)], 2) * fat
        curves = curves * (1 - pull) + (middle + around) * pull
    elif clump:
        curves = curves + (middle - curves) * (clump * t**0.8 * (0.75 + 0.25 * rng.random((n, 1, 1))))
    length = np.linalg.norm(np.diff(curves, axis=1), axis=2).sum(1)
    tangent = _unit(np.gradient(curves, axis=1))
    ref = np.array([0.31, 0.95, 0.05])
    a = _unit(ref - tangent * (tangent @ ref)[..., None])
    b = np.cross(tangent, a)
    phase0 = (rng.random(clumps) * 2 * math.pi)[own][:, None]
    rate = (0.8 + 0.4 * rng.random(clumps))[own][:, None]
    turn = phase0 + np.linspace(0, 1, k)[None] * length[:, None] / tex["pitch"] * 2 * math.pi * rate
    amp = tex["amp"] * (0.7 + 0.6 * rng.random(clumps))[own][:, None] * np.asarray(amp_at)[None]
    if dread:
        amp = amp * 0.15
    flat = 0.35 if tex["pitch"] > 0.06 else 1.0  # onda é quase plana; cacho é mola
    curves = curves + a * (np.cos(turn) * amp)[..., None] + b * (np.sin(turn) * amp * flat)[..., None]
    # Arrepiado: um desvio lento por fio, não ruído ponto a ponto.
    knots = rng.normal(0, tex["frizz"], (n, 5, 3))
    pos = np.linspace(0, 3.999, k)
    j = pos.astype(int)
    f = (pos - j)[None, :, None]
    wobble = knots[:, j] * (1 - f) + knots[:, j + 1] * f
    return curves + wobble * np.asarray(amp_at)[None, :, None]


def _result(curves, guides, index, weight, t, tex, style, longest=0.3):
    return {"curves": curves, "guides": guides, "index": index, "weight": weight, "t": t,
            "radius": 0.00016 if tex["count"] >= 14000 else 0.00021, "moves": guides is not None and longest > 0.06 and not style.get("hold", 0) >= 0.8}


def curves_object(name, curves, radius, material, coll):
    n, k, _ = curves.shape
    data = bpy.data.hair_curves.new(name)
    data.add_curves([k] * n)
    data.points.foreach_set("position", curves.astype(np.float32).ravel())
    if radius:
        taper = radius * (1 - 0.65 * np.linspace(0, 1, k) ** 3)
        data.points.foreach_set("radius", np.tile(taper, n).astype(np.float32))
        tone = data.attributes.new("tom", "FLOAT", "CURVE")
        tone.data.foreach_set("value", np.random.default_rng(3).random(n).astype(np.float32))
    if material:
        data.materials.append(material)
    obj = bpy.data.objects.new(name, data)
    coll.objects.link(obj)
    return obj


def material(name, color, tips=None):
    """Fio com brilho no comprimento, raiz mais escura e um tom por fio."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    rgb = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    tone = nodes.new("ShaderNodeAttribute")
    tone.attribute_name = "tom"
    ramp = nodes.new("ShaderNodeMapRange")
    ramp.inputs["To Min"].default_value, ramp.inputs["To Max"].default_value = 0.6, 1.45
    links.new(tone.outputs["Fac"], ramp.inputs["Value"])
    info = nodes.new("ShaderNodeHairInfo")
    root = nodes.new("ShaderNodeMapRange")
    root.inputs["From Max"].default_value = 0.35
    root.inputs["To Min"].default_value, root.inputs["To Max"].default_value = 0.55, 1.0
    links.new(info.outputs["Intercept"], root.inputs["Value"])
    both = nodes.new("ShaderNodeMath")
    both.operation = "MULTIPLY"
    links.new(ramp.outputs["Result"], both.inputs[0])
    links.new(root.outputs["Result"], both.inputs[1])
    mul = nodes.new("ShaderNodeVectorMath")
    mul.operation = "SCALE"
    mul.inputs[0].default_value = lin
    links.new(both.outputs[0], mul.inputs["Scale"])
    if tips:
        tip = [int(tips[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        tip = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in tip]
        fade = nodes.new("ShaderNodeMapRange")
        fade.inputs["From Min"].default_value, fade.inputs["From Max"].default_value = 0.35, 0.8
        links.new(info.outputs["Intercept"], fade.inputs["Value"])
        mix = nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs[6].default_value, mix.inputs[7].default_value = (*lin, 1), (*tip, 1)
        links.new(fade.outputs["Result"], mix.inputs[0])
        links.new(mix.outputs[2], mul.inputs[0])
    links.new(mul.outputs[0], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.6
    for key in ("Specular IOR Level", "Specular"):
        if key in bsdf.inputs:
            bsdf.inputs[key].default_value = 0.15
    mat.diffuse_color = (*lin, 1.0)
    mat["meshloom_preset"] = "custom"
    mat["meshloom_texture"] = "none"
    mat["meshloom_roughness"] = 0.55
    return mat


def beard(kind, head, seed):
    """Barba e bigode: fio curto no queixo, na face e acima do lábio."""
    length, count, parts = {
        "por_fazer": (0.0018, 20000, "tudo"), "curta": (0.007, 9000, "tudo"), "cheia": (0.024, 11000, "tudo"),
        "longa": (0.075, 12000, "tudo"), "bigode": (0.011, 3500, "bigode"), "cavanhaque": (0.016, 5000, "queixo"),
    }[kind]
    rng = np.random.default_rng(seed + 5)
    v, s = head["v"], head["radius"][0] / 0.068
    mx, mz = np.abs(v[:, 0]) / s, (v[:, 2] - head["mouth"][2]) / s
    front = v[:, 1] < head["center"][1] + 0.35 * head["radius"][1]
    chin = (head["chin"] - head["mouth"][2]) / s
    lip = (mx / 0.029) ** 2 + (mz / 0.0095) ** 2 < 1
    mustache = (mx < 0.031) & (mz > 0.004) & (mz < 0.0175) & (v[:, 1] < head["mouth"][1] + 0.02 * s)
    cheek = np.clip((mx - 0.034) * 1.25, -0.002, 0.047)  # para na costeleta, abaixo dos olhos
    jaw = (mz < cheek) & (mz > chin - 0.012) & front
    if parts == "bigode":
        area = mustache
    elif parts == "queixo":
        area = mustache & (mx < 0.029) | jaw & (mx < 0.024)
    else:
        area = mustache | jaw
    mask = (area & ~lip & (head["face"] > 0.4)).astype(np.float64)
    tri = head["tris"]
    a, b, c = v[tri[:, 0]], v[tri[:, 1]], v[tri[:, 2]]
    weight = np.linalg.norm(np.cross(b - a, c - a), axis=1) * (mask[tri].mean(1) > 0.3)
    if not weight.sum():
        return None
    pick = rng.choice(len(tri), count, p=weight / weight.sum())
    r1, r2 = np.sqrt(rng.random(count)), rng.random(count)
    bary = np.stack([1 - r1, r1 * (1 - r2), r1 * r2], 1)
    t = tri[pick]
    root = (v[t] * bary[:, :, None]).sum(1)
    keep = (mask[t] * bary).sum(1) > 0.35 + 0.4 * rng.random(count)
    root, normal = root[keep], _unit((head["n"][t] * bary[:, :, None]).sum(1))[keep]
    k = 5 if length < 0.01 else 10
    down = np.array([0, -0.15, -1.0]) + np.stack([np.sign(root[:, 0]) * 0.25 * (root[:, 2] > head["mouth"][2]), np.zeros(len(root)), np.zeros(len(root))], 1)
    # No rosto o fio é mais ralo e curto; no queixo, cheio.
    full = 0.45 + 0.55 * _smooth(-(root[:, 2] - head["mouth"][2]) / s, -0.01, 0.03)
    step = (length * s * full * (0.7 + 0.5 * rng.random(len(root))) / (k - 1))[:, None]
    d, p = _unit(normal * 0.8 + down * 0.6 + rng.normal(0, 0.12, normal.shape)), root.copy()
    out = np.empty((len(root), k, 3))
    out[:, 0] = root
    for i in range(1, k):
        d = _unit(d + down * 0.22 + rng.normal(0, 0.10, d.shape))
        p = p + d * step
        out[:, i] = p
    return {"curves": out, "radius": 0.00005 if length < 0.003 else 0.00012, "moves": False}


def _asset(group):
    found = bpy.data.node_groups.get(group)
    if found is not None:
        return found
    path = os.path.join(bpy.utils.system_resource("DATAFILES"), "assets", "nodes", "geometry_nodes_dynamics_assets.blend")
    if not os.path.isfile(path):
        return None
    with bpy.data.libraries.load(path) as (source, target):
        target.node_groups = [n for n in source.node_groups if n == group]
    return target.node_groups[0] if target.node_groups else None


def _inputs(modifier, values):
    """Blender 5.2 guarda as entradas em properties.inputs; antes era modifier[identificador]."""
    seen = {}
    for item in modifier.node_group.interface.items_tree:
        if item.item_type == "SOCKET" and item.in_out == "INPUT":
            seen.setdefault(item.name, item.identifier)
    for name, value in values.items():
        if name not in seen:
            continue
        if hasattr(modifier, "properties"):
            getattr(modifier.properties.inputs, seen[name]).value = value
        else:
            modifier[seen[name]] = value


def _pose_group():
    """Guarda onde o guia estaria sem física, só acompanhando a cabeça."""
    name = "Meshloom_Posado"
    if name in bpy.data.node_groups:
        return bpy.data.node_groups[name]
    g = bpy.data.node_groups.new(name, "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    store = g.nodes.new("GeometryNodeStoreNamedAttribute")
    store.data_type, store.domain = "FLOAT_VECTOR", "POINT"
    store.inputs["Name"].default_value = "posado"
    g.links.new(g.nodes.new("NodeGroupInput").outputs[0], store.inputs["Geometry"])
    g.links.new(g.nodes.new("GeometryNodeInputPosition").outputs[0], store.inputs["Value"])
    g.links.new(store.outputs[0], g.nodes.new("NodeGroupOutput").inputs[0])
    return g


def _follow_group():
    """Fio = repouso + o quanto os três guias vizinhos saíram do repouso deles.

    O balanço tem teto (`folga`): pessoa andando ou quadro pulado não estica o cabelo para trás.
    """
    name = "Meshloom_Fios"
    if name in bpy.data.node_groups:
        return bpy.data.node_groups[name]
    g = bpy.data.node_groups.new(name, "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Guias", in_out="INPUT", socket_type="NodeSocketObject")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n, link = g.nodes, g.links.new

    def attribute(label, kind):
        node = n.new("GeometryNodeInputNamedAttribute")
        node.data_type = kind
        node.inputs["Name"].default_value = label
        return node.outputs["Attribute"]

    def math_(op, a, b):
        node = n.new("ShaderNodeMath")
        node.operation = op
        for socket, value in zip(node.inputs, (a, b)):
            if isinstance(value, (int, float)):
                socket.default_value = value
            else:
                link(value, socket)
        return node.outputs[0]

    def vector(op, a, b):
        node = n.new("ShaderNodeVectorMath")
        node.operation = op
        link(a, node.inputs[0])
        link(b, node.inputs["Scale" if op == "SCALE" else 1])
        return node.outputs[0]

    start, end = n.new("NodeGroupInput"), n.new("NodeGroupOutput")
    info = n.new("GeometryNodeObjectInfo")
    link(start.outputs["Guias"], info.inputs["Object"])
    posed = attribute("posado", "FLOAT_VECTOR")
    swing = vector("SUBTRACT", n.new("GeometryNodeInputPosition").outputs[0], posed)
    size = n.new("ShaderNodeVectorMath")
    size.operation = "LENGTH"
    link(swing, size.inputs[0])
    size, limit = math_("MAXIMUM", size.outputs["Value"], 1e-6), math_("MAXIMUM", attribute("folga", "FLOAT"), 1e-6)
    soft = math_("DIVIDE", math_("MULTIPLY", math_("TANH", math_("DIVIDE", size, limit), 0), limit), size)
    moved = vector("ADD", vector("SUBTRACT", posed, attribute("repouso", "FLOAT_VECTOR")), vector("SCALE", swing, soft))
    along = math_("MULTIPLY", attribute("t", "FLOAT"), GUIDE_POINTS - 1.001)
    base = math_("FLOOR", along, 0)
    rest = math_("SUBTRACT", along, base)
    total = None
    for j in range(3):
        first = math_("ADD", math_("MULTIPLY", attribute(f"g{j}", "INT"), GUIDE_POINTS), base)
        for step, share in ((0, math_("SUBTRACT", 1.0, rest)), (1, rest)):
            sample = n.new("GeometryNodeSampleIndex")
            sample.data_type = "FLOAT_VECTOR"
            link(info.outputs["Geometry"], sample.inputs["Geometry"])
            link(moved, sample.inputs["Value"])
            link(math_("ADD", first, step), sample.inputs["Index"])
            part = vector("SCALE", sample.outputs[0], math_("MULTIPLY", share, attribute(f"w{j}", "FLOAT")))
            total = part if total is None else vector("ADD", total, part)
    place = n.new("GeometryNodeSetPosition")
    link(start.outputs["Geometry"], place.inputs["Geometry"])
    link(total, place.inputs["Offset"])
    link(place.outputs[0], end.inputs[0])
    return g


def _collider_mesh(name, head, garments, weights, scale):
    """Tubo simples em volta do tronco e da cabeça: barra o cabelo sem custar a malha inteira."""
    collider = Collider([(head["v"], head["tris"])] + garments)
    top = head["v"][:, 2].max()
    levels = np.concatenate([np.linspace(head["shoulder"] - 0.36 * scale, head["shoulder"] + 0.05 * scale, 13), np.linspace(head["shoulder"] + 0.07 * scale, top - 0.004, 13)])
    around = np.linspace(0, 2 * math.pi, 20, endpoint=False)
    out = []
    for z in levels:
        near = head["v"][(np.abs(head["v"][:, 2] - z) < 0.02 * scale) & (np.abs(head["v"][:, 0]) < 0.10 * scale)]
        cy = float((near[:, 1].min() + near[:, 1].max()) / 2) if len(near) else head["center"][1]
        for a in around:
            d = Vector((math.cos(a), math.sin(a), 0))
            far = Vector((0, cy, z)) + d * 0.17 * scale
            hit = collider.tree.ray_cast(far, -d, 0.17 * scale)[0]
            out.append(hit if hit is not None else Vector((0, cy, z)) + d * 0.03 * scale)
    rings, m = len(levels), len(around)
    faces = [(r * m + i, r * m + (i + 1) % m, (r + 1) * m + (i + 1) % m, (r + 1) * m + i) for r in range(rings - 1) for i in range(m)]
    faces += [tuple(range((rings - 1) * m, rings * m)), tuple(reversed(range(m)))]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(p) for p in out], [], faces)
    mesh.update()
    points = np.array([tuple(p) for p in out])
    nearest = np.array([np.linalg.norm(head["v"] - p, axis=1).argmin() for p in points])
    return mesh, weights[nearest]


def attach(obj, rig):
    """Preso ao osso da cabeça sem sair do lugar."""
    bone = rig.data.bones["head"]
    obj.parent, obj.parent_type, obj.parent_bone = rig, "BONE", "head"
    from mathutils import Matrix

    obj.matrix_parent_inverse = (bone.matrix_local @ Matrix.Translation((0, bone.length, 0))).inverted()


def add_physics(obj, groomed, rig, head, garments, weights, groups, scale, name):
    """Liga guias simulados e colisor. Devolve as peças escondidas, ou [] se não houver nós."""
    dynamics, collider = _asset("Hair Dynamics"), _asset("Collider")
    if dynamics is None or not groomed["moves"]:
        return []
    data, curves = obj.data, groomed["curves"]
    for j in range(3):
        a = data.attributes.new(f"g{j}", "INT", "CURVE")
        a.data.foreach_set("value", groomed["index"][:, j].astype(np.int32))
        a = data.attributes.new(f"w{j}", "FLOAT", "CURVE")
        a.data.foreach_set("value", groomed["weight"][:, j].astype(np.float32))
    a = data.attributes.new("t", "FLOAT", "POINT")
    a.data.foreach_set("value", np.tile(groomed["t"], len(curves)).astype(np.float32))
    coll = bpy.data.collections.get("Meshloom_Fisica")
    if coll is None:
        coll = bpy.data.collections.new("Meshloom_Fisica")
        bpy.context.scene.collection.children.link(coll)
    guides = curves_object(name + "_Guias", groomed["guides"], None, None, coll)
    a = guides.data.attributes.new("repouso", "FLOAT_VECTOR", "POINT")
    a.data.foreach_set("vector", groomed["guides"].astype(np.float32).ravel())
    long = np.linalg.norm(np.diff(groomed["guides"], axis=1), axis=2).cumsum(1)
    a = guides.data.attributes.new("folga", "FLOAT", "POINT")
    a.data.foreach_set("value", (0.22 * np.concatenate([np.zeros((len(long), 1)), long], 1)).astype(np.float32).ravel())
    attach(guides, rig)
    guides.modifiers.new("Meshloom_Posado", "NODES").node_group = _pose_group()
    made = [guides]
    settings = {"Mode": "Physics (Experimental)", "Substeps": 4, "Constraint Steps": 6, "Bendiness": 0.2, "Root Bendiness": 0.04}
    if collider is not None:
        mesh, w = _collider_mesh(name + "_Colisor", head, garments, weights, scale)
        body = bpy.data.objects.new(name + "_Colisor", mesh)
        effectors = bpy.data.collections.new(name + "_Colisor")
        coll.children.link(effectors)
        effectors.objects.link(body)
        groups(body, w)
        body.parent = rig
        body.modifiers.new("Meshloom_Armature", "ARMATURE").object = rig
        mod = body.modifiers.new("Meshloom_Colisor", "NODES")
        mod.node_group = collider
        _inputs(mod, {"Deforming": True, "Margin": 0.003})
        settings["Effectors Collection"] = effectors
        made.append(body)
    mod = guides.modifiers.new("Meshloom_Fisica", "NODES")
    mod.node_group = dynamics
    # O penteado já nasce caído pelo peso; gravidade inteira aqui o derrubaria de novo.
    for item in dynamics.interface.items_tree:
        if item.item_type == "SOCKET" and item.name == "Gravity" and item.socket_type == "NodeSocketVector" and hasattr(mod, "properties"):
            getattr(mod.properties.inputs, item.identifier).value = (0.0, 0.0, -1.2)
    _inputs(mod, settings)
    for piece in made:
        piece.hide_render = True
        piece.hide_viewport = True
        piece.hide_select = True
    follow = obj.modifiers.new("Meshloom_Fios", "NODES")
    follow.node_group = _follow_group()
    _inputs(follow, {"Guias": guides})
    return made


def ribbons(obj, budget=60000):
    """Malha de fitas no lugar dos fios, para formatos que não guardam cabelo (GLB, FBX, OBJ)."""
    k = len(obj.data.curves[0].points)
    pts = np.empty(len(obj.data.points) * 3, np.float32)
    obj.data.points.foreach_get("position", pts)
    curves = pts.reshape(-1, k, 3).astype(np.float64)
    seg = np.linalg.norm(np.diff(curves, axis=1), axis=2).sum(1)
    keep = min(k, 26)
    every = max(1, math.ceil(len(curves) * (keep - 1) * 2 / budget))
    curves, seg = curves[::every], seg[::every]
    curves = _resample(curves, seg, keep)
    radius = np.empty(len(obj.data.points), np.float32)
    obj.data.points.foreach_get("radius", radius)
    center = curves[:, 0].mean(0)
    out = _unit(curves - center)
    tangent = _unit(np.gradient(curves, axis=1))
    across = _unit(np.cross(tangent, out))
    width = float(radius.max()) * min(every, 14) * 0.9 * (1 - 0.7 * np.linspace(0, 1, keep) ** 3)
    a, b = curves - across * width[None, :, None], curves + across * width[None, :, None]
    verts = np.stack([a, b], 2).reshape(-1, 3)
    base = (np.arange(len(curves))[:, None] * keep * 2 + np.arange(keep - 1)[None] * 2).reshape(-1, 1)
    return verts, np.concatenate([base, base + 1, base + 3, base + 2], 1)
