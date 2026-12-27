"""Gera a parte "gente" do acervo do Meshloom a partir dos dados CC0 do MakeHuman.

    python gente.py <mpfb/data> <pacotes extraídos> <saída>

Entrada: a pasta data do MPFB (corpo, alvos, pesos) e os pacotes *_cc0.zip de
static.makehumancommunity.org extraídos juntos. Saída: npz e texturas que o addon lê
direto (living.py), sem o plugin MPFB e sem texto para interpretar em tempo de uso.
"""

import glob
import gzip
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageFilter

DATA, PACKS, OUT = sys.argv[1:4]
SKINS = [f"{a}_{r}_{g}" for a in ("young", "middleage", "old") for r in ("african", "asian", "caucasian") for g in ("female", "male")]
HAIR = {
    # Os penteados são fios gerados pelo addon (hair.py); esta malha só diz onde nasce cabelo.
    "raspado": "short04",
}
# slug: (peça original, parte que cobre, quem veste)
CLOTHES = {
    "jeans_camiseta_f": ("female_casualsuit01", "inteira", "f"), "jeans_camiseta_m": ("male_casualsuit04", "inteira", "m"),
    "jeans_camiseta_cinza_m": ("male_casualsuit06", "inteira", "m"), "jeans_manga_longa_m": ("male_casualsuit02", "inteira", "m"),
    "jeans_camisa_listrada_m": ("male_casualsuit03", "inteira", "m"), "jeans_jaqueta_m": ("male_casualsuit05", "inteira", "m"),
    "jeans_camisa_jeans_m": ("male_casualsuit01", "inteira", "m"), "macacao_trabalho_m": ("male_worksuit01", "inteira", "m"),
    "camisa_saia_f": ("female_elegantsuit01", "inteira", "f"), "terno_m": ("toigo_male_suit_3", "inteira", "m"),
    "terno_gravata_m": ("male_elegantsuit01", "inteira", "m"), "smoking_m": ("toigo_suit_with_jacket_and_bowtie", "inteira", "m"),
    "terninho_f": ("toigo_female_suit", "inteira", "f"), "terninho_calca_f": ("toigo_female_double-breasted_suit", "inteira", "f"),
    "vestido_reto_f": ("toigo_shift_dress", "inteira", "f"), "vestido_estampado_f": ("aethelraed_flapper_dress", "inteira", "f"),
    "vestido_rodado_f": ("toigo_camisole_dress_with_full_skirt", "inteira", "f"), "vestido_longo_f": ("toigo_halter_dress_midi", "inteira", "f"),
    "vestido_verao_f": ("wdg_mycenaean_tunic", "inteira", "f"), "quimono_f": ("mindfront_kimono", "inteira", "f"),
    "camiseta_f": ("joepal_crude_t-shirt_female", "cima", "f"), "camiseta_m": ("elvs_crude_t-shirt_male", "cima", "m"),
    "camiseta_justa": ("toigo_basic_tucked_t-shirt", "cima", "fm"), "polo_m": ("namuhekam_male_polo_shirt", "cima", "m"),
    "sueter": ("toigo_fisherman_sweater", "cima", "fm"),
    "calca_social": ("toigo_wool_pants", "baixo", "fm"), "calca_cargo": ("cortu_cargo_pants", "baixo", "fm"),
    "calca_larga": ("toigo_harem_pants", "baixo", "f"),
    "sapato_marrom": ("shoes01", "pes", "fm"), "sapato_preto": ("shoes04", "pes", "fm"), "mocassim": ("shoes03", "pes", "fm"),
    "tenis_branco": ("shoes05", "pes", "fm"), "tenis_azul": ("shoes06", "pes", "fm"), "bota_f": ("toigo_ankle_boots_female", "pes", "f"),
    "bota_m": ("toigo_ankle_boots_male", "pes", "m"), "sapatilha_f": ("toigo_ballet_flats", "pes", "f"),
    "chapeu": ("fedora01", "cabeca", "fm"),
}
PARTS = {
    "olhos": ("eyes", "high-poly"), "dentes": ("teeth", "teeth_base"), "lingua": ("tongue", "tongue01"),
    "cilios": ("eyelashes", "eyelashes02"), "cilios_f": ("eyelashes", "eyelashes01"),
    **{f"sobrancelha_{i}": ("eyebrows", f"eyebrow{i:03d}") for i in (1, 2, 4, 6, 8, 10)},
}
# O logotipo da marca MakeHuman sai da camiseta: caixa (x0, y0, x1, y1) e de onde vem o remendo
# (dx, dy), em fração da textura.
LOGOS = {
    "roupa_jeans_camiseta_f": [((0.700, 0.144, 0.876, 0.318), (-0.176, 0.0))],
    "roupa_jeans_camiseta_m": [((0.484, 0.090, 0.632, 0.236), (0.0, 0.134))],
    "roupa_jeans_manga_longa_m": [((0.484, 0.096, 0.636, 0.240), (0.0, 0.134))],
    "roupa_jeans_camiseta_cinza_m": [((0.195, 0.116, 0.292, 0.164), (0.0, 0.050)), ((0.442, 0.120, 0.626, 0.204), (0.0, 0.085))],
}
# Só a parte de cima muda de cor: o jeans continua jeans.
TINT = {
    "jeans_camiseta_f": [(0, 0, 1, 0.425), (0.72, 0, 1, 1)], "jeans_camiseta_m": [(0, 0, 1, 0.395)],
    "jeans_camiseta_cinza_m": [(0, 0, 1, 0.42)], "jeans_manga_longa_m": [(0, 0, 1, 0.40), (0.70, 0, 1, 1)],
}
EYES = {"castanho": "brown", "castanho_claro": "brownlight", "verde": "green", "azul": "blue", "cinza": "grey"}
FACE_DIRS = ("head", "nose", "chin", "cheek", "mouth", "eyes", "ears", "eyebrows", "forehead")
FACE_SKIP = re.compile(r"pointed|triangle|age|trans-(in|out)$|shape-square|epicanthus")


