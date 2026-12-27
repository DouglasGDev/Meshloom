"""Prédios prontos em peças: cada tipo é uma receita de fachada, térreo, cobertura e equipamentos."""

import math

from . import assembly, modules, modules_build, modules_facade, surfaces, tools
from .assembly import Piece

FACADES = modules_facade.KINDS["fachada"][2]
ROOFS = ("plano", "cornija", "guarda_vidro", "duas_aguas", "quatro_aguas", "uma_agua", "shed", "arco", "nenhum")
EXTRAS = {
    "caixa_dagua": "caixa-d'água no telhado", "ar_condicionado": "máquinas de ar no telhado", "antena": "torre de antena", "heliponto": "heliponto",
    "letreiro": "letreiro na frente (sign)", "marquise": "marquise na entrada", "toldo": "toldos no térreo", "escada_incendio": "escada de incêndio na lateral",
    "placas_solares": "placas solares", "claraboia": "claraboia", "chamine": "chaminé", "calcada": "calçada em volta", "jardineiras": "jardineiras na frente",
    "andaime": "andaime na frente", "grua": "grua ao lado", "totem": "totem na rua",
}
T = 0.3  # espessura da fachada

# andares, largura, fundo, pé-direito do tipo, pé-direito do térreo; fachadas; material, cor, caixilho, segunda cor
BASE = {
    "floors": 6, "width_m": 15.0, "depth_m": 12.0, "floor_height_m": 3.0, "ground_height_m": 3.6, "facade": "residencial", "side_facade": None, "back_facade": None, "ground": "portaria", "side_ground": None,
    "material": "reboco", "color": "#E9E4D8", "trim_color": "#2E3236", "second_color": None, "roof": "plano", "extras": (), "sign": None, "tiers": 1,
}
KINDS = {
    "predio_residencial": ("prédio de apartamentos com sacada", {"floors": 8, "width_m": 18.0, "facade": "sacada", "side_facade": "residencial", "second_color": "#B8B2A6", "extras": ("caixa_dagua", "calcada", "jardineiras")}),
    "predio_popular": ("conjunto habitacional simples", {"floors": 5, "width_m": 24.0, "depth_m": 10.0, "ground_height_m": 3.0, "second_color": "#C77F4A", "extras": ("caixa_dagua", "calcada")}),
    "predio_comercial": ("escritórios com lojas no térreo", {"floors": 10, "width_m": 20.0, "depth_m": 16.0, "floor_height_m": 3.4, "ground_height_m": 4.4, "facade": "comercial", "ground": "loja", "color": "#D9D6CF", "extras": ("ar_condicionado", "calcada")}),
    "torre_vidro": ("torre corporativa de vidro", {"floors": 24, "width_m": 26.0, "depth_m": 26.0, "floor_height_m": 3.8, "ground_height_m": 6.0, "facade": "vidro", "ground": "loja", "color": "#16303C", "trim_color": "#3A3D42", "roof": "guarda_vidro", "extras": ("heliponto", "ar_condicionado", "marquise", "calcada")}),
    "arranha_ceu": ("arranha-céu em degraus, clássico", {"floors": 36, "width_m": 30.0, "depth_m": 26.0, "floor_height_m": 3.5, "ground_height_m": 6.0, "facade": "classica", "ground": "loja", "color": "#CDBB9A", "trim_color": "#3A3D42", "roof": "cornija", "tiers": 3, "extras": ("antena", "calcada")}),
    "predio_classico": ("prédio antigo com cornija", {"floors": 5, "width_m": 16.0, "floor_height_m": 3.6, "ground_height_m": 4.4, "facade": "classica", "side_facade": "residencial", "ground": "loja", "color": "#D8B98C", "trim_color": "#F1EFE9", "roof": "cornija", "extras": ("toldo", "calcada")}),
    "predio_tijolo": ("prédio de tijolo com escada de incêndio", {"floors": 5, "width_m": 14.0, "floor_height_m": 3.4, "ground_height_m": 4.0, "facade": "industrial", "side_facade": "residencial", "ground": "loja", "material": "tijolo", "color": "#A4553A", "roof": "cornija", "extras": ("escada_incendio", "caixa_dagua", "calcada")}),
    "sobrado_loja": ("loja embaixo e moradia em cima", {"floors": 2, "width_m": 8.0, "depth_m": 11.0, "ground": "loja", "color": "#E2C79B", "sign": "LOJA", "extras": ("toldo", "letreiro", "caixa_dagua", "calcada")}),
    "hotel": ("hotel com marquise", {"floors": 12, "width_m": 22.0, "depth_m": 15.0, "floor_height_m": 3.1, "ground_height_m": 5.0, "facade": "sacada", "side_facade": "residencial", "ground": "loja", "color": "#EDE3D0", "second_color": "#8C6A46", "sign": "HOTEL", "extras": ("marquise", "letreiro", "ar_condicionado", "jardineiras", "calcada")}),
    "escola": ("escola", {"floors": 2, "width_m": 36.0, "depth_m": 11.0, "floor_height_m": 3.4, "ground_height_m": 3.6, "facade": "comercial", "side_facade": "cega", "color": "#F0D27A", "second_color": "#2F6DB5", "sign": "ESCOLA", "extras": ("letreiro", "marquise", "caixa_dagua", "calcada")}),
    "hospital": ("hospital", {"floors": 6, "width_m": 34.0, "depth_m": 18.0, "floor_height_m": 3.6, "ground_height_m": 4.5, "facade": "comercial", "color": "#F3F5F5", "second_color": "#2E9C8F", "sign": "HOSPITAL", "extras": ("letreiro", "marquise", "heliponto", "ar_condicionado", "calcada")}),
    "bombeiros": ("quartel de bombeiros ou garagem de ambulância", {"floors": 2, "width_m": 18.0, "depth_m": 14.0, "ground_height_m": 4.8, "facade": "residencial", "ground": "garagem", "material": "tijolo", "color": "#9E4A35", "second_color": "#B3121D", "sign": "BOMBEIROS", "extras": ("letreiro", "antena", "calcada")}),
    "shopping": ("shopping ou loja grande", {"floors": 2, "width_m": 50.0, "depth_m": 34.0, "floor_height_m": 5.0, "ground_height_m": 6.0, "facade": "cega", "ground": "loja", "color": "#E4E1DA", "second_color": "#2A2D31", "sign": "SHOPPING", "extras": ("letreiro", "claraboia", "ar_condicionado", "marquise", "totem", "calcada")}),
    "galpao": ("galpão ou centro de distribuição", {"floors": 1, "width_m": 24.0, "depth_m": 36.0, "ground_height_m": 8.0, "ground": "garagem", "side_ground": "chapa", "material": "metal_pintado", "color": "#C6CCD0", "second_color": "#2F6DB5", "roof": "arco", "extras": ()}),
    "fabrica": ("fábrica de tijolo com telhado em serra", {"floors": 2, "width_m": 30.0, "depth_m": 20.0, "floor_height_m": 4.2, "ground_height_m": 4.6, "facade": "industrial", "ground": "industrial", "side_ground": "industrial", "material": "tijolo", "color": "#9C5138", "roof": "shed", "extras": ("chamine",)}),
    "estacionamento": ("edifício-garagem aberto", {"floors": 5, "width_m": 32.0, "depth_m": 18.0, "floor_height_m": 3.0, "ground_height_m": 3.4, "facade": "aberta", "ground": "aberta", "side_ground": "aberta", "material": "concreto", "color": "#A3A19B", "sign": "GARAGEM", "extras": ("letreiro",)}),
    "obra": ("prédio em construção", {"floors": 7, "width_m": 18.0, "depth_m": 14.0, "ground_height_m": 3.2, "facade": None, "ground": None, "material": "concreto", "color": "#A3A19B", "roof": "nenhum", "extras": ("andaime", "grua")}),
    "igreja": ("igreja com torre e cruz", {"floors": 1, "width_m": 11.0, "depth_m": 22.0, "ground_height_m": 7.0, "ground": "classica", "side_ground": "classica", "color": "#F1ECE0", "trim_color": "#5A3822", "roof": "duas_aguas", "extras": ("calcada",)}),
    "celeiro": ("celeiro de fazenda", {"floors": 1, "width_m": 11.0, "depth_m": 16.0, "ground_height_m": 4.8, "ground": "garagem", "side_ground": "cega", "material": "madeira_pintada", "color": "#9C2A20", "trim_color": "#F1EFE9", "second_color": "#7E2018", "roof": "duas_aguas", "extras": ()}),
    "estufa": ("estufa de vidro", {"floors": 1, "width_m": 8.0, "depth_m": 18.0, "ground_height_m": 3.2, "ground": "vidro", "side_ground": "vidro", "material": "vidro", "color": "#D5E6EA", "trim_color": "#EDEFEF", "roof": "duas_aguas", "extras": ()}),
    "posto": ("posto de gasolina com bombas e loja", {"floors": 1, "width_m": 16.0, "depth_m": 10.0, "ground_height_m": 5.4, "ground": None, "color": "#F4F5F5", "second_color": "#D6271C", "sign": "POSTO", "roof": "nenhum", "extras": ("totem",)}),
}
KEYS = {
    "kind", "floors", "width_m", "depth_m", "floor_height_m", "ground_height_m", "facade", "side_facade", "back_facade", "ground", "side_ground", "material", "color",
    "trim_color", "second_color", "roof", "roof_color", "extras", "sign", "tiers", "split_floors", "low_poly",
}


