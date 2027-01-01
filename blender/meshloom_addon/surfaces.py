"""Materiais das peças modulares: textura gerada aqui, em escala real, que sai no GLB.

Cada superfície é uma imagem que se repete sem emenda (cor e relevo) e vale em metros: a UV
das peças é medida, então tijolo tem tamanho de tijolo em qualquer parede.
"""

import re

import bpy
import numpy as np

from . import tools

SIZE = 512


def _noise(rng, scale, stretch=(1.0, 1.0)):
    """Ruído suave que emenda nas bordas: ruído branco filtrado em frequência."""
    f = np.fft.fft2(rng.normal(size=(SIZE, SIZE)))
    fy, fx = np.meshgrid(np.fft.fftfreq(SIZE) * SIZE, np.fft.fftfreq(SIZE) * SIZE, indexing="ij")
    r2 = (fx * stretch[0]) ** 2 + (fy * stretch[1]) ** 2
    out = np.real(np.fft.ifft2(f * np.exp(-r2 / (2 * scale**2))))
    out -= out.mean()
    return out / (np.abs(out).max() + 1e-9)


def _grid():
    y, x = np.meshgrid((np.arange(SIZE) + 0.5) / SIZE, (np.arange(SIZE) + 0.5) / SIZE, indexing="ij")
    return x, y


def _blocks(rng, cols, rows, joint, shift=0.5, wide=1.0):
    """Fiadas de blocos: devolve (junta 0..1, tom por bloco)."""
    x, y = _grid()
    row = np.floor(y * rows).astype(int)
    xs = x * cols + (row % 2) * shift
    col = np.floor(xs).astype(int) % cols
    tone = rng.random((rows, cols))[row, col]
    fx, fy = xs % 1.0, (y * rows) % 1.0
    edge = np.minimum(np.minimum(fx, 1 - fx) * wide * rows / cols, np.minimum(fy, 1 - fy)) / joint
    return np.clip(1.5 - edge, 0, 1), tone


def _wood(rng, rings=9.0):
    x, y = _grid()
    warp = _noise(rng, 3, (6, 1)) * 0.10 + _noise(rng, 10, (10, 1)) * 0.02
    grain = 0.5 + 0.5 * np.sin((y + warp) * rings * 2 * np.pi)
    fiber = _noise(rng, 130, (30, 1))
    return grain, fiber


def _brick(rng, c):
    joint, tone = _blocks(rng, 4, 12, 0.10, wide=3.0)
    speck = _noise(rng, 60)
    rgb = c * (0.78 + 0.40 * tone + 0.16 * speck)[..., None]
    rgb = rgb * (1 - joint[..., None]) + np.array([0.62, 0.59, 0.54]) * (0.9 + 0.1 * speck)[..., None] * joint[..., None]
    return rgb, (1 - joint) * 0.008 + speck * 0.0012


def _stone(rng, c):
    joint, tone = _blocks(rng, 3, 6, 0.07, wide=1.7)
    rough = _noise(rng, 14)
    rgb = c * (0.74 + 0.42 * tone + 0.22 * rough)[..., None]
    rgb = rgb * (1 - 0.55 * joint[..., None])
    return rgb, (1 - joint) * 0.02 + rough * 0.006


def _plaster(rng, c):
    a, b = _noise(rng, 5), _noise(rng, 90)
    return c * (1 + 0.035 * a + 0.02 * b)[..., None], b * 0.0006


def _concrete(rng, c):
    a, b, d = _noise(rng, 4), _noise(rng, 40), _noise(rng, 170)
    pits = np.clip((d - 0.45) * 4, 0, 1)
    return c * (1 + 0.14 * a + 0.08 * b - 0.35 * pits)[..., None], b * 0.0008 - pits * 0.002


def _timber(rng, c):
    grain, fiber = _wood(rng)
    return c * (0.80 + 0.24 * grain + 0.20 * fiber)[..., None], fiber * 0.0005


def _boards(rng, c):
    joint, tone = _blocks(rng, 1, 8, 0.03, shift=0.37, wide=9.0)
    grain, fiber = _wood(rng, 40.0)
    return c * ((0.74 + 0.34 * tone + 0.12 * grain + 0.18 * fiber) * (1 - 0.7 * joint))[..., None], (1 - joint) * 0.003 + fiber * 0.0004


