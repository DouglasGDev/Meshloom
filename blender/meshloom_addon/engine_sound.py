"""Motor sintetizado que obedece à animação: rotação, marcha e carga saem da velocidade da cena.

Uma gravação pronta nunca bate com o quadro em que o carro arranca ou troca de marcha. Aqui o som
nasce das explosões de cada cilindro, no compasso do virabrequim, e passa pelo timbre do escape.
"""

import math

import numpy as np

RATE = 44100
# cylinders: instantes das explosões em 720°, 0 a 1. gears: m/s por 1000 rpm em cada marcha.
CLASSES = {
    "popular": dict(fire=4, idle=850, red=5600, shift=3300, gears=(2.1, 3.9, 5.9, 8.2, 10.6), body=((95, 1.2), (210, 1.6), (430, 1.1), (900, 0.7)), cut=1500, rough=0.10, hiss=0.05),
    "suv": dict(fire=6, idle=750, red=5400, shift=3000, gears=(2.3, 4.1, 6.3, 8.6, 11.4, 14.2), body=((80, 1.5), (170, 1.6), (380, 1.0), (760, 0.6)), cut=1300, rough=0.10, hiss=0.05),
    "esportivo": dict(fire=8, idle=950, red=8200, shift=6600, gears=(2.0, 3.1, 4.3, 5.6, 7.0, 8.6), body=((120, 1.3), (300, 1.8), (720, 1.5), (1700, 1.0)), cut=3600, rough=0.06, hiss=0.05, drive=1.6),
    "v8": dict(fire=(0, 0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875), uneven=0.55, idle=720, red=5600, shift=4200, gears=(2.4, 4.2, 6.4, 9.0), body=((70, 1.9), (150, 1.8), (330, 1.3), (800, 0.7)), cut=1700, rough=0.16, hiss=0.04, drive=1.5),
    "diesel": dict(fire=4, idle=780, red=4000, shift=2600, gears=(1.9, 3.5, 5.7, 8.3, 11.2), body=((85, 1.4), (190, 1.5), (520, 1.0), (1300, 0.9)), cut=1500, rough=0.14, hiss=0.07, clatter=0.30),
    "pesado": dict(fire=6, idle=620, red=2300, shift=1750, gears=(1.5, 2.4, 3.6, 5.2, 7.2, 9.8, 13.0), body=((55, 1.8), (120, 1.7), (300, 1.2), (850, 0.8)), cut=1200, rough=0.14, hiss=0.08, clatter=0.24, turbo=0.05),
    "moto4": dict(fire=4, idle=1250, red=11500, shift=8200, gears=(0.95, 1.45, 1.95, 2.45, 2.9, 3.35), body=((160, 1.0), (380, 1.6), (900, 1.6), (2300, 1.1)), cut=4200, rough=0.07, hiss=0.05, drive=1.5),
    "moto_v": dict(fire=(0, 0.4375), uneven=0.25, idle=850, red=5200, shift=3300, gears=(1.9, 2.9, 4.0, 5.2, 6.6), body=((65, 1.9), (140, 1.8), (320, 1.3), (750, 0.8)), cut=1700, rough=0.18, hiss=0.04, drive=1.7),
    "moto1": dict(fire=1, idle=1500, red=9000, shift=6400, gears=(1.0, 1.7, 2.4, 3.1, 3.8), body=((130, 1.3), (290, 1.7), (680, 1.3), (1600, 0.9)), cut=2800, rough=0.16, hiss=0.05, drive=1.5),
    "scooter": dict(fire=1, idle=1700, red=8000, shift=6200, gears=None, body=((150, 1.0), (340, 1.5), (780, 1.2), (1900, 0.8)), cut=2400, rough=0.13, hiss=0.06),
}
BY_KIND = {
    "sedan": "popular", "hatch": "popular", "suv": "suv", "esportivo": "esportivo", "picape": "diesel", "jipe": "diesel", "classico": "v8", "van": "diesel",
    "onibus": "pesado", "caminhao": "pesado", "moto": "moto4", "moto_esportiva": "moto4", "moto_custom": "moto_v", "moto_trail": "moto1", "scooter": "scooter",
}
SAMPLE = {"onibus": "onibus", "caminhao": "caminhao"}  # classe da gravação de partida; o resto cai em carro ou moto


