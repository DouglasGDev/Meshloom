"""Biblioteca de peças modulares: peça pronta, encaixe, casa por planta e cenário por mapa.

As formas moram em modules_build (construção, rua, castelo) e modules_things (móvel, mecânica,
tecnologia, carga). Aqui ficam as ferramentas que a IA chama.
"""

import json
import math
import os
import re
import zlib

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import buildkit, modules_build, modules_facade, modules_monster, modules_nature, modules_plants, modules_street, modules_things, modules_wear, scene, surfaces, tools

KINDS = {**modules_build.KINDS, **modules_street.KINDS, **modules_facade.KINDS, **modules_things.KINDS, **modules_nature.KINDS, **modules_plants.KINDS, **modules_wear.KINDS, **modules_monster.KINDS}
STYLES = {**modules_build.STYLES, **modules_street.STYLES, **modules_facade.STYLES, **modules_things.STYLES, **modules_nature.STYLES, **modules_plants.STYLES, **modules_wear.STYLES, **modules_monster.STYLES}
MAX_VERTS = 400000
# Metal polido fino precisa de poucos milímetros; terreno passa de cem.
MIN_SIZE, MAX_SIZE = 0.001, 1000.0
SIDES = ("left", "right", "front", "back", "top", "bottom")


def _error(message, hint="", code="INVALID_PARAM"):
    return tools.ToolError(code, message, hint)


class Params:
    """O que cada peça recebe: medidas, estilo e materiais já resolvidos."""

    def __init__(self, kind, args=None):
        args = args or {}
        fn, size, styles, main, side, _ = KINDS[kind]
        self.fn = fn
        self.low = bool(args.get("low_poly"))
        self.style = args.get("style") or (styles[0] if styles else "")
        own = STYLES.get((kind, self.style), (None, None, None))
        size, main, side = own[0] or size, own[1] or main, own[2] or side
        self.W, self.D, self.H = self.size = size
        self.n = args.get("count")
        self.floors, self.text = args.get("floors"), args.get("text")
        self.main, self.side, self.second = main, side, None
        self.openings, self.path = [], None
        self.open_deg = args.get("open_deg", 0.0)
        self.overhang = args.get("overhang_m", 0.45)
        self.rail = args.get("rail", False)


def _surface(value, color, default, label):
    if value is None and color is None:
        return default
    kind = value or default[0]
    if kind not in surfaces.SURFACES:
        raise _error(f"{label} não tem {kind!r}.", f"Use: {', '.join(surfaces.SURFACES)}.")
    if color is not None and not re.match(r"^#[0-9A-Fa-f]{6}$", str(color)):
        raise _error(f"A cor de {label} precisa ser hex #RRGGBB.", 'Ex.: "#C2512F".')
    # Cor sem material: mantém a superfície da peça e só troca a cor.
    return (kind, color.upper() if color else (default[1] if value is None else None))


def _openings(raw, width, height):
    if not isinstance(raw, list) or len(raw) > 40:
        raise _error("openings é uma lista de até 40 vãos.", '[{"kind":"janela","x_m":1.5,"width_m":1.2,"height_m":1.1,"sill_m":1.0}]')
    out = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict) or item.get("kind") not in ("porta", "janela", "vao"):
            raise _error(f"openings[{i}].kind é porta, janela ou vao.")
        kind = item["kind"]
        tools._reject_unknown(item, {"kind", "x_m", "width_m", "height_m", "sill_m", "style", "open_deg"}, "Campos de um vão.")
        table = {"porta": modules_build.KINDS["porta"][2], "janela": modules_build.KINDS["janela"][2], "vao": ()}[kind]
        if item.get("style") and item["style"] not in table:
            raise _error(f"openings[{i}].style: {', '.join(table)}.")
        w = tools._num(item.get("width_m"), "width_m", 0.2, width, {"porta": 0.9, "janela": 1.4, "vao": 1.0}[kind])
        z = tools._num(item.get("sill_m"), "sill_m", 0.0, height, 1.0 if kind == "janela" else 0.0)
        h = tools._num(item.get("height_m"), "height_m", 0.2, height, 1.1 if kind == "janela" else 2.1)
        x = tools._num(item.get("x_m"), "x_m", 0.0, width, width / 2)
        if x - w / 2 < -1e-6 or x + w / 2 > width + 1e-6 or z + h > height + 1e-6:
            raise _error(f"openings[{i}] sai da parede de {width:g} × {height:g} m.", "x_m é o centro do vão, contado da ponta esquerda.")
        out.append({"kind": kind, "x": x, "w": w, "z": 0.0 if kind == "porta" else z, "h": h, "style": item.get("style") or (table[0] if table else ""), "open_deg": item.get("open_deg", 0)})
    out.sort(key=lambda o: o["x"])
    for a, b in zip(out, out[1:]):
        if a["x"] + a["w"] / 2 > b["x"] - b["w"] / 2 + 1e-6:
            raise _error("Dois vãos se sobrepõem.", "Afaste os x_m ou diminua width_m.")
    return out


PIECE_KEYS = {
    "kind", "style", "width_m", "depth_m", "height_m", "material", "color", "second_material", "second_color",
    "detail_material", "detail_color", "count", "openings", "open_deg", "overhang_m", "rail", "path_m", "low_poly", "floors", "text",
}
# Material do detalhe quando só a cor dele é pedida; fora daqui, é o da peça.
SECOND = {
    "telhado": "reboco", "portao": "tijolo", "toldo": "tecido", "torre": "telha_plana", "placa": "plastico", "bancada": "marmore",
    "cadeira": "tecido", "cama": "tecido", "luminaria": "tecido", "trilho": "asfalto",
    **modules_facade.SECOND, **modules_street.SECOND, **modules_monster.SECOND, **modules_wear.SECOND,
}
# Ficam em pé em cima de algo: sem apoio por baixo, a tool avisa.
STANDING = {"mesa", "cadeira", "sofa", "cama", "estante", "armario", "bancada"}
PLACE_KEYS = {"name", "location_m", "rotation_deg", "attach", "repeat"}


def _params(args):
    kind = args.get("kind")
    if kind not in KINDS:
        raise _error(f"kind não tem {kind!r}.", f"Peças: {', '.join(KINDS)}. Coisa pronta e variada: find_part.")
    styles = KINDS[kind][2]
    if args.get("style") is not None and args["style"] not in styles:
        raise _error(f"{kind} não tem style {args['style']!r}.", f"Estilos: {', '.join(styles) or 'nenhum, omita style'}.")
    a = Params(kind, args)
    for key, attr in (("width_m", "W"), ("depth_m", "D"), ("height_m", "H")):
        if args.get(key) is not None:
            setattr(a, attr, tools._num(args[key], key, MIN_SIZE, MAX_SIZE))
    # Peça redonda ou proporcional: uma medida só leva as outras junto.
    given = [k for k in ("width_m", "depth_m", "height_m") if args.get(k) is not None]
    size = a.size
    if kind in SCALED and len(given) == 1:
        attr = {"width_m": 0, "depth_m": 1, "height_m": 2}[given[0]]
        factor = [a.W, a.D, a.H][attr] / size[attr]
        a.W, a.D, a.H = [s * factor for s in size]
    if args.get("count") is not None:
        a.n = tools._int(args["count"], "count", 0 if kind == "pistao" else 1, 200)
        if kind == "engrenagem" and a.n < 8:
            raise _error("Engrenagem precisa de 8 dentes ou mais.")
    if args.get("floors") is not None:
        a.floors = tools._int(args["floors"], "floors", 1, 120)
    if args.get("text") is not None:
        a.text = str(args["text"]).strip()[:24] or None
    a.main = _surface(args.get("material"), args.get("color"), a.main, "material")
    a.side = _surface(args.get("detail_material"), args.get("detail_color"), a.side, "detail_material")
    if args.get("second_material") or args.get("second_color"):
        a.second = _surface(args.get("second_material"), args.get("second_color"), (SECOND.get(kind, a.main[0]), None), "second_material")
    if args.get("openings"):
        if kind != "parede":
            raise _error("openings só vale para parede.")
        a.openings = _openings(args["openings"], a.W, a.H)
    a.open_deg = tools._num(args.get("open_deg"), "open_deg", 0.0, 170.0, 0.0)
    a.overhang = tools._num(args.get("overhang_m"), "overhang_m", 0.0, 3.0, 0.45)
    if args.get("path_m") is not None:
        if kind != "tubo":
            raise _error("path_m só vale para tubo.", "Outros caminhos: add_shape sweep.")
        pts = args["path_m"]
        if not isinstance(pts, list) or not 2 <= len(pts) <= 60:
            raise _error("path_m precisa de 2 a 60 pontos [x,y,z].")
        a.path = [tools._vec(p, "path_m") for p in pts]
        if any((Vector(p) - Vector(q)).length < a.H for p, q in zip(a.path, a.path[1:])):
            raise _error("Pontos de path_m perto demais para esse diâmetro (height_m).")
    return kind, a