def _roof_tile(rng, c):
    # Telha capa-canal: onda na largura e degrau a cada fiada.
    x, y = _grid()
    row = np.floor(y * 3).astype(int)
    fy = (y * 3) % 1.0
    wave = np.abs(np.sin(x * 5 * np.pi))
    tone = rng.random((3, 5))[row, np.floor(x * 5).astype(int) % 5]
    rgb = c * ((0.55 + 0.45 * wave) * (0.80 + 0.32 * tone) * (0.62 + 0.38 * np.clip((1 - fy) * 9, 0, 1)) + 0.08 * _noise(rng, 40))[..., None]
    return np.clip(rgb, 0, 1), wave * 0.045 + (1 - fy) * 0.022


def _shingle(rng, c):
    joint, tone = _blocks(rng, 5, 8, 0.05, wide=1.4)
    x, y = _grid()
    lap = (y * 8) % 1.0
    return c * ((0.70 + 0.45 * tone + 0.14 * _noise(rng, 70)) * (1 - 0.6 * joint) * (0.7 + 0.3 * np.clip((1 - lap) * 7, 0, 1)))[..., None], (1 - joint) * 0.006 + (1 - lap) * 0.008


def _tile(rng, c):
    joint, tone = _blocks(rng, 4, 4, 0.025, shift=0.0)
    rgb = c * (0.95 + 0.07 * tone)[..., None]
    return rgb * (1 - joint[..., None]) + 0.66 * joint[..., None], (1 - joint) * 0.0025


def _marble(rng, c):
    n = _noise(rng, 4) * 2.2 + _noise(rng, 14) * 0.6
    vein = np.exp(-np.abs(np.sin(n * 3.1)) * 14)
    return c * (1 - 0.42 * vein + 0.03 * _noise(rng, 30))[..., None], np.zeros((SIZE, SIZE))


def _metal(rng, c):
    brush = _noise(rng, 150, (0.02, 1.0))
    return c * (1 + 0.05 * brush)[..., None], brush * 0.00008


def _rust(rng, c):
    a, b = _noise(rng, 6), _noise(rng, 45)
    m = np.clip((a + 0.5 * b) * 3 + 0.4, 0, 1)[..., None]
    return c * (0.9 + 0.12 * b)[..., None] * (1 - m) + np.array([0.36, 0.17, 0.08]) * (1 + 0.45 * b)[..., None] * m, m[..., 0] * (0.0008 + 0.0008 * b)


def _asphalt(rng, c):
    n = _noise(rng, 190)
    return c * (1 + 0.45 * n + 0.08 * _noise(rng, 4))[..., None], n * 0.003


def _grass(rng, c):
    n, m = _noise(rng, 150), _noise(rng, 7)
    return c * np.stack([1 + 0.45 * n + 0.22 * m, 1 + 0.38 * n + 0.10 * m, 1 + 0.35 * n], 2), n * 0.012


def _earth(rng, c):
    n, m = _noise(rng, 70), _noise(rng, 8)
    return c * (1 + 0.28 * n + 0.22 * m)[..., None], n * 0.008 + m * 0.01


def _cloth(rng, c):
    x, y = _grid()
    weave = 0.5 + 0.25 * np.sin(x * 96 * 2 * np.pi) + 0.25 * np.sin(y * 96 * 2 * np.pi)
    return c * (0.86 + 0.20 * weave + 0.06 * _noise(rng, 20))[..., None], weave * 0.0004


def _bark(rng, c):
    furrow = _noise(rng, 40, (1.0, 6.0))
    ridge = np.clip(np.abs(furrow) * 3.2, 0, 1)
    fine = _noise(rng, 130, (1, 3))
    return c * (0.55 + 0.55 * ridge + 0.16 * fine)[..., None], ridge * 0.012 + fine * 0.0015