def _spectrum(x, points):
    """Filtro de fase linear por curva de ganho [(Hz, ganho)]."""
    n = len(x) + 4096
    f = np.fft.rfft(x, n)
    freq = np.fft.rfftfreq(n, 1 / RATE)
    return np.fft.irfft(f * np.interp(freq, [p[0] for p in points], [p[1] for p in points]), n)[: len(x)]


def _body(spec, cut):
    """Timbre: ressonâncias do escape sobre um corte suave nos agudos."""
    freq = np.geomspace(20, 20000, 400)
    gain = 0.35 / np.sqrt(1 + (freq / cut) ** 4)
    for centre, level in spec["body"]:
        gain += level / (1 + ((np.log2(freq / centre)) / 0.32) ** 2) / np.sqrt(1 + (freq / cut) ** 6)
    gain *= np.clip(freq / 45, 0, 1) ** 2
    return [(0, 0), *zip(freq, gain), (22050, 0)]


def gearbox(spec, speed, rate, running=None):
    """(rpm, carga, trocas, marcha) a cada instante, com histerese e embreagem."""
    n = len(speed)
    accel = np.gradient(speed) * rate
    k = max(3, int(rate * 0.18) | 1)
    accel = np.convolve(np.pad(accel, k // 2, "edge"), np.ones(k) / k, "valid")[:n]
    rpm, load, gear, shifts = np.zeros(n), np.zeros(n), np.zeros(n, int), []
    g, now, wait, dip = 0, float(spec["idle"]), 0.0, 0.0
    dt = 1 / rate
    ratios = spec["gears"]
    for i in range(n):
        v, a = max(0.0, speed[i]), accel[i]
        push = np.clip(0.30 + a * 0.22 + v * 0.012, 0, 1) if v > 0.15 else 0.0
        if a < -0.6:
            push *= 0.15
        wait -= dt
        dip = max(0.0, dip - dt)
        if v < 0.15:
            g, want = 0, spec["idle"]
        elif ratios is None:  # câmbio contínuo: sobe e segura
            want = max(spec["idle"], min(spec["shift"], spec["idle"] + v * 1000 / 1.6)) if v < 8 else spec["shift"] * (0.80 + 0.012 * v)
        else:
            point = spec["shift"] * (0.62 + 0.42 * push)
            down = spec["shift"] * (0.34 + 0.10 * push)
            here = v * 1000 / ratios[g]
            if wait <= 0 and here > point and g < len(ratios) - 1:
                g, wait, dip = g + 1, 0.75, 0.24
                shifts.append((i / rate, 1))
            elif wait <= 0 and here < down and g > 0:
                g, wait, dip = g - 1, 0.45, 0.14
                shifts.append((i / rate, -1))
            want = v * 1000 / ratios[g]
            if g == 0:  # arrancada: a embreagem patina, o motor não morre
                want = max(want, spec["idle"] * (1.0 + 1.1 * push))
            want = max(want, spec["idle"] * 0.95)
        want = min(want, spec["red"])
        pace = 7.0 if want > now else 5.0
        now += (want - now) * min(1.0, dt * pace * (2.2 if dip else 1.0))
        rpm[i], load[i], gear[i] = now, push * (0.18 if dip else 1.0), g + 1
    return rpm, load, shifts, gear


def render(kind, speed, rate, seconds, seed=7):
    """Áudio mono do motor. speed: m/s amostrada a `rate` Hz. Devolve (som, trocas, rpm)."""
    spec = CLASSES[BY_KIND.get(kind, kind)]
    rng = np.random.default_rng(seed)
    n = int(seconds * RATE)
    rpm, load, shifts, _ = gearbox(spec, speed, rate)
    t = np.arange(n) / RATE
    tc = np.arange(len(rpm)) / rate
    wobble = np.interp(t, np.arange(0, seconds + 1, 0.05), rng.normal(0, 1, len(np.arange(0, seconds + 1, 0.05))))
    r = np.interp(t, tc, rpm)
    r *= 1 + 0.010 * wobble * np.clip(1.6 - r / spec["idle"] * 0.6, 0.12, 1)
    ld = np.interp(t, tc, load)
    phase = np.cumsum(r / 120 / RATE)  # voltas de 720°
    # Uma volta completa do motor numa tabela: cada cilindro explode com força um pouco diferente.
    size = 8192
    x = np.arange(size) / size
    fire = spec["fire"]
    spots = [i / fire for i in range(fire)] if isinstance(fire, int) else list(fire)
    soft, hard = np.zeros(size), np.zeros(size)
    uneven = spec.get("uneven", 0.12)
    for spot in spots:
        g = 1 + uneven * rng.normal(0, 0.7)
        u = (x - spot) % 1.0
        width = 0.55 / max(2, len(spots))
        soft += g * np.exp(-u / width) * np.sin(np.minimum(u / width, 1) * math.pi)
        hard += g * (np.exp(-u / (width * 0.28)) - 0.6 * np.exp(-u / (width * 0.9)))
    soft, hard = soft - soft.mean(), hard - hard.mean()
    soft, hard = soft / np.abs(soft).max(), hard / np.abs(hard).max()
    at = (phase % 1.0) * size
    i0 = at.astype(int) % size
    frac = at - np.floor(at)
    read = lambda table: table[i0] * (1 - frac) + table[(i0 + 1) % size] * frac
    # Cada ciclo sai um pouco diferente do anterior: é o que tira o ar de buzina.
    cycles = np.floor(phase * len(spots)).astype(int)
    jitter = 1 + spec["rough"] * rng.normal(0, 1, cycles[-1] + 2)[cycles] * np.clip(1.5 - r / spec["red"], 0.3, 1.2)
    a, b = read(soft) * jitter, read(hard) * jitter
    noise = rng.normal(0, 1, n)
    puff = np.clip(read(soft), 0, None)
    rev = np.clip((r - spec["idle"]) / (spec["red"] - spec["idle"]), 0, 1)
    dark = _spectrum(a + noise * puff * 0.10, _body(spec, spec["cut"] * 0.55))
    bright = _spectrum(b * 0.9 + a * 0.4 + noise * puff * 0.22, _body(spec, spec["cut"]))
    mix = np.clip(0.15 + 0.75 * ld + 0.25 * rev, 0, 1)
    level = 0.30 + 0.35 * rev + 0.45 * ld
    out = (dark / (dark.std() + 1e-9) * (1 - mix) + bright / (bright.std() + 1e-9) * mix) * level
    if spec.get("clatter"):  # batida de diesel
        tick = _spectrum(noise * np.clip(read(hard), 0, None) ** 2, [(0, 0), (900, 0), (1800, 1), (4200, 1), (7000, 0), (22050, 0)])
        out += tick / (tick.std() + 1e-9) * spec["clatter"] * (0.5 + 0.5 * ld) * level
    if spec.get("turbo"):
        out += np.sin(2 * math.pi * np.cumsum(1800 + 5200 * rev) / RATE) * spec["turbo"] * ld * rev
    air = _spectrum(noise, [(0, 0), (300, 0.4), (900, 1), (2600, 0.7), (6000, 0.1), (22050, 0)])
    out += air / (air.std() + 1e-9) * spec["hiss"] * (0.4 + ld + rev)
    out = np.tanh(out * spec.get("drive", 1.0) * 0.9)
    # Pneu e vento crescem com a velocidade.
    v = np.interp(t, tc, np.maximum(speed, 0))
    road = _spectrum(rng.normal(0, 1, n), [(0, 0), (40, 0.3), (120, 1), (500, 0.55), (1400, 0.18), (4000, 0.05), (22050, 0)])
    out += road / (road.std() + 1e-9) * np.clip(v / 30, 0, 1) ** 1.3 * 0.22
    return out * 0.32, shifts, rpm