# Medida única escala a peça toda; nas outras (parede, mesa, estante) cada medida é independente.
SCALED = {"roda", "engrenagem", "parafuso", "porca", "mola", "helice", "antena", "motor", "pistao", "luminaria", "cadeira"} | modules_nature.SCALED | modules_facade.SCALED | modules_plants.SCALED | modules_monster.SCALED | modules_wear.SCALED


def _build(a):
    with buildkit.low_poly(a.low):
        b = buildkit.Build()
        a.fn(b, a)
    if len(b.verts) > MAX_VERTS:
        raise _error(f"A peça passou de {MAX_VERTS} vértices.", "Diminua a medida ou count; repita com repeat.")
    if not b.faces:
        raise _error("Essas medidas não deixam nada para desenhar.", "Aumente a peça.")
    return b


def _new(name, b, moved=None):
    """Malha com a origem no centro da base; moved é onde ela fica."""
    obj = bpy.data.objects.new(name, b.mesh(name))
    scene.ensure_collection().objects.link(obj)
    if moved is not None:
        obj.location = moved
    return obj


def _free(name):
    name = tools._check_name(name)
    if bpy.data.objects.get(name) is not None:
        raise _error(f"Já existe {name}.", "Escolha outro name ou delete_object antes.", "OBJECT_EXISTS")
    return name


def _turn(value):
    if value is None:
        return [0.0, 0.0, 0.0]
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return [0.0, 0.0, float(value)]
    return tools._vec(value, "rotation_deg")


def _snap(obj, spec, mine=None):
    """Encosta a caixa do objeto na de outro, sem sobrepor."""
    if not isinstance(spec, dict) or spec.get("side") not in SIDES:
        raise _error("attach precisa de to e side.", '{"to":"SN_Mesa","side":"top"}; side: ' + ", ".join(SIDES))
    tools._reject_unknown(spec, {"to", "side", "align", "gap_m", "shift_m"}, "Campos de attach.")
    target = tools._lookup(spec.get("to"))
    if target is obj:
        raise _error("Uma peça não encaixa nela mesma.")
    align = spec.get("align", "center")
    if align not in ("center", "start", "end"):
        raise _error("align é center, start ou end.", "start alinha pela ponta de menor coordenada.")
    gap = tools._num(spec.get("gap_m"), "gap_m", -50.0, 200.0, 0.0)
    move = tools._vec(spec.get("shift_m", [0, 0, 0]), "shift_m")
    bpy.context.view_layer.update()
    mine, box = mine or tools._bbox_world(obj), tools._bbox_world(target)
    side = spec["side"]
    axis = {"left": 0, "right": 0, "front": 1, "back": 1, "top": 2, "bottom": 2}[side]
    delta = [0.0, 0.0, 0.0]
    if side in ("right", "back", "top"):
        delta[axis] = box["max"][axis] + gap - mine["min"][axis]
    else:
        delta[axis] = box["min"][axis] - gap - mine["max"][axis]
    for k in range(3):
        if k == axis:
            continue
        if k == 2:
            delta[2] = box["min"][2] - mine["min"][2]
        elif align == "center":
            delta[k] = (box["min"][k] + box["max"][k] - mine["min"][k] - mine["max"][k]) / 2
        else:
            end = "min" if align == "start" else "max"
            delta[k] = box[end][k] - mine[end][k]
    obj.matrix_world = Matrix.Translation(Vector(delta) + Vector(move)) @ obj.matrix_world
    bpy.context.view_layer.update()


def _finish(before, objects, summary, data):
    scene.select_only(objects[0])
    bpy.context.view_layer.update()
    changed = scene.diff_state(before, scene.snapshot_state())
    scene.bump()
    data["bbox_world"] = tools._bbox_world(objects[0])
    return {"summary": summary, "data": data, "changed": changed}


def _size_text(obj):
    return " × ".join(tools._fmt(v) for v in obj.dimensions) + " m"


def _repeated(kind, a, repeat):
    b = _build(a)
    if repeat is not None:
        if not isinstance(repeat, dict) or not isinstance(repeat.get("count"), list) or len(repeat["count"]) != 3:
            raise _error("repeat precisa de count [x,y,z].", '{"count":[4,1,3],"gap_m":[0,0,0]}: 4 lado a lado, 3 andares.')
        tools._reject_unknown(repeat, {"count", "gap_m"}, "Campos de repeat.")
        counts = [tools._int(v, "repeat.count", 1, 100) for v in repeat["count"]]
        if math.prod(counts) * len(b.verts) > MAX_VERTS:
            raise _error("Repetição grande demais para uma peça só.", "Divida em mais peças ou use build_layout, que compartilha a malha.")
        gap = tools._vec(repeat.get("gap_m", [0, 0, 0]), "repeat.gap_m")
        lo, hi = b.bounds()
        # Peça que se emenda (parede, cerca, rua) avança a medida pedida, não a do enfeite que sobra.
        step = [max(0.0005, s + g) for s, g in zip((a.W, a.D, a.H) if kind in JOINED else hi - lo, gap)]
        b.repeat(counts, step)
        shift = Matrix.Translation([-step[0] * (counts[0] - 1) / 2, -step[1] * (counts[1] - 1) / 2, 0])
        b.verts = [shift @ v for v in b.verts]
    return b


def _piece_mesh(name, spec):
    kind, a = _params({k: v for k, v in spec.items() if k != "repeat"})
    return _repeated(kind, a, spec.get("repeat")).mesh(name)


def tool_add_module(args):
    args = {k: v for k, v in args.items() if v is not None}
    tools._reject_unknown(args, PIECE_KEYS | PLACE_KEYS, 'Ex.: {"name":"SN_Mesa","kind":"mesa","width_m":1.6}.')
    name = _free(args.get("name"))
    kind, a = _params(args)
    location = tools._vec(args.get("location_m", [0, 0, 0]), "location_m")
    rotation = _turn(args.get("rotation_deg"))
    repeat = args.get("repeat")
    if args.get("attach") and isinstance(args["attach"], dict):
        tools._lookup(args["attach"].get("to"))
    b = _repeated(kind, a, repeat)
    before = scene.snapshot_state()
    obj = _new(name, b, location)
    obj.rotation_euler = [math.radians(v) for v in rotation]
    obj["meshloom_module"] = kind
    _remember(obj, args)
    if args.get("attach") is not None:
        try:
            _snap(obj, args["attach"])
        except tools.ToolError:
            mesh = obj.data
            bpy.data.objects.remove(obj)
            bpy.data.meshes.remove(mesh)
            raise
    bpy.context.view_layer.update()
    where = [round(v, 3) for v in obj.matrix_world.translation]
    text = f"{name}: {kind}{' ' + a.style if a.style else ''}, {_size_text(obj)}, base em {where}, {scene.triangles(obj)} tris."
    data = {"name": name, "kind": kind, "style": a.style or None, "materials": [m.name for m in obj.data.materials]}
    base = obj.matrix_world.translation
    if kind in STANDING and base.z > 0.1:
        # Escondida, a própria peça não conta, e o raio pode partir de cima do apoio.
        obj.hide_viewport = True
        bpy.context.view_layer.update()
        hit = bpy.context.scene.ray_cast(bpy.context.evaluated_depsgraph_get(), base + Vector((0, 0, 0.03)), Vector((0, 0, -1)), distance=0.08)[0]
        obj.hide_viewport = False
        bpy.context.view_layer.update()
        if not hit:
            text += f" ATENÇÃO: está no ar, a {base.z:.2f} m, sem nada embaixo. Use set_transform com Z do piso, ou snap_to para encostar em outra peça."
            data["floating"] = True
    if kind == "engrenagem":
        m = a.W / ((a.n or 20) + 2)
        data["module_m"], data["pitch_radius_m"] = round(m, 6), round(m * (a.n or 20) / 2, 6)
        text += f" Módulo {m * 1000:.3g} mm; o centro da vizinha fica à soma dos raios primitivos (este: {data['pitch_radius_m']} m)."
    return _finish(before, [obj], text, data)