def _white_bark(rng, c):
    dash = np.clip((_noise(rng, 26, (0.5, 5.0)[::-1]) - 0.30) * 5, 0, 1)
    fine = _noise(rng, 90, (1, 3))
    return c * (0.96 + 0.05 * fine)[..., None] * (1 - 0.80 * dash)[..., None], -dash * 0.002


def _leafy(rng, c):
    # Cada folha lê um ponto: manchas largas dão tons diferentes de folha para folha.
    a, b = _noise(rng, 26), _noise(rng, 9)
    warm = np.clip(a * 1.6, -1, 1)
    return c * np.stack([1 + 0.42 * warm + 0.18 * b, 1 + 0.26 * warm + 0.16 * b, 1 + 0.10 * warm], 2), np.zeros((SIZE, SIZE))


def _rock(rng, c):
    a, b, d = _noise(rng, 5), _noise(rng, 22), _noise(rng, 110)
    moss = np.clip((_noise(rng, 6) - 0.30) * 3, 0, 1)[..., None] * 0.35
    rgb = c * (0.92 + 0.22 * a + 0.20 * b + 0.18 * d)[..., None]
    return rgb * (1 - moss) + np.array([0.33, 0.38, 0.24]) * (1 + 0.3 * d)[..., None] * moss, b * 0.02 + d * 0.006


def _sand(rng, c):
    n, rip = _noise(rng, 200), _noise(rng, 16, (0.8, 3.0))
    return c * (1 + 0.10 * n + 0.07 * rip)[..., None], rip * 0.02 + n * 0.002


def _water(rng, c):
    n = _noise(rng, 12) + 0.5 * _noise(rng, 34)
    return np.broadcast_to(c, (SIZE, SIZE, 3)) * (1 + 0.06 * n)[..., None], n * 0.018


def _cells(rng, count, stretch=1.0):
    """Células que emendam: (distância ao centro, distância à borda, tom), para escama e pele."""
    x, y = _grid()
    k = int(round(count))
    gy, gx = np.meshgrid(np.arange(k), np.arange(k), indexing="ij")
    px, py = (gx + 0.5 + rng.uniform(-0.32, 0.32, (k, k))) / k, (gy + 0.5 + rng.uniform(-0.32, 0.32, (k, k))) / k
    tone = rng.random((k, k))
    cx, cy = np.floor(x * k).astype(int), np.floor(y * k).astype(int)
    d1, d2, t = np.full((SIZE, SIZE), 9.0), np.full((SIZE, SIZE), 9.0), np.zeros((SIZE, SIZE))
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            ix, iy = (cx + i) % k, (cy + j) % k
            dx, dy = x - px[iy, ix], y - py[iy, ix]
            dx, dy = dx - np.round(dx), dy - np.round(dy)
            d = np.hypot(dx, dy * stretch) * k
            near = d < d1
            d2 = np.where(near, d1, np.minimum(d2, d))
            t = np.where(near, tone[iy, ix], t)
            d1 = np.where(near, d, d1)
    return d1, d2 - d1, t


def _scales(rng, c):
    """Escamas em fileiras, como telha."""
    x, y = _grid()
    n = 14
    best, tone, ts = np.zeros((SIZE, SIZE)), np.zeros((SIZE, SIZE)), rng.random((n * 2, n))
    for layer in range(3):
        row = np.floor(y * n * 2).astype(int) - layer
        fx = x * n + (row % 2) * 0.5
        dx, dy = (fx % 1.0) - 0.5, (y * n * 2 - row) / 2
        shape = 1 - np.sqrt((dx / 0.55) ** 2 + ((dy - 0.35) / 0.75) ** 2)
        high = np.where(shape > 0, np.sqrt(np.clip(shape, 0, 1)) * (1 - 0.22 * layer), 0)
        over = high > best
        tone = np.where(over, ts[row % (n * 2), np.floor(fx).astype(int) % n], tone)
        best = np.maximum(best, high)
    blot = _noise(rng, 5)
    return c * (0.42 + 0.62 * best + 0.22 * (tone - 0.5) + 0.22 * blot)[..., None], best * 0.012


