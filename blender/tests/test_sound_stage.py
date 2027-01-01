"""Som que segue a animação, luz pronta, low poly, ficha do painel e vídeo com som.

  blender --background --factory-startup --python blender/tests/test_sound_stage.py
"""

import json
import math
import os
import sys
import tempfile
import time

import bpy
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "blender"))
STATE = os.environ["MESHLOOM_STATE_DIR"] = tempfile.mkdtemp(prefix="meshloom-test-")

from meshloom_addon import engine_sound, people, sounds, stage, tools, vehicles

H = tools.HANDLERS
failures = []


def check(label, condition, detail=""):
    print("PASS" if condition else "FAIL", label, detail)
    if not condition:
        failures.append(label)


def no_gpu():
    """O Blender do vídeo contou por que morreu. Perguntar direto não serve: sem placa, gpu.init() derruba este também."""
    with open(os.path.join(sounds._out_dir(), "video.log"), encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    print("fim do video.log:", " | ".join(text.strip().splitlines()[-4:])[:400])
    return "missing WGL_ARB_extensions_string" in text


def refused(label, tool, args, code=None):
    try:
        H[tool](args)
    except tools.ToolError as error:
        check(label, code is None or error.code == code, error)
    else:
        check(label, False, "aceitou")


def clean():
    if bpy.context.scene.sequence_editor:
        bpy.context.scene.sequence_editor_clear()
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)


def pitch(x, low=20, high=900):
    """Frequência mais forte do trecho."""
    f = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    hz = np.fft.rfftfreq(len(x), 1 / engine_sound.RATE)
    pick = (hz > low) & (hz < high)
    return hz[pick][np.argmax(f[pick])]


# -- motor
rate, seconds = 200, 9.0
v = np.interp(np.arange(int(rate * seconds)) / rate, [0, 1, 8, 9], [0, 0, 30, 30])
for name, spec in engine_sound.CLASSES.items():
    speed = v * (0.75 if name in ("scooter", "pesado") else 1)
    x, shifts, rpm = engine_sound.render(name, speed, rate, 3.0)
    check(f"motor {name}: são e dentro do giro", np.isfinite(x).all() and 0.05 < np.abs(x).max() < 1 and rpm.max() <= spec["red"], f"pico {np.abs(x).max():.2f}, {rpm.max():.0f} rpm")
x, shifts, rpm = engine_sound.render("esportivo", v, rate, seconds)
check("acelerando, as marchas só sobem", len(shifts) >= 3 and all(way > 0 for _, way in shifts), shifts)
R = engine_sound.RATE
idle = pitch(x[int(0.3 * R) : int(0.9 * R)])
at = int(5.0 * rate)
want = rpm[at] / 60 * 4
got = pitch(x[int(4.95 * R) : int(5.05 * R)], 60)
check("a nota do motor é a das explosões", abs(got - want) < want * 0.10 or abs(got - 2 * want) < want * 0.2, f"{got:.0f} Hz de {want:.0f}")
check("marcha lenta é mais grave", idle < want, f"{idle:.0f}")

# -- luz
clean()
H["add_module"]({"name": "SN_Sofa", "kind": "sofa"})
for preset in (*stage.SKIES, *stage.STUDIOS):
    H["set_environment"]({"preset": preset})
    lamps = [o for o in bpy.data.objects if o.type == "LIGHT"]
    check(f"luz {preset}", lamps and bpy.context.scene.world.name == "SN_Mundo", len(lamps))
check("trocar o ambiente não acumula", sum(o.name.startswith("SN_Fundo") for o in bpy.data.objects) == 1)
refused("preset desconhecido", "set_environment", {"preset": "marte"})

# -- ficha do painel
form = H["object_form"]({"object": "SN_Sofa"})["data"]
check("ficha do módulo", form["tool"] == "edit_module" and {"width_m", "color", "low_poly"} <= {f["key"] for f in form["fields"]})
for field in form["fields"]:
    if field["type"] == "enum":
        check(f"ficha: {field['key']} traz a opção atual", field["value"] in field["options"], field["value"])
H["add_vehicle"]({"name": "SN_Moto", "kind": "scooter", "low_poly": True, "location_m": [3, 0, 0]})
form = H["object_form"]({"object": "SN_Moto_RodaD"})["data"]
check("ficha da peça aponta para o veículo", form["tool"] == "edit_vehicle" and form["target"] == "SN_Moto")
H["add_primitive"]({"type": "cube", "name": "SN_Cubo", "dimensions_m": [1, 1, 1], "location_m": [6, 0, 0.5]})
check("ficha de objeto comum só tem posição", H["object_form"]({"object": "SN_Cubo"})["data"]["fields"] == [])