def _remember(obj, args):
    """A receita fica na peça: dá para reajustar depois, e saber se alguém editou a malha."""
    obj["meshloom_spec"] = json.dumps({k: v for k, v in args.items() if k in PIECE_KEYS or k == "repeat"})
    obj["meshloom_print"] = mesh_print(obj)


def mesh_print(obj):
    """Impressão da peça: muda se a malha foi editada ou o material trocado."""
    mesh = obj.data
    co = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", co)
    return f"{len(mesh.polygons)}:{zlib.crc32(np.round(co, 4).tobytes() + '|'.join(m.name if m else '' for m in mesh.materials).encode())}"


def tool_edit_module(args):
    """Refaz a peça com outra medida, estilo ou cor, sem mudar lugar, nome, animação nem filhos."""
    args = dict(args)
    tools._reject_unknown(args, PIECE_KEYS | {"object", "repeat", "reset"}, 'Ex.: {"object":"SN_Mesa","width_m":1.8,"color":"#5A3822"}.')
    obj = tools._lookup(args.pop("object", None))
    reset = bool(args.pop("reset", False))
    if "meshloom_spec" not in obj:
        raise error_not_module(obj)
    if obj.get("meshloom_print") != mesh_print(obj) and not reset:
        raise _error(f"{obj.name} foi editada à mão (malha ou material); refazer apagaria isso.", "Passe reset true para refazer do molde, ou ajuste com set_transform e assign_material.", "EDITED_BY_HAND")
    spec = json.loads(obj["meshloom_spec"])
    if args.get("kind") and args["kind"] != spec["kind"]:
        spec = {"kind": args["kind"]}
    if args.get("style") and args["style"] != spec.get("style"):  # estilo novo traz as medidas dele
        same = {k: spec.pop(k) for k in ("width_m", "depth_m", "height_m") if k in spec}
        if not (spec["kind"], args["style"]) in STYLES:
            spec.update(same)
    spec.update(args)
    spec = {k: v for k, v in spec.items() if v is not None}  # null volta ao padrão
    mesh = _piece_mesh(obj.name, spec)
    before = scene.snapshot_state()
    old = obj.data
    obj.data = mesh
    if old.users == 0:
        bpy.data.meshes.remove(old)
    obj["meshloom_module"] = spec["kind"]
    _remember(obj, spec)
    changed = ", ".join(sorted(args)) or "molde"
    return _finish(before, [obj], f"{obj.name}: {spec['kind']} refeita ({changed}), {_size_text(obj)}, {scene.triangles(obj)} tris. Lugar e animação mantidos.", {"name": obj.name, "spec": spec})


def error_not_module(obj):
    hint = "Veículo: edit_vehicle. Pessoa: edit_human. Outra peça: set_transform, assign_material, mesh_edit."
    return _error(f"{obj.name} não veio do add_module.", hint)


JOINED = {"parede", "piso", "muralha", "cerca", "rua", "guarda_corpo", "trilho", "viga", "container", "arco", "painel", "bancada", "armario", "estante"} | modules_facade.JOINED | modules_street.JOINED


def tool_snap_to(args):
    args = {k: v for k, v in args.items() if v is not None}
    tools._reject_unknown(args, {"object", "to", "side", "align", "gap_m", "shift_m"}, 'Ex.: {"object":"SN_Vaso","to":"SN_Mesa","side":"top"}.')
    obj = tools._lookup(args.pop("object", None))
    before = scene.snapshot_state()
    _snap(obj, args)
    where = [round(v, 3) for v in obj.matrix_world.translation]
    return _finish(before, [obj], f"{obj.name} encostado em {args['to']} ({args['side']}), agora em {where}.", {"name": obj.name})


# ------------------------------------------------------------------ casa por planta

ROOMS = {
    # tipo: (piso, cor da parede, largura e altura da janela, peitoril)
    "sala": ("assoalho", "#EFE9DD", (1.8, 1.3), 0.9),
    "quarto": ("assoalho", "#E3E8EA", (1.5, 1.2), 1.0),
    "cozinha": ("piso_ceramico", "#F1EEE4", (1.4, 1.0), 1.15),
    "banheiro": ("azulejo", "#E9F1F2", (0.6, 0.6), 1.6),
    "corredor": ("assoalho", "#EFEBE2", (1.0, 1.1), 1.0),
    "escritorio": ("assoalho", "#E6E3DA", (1.5, 1.2), 1.0),
    "garagem": ("concreto", "#DADAD6", (1.0, 0.5), 1.8),
    "loja": ("piso_ceramico", "#F2F0EA", (2.2, 1.9), 0.4),
    "varanda": ("piso_ceramico", "#EFE9DD", None, 0.0),
}
LETTERS = {"S": "sala", "Q": "quarto", "C": "cozinha", "B": "banheiro", "H": "corredor", "E": "escritorio", "G": "garagem", "L": "loja", "V": "varanda"}


def _grid(rows, label, limit=60):
    if isinstance(rows, str):
        rows = rows.strip("\n").split("\n")
    if not isinstance(rows, list) or not rows or not all(isinstance(r, str) for r in rows):
        raise _error(f"{label} é uma lista de linhas de texto.", '["SSSQQ","SSSQQ","CCHBB"]: a primeira linha é o fundo (+Y).')
    wide = max(len(r) for r in rows)
    if not 1 <= wide <= limit or len(rows) > limit:
        raise _error(f"{label} vai até {limit} × {limit} células.")
    # A primeira linha do texto é o fundo; aqui a linha 0 vira a da frente.
    return [r.ljust(wide).replace(" ", ".") for r in rows][::-1]


def _runs(grid):
    """Trechos de parede entre letras diferentes: (eixo, linha, início, fim, lado_menor, lado_maior)."""
    h, w = len(grid), len(grid[0])
    at = lambda x, y: grid[y][x] if 0 <= x < w and 0 <= y < h else "."
    out = []
    for axis, lines, cells in (("x", h + 1, w), ("y", w + 1, h)):
        for line in range(lines):
            start = pair = None
            for c in range(cells + 1):
                now = None
                if c < cells:
                    two = (at(c, line - 1), at(c, line)) if axis == "x" else (at(line - 1, c), at(line, c))
                    now = two if two[0] != two[1] else None
                if now != pair:
                    if pair is not None:
                        out.append((axis, line, start, c, *pair))
                    start, pair = c, now
    return out


def _rectangles(grid):
    """Retângulos máximos que cobrem a planta; cada um ganha o seu telhado."""
    h, w = len(grid), len(grid[0])
    full = [[c != "." for c in row] for row in grid]
    left = {(x, y) for y in range(h) for x in range(w) if full[y][x]}
    out = []
    while left:
        best = None
        for y0 in range(h):
            free = [True] * w
            for y1 in range(y0, h):
                free = [a and b for a, b in zip(free, full[y1])]
                x = 0
                while x < w:
                    if not free[x]:
                        x += 1
                        continue
                    end = x
                    while end < w and free[end]:
                        end += 1
                    new = sum((i, j) in left for i in range(x, end) for j in range(y0, y1 + 1))
                    if new and (best is None or (new, (end - x) * (y1 - y0 + 1)) > best[0]):
                        best = ((new, (end - x) * (y1 - y0 + 1)), (x, y0, end, y1 + 1))
                    x = end
        out.append(best[1])
        x0, y0, x1, y1 = best[1]
        left -= {(i, j) for i in range(x0, x1) for j in range(y0, y1)}
    return out


HOUSE_KEYS = {"version", 
    "name", "plan", "cell_m", "wall_height_m", "floors", "rooms", "doors", "windows", "window_style", "door_style", "wall_material",
    "wall_color", "trim_color", "door_color", "roof", "roof_material", "roof_color", "roof_pitch_deg", "location_m",
}