def _hide(rng, c):
    """Couro vivo: gomos, rugas e manchas."""
    d, edge, tone = _cells(rng, 22)
    crease = np.clip(edge * 3.2, 0, 1)
    blot, fine = _noise(rng, 5), _noise(rng, 90)
    rgb = c * (0.62 + 0.36 * crease + 0.1 * (tone - 0.5) + 0.07 * fine)[..., None]
    rgb = rgb * np.stack([1 + 0.2 * blot, 1 + 0.12 * blot, 1 + 0.06 * blot], 2)
    return rgb, crease * 0.004 + fine * 0.0008


def _fur(rng, c):
    strand, clump, blot = _noise(rng, 150, (1.0, 9.0)), _noise(rng, 34, (1.0, 4.0)), _noise(rng, 5)
    return c * (0.82 + 0.42 * strand + 0.4 * clump + 0.14 * blot)[..., None], strand * 0.004 + clump * 0.008


def _bone(rng, c):
    crack = np.clip(1 - np.abs(_noise(rng, 14, (1.0, 2.5))) * 26, 0, 1)
    blot, fine = _noise(rng, 6), _noise(rng, 70)
    rgb = c * (0.93 + 0.12 * blot + 0.06 * fine - 0.22 * crack)[..., None]
    return rgb * np.stack([1 + 0 * blot, 0.99 - 0.05 * np.abs(blot), 0.97 - 0.14 * np.abs(blot)], 2), -crack * 0.002 + fine * 0.0006


def _rot(rng, c):
    a, b, veins = _noise(rng, 7), _noise(rng, 30), np.clip(1 - np.abs(_noise(rng, 11)) * 20, 0, 1)
    sore = np.clip((a - 0.28) * 5, 0, 1)[..., None]
    rgb = c * (0.86 + 0.24 * b + 0.12 * a - 0.2 * veins)[..., None]
    return rgb * (1 - sore) + np.array([0.34, 0.08, 0.07]) * (1 + 0.4 * b)[..., None] * sore, b * 0.003 - sore[..., 0] * 0.004