def check(args):
    kind = args.get("kind")
    if kind not in KINDS:
        raise modules._error(f"kind não tem {kind!r}.", f"Tipos: {', '.join(KINDS)}. Casa com planta: build_house.")
    base = {**BASE, **KINDS[kind][1]}
    n = lambda key, low, high: assembly.number(args, key, low, high, base[key])
    out = {
        "kind": kind, "floors": tools._int(args.get("floors", base["floors"]), "floors", 1, 80), "width_m": n("width_m", 4.0, 200.0), "depth_m": n("depth_m", 4.0, 200.0),
        "floor_height_m": n("floor_height_m", 2.3, 12.0), "ground_height_m": n("ground_height_m", 2.3, 20.0), "tiers": tools._int(args.get("tiers", base["tiers"]), "tiers", 1, 5),
        "color": assembly.color(args, "color", base["color"]), "trim_color": assembly.color(args, "trim_color", base["trim_color"]), "second_color": assembly.color(args, "second_color", base["second_color"]),
        "roof_color": assembly.color(args, "roof_color"), "roof": assembly.choice(args, "roof", ROOFS, base["roof"]), "material": assembly.choice(args, "material", tuple(surfaces.SURFACES), base["material"]),
        "sign": str(args.get("sign", base["sign"]) or "").strip()[:24] or None, "split_floors": bool(args.get("split_floors", False)), "low_poly": bool(args.get("low_poly", False)),
    }
    for key in ("facade", "side_facade", "back_facade", "ground", "side_ground"):
        value = args.get(key, base[key])
        if value is not None and value not in FACADES:
            raise modules._error(f"{key} não tem {value!r}.", f"Fachadas: {', '.join(FACADES)}.")
        out[key] = value
    if "material" in args and "color" not in args:
        out["color"] = surfaces.SURFACES[out["material"]][2]
    extras = args.get("extras", list(base["extras"]))
    if not isinstance(extras, (list, tuple)) or any(e not in EXTRAS for e in extras):
        raise modules._error("extras é uma lista de acessórios do prédio.", f"Use: {', '.join(EXTRAS)}.")
    extras = list(dict.fromkeys(extras))
    if args.get("sign") and "letreiro" not in extras and "totem" not in extras:
        extras.append("letreiro")
    out["extras"] = extras
    if out["floors"] * (out["width_m"] + out["depth_m"]) > 6000:
        raise modules._error("Prédio grande demais para uma peça só.", "Diminua floors, width_m ou depth_m.")
    return out


