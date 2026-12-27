"""Sons modulares: biblioteca CC0 por classe, som em qualquer quadro e sonoplastia automática.

`add_motion_sound` lê a animação já pronta e põe cada som onde ele acontece: motor pela velocidade,
porta pela dobradiça, passo pelo pé que encosta, pancada pela queda. O resultado de cada objeto é
um arquivo só, numa faixa própria da linha do tempo, que dá para trocar, mover ou apagar.
"""

import json
import math
import os
import re
import time
import zlib

import bpy
import numpy as np
from mathutils import Vector

from . import engine_sound, modules, parts, scene, tools

RATE = engine_sound.RATE
error = modules._error
_index, _waves = {}, {}
FLOORS = ("concreto", "piso", "madeira", "cascalho", "grama", "folhas", "neve", "escada", "salto")
IMPACTS = {"leve": "acao/impacto", "metal": "acao/impacto_metal", "madeira": "acao/madeira_quebrando", "vidro": "acao/vidro_quebrando", "bola": "acao/bola", "pedra": "natureza/pedra_caindo", "agua": "acao/splash", "moeda": "casa/moeda"}
# espécie do add_animal → (voz, som ao andar)
ANIMALS = {
    "cachorro": ("cachorro/latido", None), "gato": ("gato/miado", None), "cavalo": ("cavalo/relincho", "cavalo/trote"), "cavalo_galope": ("cavalo/relincho", "cavalo/galope"),
    "vaca": ("vaca/mugido", None), "vaca_malhada": ("vaca/mugido", None), "ovelha": ("ovelha/balido", None), "cabra": ("cabra/balido", None), "porco": ("porco/grunhido", None),
    "galinha": ("galinha/cacarejo", None), "galo": ("galo/canto", None), "gaivota": ("gaivota/grito", "passaro/asas"), "corvo": ("corvo/canto", None), "coruja": ("coruja/pio", None),
    "coruja_das_neves": ("coruja/pio", None), "sapo": ("sapo/coaxar", None), "abelha": (None, "abelha/zumbido"), "lobo": ("lobo/uivo", None), "leoa": ("leao/rosnado", None),
    "onca": ("leao/rosnado", None), "urso": ("leao/rosnado", None), "urso_polar": ("leao/rosnado", None), "rinoceronte": ("rinoceronte/bramido", None), "elefante": ("rinoceronte/bramido", None),
    "rato": ("rato/guincho", None), "cobra": ("cobra/silvo", None), "tiranossauro": ("dinossauro/rosnado", None), "pterodactilo": ("dinossauro/rosnado", "passaro/asas"), "arara": ("corvo/canto", None),
    "beija_flor": ("passaro/canto", "abelha/zumbido"), "pavao": ("ganso/grasnado", None), "morcego": ("rato/guincho", "passaro/asas"),
}


def library():
    base = os.environ.get("MESHLOOM_PROGRAMS_DIR") or os.path.join(os.path.expanduser("~"), ".meshloom", "programas")
    return os.environ.get("MESHLOOM_SONS_DIR") or os.path.join(base, "sons")


def _out_dir():
    base = os.environ.get("MESHLOOM_STATE_DIR") or os.path.join(os.path.expanduser("~"), ".meshloom")
    path = os.path.join(base, "audio", "cena")
    os.makedirs(path, exist_ok=True)
    return path


def index():
    path = os.path.join(library(), "sons.json")
    if not os.path.isfile(path):
        raise error("A biblioteca de sons não está instalada.", "No app: Ajustes → Instalar o que falta. Um arquivo seu entra pelo path do add_sound.", "NOT_INSTALLED")
    if _index.get("path") != path:
        _index.clear()
        _index.update(path=path, rows=json.load(open(path, encoding="utf-8")))
    return _index["rows"]


def variants(event):
    """Ids de classe/evento, ou o próprio id."""
    rows = [r for r in index() if r["id"] == event or f"{r['classe']}/{r['evento']}" == event]
    if not rows:
        raise error(f"Não há o som {event!r}.", "Procure com find_sound; o id é classe/evento, ex.: carro/porta_bater.")
    return rows


def wave(path):
    """Mono float a 44,1 kHz."""
    if path not in _waves:
        import aud

        sound = aud.Sound(path)
        data = sound.data()
        rate = sound.specs[0]
        x = data.mean(1).astype(np.float64)
        if rate != RATE:
            x = np.interp(np.arange(int(len(x) * RATE / rate)) * rate / RATE, np.arange(len(x)), x)
        if len(_waves) > 80:
            _waves.clear()
        _waves[path] = x
    return _waves[path]