# nome: (gerador ou None, tamanho em m [u, v], cor, rugosidade, metal, extras)
SURFACES = {
    "tijolo": (_brick, (1.0, 0.96), "#A4553A", 0.9, 0, {}),
    "pedra": (_stone, (1.5, 1.3), "#8E8A80", 0.92, 0, {}),
    "reboco": (_plaster, (2.0, 2.0), "#E9E4D8", 0.9, 0, {}),
    "concreto": (_concrete, (2.0, 2.0), "#A3A19B", 0.88, 0, {}),
    "madeira": (_timber, (1.2, 0.35), "#A9713F", 0.55, 0, {}),
    "madeira_escura": (_timber, (1.2, 0.35), "#5A3822", 0.5, 0, {}),
    "madeira_pintada": (_timber, (1.2, 0.35), "#F1EFE9", 0.45, 0, {"flat": 0.75}),
    "assoalho": (_boards, (1.8, 0.96), "#A0693C", 0.42, 0, {}),
    "telha": (_roof_tile, (1.0, 1.05), "#B4573A", 0.85, 0, {}),
    "telha_plana": (_shingle, (1.25, 1.05), "#4E5156", 0.9, 0, {}),
    "azulejo": (_tile, (0.8, 0.8), "#F2F3F1", 0.18, 0, {}),
    "piso_ceramico": (_tile, (2.0, 2.0), "#CFC6B6", 0.3, 0, {}),
    "marmore": (_marble, (1.6, 1.6), "#F0EEEA", 0.15, 0, {}),
    "metal": (_metal, (0.6, 0.6), "#B9BDC2", 0.32, 1, {}),
    "metal_escuro": (_metal, (0.6, 0.6), "#3A3D42", 0.42, 1, {}),
    "metal_pintado": (_plaster, (1.0, 1.0), "#2F6DB5", 0.38, 0, {"coat": 0.4}),
    "ferrugem": (_rust, (1.2, 1.2), "#7C6A5C", 0.85, 0.3, {}),
    "latao": (_metal, (0.6, 0.6), "#C9A24B", 0.28, 1, {}),
    "asfalto": (_asphalt, (2.0, 2.0), "#3B3C3E", 0.95, 0, {}),
    "grama": (_grass, (2.5, 2.5), "#4F7A32", 0.98, 0, {}),
    "terra": (_earth, (2.5, 2.5), "#7A5B3E", 1.0, 0, {}),
    "tecido": (_cloth, (0.4, 0.4), "#6E7F8D", 0.95, 0, {"sheen": 0.3}),
    "couro": (_plaster, (0.3, 0.3), "#5B3423", 0.45, 0, {}),
    "plastico": (None, (1, 1), "#D9DADC", 0.35, 0, {}),
    "borracha": (None, (1, 1), "#1E1F21", 0.85, 0, {}),
    "vidro": (None, (1, 1), "#D5E6EA", 0.03, 0, {"alpha": 0.22}),
    "vidro_escuro": (None, (1, 1), "#0A0D0F", 0.03, 0, {"alpha": 0.72}),
    "lataria": (None, (1, 1), "#B3121D", 0.32, 0.25, {"coat": 1.0}),
    "preto_brilhante": (None, (1, 1), "#0B0C0E", 0.12, 0, {"coat": 0.6}),
    "plastico_preto": (None, (1, 1), "#17181A", 0.6, 0, {}),
    "cromado": (None, (1, 1), "#D9DCE0", 0.08, 1, {}),
    "lanterna": (None, (1, 1), "#A30B12", 0.12, 0, {"glow": 0.35, "coat": 1.0}),
    "farol": (None, (1, 1), "#F4F8FF", 0.2, 0, {"glow": 3.0}),
    "casca": (_bark, (0.9, 1.6), "#6B4F3A", 0.95, 0, {}),
    "casca_clara": (_white_bark, (0.7, 0.9), "#E8E4DA", 0.75, 0, {}),
    "folha": (_leafy, (1.0, 1.0), "#4E7F33", 0.55, 0, {"thin": 0.35}),
    "petala": (_leafy, (1.0, 1.0), "#F1D9E2", 0.6, 0, {"flat": 0.55, "thin": 0.3}),
    "rocha": (_rock, (2.4, 2.4), "#8B8780", 0.93, 0, {}),
    "areia": (_sand, (3.0, 3.0), "#D9BE8C", 1.0, 0, {}),
    "neve": (_sand, (4.0, 4.0), "#F3F6FA", 0.7, 0, {"flat": 0.6}),
    "agua": (_water, (4.0, 4.0), "#1D5C6B", 0.05, 0, {"alpha": 0.86}),
    "lava": (None, (1, 1), "#FF5A14", 0.8, 0, {"glow": 7.0}),
    "luz": (None, (1, 1), "#FFE3B0", 0.5, 0, {"glow": 6.0}),
    "luz_vermelha": (None, (1, 1), "#FF3524", 0.5, 0, {"glow": 5.0}),
    "escama": (_scales, (0.7, 0.7), "#4E7A3A", 0.45, 0.0, {"coat": 0.25}),
    "pele_monstro": (_hide, (0.6, 0.6), "#6E8A5A", 0.6, 0, {}),
    "pelo": (_fur, (0.5, 0.5), "#5B4A3C", 0.95, 0, {"sheen": 0.4}),
    "osso": (_bone, (0.7, 0.7), "#E8DFC8", 0.55, 0, {}),
    "podre": (_rot, (0.8, 0.8), "#7E8F6A", 0.7, 0, {}),
    "gosma": (None, (1, 1), "#5FD35A", 0.08, 0, {"alpha": 0.68, "coat": 1.0}),
    "olho": (None, (1, 1), "#F4F1E6", 0.08, 0, {"coat": 1.0}),
    "luz_azul": (None, (1, 1), "#3FA9FF", 0.5, 0, {"glow": 5.0}),
}


def _image(name, rgb, data=False):
    old = bpy.data.images.get(name)
    if old is not None:
        return old
    img = bpy.data.images.new(name, SIZE, SIZE, alpha=False)
    if data:
        img.colorspace_settings.name = "Non-Color"
    px = np.ones((SIZE, SIZE, 4), np.float32)
    px[:, :, :3] = np.clip(rgb, 0, 1)
    img.pixels.foreach_set(px.ravel())
    img.update()
    img.pack()
    return img