def _walls(prefix, W, D, H, z, floors, styles, look, mother=""):
    """Quatro fachadas em volta de um andar ou de um bloco de andares."""
    out = []
    front, side, back = styles
    for name, style, width, at, turn in (
        ("Frente", front, W, (0, -D / 2 + T / 2, z), 0), ("Fundo", back, W, (0, D / 2 - T / 2, z), 180),
        ("Direita", side, D - 2 * T, (W / 2 - T / 2, 0, z), 90), ("Esquerda", side, D - 2 * T, (-W / 2 + T / 2, 0, z), -90),
    ):
        if style is None:
            continue
        material, color, trim, second, low = look
        spec = {"kind": "fachada", "style": style, "width_m": round(width, 3), "depth_m": T, "height_m": round(H, 3), "floors": floors, "count": max(1, round(width / (4.5 if style in ("garagem", "loja") else 3.0))), "detail_color": trim, "second_color": second, "low_poly": low or None}
        if style == "vidro":
            glass = material in ("vidro", "vidro_escuro")
            spec.update({"material": material if glass else "vidro_escuro", "color": color if glass or color == "#16303C" else "#16303C", "second_color": None})
        else:
            spec.update({"material": material, "color": color})
        out.append(Piece(prefix + name, spec, at, turn, mother))
    return out