def _doors(raw, runs, letters):
    """Portas por par de cômodos; sem lista, liga tudo sozinho a partir da rua."""
    pairs = {}
    for r in runs:
        key = frozenset((r[4], r[5]))
        if key not in pairs or r[3] - r[2] > pairs[key][3] - pairs[key][2]:
            pairs[key] = r
    chosen = []
    if raw is not None:
        if not isinstance(raw, list) or len(raw) > 60:
            raise _error("doors é uma lista de portas.", '[{"between":"S.","style":"dupla"},{"between":"SC"}]; "." é a rua.')
        for i, d in enumerate(raw):
            d = {"between": d} if isinstance(d, str) else d
            if not isinstance(d, dict) or not isinstance(d.get("between"), str) or len(d["between"]) != 2:
                raise _error(f"doors[{i}].between são duas letras da planta.", '"S." liga a sala à rua.')
            tools._reject_unknown(d, {"between", "style", "width_m", "open_deg", "side"}, "Campos de uma porta.")
            key = frozenset(d["between"])
            options = [r for r in runs if frozenset((r[4], r[5])) == key]
            if d.get("side") is not None:
                if d["side"] not in ("front", "back", "left", "right"):
                    raise _error("doors.side é front, back, left ou right.")
                want = {"front": ("x", 4), "back": ("x", 5), "left": ("y", 4), "right": ("y", 5)}[d["side"]]
                options = [r for r in options if r[0] == want[0] and r[want[1]] == "."]
            if not options:
                near = sorted({"".join(sorted(k)) for k in pairs})
                raise _error(f"Não há parede entre {d['between'][0]} e {d['between'][1]}.", f"Pares que se tocam: {', '.join(near)}.")
            if d.get("style") and d["style"] not in modules_build.KINDS["porta"][2]:
                raise _error(f"doors.style: {', '.join(modules_build.KINDS['porta'][2])}.")
            # Sem lado escolhido, a porta da rua fica na frente da casa.
            front = [r for r in options if r[0] == "x" and r[4] == "."] if "." in key else []
            chosen.append((max(front or options, key=lambda r: r[3] - r[2]), d))
        return chosen
    fronts = [r for r in runs if r[0] == "x" and r[4] == "."] or [r for r in runs if "." in (r[4], r[5])]
    order = {"sala": 0, "loja": 0, "varanda": 1, "corredor": 1}
    entry = min(fronts, key=lambda r: (order.get(letters[r[5] if r[4] == "." else r[4]], 5), -(r[3] - r[2])))
    chosen.append((entry, {}))
    seen, todo = {entry[5] if entry[4] == "." else entry[4]}, set(letters)
    while todo - seen:
        links = [(r, a, b) for k, r in pairs.items() if "." not in k for a, b in ((r[4], r[5]), (r[5], r[4])) if a in seen and b not in seen]
        if not links:
            lonely = sorted(todo - seen)[0]
            r = max((r for r in runs if {r[4], r[5]} == {".", lonely}), key=lambda r: r[3] - r[2])
            chosen.append((r, {}))
            seen.add(lonely)
            continue
        # Passar pelo corredor ou pela sala; da varanda se entra na sala, não no quarto.
        rank = {"corredor": 0, "sala": 1, "loja": 1, "cozinha": 2, "escritorio": 3, "quarto": 4, "garagem": 5, "varanda": 6, "banheiro": 9}
        r, _, b = min(links, key=lambda q: (rank.get(letters[q[1]], 3), rank.get(letters[q[2]], 3) if letters[q[1]] == "varanda" else 0, -(q[0][3] - q[0][2])))
        chosen.append((r, {}))
        seen.add(b)
    return chosen


def _gates(doors, runs, letters, cell):
    """Toda garagem ganha portão na rua, de preferência na frente; "G." em doors só diz quanto abre."""
    gates, asked = {}, {}
    for r, d in doors:
        room = letters.get(r[5] if r[4] == "." else r[4]) if "." in (r[4], r[5]) else None
        if room == "garagem" and not d.get("style"):  # com style é porta de gente, a pedido
            asked[r] = d
    for c in sorted({c for c, kind in letters.items() if kind == "garagem"}):
        street = [r for r in runs if {r[4], r[5]} == {".", c}]
        if not street:
            continue
        r = next((r for r in street if r in asked), None) or max(street, key=lambda r: (r[0] == "x" and r[4] == ".", r[3] - r[2]))
        width = min(5.0, (r[3] - r[2]) * cell - 0.6)
        if width >= 2.0 and not any(q is r and d.get("style") for q, d in doors):
            gates[r] = (tools._num(asked.get(r, {}).get("width_m"), "doors.width_m", 2.0, width, width), asked.get(r, {}))
    return gates, [(r, d) for r, d in doors if r not in gates]


def tool_build_house(args):
    args = {k: v for k, v in args.items() if v is not None}
    tools._reject_unknown(args, HOUSE_KEYS, 'Ex.: {"name":"SN_Casa","plan":["QQQBB","SSSCC","SSSCC"],"cell_m":1.5}.')
    if args.get("version", "inteira") not in ("inteira", "componentes"):
        raise _error("version é inteira ou componentes.", "componentes: cada parede, janela, porta, piso e água do telhado é uma peça ajustável.")
    if args.pop("version", "inteira") == "componentes":
        from . import houses

        return houses.add(args)
    name = _free(args.get("name"))
    if len(name) > 30:
        raise _error("name longo demais para nomear as peças.", "Use até 30 caracteres.")
    return _house(args, name)


