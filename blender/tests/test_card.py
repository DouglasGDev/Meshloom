"""A escolha da placa do Cycles, com placas de mentira: nenhuma máquina tem as três marcas."""

import os
import sys
from types import SimpleNamespace

import bpy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from meshloom_addon import card, server

failures = []
logged = []
server.log = logged.append
os.environ.pop("MESHLOOM_RENDER", None)


def check(label, condition, detail=""):
    print(("PASS" if condition else "FAIL"), label, detail)
    if not condition:
        failures.append(label)


class Prefs:
    """O que o Cycles mostra: a lista muda com o modo, e o processador vem junto."""

    def __init__(self, **cards):
        self.cards = {mode: [SimpleNamespace(name=n, type=mode, id=n, use=True) for n in names] for mode, names in cards.items()}
        self.cpu = SimpleNamespace(name="Processador", type="CPU", id="cpu", use=True)
        self.compute_device_type = "NONE"

    def get_devices_for_type(self, mode):
        found = self.cards.get(mode, [])
        return [*found, self.cpu] if found else []

    @property
    def devices(self):
        return self.get_devices_for_type(self.compute_device_type)


scene = bpy.context.scene
scene.render.engine = "CYCLES"


def run(prefs, broken=(), why="driver velho", forget=True):
    """Devolve quem calculou e os modos tentados. broken: modos que falham."""
    if forget:
        card._failed.clear()
    tried = []

    def draw():
        mode = prefs.compute_device_type if scene.cycles.device == "GPU" else "CPU"
        tried.append((mode, sorted(d.name for d in prefs.devices if d.use) if mode != "CPU" else []))
        if mode in broken:
            raise RuntimeError(why)

    card._preferences = lambda: prefs
    card._draw = draw
    return card.render(), tried


RTX, GTX = "NVIDIA GeForce RTX 4060", "NVIDIA GeForce GTX 960"
RX, ARC = "AMD Radeon RX 9060 XT", "Intel(R) Arc(TM) A770 Graphics"
UHD, VEGA = "Intel(R) UHD Graphics 770", "AMD Radeon(TM) Graphics"

for label, prefs, mode, name in (
    ("NVIDIA RTX usa OptiX", Prefs(OPTIX=[RTX], CUDA=[RTX]), "OPTIX", RTX),
    ("NVIDIA antiga usa CUDA", Prefs(CUDA=[GTX]), "CUDA", GTX),
    ("AMD usa HIP", Prefs(HIP=[RX]), "HIP", RX),
    ("Intel usa oneAPI", Prefs(ONEAPI=[ARC]), "ONEAPI", ARC),
    ("notebook Intel com NVIDIA usa a NVIDIA", Prefs(ONEAPI=[UHD], OPTIX=[RTX]), "OPTIX", RTX),
    ("Ryzen com vídeo e placa Intel usa a Intel", Prefs(HIP=[VEGA], ONEAPI=[ARC]), "ONEAPI", ARC),
    ("Ryzen com vídeo e placa AMD usa só a placa", Prefs(HIP=[VEGA, RX]), "HIP", RX),
    ("só vídeo embutido ainda serve", Prefs(ONEAPI=[UHD]), "ONEAPI", UHD),
):
    who, tried = run(prefs)
    check(label, who == name and tried == [(mode, [name])], (who, tried))

who, tried = run(Prefs())
check("sem placa, o processador calcula", who == "processador" and tried == [("CPU", [])], (who, tried))

prefs = Prefs(OPTIX=[RTX], CUDA=[RTX])
who, tried = run(prefs, broken=("OPTIX",))
check("OptiX falhou, CUDA assume", who == RTX and [m for m, _ in tried] == ["OPTIX", "CUDA"], tried)
check("e a falha fica no registro", any("OPTIX" in line and "driver velho" in line for line in logged), logged)
who, tried = run(prefs, broken=("OPTIX",), forget=False)
check("na vez seguinte vai direto no que funciona", [m for m, _ in tried] == ["CUDA"], tried)

prefs = Prefs(HIP=[RX])
who, tried = run(prefs, broken=("HIP",))
check("placa falhou, o processador termina", who == "processador" and [m for m, _ in tried] == ["HIP", "CPU"], tried)
run(prefs, broken=("HIP",), why="Out of memory in HIP")
who, tried = run(prefs, forget=False)
check("memória cheia não aposenta a placa", who == RX, (who, tried))

try:
    run(prefs, broken=("HIP", "CPU"), why="sem câmera")
    check("erro da cena continua sendo erro", False)
except RuntimeError as exc:
    check("erro da cena continua sendo erro", "sem câmera" in str(exc) and not card._failed, card._failed)

scene.cycles.device = "CPU"
prefs = Prefs(HIP=[VEGA, RX])
run(prefs)
check("cena e preferências voltam como estavam", scene.cycles.device == "CPU" and not scene.cycles.denoising_use_gpu and prefs.compute_device_type == "NONE")

os.environ["MESHLOOM_RENDER"] = "cpu"
who, tried = run(Prefs(HIP=[RX]))
check("MESHLOOM_RENDER=cpu deixa a placa de fora", who == "processador" and tried == [("CPU", [])], tried)
del os.environ["MESHLOOM_RENDER"]

scene.render.engine = "BLENDER_WORKBENCH"
who, tried = run(Prefs(HIP=[RX]))
check("fora do Cycles não mexe em nada", who == "" and len(tried) == 1, (who, tried))

built_in = [UHD, VEGA, "Intel(R) Iris(R) Xe Graphics", "Intel(R) Arc(TM) Graphics", "Intel(R) Arc(TM) 140V GPU (16GB)", "AMD Radeon 780M", "AMD Radeon(TM) Vega 8 Graphics"]
real = [RTX, GTX, RX, ARC, "Intel(R) Arc(TM) B580 Graphics", "Intel(R) Arc(TM) Pro B50 Graphics", "AMD Radeon RX 7600M XT", "AMD Radeon Pro W7800"]
check("reconhece vídeo embutido", all(card.BUILT_IN.search(n) for n in built_in), [n for n in built_in if not card.BUILT_IN.search(n)])
check("e placa de verdade", not any(card.BUILT_IN.search(n) for n in real), [n for n in real if card.BUILT_IN.search(n)])

print("RESULT", "FAIL" if failures else "PASS", failures or "")
