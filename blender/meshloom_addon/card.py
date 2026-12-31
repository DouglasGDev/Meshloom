"""Qual placa de vídeo calcula o render do Cycles: NVIDIA, AMD ou Intel, a que houver.

O Blender vem com o Cycles no processador. Aqui a placa é procurada na hora do render e, se o
modo dela falhar (driver velho, memória cheia), tenta o próximo e termina no processador.
MESHLOOM_RENDER=cpu deixa a placa de fora. A vista e o EEVEE não passam por aqui: o Blender
já os desenha em qualquer marca.
"""

import os
import re

import bpy

# OptiX é o mais rápido nas RTX; CUDA cobre as NVIDIA antigas; HIP é AMD; oneAPI é Intel.
MODES = ("OPTIX", "CUDA", "HIP", "ONEAPI")
# Vídeo embutido no processador: só serve se não houver placa de verdade.
# "Arc A770 Graphics" é placa; "Arc Graphics" e "Arc 140V GPU" vêm no processador.
BUILT_IN = re.compile(
    r"Radeon(\(TM\))?(?! (RX|Pro))[\w ]*Graphics|Radeon(\(TM\))? \d{3}M\b|\b(U?HD|Iris)\b.*Graphics|Arc(\(TM\))?( \d{3}\w)? (Graphics|GPU)", re.I
)

_failed = set()


def _preferences():
    addon = bpy.context.preferences.addons.get("cycles")
    return addon.preferences if addon else None


def options(prefs):
    """[(modo, [nomes])] do melhor para o pior."""
    found = []
    for mode in MODES:
        if mode in _failed:
            continue
        try:
            names = [d.name for d in prefs.get_devices_for_type(mode) if d.type == mode]
        except Exception:  # este Blender veio sem o modo
            continue
        real = [n for n in names if not BUILT_IN.search(n)]
        if names:
            found.append((not real, mode, real or names))
    found.sort(key=lambda item: item[0])  # estável: dentro do grupo vale a ordem de MODES
    return [(mode, names) for _, mode, names in found]


def _turn_on(prefs, mode, names):
    prefs.compute_device_type = mode
    for device in prefs.devices:
        device.use = device.type == mode and device.name in names


def _draw():
    bpy.ops.render.render(write_still=True)


def _remember(broken):
    """O render saiu por outro caminho, então o defeito era do modo, não da cena."""
    from . import server

    for mode, why in broken.items():
        server.log(f"o render não saiu em {mode} ({why})")
        if "memory" not in why.lower():  # memória cheia passa: vale tentar de novo depois
            _failed.add(mode)


def render():
    """Renderiza a imagem e devolve quem calculou, ou "" fora do Cycles."""
    sc = bpy.context.scene
    if sc.render.engine != "CYCLES":
        _draw()
        return ""
    prefs = None if os.environ.get("MESHLOOM_RENDER", "").lower() == "cpu" else _preferences()
    before = sc.cycles.device, sc.cycles.denoising_use_gpu
    broken = {}
    kept = None if prefs is None else (prefs.compute_device_type, [(d.type, d.id, d.use) for d in prefs.devices])
    try:
        for mode, names in options(prefs) if prefs else ():
            try:
                _turn_on(prefs, mode, names)
                sc.cycles.device = "GPU"
                sc.cycles.denoising_use_gpu = True  # no processador, limpar o ruído demorava mais que desenhar
                _draw()
                _remember(broken)
                return " + ".join(dict.fromkeys(names))
            except Exception as exc:
                broken[mode] = f"{', '.join(names)}: {exc}"
        sc.cycles.device, sc.cycles.denoising_use_gpu = "CPU", False
        _draw()
        _remember(broken)
        return "processador"
    finally:
        # O projeto e as preferências ficam como a pessoa deixou.
        sc.cycles.device, sc.cycles.denoising_use_gpu = before
        if kept:
            prefs.compute_device_type = kept[0]
            use = {(kind, ident): on for kind, ident, on in kept[1]}
            for device in prefs.devices:
                device.use = use.get((device.type, device.id), device.use)


def screen():
    """A placa que desenha a vista, para o app mostrar. Só na thread principal."""
    try:
        import gpu

        return re.sub(r"/PCIe.*| \(0x.*|\((TM|R)\)", "", gpu.platform.renderer_get()).strip()
    except Exception:
        return ""