def _house(args, name, parts=None):
    """Calcula a casa. Com parts (uma lista), só anota nela as peças soltas: (nome, spec, matriz)."""
    grid = _grid(args.get("plan"), "plan", 40)
    cell = tools._num(args.get("cell_m"), "cell_m", 0.5, 6.0, 1.0)
    height = tools._num(args.get("wall_height_m"), "wall_height_m", 2.0, 8.0, 2.7)
    floors = tools._int(args.get("floors", 1), "floors", 1, 30)
    used = sorted({c for row in grid for c in row} - {"."})
    if not used:
        raise _error("A planta está vazia.", "Cada letra é um cômodo; ponto é fora da casa.")
    rooms = args.get("rooms", {})
    if not isinstance(rooms, dict):
        raise _error("rooms é {letra: tipo}.", f"Tipos: {', '.join(ROOMS)}.")
    kinds, custom = {}, {}
    for c in used:
        spec = rooms.get(c, LETTERS.get(c.upper(), "sala"))
        spec = {"type": spec} if isinstance(spec, str) else spec
        if not isinstance(spec, dict) or spec.get("type", "sala") not in ROOMS:
            raise _error(f"rooms[{c}] não é um tipo de cômodo.", f"Tipos: {', '.join(ROOMS)}.")
        tools._reject_unknown(spec, {"type", "floor", "color"}, "Campos de um cômodo.")
        kinds[c], custom[c] = spec.get("type", "sala"), spec
    look = {
        c: (
            _surface(custom[c].get("floor"), None, (ROOMS[kinds[c]][0], None), "floor"),
            _surface("azulejo" if kinds[c] == "banheiro" else "reboco", custom[c].get("color", ROOMS[kinds[c]][1]), None, "color"),
        )
        for c in used
    }
    outer = _surface(args.get("wall_material", "reboco"), args.get("wall_color"), ("reboco", None), "wall_material")
    trim = ("madeira_pintada", args.get("trim_color", "#F1EFE9"))
    roof = args.get("roof", "duas_aguas")
    if roof not in (*modules_build.KINDS["telhado"][2], "nenhum"):
        raise _error(f"roof: {', '.join(modules_build.KINDS['telhado'][2])} ou nenhum.")
    tiles = _surface(args.get("roof_material", "telha"), args.get("roof_color"), ("telha", None), "roof_material")
    pitch = tools._num(args.get("roof_pitch_deg"), "roof_pitch_deg", 5.0, 65.0, 10.0 if roof == "uma_agua" else 30.0)
    styles = modules_build.KINDS["janela"][2]
    window_style = args.get("window_style", "correr")
    if window_style not in styles:
        raise _error(f"window_style: {', '.join(styles)}.")
    leaf_style = args.get("door_style", "almofadada")
    if leaf_style not in modules_build.KINDS["porta"][2]:
        raise _error(f"door_style: {', '.join(modules_build.KINDS['porta'][2])}.")
    if not isinstance(args.get("windows", True), bool):
        raise _error("windows é true ou false.")
    location = Vector(tools._vec(args.get("location_m", [0, 0, 0]), "location_m"))
    runs = _runs(grid)
    doors = _doors(args.get("doors"), runs, kinds)
    asked = dict(kinds)  # o que a planta pediu, para contar no fim
    gates, doors = _gates(doors, runs, kinds, cell)
    # No andar de cima não entra carro: a garagem vira quarto.
    upstairs = {c: (look[c] if kind != "garagem" else (_surface(None, None, (ROOMS["quarto"][0], None), "floor"), _surface("reboco", custom[c].get("color", ROOMS["quarto"][1]), None, "color"))) for c, kind in kinds.items()}

    rows, cols = len(grid), len(grid[0])
    ox, oy = -cols * cell / 2, -rows * cell / 2
    slab, base = 0.15, 0.15
    storey = height + slab
    # Varanda conta como lado de fora: a parede atrás dela é fachada, com janela e porta de rua.
    airy = lambda c: c == "." or kinds[c] == "varanda"
    thick = lambda r: 0.2 if airy(r[4]) or airy(r[5]) else 0.12
    touch = {}
    for r in runs:
        for end in (r[2], r[3]):
            point = (end, r[1]) if r[0] == "x" else (r[1], end)
            touch.setdefault(point, []).append(r)
    cellat = lambda x, y: grid[y][x] if 0 <= x < cols and 0 <= y < rows else "."

    def ends(r):
        """Quanto cada ponta avança ou recua para o canto fechar sem sobrepor."""
        out = []
        for sign, end in ((-1, r[2]), (1, r[3])):
            point = (end, r[1]) if r[0] == "x" else (r[1], end)
            others = [q for q in touch[point] if q is not r]
            cross = [thick(q) for q in others if q[0] != r[0]]
            same = any(q[0] == r[0] for q in others)
            if r[0] == "x":
                out.append((0.0 if same or not cross else max(cross) / 2, point))
            else:
                out.append((-max(cross) / 2 if cross else 0.0, point))
        return out

    wall_mat = lambda c: outer if airy(c) else look[c][1]
    summary_doors, summary_gates = [], []
    door_specs = {}
    for r, d in doors:
        door_specs.setdefault(r, []).append(d)
    pieces = []  # (sufixo, Build, posição, rotação)
    windows = 0
    for level in range(floors):
        z0 = base + level * storey
        if level == 1:
            look, kinds = upstairs, {c: "quarto" if k == "garagem" else k for c, k in kinds.items()}
        walls = buildkit.Build()
        walls.world_uv = True
        a = Params("parede")
        a.side = trim
        posts = set()
        for r in runs:
            axis, line, start, end, low, high = r
            street = "." in (low, high)
            outside = airy(low) or airy(high)
            room = high if airy(low) else low
            if airy(low) and airy(high):
                # Varanda é aberta: guarda-corpo no lugar da parede, e passagem livre no lugar da porta.
                span = (end - start) * cell
                gaps = []
                for d in door_specs.get(r, []) if level == 0 or not street else []:
                    gap = min(tools._num(d.get("width_m"), "doors.width_m", 0.6, 4.0, 1.4), span - 0.12)
                    gaps.append(gap)
                    summary_doors.append({"name": "passagem aberta", "between": low + high, "floor": level})
                if not street:
                    continue
                gap = max(gaps, default=0.0)
                sides = [(0.0, span - 0.12)] if not gap else [(s * (span / 2 + gap / 2) / 2, (span - gap) / 2 - 0.06) for s in (-1, 1)]
                mid = (start + end) / 2 * cell
                place = buildkit.shift(ox + mid, oy + line * cell, z0) if axis == "x" else buildkit.shift(ox + line * cell, oy + mid, z0) @ buildkit.turn(90)
                with walls.at(place):
                    for x, width in sides:
                        if width < 0.25:
                            continue
                        rail = Params("guarda_corpo")
                        rail.W, rail.main = width, ("madeira_pintada", trim[1])
                        with walls.at(buildkit.shift(x, 0, 0)):
                            modules_build.guarda_corpo(walls, rail)
                    for s, corner in ((-1, start), (1, end)):
                        point = (corner, line) if axis == "x" else (line, corner)
                        if point in posts:  # o canto é de duas bordas, o pilar é um só
                            continue
                        posts.add(point)
                        x = s * ((end - start) * cell / 2)
                        walls.box(x - 0.06, x + 0.06, -0.06, 0.06, 0, height, trim, 0.008)
                    if parts is not None:
                        tag = f"{'' if level == 0 else f'Andar{level + 1}'}Varanda{len(parts) + 1}"
                        for i, (x, width) in enumerate(sides):
                            if width >= 0.25:
                                parts.append((f"{tag}Grade{'ab'[i]}", {"kind": "guarda_corpo", "width_m": width, "material": "madeira_pintada", "color": trim[1]}, place @ buildkit.shift(x, 0, 0)))
                        for s, corner in ((-1, start), (1, end)):
                            point = (corner, line, level) if axis == "x" else (line, corner, level)
                            if point not in posts:
                                posts.add(point)
                                parts.append((f"{tag}Pilar{'ab'[s > 0]}", {"kind": "coluna", "style": "quadrada", "width_m": 0.12, "depth_m": 0.12, "height_m": height, "material": trim[0], "color": trim[1]}, place @ buildkit.shift(s * ((end - start) * cell / 2), 0, 0)))
                        parts.append((f"{tag}Viga", {"kind": "viga", "style": "madeira", "width_m": (end - start) * cell - 0.116, "depth_m": 0.11, "height_m": 0.198, "material": trim[0], "color": trim[1]}, place @ buildkit.shift(0, 0, height - 0.2)))
                    walls.box(-(end - start) * cell / 2 + 0.058, (end - start) * cell / 2 - 0.058, -0.055, 0.055, height - 0.2, height - 0.002, trim, 0.008)
                continue
            (e0, p0), (e1, p1) = ends(r)
            length = (end - start) * cell + e0 + e1
            t = thick(r)
            openings = []
            for d in door_specs.get(r, []) if level == 0 or not street else []:
                style = d.get("style", leaf_style if outside or leaf_style != "dupla" else "almofadada")
                w = tools._num(d.get("width_m"), "doors.width_m", 0.6, 4.0, {"garagem": 2.6}.get(kinds[room], 0.95) if outside else 0.85)
                if style == "dupla" and "width_m" not in d:
                    w = max(w, 1.5)
                w = min(w, (end - start) * cell - 0.35)
                if w < 0.55:
                    raise _error(f"A parede entre {low} e {high} é curta demais para uma porta.", "Aumente cell_m ou o cômodo.")
                n = max(1, int((end - start) * cell / 2.8)) if outside and args.get("windows", True) else 1
                slot = n // 2
                openings.append({"kind": "porta", "x": e0 + (end - start) * cell * (slot + 0.5) / n, "w": w, "z": 0.0, "h": min(2.15, height - 0.2), "style": style, "leaf": False, "d": d})
            if r in gates and level == 0:
                w, h = gates[r][0], min(2.4, height - 0.25)
                openings.append({"kind": "portao", "x": e0 + (end - start) * cell / 2, "w": w, "z": 0.0, "h": h, "open": tools._num(gates[r][1].get("open_deg"), "doors.open_deg", 0.0, 170.0, 0.0)})
            if outside and args.get("windows", True) and ROOMS[kinds[room]][2]:
                (ww, wh), sill = ROOMS[kinds[room]][2:4]
                span = (end - start) * cell
                n = max(1, int(span / 2.8))
                for k in range(n):
                    x = e0 + span * (k + 0.5) / n
                    w = min(ww, span / n - 0.5)
                    clear = all(abs(x - o["x"]) > (w + o["w"]) / 2 + 0.15 for o in openings)
                    if w >= 0.45 and clear:
                        openings.append({"kind": "janela", "x": x, "w": w, "z": sill, "h": min(wh, height - sill - 0.15), "style": window_style})
                        windows += 1
            # No eixo Y a parede gira 90°: a frente (-Y local) passa a olhar para +X.
            front, back = (wall_mat(low), wall_mat(high)) if axis == "x" else (wall_mat(high), wall_mat(low))
            caps = tuple(outer if any(airy(cellat(p[0] + i, p[1] + j)) for i in (-1, 0) for j in (-1, 0)) else front for p in (p0, p1))
            first = start * cell - e0
            place = buildkit.shift(ox + first, oy + line * cell, z0) if axis == "x" else buildkit.shift(ox + line * cell, oy + first, z0) @ buildkit.turn(90)
            flip = back == outer and front != outer
            if flip:  # o peitoril da janela sai para o lado de fora
                place = place @ buildkit.shift(length, 0, 0) @ buildkit.turn(180)
                front, back, caps = back, front, caps[::-1]
                for o in openings:
                    o["x"] = length - o["x"]
            if parts is not None:
                tag = f"{'' if level == 0 else f'Andar{level + 1}'}Parede{len([p for p in parts if p[1]['kind'] == 'parede']) + 1:02d}"
                spec = {"kind": "parede", "width_m": length, "depth_m": t, "height_m": height, "material": front[0], "color": front[1], "second_material": back[0], "second_color": back[1]}
                if openings:
                    spec["openings"] = [{"kind": "vao", "x_m": o["x"], "width_m": o["w"], "sill_m": o["z"], "height_m": o["h"]} for o in openings]
                parts.append((tag, spec, place @ buildkit.shift(length / 2, 0, 0)))
                for i, o in enumerate(openings):
                    if o["kind"] == "janela":
                        gap = 0.0 if o["style"] == "arco" else 0.05
                        parts.append((f"{tag}Janela{i + 1}", {"kind": "janela", "style": o["style"], "width_m": o["w"], "depth_m": t, "height_m": o["h"] + gap, "material": trim[0], "color": trim[1], "detail_material": trim[0], "detail_color": trim[1]}, place @ buildkit.shift(o["x"], 0, o["z"] - gap)))
            with walls.at(place):
                modules_build.pierced(walls, length, height, t, openings, front, back, a, caps=caps)
            for o in openings:
                if o["kind"] == "portao":
                    gate = Params("portao_garagem")
                    gate.W, gate.D, gate.H, gate.open_deg = o["w"], t, o["h"], o["open"]
                    gate.main, gate.side = ("metal_pintado", args.get("trim_color", gate.main[1])), trim
                    leaf = buildkit.Build()
                    gate.fn(leaf, gate)
                    # O trilho corre para dentro: +Y do portão é o lado do cômodo.
                    inward = (low == "." if axis == "x" else high == ".") != flip
                    at = place @ buildkit.shift(o["x"], 0, 0) @ buildkit.turn(0 if inward else 180)
                    tag = "Portao" + (str(len(summary_gates) + 1) if summary_gates else "")
                    pieces.append((tag, leaf, at))
                    if parts is not None:
                        parts.append((tag, {"kind": "portao_garagem", "width_m": o["w"], "depth_m": t, "height_m": o["h"], "material": gate.main[0], "color": gate.main[1], "detail_material": trim[0], "detail_color": trim[1], "open_deg": o["open"]}, at))
                    summary_gates.append({"name": f"{name}_{tag}", "between": low + high, "width_m": round(o["w"], 2)})
                if o["kind"] != "porta":
                    continue
                leaves = 2 if o["style"] == "dupla" or o["w"] > 1.3 else 1
                w = (o["w"] - 0.09) / leaves
                color = (("madeira", args.get("door_color")) if o["style"] != "vidro" else ("metal_escuro", None)) if outside else ("madeira_pintada", None)
                for i in range(leaves):
                    s = 1 if i == 0 else -1
                    leaf = buildkit.Build()
                    modules_build.door_leaf(leaf, w - 0.004, o["h"] - 0.055, color, "almofadada" if o["style"] == "dupla" else o["style"])
                    at = place @ buildkit.shift(o["x"] - s * (o["w"] / 2 - 0.045), 0, 0.005) @ buildkit.turn(0 if s > 0 else 180)
                    swing = tools._num(o["d"].get("open_deg"), "doors.open_deg", 0.0, 170.0, 0.0)
                    pieces.append((f"Porta{len(summary_doors) + 1}" + ("ab"[i] if leaves > 1 else ""), leaf, at @ buildkit.turn(-s * swing)))
                if parts is not None:
                    parts.append((f"Porta{len(summary_doors) + 1}", {"kind": "porta", "style": o["style"], "width_m": o["w"], "depth_m": t, "height_m": o["h"], "material": color[0], "color": color[1], "detail_material": trim[0], "detail_color": trim[1], "open_deg": tools._num(o["d"].get("open_deg"), "doors.open_deg", 0.0, 170.0, 0.0)}, place @ buildkit.shift(o["x"], 0, 0)))
                summary_doors.append({"name": f"{name}_Porta{len(summary_doors) + 1}" + ("a" if leaves > 1 else ""), "between": low + high, "floor": level})
        pieces.append(("" if level == 0 else f"Andar{level + 1}", walls, None))
        ground = buildkit.Build()
        ground.world_uv = True
        for c in used:
            for y in range(rows):
                x = 0
                while x < cols:
                    if grid[y][x] != c:
                        x += 1
                        continue
                    end = x
                    while end < cols and grid[y][end] == c:
                        end += 1
                    x0, x1, y0, y1 = ox + x * cell, ox + end * cell, oy + y * cell, oy + (y + 1) * cell
                    ground.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)], [(0, 1, 2, 3)], look[c][0])
                    x = end
        # Laje: fecha o piso por baixo e aparece na fachada entre os andares.
        for x0, y0, x1, y1 in _disjoint(grid):
            g = 0.1
            bounds = [ox + x0 * cell, ox + x1 * cell, oy + y0 * cell, oy + y1 * cell]
            if all(cellat(x0 - 1, k) == "." for k in range(y0, y1)):
                bounds[0] -= g
            if all(cellat(x1, k) == "." for k in range(y0, y1)):
                bounds[1] += g
            if all(cellat(k, y0 - 1) == "." for k in range(x0, x1)):
                bounds[2] -= g
            if all(cellat(k, y1) == "." for k in range(x0, x1)):
                bounds[3] += g
            ground.box(*bounds, z0 - slab, z0 - 0.002, ("concreto", None))
            if parts is not None:
                parts.append((f"Laje{level + 1}_{len(parts)}", {"kind": "piso", "material": "concreto", "width_m": bounds[1] - bounds[0], "depth_m": bounds[3] - bounds[2], "height_m": slab - 0.012}, buildkit.shift((bounds[0] + bounds[1]) / 2, (bounds[2] + bounds[3]) / 2, z0 - slab)))
        if parts is not None:
            for c in used:
                for i, (x0, y0, x1, y1) in enumerate(_disjoint(["".join(q if q == c else "." for q in row) for row in grid])):
                    parts.append((f"{'' if level == 0 else f'Andar{level + 1}'}Piso{c}{i + 1 if i else ''}", {"kind": "piso", "material": look[c][0][0], "color": look[c][0][1], "width_m": (x1 - x0) * cell, "depth_m": (y1 - y0) * cell, "height_m": 0.012}, buildkit.shift(ox + (x0 + x1) / 2 * cell, oy + (y0 + y1) / 2 * cell, z0 - 0.012)))
        pieces.append((f"Piso{level + 1}" if floors > 1 else "Piso", ground, None))
    top = base + floors * storey - slab
    if roof != "nenhum":
        cover = buildkit.Build()
        cover.world_uv = True
        if roof == "plano":
            _flat_roof(cover, grid, cell, ox, oy, top, outer, cellat)
            if parts is not None:
                for i, (x0, y0, x1, y1) in enumerate(_disjoint(grid)):
                    parts.append((f"Cobertura{i + 1}", {"kind": "piso", "material": "concreto", "width_m": (x1 - x0) * cell, "depth_m": (y1 - y0) * cell, "height_m": 0.15}, buildkit.shift(ox + (x0 + x1) / 2 * cell, oy + (y0 + y1) / 2 * cell, top)))
                for i, (axis, line, start, end, low, high) in enumerate([r for r in runs if "." in (r[4], r[5])]):
                    mid, length = (start + end) / 2 * cell, (end - start) * cell + (0.2 if axis == "x" else -0.2)
                    at = buildkit.shift(ox + mid, oy + line * cell, top) if axis == "x" else buildkit.shift(ox + line * cell, oy + mid, top) @ buildkit.turn(90)
                    parts.append((f"Mureta{i + 1}", {"kind": "parede", "width_m": length, "depth_m": 0.2, "height_m": 0.66, "material": outer[0], "color": outer[1]}, at))
        else:
            for x0, y0, x1, y1 in _rectangles(grid):
                w, d = (x1 - x0) * cell + 0.2, (y1 - y0) * cell + 0.2
                rise = math.tan(math.radians(pitch)) * (d if roof == "uma_agua" else min(w, d) / 2)
                with cover.at(buildkit.shift(ox + (x0 + x1) / 2 * cell, oy + (y0 + y1) / 2 * cell, top)):
                    cover.box(-w / 2, w / 2, -d / 2, d / 2, 0, 0.004, ("reboco", "#F4F2EC"))
                    modules_build.roof_solid(cover, w, d, rise, 0.5, tiles, outer, roof)
                if parts is not None:
                    n = len([p for p in parts if p[1]["kind"] == "telhado"])
                    parts.append(("Telhado" + (str(n + 1) if n else ""), {"kind": "telhado", "style": roof, "width_m": w, "depth_m": d, "height_m": rise, "material": tiles[0], "color": tiles[1], "second_material": outer[0], "second_color": outer[1], "overhang_m": 0.5}, buildkit.shift(ox + (x0 + x1) / 2 * cell, oy + (y0 + y1) / 2 * cell, top)))
        pieces.append(("Telhado", cover, None))

    if parts is not None:
        return {"doors": summary_doors, "gates": summary_gates, "windows": windows, "storey_m": round(storey, 3), "size_m": [cols * cell, rows * cell], "top_m": top, "cells": {c: asked[c] for c in used}}
    total = sum(len(p[1].verts) for p in pieces)
    if total > MAX_VERTS * 2:
        raise _error(f"A casa passou de {MAX_VERTS * 2} vértices.", "Use menos andares ou window_style fixa.")
    pieces.sort(key=lambda p: p[0] != "")  # a casa em si vem primeiro
    names = [name if not suffix else f"{name}_{suffix}" for suffix, _, _ in pieces]
    taken = [n for n in names if bpy.data.objects.get(n) is not None]
    if taken:
        raise _error(f"Já existe {taken[0]}.", "Escolha outro name ou apague a casa antiga.", "OBJECT_EXISTS")
    before = scene.snapshot_state()
    made = []
    for label, (suffix, build, at) in zip(names, pieces):
        obj = bpy.data.objects.new(label, build.mesh(label))
        scene.ensure_collection().objects.link(obj)
        obj.matrix_world = Matrix.Translation(location) @ (at if at is not None else Matrix.Identity(4))
        obj["meshloom_module"] = "casa"
        made.append(obj)
    root = bpy.data.objects[name]
    bpy.context.view_layer.update()
    for obj in made:
        if obj is not root:
            world = obj.matrix_world.copy()
            obj.parent = root
            obj.matrix_parent_inverse = root.matrix_world.inverted()
            obj.matrix_world = world
    info = {}
    for c in used:
        cells = [(x, y) for y in range(rows) for x in range(cols) if grid[y][x] == c]
        x0, x1 = min(p[0] for p in cells), max(p[0] for p in cells) + 1
        y0, y1 = min(p[1] for p in cells), max(p[1] for p in cells) + 1
        info[c] = {
            "type": asked[c],
            "x_m": [round(location.x + ox + v * cell, 2) for v in (x0, x1)],
            "y_m": [round(location.y + oy + v * cell, 2) for v in (y0, y1)],
            "floor_z_m": round(location.z + base, 3),
        }
    lines = "; ".join(f"{c} {i['type']} X {i['x_m'][0]:g} a {i['x_m'][1]:g}, Y {i['y_m'][0]:g} a {i['y_m'][1]:g}" for c, i in info.items())
    text = (
        f"{name}: {cols * cell:g} × {rows * cell:g} m, {floors} andar(es), {len(summary_doors)} porta(s), {windows} janela(s), telhado {roof}. "
        f"Piso interno em Z {location.z + base:g}; terreno em volta com o topo em Z {location.z:g}, senão entra na casa. Cômodos: {lines}. Peças: {', '.join(names)}. "
        + (f"{summary_gates[0]['name']} é o portão da garagem ({summary_gates[0]['width_m']:g} m). " if summary_gates else "")
        + f"Paredes, pisos, portas, janelas e varanda já estão prontos: não os refaça. Para ver ou mobiliar por dentro, esconda {name}_Telhado."
    )
    result = _finish(before, [root], text, {"name": name, "objects": names, "rooms": info, "doors": summary_doors, "gates": summary_gates, "storey_m": round(storey, 3)})
    return result