def read_obj(path):
    v, vt, faces, uvs = [], [], [], []
    for line in open(path, encoding="utf-8", errors="ignore"):
        p = line.split()
        if not p:
            continue
        if p[0] == "v":
            v.append([float(x) for x in p[1:4]])
        elif p[0] == "vt":
            vt.append([float(x) for x in p[1:3]])
        elif p[0] == "f":
            c = [q.split("/") for q in p[1:]]
            if len(c) > 4:
                raise SystemExit(f"{path}: face com {len(c)} lados")
            f = [int(q[0]) - 1 for q in c] + [-1] * (4 - len(c))
            t = [int(q[1]) - 1 if len(q) > 1 and q[1] else -1 for q in c] + [-1] * (4 - len(c))
            faces.append(f)
            uvs.append(t)
    uv = np.array(vt + [[0, 0]], np.float32)[np.array(uvs)]
    return np.array(v, np.float32), np.array(faces, np.int32), uv


def read_target(path):
    rows = [l.split() for l in gzip.open(path, "rt", encoding="utf-8", errors="ignore") if l.strip() and l[0] not in "#\""]
    if not rows:
        return np.zeros(0, np.uint16), np.zeros((0, 3), np.float16)
    a = np.array(rows, np.float64)
    return a[:, 0].astype(np.uint16), a[:, 1:4].astype(np.float32).astype(np.float16)


def find(kind, name, ext):
    hits = sorted(glob.glob(os.path.join(PACKS, kind, glob.escape(name), "*" + ext)))
    if not hits:
        raise SystemExit(f"faltou {kind}/{name}{ext}")
    return hits[0]


def read_mhclo(path):
    refs, weights, offsets, scale, delete, mode, obj, mat = [], [], [], [[0, 0, 1.0]] * 3, [], "", None, None
    for line in open(path, encoding="utf-8", errors="ignore"):
        p = line.split()
        if not p or p[0].startswith("#"):
            continue
        if p[0] in ("x_scale", "y_scale", "z_scale"):
            scale["xyz".index(p[0][0])] = [int(p[1]), int(p[2]), float(p[3])]
            scale = list(scale)
            continue
        if p[0] in ("obj_file", "material"):
            obj, mat = (p[1], mat) if p[0] == "obj_file" else (obj, p[1])
            continue
        if p[0] in ("verts", "delete_verts"):
            mode = p[0]
            continue
        if not re.match(r"^-?\.?\d", p[0]):
            mode = mode if mode == "verts" and not refs else ""
            continue
        if mode == "verts":
            if len(p) == 1:
                refs.append([int(p[0])] * 3); weights.append([1, 0, 0]); offsets.append([0, 0, 0])
            else:
                refs.append([int(x) for x in p[:3]]); weights.append([float(x) for x in p[3:6]])
                offsets.append([float(x) for x in p[6:9]] if len(p) >= 9 else [0, 0, 0])
        elif mode == "delete_verts":
            nums = re.findall(r"(\d+)\s*-\s*(\d+)|(\d+)", line)
            for a, b, c in nums:
                delete += [int(c)] if c else list(range(int(a), int(b) + 1))
    return obj, mat, np.array(refs, np.uint16), np.array(weights, np.float32), np.array(offsets, np.float32), scale, np.array(delete, np.uint16)