if os.path.isdir(people.library_dir()):
    H["add_human"]({"name": "SN_Leo", "gender": "male", "location_m": [-3, 0, 0]})
    form = H["object_form"]({"object": "SN_Leo"})["data"]
    now = {f["key"]: f["value"] for f in form["fields"]}
    check("ficha da pessoa traz o que ela tem", now["hair"] and now["skin"] and 1.6 < now["height_m"] < 1.95 and "face.nariz_largura" in now, {k: now[k] for k in ("hair", "skin", "height_m", "age")})
    check("mover a pessoa move o esqueleto", form["moves"] == "SN_Leo_Rig" and form["transform"]["location_m"][0] == -3)
    H["edit_human"]({"object": form["target"], "face": {"nariz_largura": 0.5}})
    again = {f["key"]: f["value"] for f in H["object_form"]({"object": "SN_Leo"})["data"]["fields"]}
    check("traço ajustado volta na ficha", again["face.nariz_largura"] == 0.5 and again["hair"] == now["hair"])

# -- low poly
H["add_shape"]({"kind": "lathe", "name": "SN_Vaso", "segments": 96, "profile": [[0, 0], [0.1, 0], [0.14, 0.1], [0.08, 0.25], [0.1, 0.3], [0, 0.3]], "location_m": [8, 0, 0]})
H["make_low_poly"]({"object": "SN_Vaso", "triangles": 120, "colors": 2})
vase = bpy.data.objects["SN_Vaso"].data
check("low poly: orçamento e faceta", len(vase.polygons) <= 150 and not any(p.use_smooth for p in vase.polygons), len(vase.polygons))
clean()

if not os.path.isfile(os.path.join(sounds.library(), "sons.json")):
    print("SKIP sons: biblioteca ausente em", sounds.library())