def size_of(kind):
    return SURFACES[kind][1]


def has_grain(mat):
    return (mat[0] if isinstance(mat, tuple) else mat).startswith("madeira")


def flat(kind, color=None):
    """Mesma superfície em cor chapada, para low poly. Vidro, luz e metal guardam o jeito deles."""
    make, _, base, _, metal, extra = SURFACES[kind]
    if kind in ("vidro", "vidro_escuro"):
        return material("plastico", color or ("#9CC4D4" if kind == "vidro" else "#2C3A44"))
    if "glow" in extra and extra["glow"] > 1 or (metal and make is None):
        return material(kind, color)
    return material("plastico", color or base)


def material(kind, color=None):
    """Material pronto, um por superfície e cor; a mesma chamada devolve o mesmo material."""
    if kind not in SURFACES:
        raise tools.ToolError("INVALID_PARAM", f"material não tem {kind!r}.", f"Use: {', '.join(SURFACES)}.")
    make, (w, h), base, rough, metal, extra = SURFACES[kind]
    if color is not None and not re.match(r"^#[0-9A-Fa-f]{6}$", str(color)):
        raise tools.ToolError("INVALID_PARAM", "A cor precisa ser hex #RRGGBB.", 'Ex.: "#C2512F".')
    color = (color or base).upper()
    name = f"SN_Mat_{kind.title().replace('_', '')}_{color[1:]}"
    found = bpy.data.materials.get(name)
    if found is not None:
        return found
    linear = tools._hex_to_linear(color)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    bsdf = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = linear
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if "coat" in extra:
        bsdf.inputs["Coat Weight"].default_value = extra["coat"]
    if "sheen" in extra:
        bsdf.inputs["Sheen Weight"].default_value = extra["sheen"]
        if kind == "tecido":
            bsdf.inputs["Sheen Tint"].default_value = tools.sheen_tint(linear)
    if "alpha" in extra:
        bsdf.inputs["Alpha"].default_value = extra["alpha"]
        mat.surface_render_method = "BLENDED"
        linear = (*linear[:3], 0.3)
    if "thin" in extra:  # folha deixa passar luz
        bsdf.inputs["Subsurface Weight"].default_value = extra["thin"]
        bsdf.inputs["Subsurface Radius"].default_value = (0.02, 0.03, 0.01)
        bsdf.inputs["Subsurface Scale"].default_value = 0.05
    if "glow" in extra:
        bsdf.inputs["Emission Color"].default_value = linear
        bsdf.inputs["Emission Strength"].default_value = extra["glow"]
    mat.diffuse_color, mat.roughness, mat.metallic = linear, rough, metal
    if make is not None:
        rng = np.random.default_rng(sum(map(ord, kind)))
        srgb = np.array([int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)])
        rgb, height = make(rng, srgb)
        if "flat" in extra:
            rgb = rgb * (1 - extra["flat"]) + srgb * extra["flat"]
        paint = tree.nodes.new("ShaderNodeTexImage")
        paint.image = _image(f"SN_Tex_{kind}_{color[1:]}", rgb)
        paint.location = (-420, 200)
        tree.links.new(paint.outputs["Color"], bsdf.inputs["Base Color"])
        if np.ptp(height) > 1e-6:
            dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * SIZE / (2 * w)
            dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * SIZE / (2 * h)
            n = np.stack([-dx, -dy, np.ones_like(dx)], 2)
            n /= np.linalg.norm(n, axis=2, keepdims=True)
            relief = tree.nodes.new("ShaderNodeTexImage")
            relief.image = _image(f"SN_Rel_{kind}", n * 0.5 + 0.5, data=True)
            relief.location = (-680, -200)
            bump = tree.nodes.new("ShaderNodeNormalMap")
            bump.location = (-240, -200)
            tree.links.new(relief.outputs["Color"], bump.inputs["Color"])
            tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
        tree.nodes.active = paint
    mat["meshloom_preset"], mat["meshloom_texture"] = "custom", "image" if make else "none"
    mat["meshloom_base_color"], mat["meshloom_roughness"], mat["meshloom_metallic"] = color, rough, metal
    return mat