def _disjoint(grid):
    """Retângulos sem sobreposição que cobrem a planta."""
    h, w = len(grid), len(grid[0])
    left = {(x, y) for y in range(h) for x in range(w) if grid[y][x] != "."}
    out = []
    while left:
        x0, y0 = min(left, key=lambda p: (p[1], p[0]))
        x1 = x0
        while (x1, y0) in left:
            x1 += 1
        y1 = y0
        while all((x, y1) in left for x in range(x0, x1)):
            y1 += 1
        out.append((x0, y0, x1, y1))
        left -= {(x, y) for x in range(x0, x1) for y in range(y0, y1)}
    return out


def _flat_roof(b, grid, cell, ox, oy, top, wall, cellat):
    for x0, y0, x1, y1 in _disjoint(grid):
        b.box(ox + x0 * cell, ox + x1 * cell, oy + y0 * cell, oy + y1 * cell, top, top + 0.15, ("concreto", None))
    for axis, line, start, end, low, high in _runs(grid):
        if "." not in (low, high):
            continue
        g = 0.1 if axis == "x" else -0.1
        lo, hi, at = start * cell - g, end * cell + g, line * cell
        for z0, z1, t, mat in ((top, top + 0.6, 0.1, wall), (top + 0.6, top + 0.66, 0.14, ("concreto", None))):
            if axis == "x":
                b.box(ox + lo, ox + hi, oy + at - t, oy + at + t, z0, z1, mat)
            else:
                b.box(ox + at - t, ox + at + t, oy + lo, oy + hi, z0, z1, mat)