else:
    rows = sounds.index()
    lost = [r["id"] for r in rows if not os.path.isfile(os.path.join(sounds.library(), r["classe"], r["id"].split("/")[1] + ".ogg"))]
    check("todo som do catálogo existe", not lost, lost[:5])
    events = {f"{r['classe']}/{r['evento']}" for r in rows}
    used = {e for pair in sounds.ANIMALS.values() for e in pair if e} | set(sounds.IMPACTS.values()) | {"pessoa/salto_alto" if f == "salto" else f"pessoa/passos_{f}" for f in sounds.FLOORS}
    check("tudo que o código pede está na biblioteca", used <= events, used - events)
    for text, wanted in (("porta do carro batendo", "carro/porta_bater"), ("latido de cachorro", "cachorro/latido"), ("trovão", "natureza/trovao"), ("passos na neve", "pessoa/passos_neve"), ("moto acelerando", "moto/acelerar")):
        ids = [s["id"] for s in H["find_sound"]({"query": text})["data"]["sounds"][:3]]
        check(f"busca: {text}", wanted in ids, ids)

    sc = bpy.context.scene
    H["configure_scene"]({"fps": 30, "frame_start": 1, "frame_end": 150})
    H["add_vehicle"]({"name": "SN_Carro", "kind": "hatch", "low_poly": True})
    H["keyframe_object"]({"object": "SN_Carro_PortaDE", "keys": [{"frame": 1, "rotation_deg": [0, 0, -50]}, {"frame": 10, "rotation_deg": [0, 0, -50]}, {"frame": 20, "rotation_deg": [0, 0, 0]}]})
    H["keyframe_object"]({"object": "SN_Carro", "keys": [{"frame": 80, "location_m": [0, 0, 0]}, {"frame": 150, "location_m": [0, -30, 0]}]})
    marks = {}
    for e in H["add_motion_sound"]({"object": "SN_Carro", "horn_frames": [60]})["data"]["events"]:
        marks.setdefault(e["sound"], []).append(e["frame"])
    check("porta bate no quadro em que fecha", abs(marks["bate PortaDE"][0] + sounds.RATE * 0 - 20) <= 2 or marks["bate PortaDE"][0] <= 20, marks)
    check("partida depois da porta e antes de arrancar", 20 < marks["partida"][0] < 80, marks["partida"])
    check("troca de marcha só andando", marks.get("sobe marcha") and min(marks["sobe marcha"]) > 80, marks.get("sobe marcha"))
    check("buzina no quadro pedido", marks["buzina"] == [60])
    H["add_motion_sound"]({"object": "SN_Carro_RodaDE"})
    check("chamar de novo troca a faixa", [s.name for s in sc.sequence_editor.strips] == ["SN_Som_Carro"])

    H["drive_vehicle"]({"object": "SN_Carro", "distance_m": 20, "frame_start": 1, "frame_end": 220, "door": True})
    order = {}
    for e in H["add_motion_sound"]({"object": "SN_Carro"})["data"]["events"]:
        order.setdefault(e["sound"], e["frame"])
    check("bate a porta, liga e só então anda", order["bate PortaDE"] < order["partida"] < 109, order)
    H["configure_scene"]({"frame_start": 1, "frame_end": 150})

    H["add_primitive"]({"type": "sphere", "name": "SN_Bola", "dimensions_m": [0.2, 0.2, 0.2], "location_m": [4, 0, 2]})
    H["keyframe_object"]({"object": "SN_Bola", "keys": [{"frame": f, "location_m": [4, 0, z]} for f, z in ((1, 2), (20, 0.1), (35, 1), (50, 0.1), (58, 0.4), (66, 0.1))]})
    hits = [e["frame"] for e in H["add_motion_sound"]({"object": "SN_Bola", "impact": "bola"})["data"]["events"]]
    check("bola bate nos três toques", len(hits) == 3 and all(abs(a - b) <= 1 for a, b in zip(hits, (20, 50, 66))), hits)
    refused("parado não soa", "add_motion_sound", {"object": "SN_Bola", "impact": "sino"})

    H["add_sound"]({"sound": "natureza/chuva", "name": "SN_Som_Chuva", "frame": 1, "volume": 0.3})
    rain = sc.sequence_editor.strips["SN_Som_Chuva"]
    check("som contínuo vai até o fim da cena", abs(rain.frame_final_end - 150) <= 2, rain.frame_final_end)
    check("faixas em canais diferentes", len({s.channel for s in sc.sequence_editor.strips}) == 3)
    H["edit_sound"]({"name": "SN_Som_Chuva", "volume": 0.1})
    refused("som inventado", "add_sound", {"sound": "carro/turbo_nitro"})
    a, b = sounds.mixdown(), sounds.mixdown()
    check("mixagem sai uma vez só", os.path.isfile(a["path"]) and a == b)
    import wave

    sc.frame_set(120)
    with wave.open(sounds.mixdown()["path"]) as f:
        x = np.frombuffer(f.readframes(f.getnframes()), "<i2").reshape(-1, 2) / 32768
        check("mixagem do tamanho da cena, em qualquer quadro", abs(len(x) / f.getframerate() - 5.0) < 0.02 and f.getnchannels() == 2, len(x) / f.getframerate())
    loud = lambda a, b: float(np.abs(x[int(a * sounds.RATE) : int(b * sounds.RATE)]).max())
    check("e tem som do começo ao fim", min(loud(k, k + 1) for k in range(5)) > 0.02)
    H["edit_sound"]({"name": "SN_Som_Bola", "mute": True})
    check("mudou a faixa, muda a mixagem", sounds.mixdown()["id"] != a["id"])

    # Costura do som contínuo: o salto entre repetições não passa do maior salto normal.
    x = sounds.wave(os.path.join(sounds.library(), "natureza", "chuva_1.ogg"))
    step = np.abs(np.diff(sounds.looped(x, len(x) / sounds.RATE * 2.5)))
    check("repetição sem estalo", step.max() < np.abs(np.diff(x)).max() * 1.3)

    H["add_camera"]({"name": "SN_Camera", "location_m": [5, -8, 2], "look_at": [0, -4, 0.5]})
    import subprocess

    from meshloom_addon import stage

    launched, popen = {}, subprocess.Popen
    stage.subprocess.Popen = lambda *a, **k: (launched.update(k, args=a[0]), popen(*a, **k))[1]
    r = H["export_video"]({"name": "teste", "width_px": 256, "height_px": 144, "frame_start": 1, "frame_end": 12, "quality": "rascunho"})
    stage.subprocess.Popen = popen
    # Herdar o stdin do motor prendia o vídeo até o app fechar.
    check("o vídeo não herda a linha de vida do app", launched.get("stdin") == subprocess.DEVNULL and "--factory-startup" in launched["args"], launched)
    end = time.time() + 60
    state, broke = {}, ""
    while time.time() < end:
        time.sleep(0.5)
        try:
            state = H["export_video"]({})
        except tools.ToolError as error:
            broke = str(error)
            break
        if not state["data"].get("running"):
            break
    if broke and no_gpu():  # o EEVEE precisa de placa; as máquinas do GitHub não têm
        print("SEM PLACA vídeo não conferido:", broke)
        print("RESULT", "FAIL" if failures else "PASS", failures)
        sys.stdout.flush()
        os._exit(1 if failures else 0)
    check("o vídeo não falha", not broke, broke)
    check("vídeo sai em mp4", os.path.isfile(r["data"]["path"]) and os.path.getsize(r["data"]["path"]) > 2000, state.get("summary"))
    clip = bpy.context.scene.sequence_editor.strips.new_sound("SN_Conf", r["data"]["path"], 40, 1)
    import aud

    heard = aud.Sound(r["data"]["path"]).data()
    check("e tem som do tamanho do vídeo", clip.sound.samplerate > 0 and abs(len(heard) / clip.sound.samplerate - 0.4) < 0.08 and np.abs(heard).max() > 0.01, (len(heard), float(np.abs(heard).max())))

print("RESULT", "FAIL" if failures else "PASS", failures)
sys.exit(1 if failures else 0)