def clip(event, rng=None):
    rows = variants(event)
    row = rows[0] if rng is None else rows[int(rng.integers(len(rows)))]
    return wave(os.path.join(library(), row["classe"], row["id"].split("/")[1] + ".ogg")), row


def looped(x, seconds):
    """Repete com emenda cruzada até dar o tempo."""
    need = int(seconds * RATE)
    if len(x) >= need:
        return x[:need].copy()
    out = np.zeros(need + len(x))
    fade = min(len(x) // 8, RATE // 20)
    ramp = np.linspace(0, 1, max(1, fade))
    piece = x.copy()
    piece[:fade] *= ramp
    piece[-fade:] *= ramp[::-1]
    pos = 0
    while pos < need:
        out[pos : pos + len(x)] += piece
        pos += len(x) - fade
    return out[:need]


def pitched(x, factor):
    return x if abs(factor - 1) < 1e-3 else np.interp(np.arange(int(len(x) / factor)) * factor, np.arange(len(x)), x)


def save(name, x):
    """Grava WAV de 16 bits; o nome muda a cada vez para o Blender não reaproveitar o antigo."""
    import wave as wav

    x = np.asarray(x, np.float64)
    if x.ndim == 1:
        x = x[:, None]
    peak = np.abs(x).max() if len(x) else 0
    if peak > 0.95:
        x = x * (0.95 / peak)
    path = os.path.join(_out_dir(), f"{re.sub(r'[^A-Za-z0-9_]+', '_', name)}_{int(time.time() * 1000) % 10**9}.wav")
    with wav.open(path, "wb") as f:
        f.setnchannels(x.shape[1])
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return path


# ------------------------------------------------------------------ faixas

def _strips():
    sc = bpy.context.scene
    editor, strips = tools._audio_strips(sc)
    if strips is None:
        if editor is None:
            sc.sequence_editor_create()
        _, strips = tools._audio_strips(sc)  # lista vazia é falsa: nada de `or` aqui
    return strips


def lay(name, path, frame, volume=1.0):
    """Faixa nova no primeiro canal livre; a de mesmo nome sai antes."""
    strips = _strips()
    for old in [s for s in strips if s.name == name]:
        strips.remove(old)
    strip = strips.new_sound(name=name, filepath=path, channel=1, frame_start=int(frame))
    used = {s.channel for s in strips if s != strip and s.frame_final_start < strip.frame_final_end and s.frame_final_end > strip.frame_final_start}
    strip.channel = next(c for c in range(1, 129) if c not in used)
    strip.volume = volume
    return strip


def track_name(obj):
    return "SN_Som_" + obj.name.replace("SN_", "", 1)


def _fps():
    r = bpy.context.scene.render
    return r.fps / r.fps_base


def tool_find_sound(args):
    tools._reject_unknown(args, {"query", "limit"}, 'Ex.: {"query":"porta do carro batendo"}.')
    words = [w for w in parts.plain(args.get("query") or "").split() if len(w) > 2 and w not in ("som", "sons", "barulho", "dos", "das", "uma", "com", "para")]
    limit = tools._int(args.get("limit"), "limit", 1, 60, 15)
    groups = {}
    for r in index():
        groups.setdefault(f"{r['classe']}/{r['evento']}", []).append(r)
    scored = []
    for key, rows in groups.items():
        text = parts.plain(f"{key} {rows[0]['busca']}").split()
        hits = sum(1.0 if w in text else 0.6 if any(t.startswith(w[: max(4, len(w) - 2)]) for t in text) else 0 for w in words)
        if hits or not words:
            scored.append((-hits, key, rows))
    scored.sort(key=lambda s: (s[0], s[1]))
    if not scored:
        classes = sorted({r["classe"] for r in index()})
        return {"summary": f"Nada para {args.get('query')!r}. Classes: {', '.join(classes)}.", "data": {"sounds": [], "classes": classes}, "changed": scene.empty_changes()}
    found = [{"id": key, "variants": len(rows), "seconds": rows[0]["segundos"], "loop": rows[0]["laco"]} for _, key, rows in scored[:limit]]
    text = "; ".join(f"{f['id']} ({f['seconds']} s{', contínuo' if f['loop'] else ''}{', ' + str(f['variants']) + ' versões' if f['variants'] > 1 else ''})" for f in found)
    return {"summary": f"{len(scored)} som(ns): {text}.", "data": {"sounds": found}, "changed": scene.empty_changes()}


def tool_add_sound(args):
    args = {k: v for k, v in args.items() if v is not None}
    tools._reject_unknown(args, {"sound", "path", "name", "frame", "until_frame", "volume", "speed", "fade_in_s", "fade_out_s"}, 'Ex.: {"sound":"carro/porta_bater","frame":48}.')
    if bool(args.get("sound")) == bool(args.get("path")):
        raise error("Passe sound (id do find_sound) ou path (arquivo seu), um dos dois.")
    frame = tools._int(args.get("frame"), "frame", 0, 100000, bpy.context.scene.frame_current)
    volume = tools._num(args.get("volume"), "volume", 0.0, 2.0, 1.0)
    speed = tools._num(args.get("speed"), "speed", 0.25, 4.0, 1.0)
    loop = False
    if args.get("sound"):
        x, row = clip(args["sound"])
        loop, label = row["laco"], row["id"]
    else:
        path = args["path"]
        if not isinstance(path, str) or not os.path.isfile(path) or os.path.splitext(path)[1].lower() not in tools.AUDIO_EXTENSIONS:
            raise error("path precisa ser um .wav, .mp3, .ogg ou .flac que exista.", "Caminho completo do arquivo.")
        x, label = wave(path), os.path.basename(path)
    x = pitched(x, speed)
    fps = _fps()
    end = args.get("until_frame")
    if end is None and loop:
        end = bpy.context.scene.frame_end
    if end is not None:
        end = tools._int(end, "until_frame", frame + 1, 200000)
        x = looped(x, (end - frame) / fps)
    x = x.copy()
    for key, side in (("fade_in_s", 0), ("fade_out_s", 1)):
        n = min(len(x), int(tools._num(args.get(key), key, 0.0, 60.0, 0.15 if loop else 0.0) * RATE))
        if n:
            ramp = np.linspace(0, 1, n)
            if side:
                x[-n:] *= ramp[::-1]
            else:
                x[:n] *= ramp
    name = tools._check_name(args["name"]) if args.get("name") else "SN_Som_" + re.sub(r"[^A-Za-z0-9]+", "_", label.split(".")[0]).title() + f"_{frame}"
    strip = lay(name, save(name, x), frame, volume)
    last = int(math.ceil(strip.frame_final_end))
    scene.bump()
    note = "" if last <= bpy.context.scene.frame_end else f" O som passa do fim da cena ({bpy.context.scene.frame_end}); aumente frame_end se quiser ouvir tudo."
    return {"summary": f"{name}: {label} do quadro {frame} ao {last} ({len(x) / RATE:.1f} s).{note}", "data": {"name": name, "frame": frame, "end": last, "sound": label}, "changed": {"added": [], "modified": [name], "removed": []}}


def tool_edit_sound(args):
    args = {k: v for k, v in args.items() if v is not None}
    tools._reject_unknown(args, {"name", "frame", "volume", "mute", "delete"}, 'Ex.: {"name":"SN_Som_Carro","volume":0.5}.')
    strips = _strips()
    strip = next((s for s in strips if s.name == args.get("name")), None)
    if strip is None:
        raise error(f"Não há faixa de som {args.get('name')!r}.", "Faixas: " + (", ".join(s.name for s in strips) or "nenhuma") + ".")
    name = strip.name
    if args.get("delete"):
        strips.remove(strip)
        scene.bump()
        return {"summary": f"Som {name} apagado.", "data": {"name": name}, "changed": {"added": [], "modified": [name], "removed": []}}
    if "frame" in args:
        strip.frame_start = tools._int(args["frame"], "frame", 0, 100000)
    if "volume" in args:
        strip.volume = tools._num(args["volume"], "volume", 0.0, 2.0)
    if "mute" in args:
        strip.mute = bool(args["mute"])
    scene.bump()
    return {"summary": f"{name}: quadro {int(strip.frame_final_start)}, volume {strip.volume:.2f}{', mudo' if strip.mute else ''}.", "data": {"name": name, "frame": int(strip.frame_final_start), "volume": round(strip.volume, 3)}, "changed": {"added": [], "modified": [name], "removed": []}}


# ------------------------------------------------------------------ leitura do movimento

class Track:
    """Amostra a cena quadro a quadro uma vez só."""

    def __init__(self, root, watch):
        sc = bpy.context.scene
        self.fps = _fps()
        self.first, self.last = sc.frame_start, sc.frame_end
        self.frames = list(range(self.first, self.last + 1))
        if len(self.frames) > 6000:
            raise error("Cena longa demais para sonorizar de uma vez.", "Use até 6000 quadros em configure_scene.")
        self.root, self.cam, self.data = [], [], {k: [] for k in watch}
        now = sc.frame_current
        # Física de cabelo e de roupa não muda onde o pé pisa, e custa caro por quadro.
        heavy = [(o, o.hide_viewport) for o in bpy.data.objects if o.type == "CURVES" or any(m.type in ("CLOTH", "SOFT_BODY") for m in o.modifiers)]
        for o, _ in heavy:
            o.hide_viewport = True
        try:
            for f in self.frames:
                sc.frame_set(f)
                self.root.append(tuple(root.matrix_world.translation))
                if sc.camera:
                    m = sc.camera.matrix_world
                    self.cam.append((*m.translation, *(m.to_3x3() @ Vector((1, 0, 0)))))
                for key, read in watch.items():
                    self.data[key].append(read())
        finally:
            for o, was in heavy:
                o.hide_viewport = was
            sc.frame_set(now)
        self.root = np.array(self.root)
        self.cam = np.array(self.cam) if self.cam else None
        self.seconds = len(self.frames) / self.fps

    def smooth(self, y, seconds=0.12):
        k = max(1, int(self.fps * seconds) | 1)
        y = np.asarray(y, float)
        return y if k < 3 or len(y) < k else np.convolve(np.pad(y, k // 2, "edge"), np.ones(k) / k, "valid")

    def speed(self):
        if len(self.root) < 2:
            return np.zeros(len(self.root))
        step = np.linalg.norm(np.diff(self.root[:, :2], axis=0), axis=1) * self.fps
        return self.smooth(np.concatenate([step[:1], step]), 0.2)


class Mix:
    def __init__(self, track):
        self.t = track
        self.x = np.zeros(int(track.seconds * RATE) + RATE * 4)
        self.log = []

    def put(self, x, at, gain=1.0, label=None):
        """at em segundos desde o primeiro quadro."""
        i = int(at * RATE)
        if i < 0:
            x, i = x[-i:], 0
        n = min(len(x), len(self.x) - i)
        if n > 0:
            self.x[i : i + n] += x[:n] * gain
        if label:
            self.log.append((round(at * self.t.fps) + self.t.first, label))

    def done(self, listen):
        """Corta no fim da cena; com câmera, distância muda volume, lado e tom (efeito Doppler)."""
        n = int(self.t.seconds * RATE)
        x = self.x[:n].copy()
        tail = min(n, RATE // 10)
        x[-tail:] *= np.linspace(1, 0, tail)
        cam = self.t.cam
        if not listen or cam is None:
            return x
        t = np.arange(n) / RATE
        tc = np.arange(len(self.t.root)) / self.t.fps
        gap = self.t.root - cam[:, :3]
        dist = self.t.smooth(np.linalg.norm(gap, axis=1), 0.1)
        side = self.t.smooth(np.einsum("ij,ij->i", gap, cam[:, 3:]) / np.maximum(dist, 0.5), 0.1)
        d = np.interp(t, tc, dist)
        moved = np.interp(t - (d - d.min()) / 343.0, t, x)
        near = max(2.0, float(np.percentile(dist, 10)))
        gain = np.clip(near / np.maximum(d, near * 0.5), 0.02, 1.6)
        pan = np.clip(np.interp(t, tc, side), -1, 1) * 0.75
        return np.stack([moved * gain * np.sqrt((1 - pan) / 2) * 1.35, moved * gain * np.sqrt((1 + pan) / 2) * 1.35], 1)


def _angle(obj):
    """Quanto a peça girou desde a posição fechada, em graus."""
    return math.degrees(obj.matrix_basis.to_quaternion().angle) if obj.parent else 0.0


HINGES = (("PortaMalas", "porta_malas"), ("Capo", "capo"), ("PortaC", "porta"), ("Porta", "porta"))


def _vehicle(root, args, rng):
    spec = json.loads(root["meshloom_vehicle"])
    kind = spec["kind"]
    bike = kind.startswith("moto") or kind == "scooter"
    family = "moto" if bike else engine_sound.SAMPLE.get(kind, "carro")
    moving = {}
    for child in root.children_recursive:
        name = child.name[len(root.name) + 1 :]
        for prefix, event in HINGES:
            if name.startswith(prefix) and child.animation_data:
                moving[name] = (event, child)
                break
    watch = {name: (lambda o=o: (_angle(o), o.matrix_basis.translation.length)) for name, (_, o) in moving.items()}
    track = Track(root, watch)
    mix = Mix(track)
    v = track.speed()
    fps = track.fps
    engine = args.get("engine", True)
    drives = v.max() > 0.3 if len(v) else False
    report = []
    if not drives:
        report.append("ATENÇÃO: o veículo não sai do lugar na animação; anime com drive_vehicle, que já traz o som")
    if engine and (drives or args.get("engine")):
        go = int(np.argmax(v > 0.15)) / fps if drives else track.seconds
        begin = 0.0
        if args.get("start", True) and go > 1.2:
            x, _ = clip(f"{family}/partida" if not (kind == "moto_esportiva") else "moto/partida_esportiva", rng)
            # Liga depois da última porta que bate antes de arrancar.
            shut = 0.0
            for name in moving:
                still = np.array([a[0] for a in track.data[name]]) > 2.0
                ends = [i / fps for i in range(1, len(still)) if still[i - 1] and not still[i] and i / fps < go]
                shut = max([shut, *ends])
            begin = max(0.0, min(go - (1.1 if shut else 1.8), shut + 0.5))
            on = min(1.6, len(x) / RATE * 0.6, max(0.7, go - begin))
            piece = x[: int((on + 0.7) * RATE)].copy()
            fade = int(0.7 * RATE)
            piece[-fade:] *= np.linspace(1, 0, fade)
            mix.put(piece, begin, 1.0, "partida")
            begin += on
        stop = track.seconds
        still = np.nonzero(v > 0.15)[0]
        if args.get("stop") and len(still) and still[-1] / fps + 1.0 < track.seconds:
            stop = still[-1] / fps + 0.8
        fine = 200
        speed = np.interp(np.arange(int(track.seconds * fine)) / fine, np.arange(len(v)) / fps, v)
        x, shifts, rpm = engine_sound.render(kind, speed, fine, track.seconds, int(rng.integers(1e6)))
        t = np.arange(len(x)) / RATE
        x *= np.clip((t - begin) / 0.5, 0, 1) if begin else np.clip(t / 0.05, 0, 1)
        if stop < track.seconds:
            x *= np.clip((stop + 0.35 - t) / 0.35, 0, 1)
            mix.log.append((round(stop * fps) + track.first, "desliga"))
        mix.put(x, 0.0, 1.0)
        for at, way in shifts:
            mix.log.append((round(at * fps) + track.first, "sobe marcha" if way > 0 else "reduz"))
            if family in ("onibus", "caminhao") and way > 0:
                mix.put(clip("caminhao/freio_a_ar", rng)[0], at, 0.12)
        report.append(f"motor {engine_sound.BY_KIND[kind]}, {len([s for s in shifts if s[1] > 0])} troca(s) de marcha, até {v.max() * 3.6:.0f} km/h e {rpm.max():.0f} rpm")
        brake = track.smooth(np.gradient(v) * fps, 0.15) if len(v) > 2 else np.zeros(1)
        hard = np.nonzero((brake < -6.5) & (v > 2))[0]
        if len(hard):
            x, _ = clip("carro/freada", rng)
            mix.put(x, hard[0] / fps, 0.8, "freada")
    for name, (event, _) in moving.items():
        opened = np.array([a[0] for a in track.data[name]])
        slid = np.array([a[1] for a in track.data[name]])
        if name.startswith("PortaC"):
            opened = np.abs(slid - slid.min()) * 60
        is_open = opened > 2.0
        for i in range(1, len(is_open)):
            if is_open[i] and not is_open[i - 1]:
                what = {"porta": "carro/porta_abrir", "porta_malas": "carro/porta_malas_abrir", "capo": "carro/capo_abrir"}[event]
                x, _ = clip(what, rng)
                mix.put(x[: int(1.6 * RATE)], (i - 1) / fps, 0.9, f"abre {name}")
            elif is_open[i - 1] and not is_open[i]:
                what = {"porta": "carro/porta_bater", "porta_malas": "carro/porta_malas_fechar", "capo": "carro/capo_fechar"}[event]
                x, _ = clip(what, rng)
                hit = int(np.argmax(np.abs(x))) / RATE  # a batida cai no quadro em que fecha
                mix.put(x, i / fps - hit, 1.0, f"bate {name}")
    for f in args.get("horn_frames") or []:
        x, _ = clip("trem/buzina" if kind == "trem" else "carro/buzina", rng)
        mix.put(x, (tools._int(f, "horn_frames", 0, 200000) - track.first) / fps, 1.0, "buzina")
    return mix, report


def _slices(event, rng):
    """Passos soltos tirados de uma caminhada gravada: cada pancada vira um."""
    out = []
    for row in variants(event):
        x = wave(os.path.join(library(), row["classe"], row["id"].split("/")[1] + ".ogg"))
        hop = RATE // 100
        env = np.sqrt((x[: len(x) // hop * hop].reshape(-1, hop) ** 2).mean(1))
        env = np.convolve(env, np.ones(5) / 5, "same")
        order = np.argsort(-env)
        taken = []
        for i in order:
            if env[i] < env.max() * 0.35 or len(taken) >= 8:
                break
            if all(abs(i - j) > 28 for j in taken):
                taken.append(int(i))
        for i in taken:
            a = max(0, i - 6) * hop
            piece = x[a : a + int(0.34 * RATE)].copy()
            if len(piece) < RATE // 8:
                continue
            piece[:220] *= np.linspace(0, 1, 220)
            n = len(piece) // 2
            piece[-n:] *= np.linspace(1, 0, n) ** 1.5
            out.append(piece / (np.abs(piece).max() + 1e-9) * 0.6)
    return out


def contacts(height, across, fps):
    """Quadros em que a sola chega ao chão: para de descer perto do ponto mais baixo."""
    h = np.asarray(height, float)
    if len(h) < 4 or np.ptp(h) < 0.015:
        return []
    low = np.percentile(h, 4)
    gate = low + max(0.012, np.ptp(h) * 0.16)
    out = []
    for i in range(1, len(h)):
        if h[i] <= gate < h[i - 1] and (not out or i - out[-1] > fps * 0.18):
            out.append(i)
    return out


def _person(rig, args, rng):
    feet = [b for b in ("foot.L", "foot.R") if b in rig.pose.bones] or [b.name for b in rig.pose.bones if re.search(r"foot|ankle|p[eé]\b", b.name, re.I)][:2]
    if not feet:
        raise error(f"{rig.name} não tem ossos de pé.", "Use add_sound para pôr o som à mão.")
    track = Track(rig, {b: (lambda b=b: tuple(rig.matrix_world @ rig.pose.bones[b].tail)) for b in feet})
    mix = Mix(track)
    floor = args.get("floor") or "concreto"
    if floor not in FLOORS:
        raise error(f"floor não tem {floor!r}.", f"Use: {', '.join(FLOORS)}.")
    steps = _slices("pessoa/salto_alto" if floor == "salto" else f"pessoa/passos_{floor}", rng)
    total = 0
    for b in feet:
        p = np.array(track.data[b])
        for i in contacts(p[:, 2], p[:, :2], track.fps):
            x = pitched(steps[int(rng.integers(len(steps)))], float(rng.uniform(0.94, 1.06)))
            drop = abs(p[i, 2] - p[max(0, i - 2), 2]) * track.fps / 2
            mix.put(x, i / track.fps, float(np.clip(0.45 + drop * 0.5, 0.45, 1.1)), "passo")
            total += 1
    return mix, [f"{total} passo(s) em {floor}"]


def _animal(root, args, rng):
    from . import animals

    slug = root.get("meshloom_animal", "")
    voice, gait = ANIMALS.get(slug, (None, None))
    track = Track(root, {})
    mix = Mix(track)
    v = track.speed()
    report = []
    walking = v > 0.12
    if gait and walking.any():
        a, b = np.nonzero(walking)[0][[0, -1]] / track.fps
        x, _ = clip(gait, rng)
        if gait == "passaro/asas":
            beat = float(a)
            while beat < b:
                mix.put(x[: RATE // 2], beat, 0.5)
                beat += 0.42
        else:
            x = looped(x, b - a + 0.2)
            n = min(len(x), RATE // 5)
            x[:n] *= np.linspace(0, 1, n)
            x[-n:] *= np.linspace(1, 0, n)
            mix.put(x, a, 0.9)
        report.append(gait.replace("_", " "))
    elif walking.any() and slug not in ("cobra", "peixe_dourado", "golfinho", "tubarao"):
        playing = root.get("meshloom_clip")
        pace = json.loads(root.get("meshloom_pace", "{}"))
        clipped = max(pace, key=pace.get) if pace else None
        stride = 0.7
        try:
            stride = animals._seconds([root, *root.children_recursive], playing or clipped, root["meshloom_fps"]) / max(0.2, root.get("meshloom_speed", 1.0))
        except Exception:
            pass
        steps = _slices("pessoa/passos_" + (args.get("floor") if args.get("floor") in FLOORS else "grama"), rng)
        at, last = np.nonzero(walking)[0][[0, -1]] / track.fps
        size = float(np.clip(max(root.dimensions) if root.type == "MESH" else 0.7, 0.2, 3))
        n = 0
        while at < last:
            mix.put(pitched(steps[int(rng.integers(len(steps)))], float(np.clip(1.5 - size * 0.25, 0.6, 1.5))), at, float(np.clip(0.18 + size * 0.2, 0.18, 0.8)))
            at += max(0.08, stride / 4) * float(rng.uniform(0.92, 1.08))
            n += 1
        report.append(f"{n} passadas")
    if args.get("voice", True) and voice:
        at = 0.5
        n = 0
        while at < track.seconds - 0.3:
            x, _ = clip(voice, rng)
            mix.put(x, at, 0.9, voice.split("/")[1])
            at += len(x) / RATE + float(rng.uniform(2.2, 4.5))
            n += 1
        report.append(f"{n}× {voice.split('/')[1]}")
    if not report:
        raise error(f"Não sei que som {root.name} faz parado.", "Procure um com find_sound e ponha com add_sound.")
    return mix, report


def _thing(obj, args, rng):
    """Objeto solto: pancada a cada batida, mais forte quanto mais rápido chega."""
    def low():
        deps = bpy.context.evaluated_depsgraph_get()
        ev = obj.evaluated_get(deps)
        return min((ev.matrix_world @ Vector(c)).z for c in ev.bound_box) if obj.type == "MESH" else ev.matrix_world.translation.z

    track = Track(obj, {"z": low})
    mix = Mix(track)
    impact = args.get("impact") or "leve"
    if impact not in IMPACTS:
        raise error(f"impact não tem {impact!r}.", f"Use: {', '.join(IMPACTS)}.")
    z = np.array(track.data["z"])
    hits, top_z = [], z[0]
    for i in range(1, len(z) - 1):
        top_z = max(top_z, z[i])
        # Fundo do movimento, depois de uma queda que se vê.
        if z[i] <= z[i - 1] and z[i] < z[i + 1] + 1e-6 and z[i - 1] - z[i] + z[max(0, i - 2)] - z[i] > 1e-4 and top_z - z[i] > 0.03:
            hits.append((i, math.sqrt(2 * 9.81 * (top_z - z[i]))))
            top_z = z[i]
    if not hits:
        raise error(f"{obj.name} não cai nem bate em nada na animação.", "Para som contínuo ou no quadro que quiser, use add_sound.")
    top = max(f for _, f in hits)
    for i, speed in hits:
        x, _ = clip(IMPACTS[impact], rng)
        force = speed / top
        mix.put(pitched(x, 1.0 + 0.12 * (1 - force)), i / track.fps, float(np.clip(force**1.4, 0.08, 1)), "batida")
    return mix, [f"{len(hits)} batida(s), som {impact}"]


def tool_add_motion_sound(args):
    args = {k: v for k, v in args.items() if v is not None}
    tools._reject_unknown(args, {"object", "floor", "impact", "engine", "start", "stop", "horn_frames", "voice", "listen", "volume"}, 'Ex.: {"object":"SN_Carro"}.')
    obj = tools._lookup(args.get("object"))
    index()
    top = obj
    while top is not None and "meshloom_vehicle" not in top and "meshloom_animal" not in top:
        top = top.parent
    rng = np.random.default_rng(sum(map(ord, obj.name)))
    if top is not None and "meshloom_vehicle" in top:
        obj, (mix, report) = top, _vehicle(top, args, rng)
    elif top is not None:
        obj, (mix, report) = top, _animal(top, args, rng)
    else:
        rig = obj if obj.type == "ARMATURE" else obj.parent if obj.parent and obj.parent.type == "ARMATURE" else next((m.object for m in obj.modifiers if m.type == "ARMATURE" and m.object), None) if obj.type == "MESH" else None
        if rig is not None and any(re.search(r"foot|ankle", b.name, re.I) for b in rig.pose.bones):
            obj, (mix, report) = rig, _person(rig, args, rng)
        else:
            mix, report = _thing(obj, args, rng)
    if not np.abs(mix.x).max() > 1e-4:
        raise error(f"{obj.name} não faz nada que soe na animação.", "Anime primeiro (andar, abrir porta, cair) ou use add_sound num quadro.")
    name = track_name(obj)
    x = mix.done(args.get("listen", True))
    peak = np.abs(x).max()
    if peak > 0.9:
        x = x * 0.9 / peak
    strip = lay(name, save(name, x), mix.t.first, tools._num(args.get("volume"), "volume", 0.0, 2.0, 1.0))
    scene.bump()
    seen = {}
    for f, label in sorted(mix.log):
        seen.setdefault(label, []).append(f)
    marks = "; ".join(f"{label}: {', '.join(map(str, fs[:8]))}{'…' if len(fs) > 8 else ''}" for label, fs in seen.items())
    heard = " Ouvido da câmera: volume, lado e Doppler." if args.get("listen", True) and mix.t.cam is not None else ""
    return {
        "summary": f"{name}: {'; '.join(report) or 'sons da animação'}.{' Quadros — ' + marks + '.' if marks else ''}{heard} Se a animação mudar, chame de novo: a faixa é trocada.",
        "data": {"name": name, "events": [{"frame": f, "sound": s} for f, s in sorted(mix.log)][:80], "volume": strip.volume}, "changed": {"added": [], "modified": [name], "removed": []},
    }


# ------------------------------------------------------------------ mixagem para o app e o vídeo

def signature():
    _, strips = tools._audio_strips(bpy.context.scene)
    sc = bpy.context.scene
    rows = [(s.name, s.sound.filepath if s.sound else "", round(s.frame_final_start, 2), round(s.frame_final_end, 2), round(s.volume, 3), s.mute) for s in strips or [] if s.type == "SOUND"]
    return json.dumps([rows, sc.frame_start, sc.frame_end, _fps()]) if any(not r[5] for r in rows) else ""


def _stereo(path):
    """Som em dois canais a 44,1 kHz."""
    import aud

    sound = aud.Sound(path)
    data, rate = sound.data().astype(np.float64), sound.specs[0]
    if data.shape[1] == 1:
        data = np.repeat(data, 2, 1)
    data = data[:, :2]
    if rate != RATE:
        at = np.arange(int(len(data) * RATE / rate)) * rate / RATE
        data = np.stack([np.interp(at, np.arange(len(data)), data[:, k]) for k in (0, 1)], 1)
    return data


def mixdown():
    """WAV da cena inteira, refeito só quando alguma faixa muda; path None sem som.

    Conta feita aqui: o operador do Blender devolve FINISHED antes de escrever o arquivo.
    """
    import wave as wav

    mark = signature()
    if not mark:
        return {"path": None, "id": ""}
    key = f"{zlib.crc32(mark.encode()):08x}"
    folder = _out_dir()
    path = os.path.join(folder, f"mix_{key}.wav")
    sc, fps = bpy.context.scene, _fps()
    if not os.path.isfile(path):
        total = np.zeros((int((sc.frame_end - sc.frame_start + 1) / fps * RATE), 2))
        for strip in _strips():
            if strip.type != "SOUND" or strip.mute or strip.sound is None:
                continue
            source = bpy.path.abspath(strip.sound.filepath)
            if not os.path.isfile(source):
                continue
            x = _stereo(source)
            skip = int(max(0.0, strip.frame_final_start - strip.frame_start) / fps * RATE)  # faixa aparada
            x = x[skip : skip + int((strip.frame_final_end - strip.frame_final_start) / fps * RATE)] * strip.volume
            at = int((strip.frame_final_start - sc.frame_start) / fps * RATE)
            if at < 0:
                x, at = x[-at:], 0
            x = x[: max(0, len(total) - at)]
            total[at : at + len(x)] += x
        peak = np.abs(total).max() if len(total) else 0
        if peak > 0.98:
            total *= 0.98 / peak
        for old in os.listdir(folder):
            if old.startswith("mix_"):
                try:
                    os.remove(os.path.join(folder, old))
                except OSError:
                    pass
        with wav.open(path + ".parte", "wb") as f:
            f.setnchannels(2)
            f.setsampwidth(2)
            f.setframerate(RATE)
            f.writeframes((np.clip(total, -1, 1) * 32767).astype("<i2").tobytes())
        os.replace(path + ".parte", path)
    return {"path": path, "id": key, "fps": fps, "frame_start": sc.frame_start}


HANDLERS = {"find_sound": tool_find_sound, "add_sound": tool_add_sound, "edit_sound": tool_edit_sound, "add_motion_sound": tool_add_motion_sound}
MUTATING = {"add_sound", "edit_sound", "add_motion_sound"}
SCHEMAS = []
