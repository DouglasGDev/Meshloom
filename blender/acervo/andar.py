"""Passo de quatro patas para modelo com esqueleto e sem clipe de andar.

Acha as pernas pelo esqueleto: em cada quarto do corpo, o osso que mais pesa nos vértices que
tocam o chão; daí sobe até o tronco. O pé segue o chão e as juntas se resolvem no plano YZ.
"""

import math

import bpy
import numpy as np
from mathutils import Matrix, Vector

# Ordem do passo lento: traseira esquerda, dianteira esquerda, traseira direita, dianteira direita.
PHASE = {("L", "back"): 0.0, ("L", "front"): 0.25, ("R", "back"): 0.5, ("R", "front"): 0.75}
TROT = {("L", "back"): 0.0, ("R", "front"): 0.0, ("R", "back"): 0.5, ("L", "front"): 0.5}
# fases, tempo no chão, passada e altura do pé (em quadris), duração, quanto abaixa e balança
GAITS = {
    "anda": (PHASE, 0.64, 0.72, 0.11, 4.2, 0.035, 0.012),
    "trota": (TROT, 0.46, 0.95, 0.17, 3.0, 0.055, 0.022),
}


def _ground(meshes):
    """Posição e peso por osso dos vértices avaliados."""
    graph = bpy.context.evaluated_depsgraph_get()
    points, owners = [], []
    for obj in meshes:
        ev = obj.evaluated_get(graph)
        mesh = ev.to_mesh()
        names = [g.name for g in obj.vertex_groups]
        for v in mesh.vertices:
            points.append(ev.matrix_world @ v.co)
            owners.append([(names[g.group], g.weight) for g in v.groups if g.group < len(names)])
        ev.to_mesh_clear()
    return points, owners


def _legs(rig, meshes, height):
    points, owners = _ground(meshes)
    for reach in (0.05, 0.08, 0.12):  # na pose parada uma pata pode estar um pouco erguida
        try:
            return _split(rig, points, owners, reach * height)
        except ValueError as error:
            last = error
    raise last


def _widest(values):
    """Meio do maior vão entre os valores."""
    line = sorted(values)
    gap = max(range(1, len(line)), key=lambda i: line[i] - line[i - 1])
    return (line[gap] + line[gap - 1]) / 2


def _split(rig, points, owners, reach):
    low = [i for i, p in enumerate(points) if p.z < reach]
    # As patas formam dois grupos no comprimento; o corte fica no maior vão entre eles.
    middle = _widest([points[i].y for i in low])
    # Esquerda e direita também, em cada par: na pose parada o corpo pode estar torto.
    side = {end: _widest([points[i].x for i in low if (points[i].y < middle) == end]) for end in (True, False)}
    votes, touch = {}, {}
    for i in low:
        spot = ("L" if points[i].x > side[points[i].y < middle] else "R", "front" if points[i].y < middle else "back")
        touch.setdefault(spot, []).append(points[i])
        for bone, weight in owners[i]:
            if bone in rig.pose.bones:
                votes.setdefault(spot, {}).setdefault(bone, 0.0)
                votes[spot][bone] += weight
    if len(votes) != 4:
        raise ValueError(f"achei {len(votes)} patas")
    feet = {spot: max(count, key=count.get) for spot, count in votes.items()}
    lines = {spot: [rig.pose.bones[foot], *rig.pose.bones[foot].parent_recursive] for spot, foot in feet.items()}
    legs = {}
    for spot, line in lines.items():
        others = {b.name for s, other in lines.items() if s != spot for b in other}
        legs[spot] = [b for b in line if b.name not in others][::-1]
        if len(legs[spot]) < 2:
            raise ValueError(f"perna curta demais em {spot}: {[b.name for b in legs[spot]]}")
    shared = [b for b in lines[("L", "back")] if all(b in line for line in lines.values())]
    return legs, shared[0], {s: Vector((sum(p.x for p in t) / len(t), sum(p.y for p in t) / len(t), min(p.z for p in t))) for s, t in touch.items()}, {s: min(p.y for p in t) for s, t in touch.items()}