def plan(s):
    special = {"igreja": _church, "posto": _station, "obra": _site}.get(s["kind"])
    if special:
        return special(s)
    return _generic(s)


def _look(s):
    return (s["material"], s["color"], s["trim_color"], s["second_color"], s["low_poly"])


def _core(W, D, H, floors, style="nucleo", low=False):
    return {"kind": "estrutura", "style": style, "width_m": round(W - 2 * T, 3), "depth_m": round(D - 2 * T, 3), "height_m": round(H, 3), "floors": floors, "low_poly": low or None}


def _generic(s):
    W, D, g, fh, n = s["width_m"], s["depth_m"], s["ground_height_m"], s["floor_height_m"], s["floors"]
    low = s["low_poly"] or None
    single = s["ground"] in (None, "garagem", "chapa", "cega", "vidro") or (s["ground"] == "industrial")
    inside = "colunas" if s["kind"] in ("estacionamento", "galpao", "fabrica", "shopping", "celeiro", "estufa", "bombeiros") else "nucleo"
    out = [Piece("", _core(W, D, g, 1, inside, low))] if inside == "nucleo" or n > 1 or s["kind"] == "estacionamento" else [Piece("", {"kind": "piso", "material": "concreto", "width_m": round(W - 2 * T, 3), "depth_m": round(D - 2 * T, 3), "height_m": 0.12, "low_poly": low})]
    side = s["side_facade"] or s["facade"]
    side_ground = s["side_ground"] or ("cega" if s["ground"] in ("garagem", "loja") else "residencial" if s["ground"] == "portaria" else s["ground"])
    front_ground = s["ground"]
    out += _walls("Terreo", W, D, g, 0.0, 1, (front_ground, side_ground, side_ground), _look(s))
    left, z, tiers = n - 1, g, min(s["tiers"], max(1, n - 1))
    w, d, crown = W, D, []
    for t in range(tiers):
        count = left if t == tiers - 1 else max(1, round((n - 1) * (0.5 if t == 0 else 0.5 / (tiers - 1)) if tiers > 1 else left))
        count = min(count, left)
        if count < 1:
            break
        tag = f"Bloco{t + 1}" if tiers > 1 else ""
        H = count * fh
        out.append(Piece(tag + "Lajes", _core(w, d, H, count, inside, low), (0, 0, z)))
        styles = (s["facade"], side, s["back_facade"] or side)
        if s["split_floors"]:
            for k in range(count):
                out += _walls(f"{tag}Andar{k + 2}", w, d, fh, z + k * fh, 1, styles, _look(s))
        else:
            out += _walls(tag + "Andares", w, d, H, z, count, styles, _look(s))
        z, left = z + H, left - count
        if t < tiers - 1:
            crown.append((w, d, z, tag))
            w, d = w * 0.78, d * 0.78
    for cw, cd, cz, tag in crown:
        out.append(_flat(s, tag + "Terraco", cw, cd, cz))
    out += _roof(s, w, d, z)
    return out + _extras(s, w, d, z, single)


def _flat(s, name, w, d, z):
    style = {"cornija": "cornija", "guarda_vidro": "vidro"}.get(s["roof"], "simples")
    solid = s["material"] not in ("vidro", "vidro_escuro")
    return Piece(name, {"kind": "platibanda", "style": style, "width_m": round(w, 3), "depth_m": round(d, 3), "height_m": 1.1, "material": s["material"] if solid else None, "color": s["color"] if solid and s["facade"] != "vidro" else None, "low_poly": s["low_poly"] or None}, (0, 0, z))