# ------------------------------------------------------------------ cenário por mapa

LINKED = {"rua", "muralha", "parede", "cerca", "guarda_corpo", "trilho"}
LAYOUT_KEYS = {"name", "map", "legend", "cell_m", "location_m"}


def _arms(grid, x, y, c):
    h, w = len(grid), len(grid[0])
    at = lambda i, j: grid[j][i] if 0 <= i < w and 0 <= j < h else None
    return {k for k, (i, j) in {"e": (1, 0), "w": (-1, 0), "n": (0, 1), "s": (0, -1)}.items() if at(x + i, y + j) == c}


def _tile(kind, arms, spec, cell):
    """Trecho certo conforme os vizinhos: devolve (chave, Build ou None, giro)."""
    straight = arms <= {"n", "s"}, arms <= {"e", "w"}
    if kind in ("rua", "trilho"):
        style, spin = spec.get("style", "reta"), 0
        if len(arms) == 4 and kind == "rua":
            style = "cruzamento"
        elif len(arms) == 3 and kind == "rua":
            style = "t"
            spin = {"n": 0, "w": 90, "s": 180, "e": 270}[next(iter(set("nsew") - arms))]
        elif len(arms) == 2 and not any(straight) and kind == "rua":
            style = "curva"
            spin = {frozenset("se"): 0, frozenset("en"): 90, frozenset("nw"): 180, frozenset("ws"): 270}[frozenset(arms)]
        elif straight[1] and arms:
            spin = 90
        args = {**spec, "kind": kind, "depth_m": cell}
        if kind == "rua":
            args.update(style=style, width_m=cell)
        return (style, args, spin)
    if straight[1] or not arms:
        return ("x", {**spec, "kind": kind, "width_m": cell}, 0)
    if straight[0]:
        return ("x", {**spec, "kind": kind, "width_m": cell}, 90)
    return ("no_" + "".join(sorted(arms)), arms, 0)