def read_mat(path):
    out = {}
    for line in open(path, encoding="utf-8", errors="ignore"):
        p = line.split(None, 1)
        if len(p) == 2 and p[0] in ("diffuseTexture", "normalmapTexture", "aomapTexture", "diffuseColor"):
            out[p[0]] = p[1].strip()
    return out


def see_through(im, uv):
    """A transparência aparece na peça, ou é só sobra entre as ilhas do UV?"""
    if "A" not in im.getbands():
        return False
    if uv is None:
        return True
    a = np.asarray(im.getchannel("A"))
    p = np.concatenate([uv.reshape(-1, 2), uv[:, :3].mean(1), uv[:, [0, 2]].mean(1)]) % 1.0
    seen = a[((1 - p[:, 1]) * (a.shape[0] - 1)).astype(int), (p[:, 0] * (a.shape[1] - 1)).astype(int)]
    return bool((seen < 128).mean() > 0.004)


def texture(path, dest, size, ao=None, alpha=False, quality=88, uv=None):
    im = Image.open(path)
    keep = alpha and see_through(im, uv)
    im = im.convert("RGBA" if keep else "RGB")
    if max(im.size) > size:
        k = size / max(im.size)
        im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    if ao:
        a = np.asarray(Image.open(ao).convert("L").resize(im.size, Image.LANCZOS), np.float32)[..., None] / 255
        rgb = np.asarray(im, np.float32).copy()
        rgb[..., :3] *= 0.45 + 0.55 * a
        im = Image.fromarray(rgb.astype(np.uint8), im.mode)
    for (x0, y0, x1, y1), (dx, dy) in LOGOS.get(os.path.basename(dest), []):
        w, h = im.size
        box = tuple(round(k) for k in (x0 * w, y0 * h, x1 * w, y1 * h))
        patch = im.crop(tuple(b + round(k) for b, k in zip(box, (dx * w, dy * h, dx * w, dy * h))))
        soft = Image.new("L", patch.size, 0)
        edge = max(4, round(0.008 * w))
        soft.paste(255, (edge, edge, patch.width - edge, patch.height - edge))
        im.paste(patch, box[:2], soft.filter(ImageFilter.GaussianBlur(edge / 2)))
    if keep:
        im.save(dest + ".png", optimize=True)
        return os.path.basename(dest) + ".png"
    im.save(dest + ".jpg", quality=quality, optimize=True)
    return os.path.basename(dest) + ".jpg"


def asset(slug, kind, name, alpha, size, log):
    path = find(kind, name, ".mhclo")
    folder = os.path.dirname(path)
    obj, mat, refs, weights, offsets, scale, delete = read_mhclo(path)
    v, faces, uv = read_obj(os.path.join(folder, obj))
    if len(refs) != len(v):
        raise SystemExit(f"{slug}: {len(refs)} referências para {len(v)} vértices")
    np.savez_compressed(os.path.join(OUT, "pecas", slug + ".npz"), faces=faces, uv=uv.astype(np.float32), refs=refs,
                        weights=weights, offsets=offsets, scale=np.array(scale, np.float64), delete=delete)
    entry = {"origem": name}
    if kind != "eyes":
        mats = glob.glob(os.path.join(folder, "*.mhmat"))
        m = read_mat(os.path.join(folder, mat) if mat and os.path.exists(os.path.join(folder, mat)) else mats[0])
        here = lambda key: os.path.join(folder, m[key]) if m.get(key) and os.path.exists(os.path.join(folder, m[key])) else None
        if here("diffuseTexture"):
            entry["cor"] = texture(here("diffuseTexture"), os.path.join(OUT, "texturas", slug), size, here("aomapTexture"), alpha, uv=uv if kind == "clothes" else None)
        else:
            log.append(f"{slug} sem textura de cor")
        if here("normalmapTexture"):
            entry["normal"] = texture(here("normalmapTexture"), os.path.join(OUT, "texturas", slug + "_normal"), 1024, quality=90)
    return entry