def _roof(s, w, d, z):
    roof, low = s["roof"], s["low_poly"] or None
    if roof == "nenhum":
        return []
    if roof in ("plano", "cornija", "guarda_vidro"):
        return [_flat(s, "Cobertura", w, d, z)]
    if roof in ("shed", "arco"):
        rise = 2.4 if roof == "shed" else round(min(w, d) * 0.16, 2)
        return [Piece("Cobertura", {"kind": "telhado_industrial", "style": roof, "width_m": w, "depth_m": d, "height_m": rise, "color": s["roof_color"], "second_material": "metal_pintado" if s["material"] == "metal_pintado" else s["material"], "second_color": s["color"], "low_poly": low}, (0, 0, z))]
    glass = s["material"] in ("vidro", "vidro_escuro")
    rise = round((d if roof == "uma_agua" else min(w, d) / 2) * {"igreja": 1.0, "celeiro": 0.8, "uma_agua": 0.15}.get(s["kind"], 0.55), 2)
    material = "vidro" if glass else "telha_plana" if s["kind"] in ("igreja", "celeiro") else "telha"
    return [Piece("Cobertura", {"kind": "telhado", "style": roof, "width_m": w, "depth_m": d, "height_m": rise, "material": material, "color": s["roof_color"], "second_material": s["material"], "second_color": s["color"], "overhang_m": 0.1 if glass else 0.5, "low_poly": low}, (0, 0, z))]