def _solve(joints, target):
    """Rotação absoluta de cada segmento para a ponta chegar ao alvo, longe do mínimo da pose."""
    seg = np.diff(joints, axis=0)
    n = len(seg)
    length = np.linalg.norm(seg, axis=1)
    turn = np.zeros(n)
    # Escápula e quadril giram pouco; é ali que a pele rasga.
    limit = np.radians(np.array([22.0, *[75.0] * (n - 1)]) if n > 2 else np.full(n, 60.0))
    stiff = np.linspace(2.2, 1.0, n) if n > 2 else np.ones(n)
    for _ in range(60):
        c, s = np.cos(turn), np.sin(turn)
        now = np.stack([c * seg[:, 0] - s * seg[:, 1], s * seg[:, 0] + c * seg[:, 1]], 1)
        miss = target - (joints[0] + now.sum(0))
        jac = np.stack([-now[:, 1], now[:, 0]])
        inv = 1 / stiff
        step = inv[:, None] * jac.T @ np.linalg.solve(jac * inv @ jac.T + 1e-5 * length.sum() ** 2 * np.eye(2), miss)
        turn = np.clip(turn + np.clip(step, -0.2, 0.2), -limit, limit)
        if np.linalg.norm(miss) < 1e-5:
            break
    return turn


def add_walk(rig, meshes, height, name="anda"):
    """Cria a faixa `name` no esqueleto. Devolve (duração em s, velocidade em m/s)."""
    phase, duty, reach, rise, beat, crouch, bob = GAITS[name]
    fps = bpy.context.scene.render.fps
    bpy.context.view_layer.update()
    legs, trunk, touch, tips = _legs(rig, meshes, height)
    world = rig.matrix_world.copy()
    back = world.inverted()
    for spot, leg in legs.items():
        print("PERNA", *spot, [b.name for b in leg], "toca", [round(x, 2) for x in touch[spot]])
    print("TRONCO", trunk.name)
    base = {b.name: world @ b.matrix for b in rig.pose.bones}
    still = {b.name: b.matrix_basis.copy() for b in rig.pose.bones}
    order = [b for b in rig.pose.bones if b.parent is None]
    for b in order:
        order.extend(b.children)
    hip = sum(base[leg[0].name].translation.z for leg in legs.values()) / 4
    frames = max(8, round(beat * math.sqrt(hip / 9.81) * fps))
    stride, lift = reach * hip, rise * hip
    plans = {}
    for spot, leg in legs.items():
        heads = [base[b.name].translation for b in leg]
        first = next((i for i in range(1, len(leg)) if heads[i].z < 0.11 * hip), None)
        if first is None and len(leg) >= 3 and heads[-1].z < 0.4 * hip:
            first = len(leg) - 1  # sem osso de dedo: o último é o próprio pé e fica plano
        end = heads[first] if first else touch[spot]
        bones, joints = [], []
        for b, head in zip(leg[: first or len(leg)], heads):
            if joints and (head - joints[-1]).length < 0.02 * hip:
                bones[-1].append(b)
                continue
            bones.append([b])
            joints.append(head)
        plans[spot] = {"bones": bones, "joints": joints, "end": end, "foot": leg[first] if first else None, "toe": max(0.0, end.y - tips[spot]) if first else 0.0}
    nod = next((b for b in order if "neck" in b.name.lower() or "head" in b.name.lower()), None)
    tail = next((b for b in order if "tail" in b.name.lower()), None)

    data = rig.animation_data_create()
    action = bpy.data.actions.new(name)
    muted = [(t, t.mute) for t in data.nla_tracks]
    for track, _ in muted:
        track.mute = True
    data.action = action
    last, most = {}, {}
    for frame in range(frames + 1):
        t = frame / frames
        drop = -crouch * hip + bob * hip * math.cos(4 * math.pi * t)
        turned = {trunk.name: Matrix.Translation((0, 0, drop)) @ base[trunk.name]}
        for spot, plan in plans.items():
            p = (t - phase[spot]) % 1.0
            if p < duty:
                y, z, curl = -stride / 2 + stride * p / duty, 0.0, 0.0
            else:
                q = (p - duty) / (1 - duty)
                y = stride / 2 - stride * (q - math.sin(2 * math.pi * q) / (2 * math.pi) * 0.6)
                z, curl = lift * math.sin(math.pi * q) ** 1.3, math.radians(24) * math.sin(math.pi * q) * (1 - 0.7 * q)
            z += plan["toe"] * math.sin(curl)  # dobrada, a ponta do pé desce: o tornozelo sobe junto
            joints = [j + Vector((0, 0, drop)) for j in plan["joints"]]
            goal = plan["end"] + Vector((0, y, z))
            flat = np.array([[j.y, j.z] for j in [*joints, plan["end"] + Vector((0, 0, drop))]])
            turn = _solve(flat, np.array([goal.y, goal.z]))
            most[spot] = np.maximum(most.get(spot, 0), np.abs(np.degrees(turn)))
            head = joints[0]
            for group, angle, old, nxt in zip(plan["bones"], turn, plan["joints"], [*plan["joints"][1:], plan["end"]]):
                spin = Matrix.Rotation(angle, 4, "X")
                for b in group:
                    turned[b.name] = Matrix.Translation(head) @ spin @ Matrix.Translation(-old) @ base[b.name]
                head = head + spin.to_3x3() @ (nxt - old)
            if plan["foot"]:
                turned[plan["foot"].name] = Matrix.Translation(head) @ Matrix.Rotation(curl, 4, "X") @ Matrix.Translation(-plan["end"]) @ base[plan["foot"].name]
        now = {}
        for b in order:
            up = b.parent
            pose = turned.get(b.name)
            if pose is None:
                pose = now[up.name] @ base[up.name].inverted() @ base[b.name] if up else base[b.name]
                spin = None
                if b == nod:
                    spin = Matrix.Rotation(math.radians(2.0) * math.sin(4 * math.pi * t), 4, "X")
                elif b == tail:
                    spin = Matrix.Rotation(math.radians(7.0) * math.sin(2 * math.pi * t), 4, "Z")
                if spin:
                    at = Matrix.Translation(pose.translation)
                    pose = at @ spin @ at.inverted() @ pose
            now[b.name] = pose
            if frame and b.name not in turned and b not in (nod, tail):
                continue
            if b.name not in turned and b not in (nod, tail):
                # Copiar a pose como está: refazer a conta entortava ossos do rosto com escala torta.
                b.rotation_mode = "QUATERNION"
                b.matrix_basis = still[b.name]
                for path in ("location", "rotation_quaternion", "scale"):
                    b.keyframe_insert(path, frame=frame)
                continue
            rest = {"parent_matrix": back @ now[up.name], "parent_matrix_local": up.bone.matrix_local} if up else {}
            b.matrix_basis = b.bone.convert_local_to_pose(back @ pose, b.bone.matrix_local, invert=True, **rest)
            b.rotation_mode = "QUATERNION"
            if b.name in last and last[b.name].dot(b.rotation_quaternion) < 0:
                b.rotation_quaternion.negate()
            last[b.name] = b.rotation_quaternion.copy()
            for path in ("location", "rotation_quaternion", "scale"):
                b.keyframe_insert(path, frame=frame)
    for spot, plan in plans.items():
        print("GIRO", *spot, [f"{b[0].name} {a:.0f}°" for b, a in zip(plan["bones"], most[spot])])
    data.action = None
    track = data.nla_tracks.new()
    strip = track.strips.new(name, 1, action)
    track.name = strip.name = name
    track.mute = True
    for other, mute in muted:
        other.mute = mute
    return frames / fps, stride / (duty * frames / fps)