def main():
    for d in ("pecas", "texturas"):
        os.makedirs(os.path.join(OUT, d), exist_ok=True)
    v, faces, uv = read_obj(os.path.join(DATA, "3dobjs", "base.obj"))
    groups = {k: r for k, r in json.load(open(os.path.join(DATA, "mesh_metadata", "basemesh_vertex_groups.json"))).items()
              if k.startswith(("joint-", "helper-", "body"))}
    rig = json.load(open(os.path.join(DATA, "rigs", "standard", "weights.game_engine.json")))["weights"]
    names = sorted(k for k in rig if rig[k])
    rows = [(int(i), b, float(w)) for b, n in enumerate(names) for i, w in rig[n]]
    base = {"v": v, "faces": faces, "uv": uv, "w": np.array(rows, np.float32)}
    targets = {}
    T = os.path.join(DATA, "targets")
    for path in sorted(glob.glob(T + "/macrodetails/**/*.target.gz", recursive=True)):
        targets[os.path.relpath(path, T).replace("\\", "/")[:-10]] = path
    for d in FACE_DIRS:
        for path in sorted(glob.glob(f"{T}/{d}/*.target.gz")):
            if not FACE_SKIP.search(os.path.basename(path)[:-10]):
                targets["rosto/" + os.path.basename(path)[:-10]] = path
    for path in sorted(glob.glob(T + "/expression/units/caucasian/*.target.gz")):
        targets["expressao/" + os.path.basename(path)[:-10]] = path
    idx, delta, starts = [], [], [0]
    for path in targets.values():
        i, d = read_target(path)
        idx.append(i); delta.append(d); starts.append(starts[-1] + len(i))
    base.update(t_idx=np.concatenate(idx), t_delta=np.concatenate(delta), t_start=np.array(starts, np.int64))
    np.savez_compressed(os.path.join(OUT, "corpo.npz"), **base)
    log = []
    cat = {"alvos": list(targets), "grupos": groups, "ossos": names, "macro": json.load(open(T + "/macrodetails/macro.json")),
           "peles": {}, "cabelos": {}, "roupas": {}, "partes": {}, "olhos": {}}
    pool = ThreadPoolExecutor(8)

    def skin(s):
        src = [f for f in glob.glob(os.path.join(PACKS, "skins", s, "*.png")) if "diffuse" in f][0]
        return texture(src, os.path.join(OUT, "texturas", "pele_" + s), 2048, quality=91)

    cat["peles"] = dict(zip(SKINS, pool.map(skin, SKINS)))
    # Tom entre as duas peles do mesmo rosto (mesmo UV): o Brasil não cabe em três tons.
    def tones(pair):
        a, g = pair
        one, two = (np.asarray(Image.open(os.path.join(OUT, "texturas", cat["peles"][f"{a}_{r}_{g}"])).resize((2048, 2048)), np.float32) for r in ("caucasian", "african"))
        for tone, k in (("morena", 0.3), ("parda", 0.58)):
            file = f"pele_{a}_{tone}_{g}.jpg"
            Image.fromarray((one * (1 - k) + two * k).astype(np.uint8)).save(os.path.join(OUT, "texturas", file), quality=91, optimize=True)
            cat["peles"][f"{a}_{tone}_{g}"] = file

    list(pool.map(tones, [(a, g) for a in ("young", "middleage", "old") for g in ("female", "male")]))
    for slug, (kind, name) in PARTS.items():
        cat["partes"][slug] = asset(slug, kind, name, True, 1024, log)
    for slug, name in EYES.items():
        cat["olhos"][slug] = texture(os.path.join(PACKS, "eyes", "materials", name + "_eye.png"), os.path.join(OUT, "texturas", "olho_" + slug), 512, alpha=True)
    cat["cabelos"] = dict(zip(HAIR, pool.map(lambda i: asset("cabelo_" + i[0], "hair", i[1], True, 1024, log), HAIR.items())))
    made = pool.map(lambda i: asset("roupa_" + i[0], "clothes", i[1][0], True, 1536, log), CLOTHES.items())
    cat["roupas"] = {slug: {**e, "parte": CLOTHES[slug][1], "para": CLOTHES[slug][2], **({"tinge": TINT[slug]} if slug in TINT else {})} for slug, e in zip(CLOTHES, made)}
    credits = {}
    for f in glob.glob(os.path.join(PACKS, "packs", "*.json")):
        for name, meta in json.load(open(f, encoding="utf-8")).items():
            credits[name] = (meta.get("author"), meta.get("license"))
    used = {e["origem"] for k in ("cabelos", "roupas", "partes") for e in cat[k].values()}
    cat["autores"] = sorted({str(a) for n, (a, l) in credits.items() if any(u.replace("_", "").lower() in n.replace("_", "").replace(" ", "").lower() for u in used)})
    wrong = [n for n, (a, l) in credits.items() if l != "CC0" and any(u in n for u in used)]
    if wrong:
        raise SystemExit(f"licença diferente de CC0: {wrong}")
    json.dump(cat, open(os.path.join(OUT, "gente.json"), "w", encoding="utf-8"), ensure_ascii=False)
    total = sum(os.path.getsize(f) for f in glob.glob(OUT + "/**/*", recursive=True) if os.path.isfile(f))
    print(len(targets), "alvos;", f"{total / 1e6:.0f} MB;", log)


main()