def _extras(s, w, d, top, single=False):
    W, D, g, low = s["width_m"], s["depth_m"], s["ground_height_m"], s["low_poly"] or None
    flat = s["roof"] in ("plano", "cornija", "guarda_vidro")
    deck = top + 0.12
    ask, out = s["extras"], []

    def put(name, spec, at, turn=0):
        out.append(Piece(name, {**spec, "low_poly": low}, at, turn))

    if "calcada" in ask:
        put("Calcada", {"kind": "piso", "material": "concreto", "width_m": W + 5.0, "depth_m": D + 5.0, "height_m": 0.12}, (0, 0, -0.12))
    if flat:
        wide = w > 11 and d > 9
        if "heliponto" in ask and wide:
            r = round(min(w, d) * 0.55, 1)
            put("Heliponto", {"kind": "heliponto", "width_m": r, "depth_m": r}, (w * 0.18, 0, deck + 0.4))
        if "caixa_dagua" in ask:
            if wide:
                put("CasaDeMaquinas", {"kind": "fachada", "style": "cega", "material": s["material"], "color": s["color"], "width_m": 4.0, "depth_m": 3.4, "height_m": 2.6, "count": 1, "floors": 1}, (-w * 0.2, 0, deck))
                put("CaixaDagua", {"kind": "caixa_dagua", "width_m": 2.4, "depth_m": 2.4, "height_m": 1.9}, (-w * 0.2, 0, deck + 2.6))
            else:
                put("CaixaDagua", {"kind": "caixa_dagua"}, (-w * 0.22, d * 0.2, deck))
        if "ar_condicionado" in ask:
            for i in range(min(4, max(1, round(w / 9)))):
                put(f"Ar{i + 1}", {"kind": "ar_condicionado", "style": "chiller"}, (-w / 2 + 2.6 + i * 4.2 if w > 8 else 0, d / 2 - 1.8, deck))
        if "placas_solares" in ask:
            for i in range(max(1, int((w - 3) / 1.6))):
                if -w / 2 + 2 + i * 1.6 < w / 2 - 1.2:
                    put(f"Solar{i + 1}", {"kind": "painel", "style": "solar"}, (-w / 2 + 2 + i * 1.6, -d * 0.2, deck))
        if "claraboia" in ask:
            put("Claraboia", {"kind": "claraboia", "style": "piramide", "width_m": round(min(w, d) * 0.3, 1), "depth_m": round(min(w, d) * 0.3, 1), "height_m": round(min(w, d) * 0.1, 1)}, (0, 0, deck))
    if "antena" in ask:
        height = max(5.0, min(24.0, top * 0.16))
        put("Antena", {"kind": "antena", "style": "torre", "height_m": round(height, 1)}, (0 if s["tiers"] > 1 else w * 0.3, 0 if s["tiers"] > 1 else d * 0.25, deck if flat else top))
    if "chamine" in ask:
        put("Chamine", {"kind": "chamine", "width_m": 1.7, "depth_m": 1.7, "height_m": round(top + 9.0, 1)}, (w / 2 + 1.8, d * 0.2, 0))
    front = -D / 2
    if "marquise" in ask:
        put("Marquise", {"kind": "marquise", "width_m": round(min(8.0, W * 0.34), 2), "depth_m": 2.6}, (0, front + 0.02, round(min(g - 0.75, 3.4), 2)))
    if "toldo" in ask:
        bays = max(1, round(W / 4.5))
        for i in range(bays):
            put(f"Toldo{i + 1}", {"kind": "toldo", "width_m": round(W / bays * 0.86, 2), "color": s["second_color"]}, (-W / 2 + W * (i + 0.5) / bays, front, round(g * 0.74 - 0.65, 2)))
    if "letreiro" in ask:
        words = s["sign"] or "LOJA"
        height = 0.55 if s["floors"] == 1 or s["ground"] == "loja" else 0.9
        z = g * 0.74 + (g * 0.26 - height) / 2 if s["ground"] in ("loja", "garagem") or s["floors"] == 1 else top - 0.2 if flat else g - height
        if s["kind"] in ("hospital", "hotel", "shopping", "estacionamento", "escola") and s["floors"] > 1:
            height, z = max(1.2, min(2.4, top * 0.07)), top + 1.1
        put("Letreiro", {"kind": "letreiro", "text": words, "width_m": round(min(W * 0.7, height * 0.95 * len(words)), 2), "depth_m": 0.14, "height_m": round(height, 2), "color": "#FFF3D6"}, (0, front - 0.2, round(z, 2)))
    if "totem" in ask:
        put("Totem", {"kind": "letreiro", "style": "totem", "text": s["sign"] or "LOJA", "color": s["second_color"] or "#D6271C"}, (-W / 2 - 1.6, front - 2.4, 0))
    if "jardineiras" in ask:
        for i, x in enumerate((-W * 0.36, -W * 0.22, W * 0.22, W * 0.36)):
            put(f"Jardineira{i + 1}", {"kind": "urbano", "style": "jardineira", "width_m": round(W * 0.11, 2)}, (x, front - 0.7, 0))
    if "escada_incendio" in ask and s["floors"] > 1:
        floors = s["floors"] - 1
        put("EscadaIncendio", {"kind": "escada_incendio", "floors": floors, "height_m": round(floors * s["floor_height_m"], 2)}, (W / 2 + 0.78, 0, g - 0.0), 90)
    if "andaime" in ask:
        put("Andaime", {"kind": "andaime", "width_m": round(W, 1), "height_m": round(min(top, 24.0), 1), "floors": max(1, round(min(top, 24.0) / 2.0))}, (0, front - 0.9, 0))
    if "grua" in ask:
        put("Grua", {"kind": "grua", "width_m": round(max(24.0, W * 1.7), 1), "height_m": round(top * 1.5 + 6, 1)}, (W / 2 + 3.5, D * 0.2, 0), 205)
    return out