def tool_build_layout(args):
    args = {k: v for k, v in args.items() if v is not None}
    tools._reject_unknown(args, LAYOUT_KEYS, 'Ex.: {"name":"SN_Vila","map":["#..#","#..#"],"legend":{"#":{"kind":"rua"}},"cell_m":10}.')
    name = _free(args.get("name"))
    if len(name) > 30:
        raise _error("name longo demais para nomear as peças.", "Use até 30 caracteres.")
    grid = _grid(args.get("map"), "map")
    cell = tools._num(args.get("cell_m"), "cell_m", 0.05, 100.0, 1.0)
    origin = Vector(tools._vec(args.get("location_m", [0, 0, 0]), "location_m"))
    legend = args.get("legend")
    if not isinstance(legend, dict) or not legend:
        raise _error("legend diz o que é cada letra do mapa.", '{"R":{"kind":"rua"},"A":{"object":"SN_Arvore"},"C":{"part":"kaykit_city/building_A"}}')
    used = {c for row in grid for c in row} - {"."}
    missing = sorted(used - set(legend))
    if missing:
        raise _error(f"legend não explica {', '.join(missing)}.", "Ponto é vazio; todo outro caractere precisa de legenda.")
    if sum(c != "." for row in grid for c in row) > 1500:
        raise _error("O mapa passa de 1500 peças.", "Aumente cell_m ou divida o cenário.")
    # Cada entrada vira uma malha só, compartilhada por todas as cópias.
    specs = {}
    for c in used:
        spec = legend[c]
        spec = {"kind": spec} if isinstance(spec, str) and spec in KINDS else spec
        if not isinstance(spec, dict) or sum(k in spec for k in ("kind", "object", "part")) != 1:
            raise _error(f"legend[{c}] precisa de kind, object ou part.", "kind: peça do add_module; object: algo da cena para copiar; part: id do find_part.")
        spec = {k: v for k, v in spec.items() if v is not None}
        extra = {"rotation_deg", "fit", "random_turn", "on", "face"}
        if "kind" in spec:
            tools._reject_unknown(spec, PIECE_KEYS | extra, f"Campos de legend[{c}].")
            _params({k: v for k, v in spec.items() if k not in extra})
        else:
            tools._reject_unknown(spec, {"object", "part"} | extra, f"Campos de legend[{c}].")
            if "object" in spec:
                source = tools._lookup(spec["object"])
                if source.type != "MESH":
                    raise _error(f"{source.name} não é uma peça de malha.")
        turn = spec.get("rotation_deg", 0)
        if not isinstance(turn, (int, float)) or isinstance(turn, bool):
            raise _error(f"legend[{c}].rotation_deg é um número, o giro em Z.")
        if spec.get("on") is not None and spec["on"] not in used | set(legend):
            raise _error(f"legend[{c}].on é outra letra da legenda, posta por baixo.")
        if spec.get("face") is not None and spec["face"] not in used:
            raise _error(f"legend[{c}].face é a letra vizinha para onde a frente olha.", 'Prédio virado para a rua: "face":"#".')
        specs[c] = spec
    for c, spec in list(specs.items()):
        if spec.get("on") and spec["on"] not in specs:
            under = legend[spec["on"]]
            if not isinstance(under, dict) or under.get("kind") not in KINDS:
                raise _error(f"legend[{spec['on']}] usada em on precisa de kind.")
            _params({k: v for k, v in under.items() if k not in ("rotation_deg", "fit", "random_turn", "on", "face")})
            specs[spec["on"]] = under
    before = scene.snapshot_state()
    meshes, made = {}, []
    root = bpy.data.objects.new(name, None)
    root.empty_display_size = min(0.5, cell / 4)
    root.location = origin
    scene.ensure_collection().objects.link(root)
    rows, cols = len(grid), len(grid[0])

    def mesh_for(c, x, y):
        spec = specs[c]
        clean = {k: v for k, v in spec.items() if k not in ("rotation_deg", "fit", "random_turn", "on", "face")}
        if "object" in spec or "part" in spec:
            if c not in meshes:
                meshes[c] = _source_mesh(spec, cell)
            return *meshes[c], 0
        kind = spec["kind"]
        if kind not in LINKED or spec.get("rotation_deg") is not None:
            if kind == "piso":
                clean = {"width_m": cell, "depth_m": cell, **clean}
            if c not in meshes:
                mesh = _build(_params(clean)[1]).mesh(f"{name}_{kind}")
                meshes[c] = (mesh, Matrix.Identity(4))
            return *meshes[c], 0
        key, plan, spin = _tile(kind, _arms(grid, x, y, c), clean, cell)
        if (c, key) not in meshes:
            if key.startswith("no_"):
                # Canto: meio trecho para cada vizinho, com um pilar no encontro.
                b = buildkit.Build()
                _, half = _params({**clean, "width_m": cell / 2})
                full = _params(clean)[1]
                for arm in plan:
                    spun = {"e": 0, "n": 90, "w": 180, "s": 270}[arm]
                    with b.at(buildkit.turn(spun) @ buildkit.shift(cell / 4)):
                        half.fn(b, half)
                p = max(full.D, 0.1) / 2 + 0.005
                b.box(-p, p, -p, p, 0, full.H + 0.01, full.main)
            else:
                b = _build(_params(plan)[1])
            meshes[(c, key)] = (b.mesh(f"{name}_{kind}_{key}"), Matrix.Identity(4))
        return *meshes[(c, key)], spin

    try:
        count = {}
        for y in range(rows):
            for x in range(cols):
                c = grid[y][x]
                if c == ".":
                    continue
                stack = [c] if not specs[c].get("on") else [specs[c]["on"], c]
                z = 0.0
                for layer in stack:
                    mesh, local, spin = mesh_for(layer, x, y)
                    count[layer] = count.get(layer, 0) + 1
                    obj = bpy.data.objects.new(f"{name}_{_label(specs[layer])}{count[layer]}", mesh)
                    scene.ensure_collection().objects.link(obj)
                    turn = float(specs[layer].get("rotation_deg", 0)) + spin
                    if specs[layer].get("face"):
                        # A frente das peças olha para -Y; gira até a letra vizinha pedida.
                        near = _arms(grid, x, y, specs[layer]["face"])
                        turn += next((d for k, d in (("s", 0), ("e", 90), ("n", 180), ("w", 270)) if k in near), 0)
                    if specs[layer].get("random_turn"):
                        turn += (x * 73 + y * 151 + x * y * 37) % 360
                    spot = Vector(((x + 0.5 - cols / 2) * cell, (y + 0.5 - rows / 2) * cell, z))
                    obj.parent = root
                    obj.matrix_local = Matrix.Translation(spot) @ buildkit.turn(turn) @ local
                    obj["meshloom_module"] = "mapa"
                    made.append(obj)
                    z += max(v.co.z for v in mesh.vertices) if layer != stack[-1] else 0.0
    except Exception:
        for obj in made:
            bpy.data.objects.remove(obj)
        bpy.data.objects.remove(root)
        for mesh, _ in meshes.values():
            if mesh.users == 0:
                bpy.data.meshes.remove(mesh)
        raise
    scene.select_only(made[0])
    bpy.context.view_layer.update()
    changed = scene.diff_state(before, scene.snapshot_state())
    scene.bump()
    tally = ", ".join(f"{n}× {_label(specs[c])} ({c})" for c, n in count.items())
    return {
        "summary": f"{name}: mapa de {cols} × {rows} células de {cell:g} m ({cols * cell:g} × {rows * cell:g} m), {len(made)} peças: {tally}. Mover {name} leva tudo junto.",
        "data": {
            "name": name, "count": len(made), "objects": [o.name for o in made[:60]],
            "size_m": [round(cols * cell, 3), round(rows * cell, 3)],
            "cell_center": "x = (coluna + 0.5 - colunas/2) × cell_m; y cresce para o fundo",
        },
        "changed": changed[:40] if isinstance(changed, list) else changed,
    }


def _label(spec):
    raw = spec.get("kind") or spec.get("object", "").replace("SN_", "") or spec["part"].split("/")[-1]
    return "".join(w[:1].upper() + w[1:] for w in re.split(r"[^A-Za-z0-9]+", raw))[:20]


def _source_mesh(spec, cell):
    """Malha para copiar, assentada com o centro da base na origem."""
    if "object" in spec:
        obj = tools._lookup(spec["object"])
        bpy.context.view_layer.update()
        world = obj.matrix_world.copy()
        world.translation = (0, 0, 0)
        mesh = obj.data
    else:
        from . import parts

        mesh, world = parts.mesh_of(spec["part"])
    pts = [world @ v.co for v in mesh.vertices]
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    size = 1.0
    if spec.get("fit"):
        size = cell / max(hi.x - lo.x, hi.y - lo.y, 1e-6)
    centre = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    return mesh, Matrix.Scale(size, 4) @ Matrix.Translation(-centre) @ world


HANDLERS = {
    "add_module": tool_add_module,
    "edit_module": tool_edit_module,
    "snap_to": tool_snap_to,
    "build_house": tool_build_house,
    "build_layout": tool_build_layout,
}
MUTATING = set(HANDLERS)


def load_schemas(name):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"{name}_schemas.json")
    if not os.path.isfile(path):  # manual_pecas.py ainda vai gerar
        return []
    with open(path, encoding="utf-8") as fh:
        return [{"type": "function", "function": item} for item in json.load(fh)]


SCHEMAS = load_schemas("modules")