def _site(s):
    """Obra: estrutura inteira no osso, fachada só nos primeiros andares."""
    W, D, g, fh, n, low = s["width_m"], s["depth_m"], s["ground_height_m"], s["floor_height_m"], s["floors"], s["low_poly"] or None
    out = [Piece("", {**_core(W, D, g, 1, "colunas", low)})]
    top = g + (n - 1) * fh
    if n > 1:
        out.append(Piece("Lajes", _core(W, D, top - g, n - 1, "obra", low), (0, 0, g)))
    done = max(0, (n - 1) // 2)
    if done:
        look = ("tijolo", "#B5694A", s["trim_color"], None, s["low_poly"])
        style = s["facade"] or "residencial"
        out += _walls("Andares", W, D, done * fh, g, done, (style, style, style), look)
    return out + _extras(s, W, D, top)


def _church(s):
    s = {**s, "facade": s["facade"] or "classica"}
    W, D, H, low = s["width_m"], s["depth_m"], s["ground_height_m"], s["low_poly"] or None
    look = (s["material"], s["color"], s["trim_color"], s["second_color"], s["low_poly"])
    side = s["side_ground"] or "classica"
    out = [Piece("", {"kind": "piso", "material": "piso_ceramico", "width_m": W - 2 * T, "depth_m": D - 2 * T, "height_m": 0.15, "low_poly": low})]
    out += _walls("Nave", W, D, H, 0.0, 1, ("cega", side, "cega"), look)
    out += _roof(s, W, D, H)
    t = round(min(4.6, W * 0.42), 2)
    high = round(H * 1.9, 2)
    y = -D / 2 - t / 2 + 0.3
    trim = {"detail_color": s["trim_color"], "low_poly": low}
    body = {"material": s["material"], "color": s["color"]}
    for name, at, turn, width in (("TorreFrente", (0, y - t / 2 + T / 2, 0), 0, t), ("TorreDireita", (t / 2 - T / 2, y, 0), 90, t - 2 * T), ("TorreEsquerda", (-t / 2 + T / 2, y, 0), -90, t - 2 * T), ("TorreFundo", (0, y + t / 2 - T / 2, 0), 180, t)):
        out.append(Piece(name, {"kind": "fachada", "style": "classica", "width_m": round(width, 2), "depth_m": T, "height_m": high, "floors": 3, "count": 1, **body, **trim}, at, turn))
    rise = round(t * 1.5, 2)
    out.append(Piece("TorreTelhado", {"kind": "telhado", "style": "quatro_aguas", "width_m": t, "depth_m": t, "height_m": rise, "material": "telha_plana", "color": s["roof_color"], "overhang_m": 0.25, "low_poly": low}, (0, y, high)))
    out.append(Piece("Cruz", {"kind": "viga", "style": "madeira", "material": "latao", "width_m": 1.1, "depth_m": 0.12, "height_m": 0.14, "low_poly": low}, (0, y, high + rise + 1.15)))
    out.append(Piece("CruzHaste", {"kind": "coluna", "style": "quadrada", "material": "latao", "width_m": 0.14, "depth_m": 0.12, "height_m": 1.9, "low_poly": low}, (0, y, high + rise - 0.05)))
    out.append(Piece("Porta", {"kind": "porta", "style": "dupla", "width_m": round(t * 0.52, 2), "depth_m": 0.16, "height_m": 2.9, "color": s["trim_color"], "detail_color": s["trim_color"], "low_poly": low}, (0, y - t / 2 - 0.12, 0)))
    out.append(Piece("Degraus", {"kind": "piso", "material": "pedra", "width_m": round(t * 1.1, 2), "depth_m": 1.2, "height_m": 0.16, "low_poly": low}, (0, y - t / 2 - 0.65, 0)))
    if "calcada" in s["extras"]:
        out.append(Piece("Calcada", {"kind": "piso", "material": "concreto", "width_m": W + 6, "depth_m": D + t * 2 + 5, "height_m": 0.12, "low_poly": low}, (0, -t / 2, -0.12)))
    return out + _extras({**s, "extras": [e for e in s["extras"] if e != "calcada"]}, W, D, H)


def _station(s):
    W, D, H, low, red = s["width_m"], s["depth_m"], s["ground_height_m"], s["low_poly"] or None, s["second_color"] or "#D6271C"
    out = [Piece("", {"kind": "piso", "material": "asfalto", "width_m": round(W + 10, 2), "depth_m": round(D + 16, 2), "height_m": 0.12, "low_poly": low})]
    z = 0.12
    out.append(Piece("Cobertura", {"kind": "cobertura", "style": "posto", "width_m": W, "depth_m": D, "height_m": H, "color": s["color"], "second_color": red, "low_poly": low}, (0, -3.0, z)))
    lanes = max(1, round(W / 7.0))
    for i in range(lanes):
        x = -W / 2 + W * (i + 0.5) / lanes
        out.append(Piece(f"Ilha{i + 1}", {"kind": "piso", "material": "concreto", "width_m": 1.2, "depth_m": round(D * 0.72, 2), "height_m": 0.16, "low_poly": low}, (x, -3.0, z)))
        for k, y in enumerate((-D * 0.18, D * 0.18)):
            out.append(Piece(f"Bomba{i + 1}{'ab'[k]}", {"kind": "bomba_combustivel", "color": red, "low_poly": low}, (x, -3.0 + y, z + 0.16), 90))
    w, d, h, y = round(W * 0.8, 2), 6.0, 3.6, D / 2 + 3.6
    out.append(Piece("LojaPiso", {"kind": "piso", "material": "piso_ceramico", "width_m": w - 2 * T, "depth_m": d - 2 * T, "height_m": 0.1, "low_poly": low}, (0, y, z)))
    for p in _walls("Loja", w, d, h, 0.0, 1, ("loja", "cega", "cega"), ("reboco", s["color"], s["trim_color"], red, s["low_poly"])):
        p.at = (p.at[0], p.at[1] + y, z)
        out.append(p)
    out.append(Piece("LojaCobertura", {"kind": "platibanda", "width_m": w, "depth_m": d, "height_m": 0.7, "color": s["color"], "low_poly": low}, (0, y, z + h)))
    out.append(Piece("Letreiro", {"kind": "letreiro", "text": s["sign"] or "POSTO", "width_m": 3.4, "depth_m": 0.12, "height_m": 0.55, "color": "#FFFFFF", "low_poly": low}, (0, y - d / 2 - 0.16, z + h * 0.74 + 0.2)))
    if "totem" in s["extras"]:
        out.append(Piece("Totem", {"kind": "letreiro", "style": "totem", "text": s["sign"] or "POSTO", "color": red, "low_poly": low}, (-W / 2 - 3.2, -D / 2 - 5.0, z)))
    return out


def summary(root, s, names):
    top = s["ground_height_m"] + (s["floors"] - 1) * s["floor_height_m"]
    text = f"{root.name}: {KINDS[s['kind']][0]}, {s['width_m']:g} × {s['depth_m']:g} m, {s['floors']} andar(es), {top:.1f} m até a cobertura, frente para -Y local."
    return text, {"kind": s["kind"], "floors": s["floors"], "roof_z_m": round(root.location.z + top, 2)}


def fields(s, field):
    pick = lambda key, label, options: field(key, label, "enum", s[key] or "", options=list(options))
    out = [
        pick("kind", "Tipo", KINDS), field("floors", "Andares", "integer", s["floors"], min=1, max=80, step=1),
        field("width_m", "Largura", "number", s["width_m"], min=4, max=120, step=0.5, unit="m"), field("depth_m", "Profundidade", "number", s["depth_m"], min=4, max=120, step=0.5, unit="m"),
        field("floor_height_m", "Pé-direito", "number", s["floor_height_m"], min=2.3, max=8, step=0.1, unit="m"), field("ground_height_m", "Pé-direito do térreo", "number", s["ground_height_m"], min=2.3, max=12, step=0.1, unit="m"),
        pick("facade", "Fachada", FACADES), pick("side_facade", "Fachada lateral", FACADES), pick("ground", "Térreo", FACADES), pick("roof", "Cobertura", ROOFS),
        field("material", "Material", "enum", s["material"], options=list(surfaces.SURFACES)), field("color", "Cor", "color", s["color"]), field("trim_color", "Caixilhos", "color", s["trim_color"]),
        field("second_color", "Segunda cor", "color", s["second_color"] or s["color"]), field("sign", "Letreiro", "text", s["sign"] or ""),
        field("tiers", "Degraus do bloco", "integer", s["tiers"], min=1, max=5, step=1), field("split_floors", "Andar por andar", "bool", s["split_floors"]), field("low_poly", "Low poly", "bool", s["low_poly"]),
        field("extras", "Acessórios", "multi", s["extras"], options=list(EXTRAS), hints=dict(EXTRAS)),
    ]
    return out


FAMILY = assembly.Family("predio", "edit_building", KEYS, check, plan, fields, summary)
HANDLERS = {"add_building": lambda args: assembly.add(FAMILY, args), "edit_building": lambda args: assembly.edit(FAMILY, args)}
MUTATING = set(HANDLERS)
SCHEMAS = []
