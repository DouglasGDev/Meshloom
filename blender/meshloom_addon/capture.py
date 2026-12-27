import os
import struct
import time
import zlib

import bpy
import gpu
from mathutils import Matrix, Vector

from . import scene as scene_mod

MIRROR_WIDTH = 640
MIRROR_HEIGHT = 360

_cache = {"key": None, "offscreen": None}
_last_stats = {"ms": 0.0, "at": 0.0}


def _get_offscreen(width, height):
    key = (width, height)
    if _cache["key"] == key and _cache["offscreen"] is not None:
        return _cache["offscreen"]
    if _cache["offscreen"] is not None:
        _cache["offscreen"].free()
    _cache["offscreen"] = gpu.types.GPUOffScreen(width, height)
    _cache["key"] = key
    return _cache["offscreen"]


def view_matrices(space, width, height):
    """(view, projeção) do viewport sem depender da janela.

    Em --background ninguém redesenha a região, então region_3d.view_matrix fica velha, e
    region_3d.update() derruba o Blender 5.2.2 (EXCEPTION_ACCESS_VIOLATION). A conta é a do
    próprio editor: sensor de 36 mm e zoom 2 sobre o lado maior do quadro.
    """
    r3d = space.region_3d
    camera = bpy.context.scene.camera
    if r3d.view_perspective == "CAMERA" and camera is not None:
        depsgraph = bpy.context.evaluated_depsgraph_get()
        projection = camera.calc_matrix_camera(depsgraph, x=width, y=height)
        return camera.matrix_world.normalized().inverted(), projection
    distance = r3d.view_distance
    world = (
        Matrix.Translation(r3d.view_location)
        @ r3d.view_rotation.to_matrix().to_4x4()
        @ Matrix.Translation((0.0, 0.0, distance))
    )
    half = 36.0 / space.lens
    big = max(width, height)
    half_x, half_y = half * width / big, half * height / big
    far = space.clip_end
    if r3d.view_perspective == "ORTHO":
        half_x, half_y = half_x * distance, half_y * distance
        projection = Matrix(
            ((1 / half_x, 0, 0, 0), (0, 1 / half_y, 0, 0), (0, 0, -1 / far, 0), (0, 0, 0, 1))
        )
    else:
        near = space.clip_start
        depth = far - near
        projection = Matrix(
            (
                (1 / half_x, 0, 0, 0),
                (0, 1 / half_y, 0, 0),
                (0, 0, -(far + near) / depth, -2 * far * near / depth),
                (0, 0, -1, 0),
            )
        )
    return world.inverted(), projection


def view_ray(space, region, u, v):
    """Raio (origem, direção) do ponto u,v do espelho, com v de cima para baixo."""
    if not bpy.app.background:
        from bpy_extras.view3d_utils import region_2d_to_origin_3d, region_2d_to_vector_3d

        coord = (u * region.width, (1.0 - v) * region.height)
        return (
            region_2d_to_origin_3d(region, space.region_3d, coord),
            region_2d_to_vector_3d(region, space.region_3d, coord),
        )
    view, projection = view_matrices(space, MIRROR_WIDTH, MIRROR_HEIGHT)
    inverse = (projection @ view).inverted()

    def unproject(z):
        point = inverse @ Vector((u * 2.0 - 1.0, 1.0 - v * 2.0, z, 1.0))
        return point.to_3d() / point.w

    near, far = unproject(-1.0), unproject(1.0)
    return near, (far - near).normalized()


def view_state():
    """O que muda a imagem sem passar pela cena: câmera do editor, sombreamento e overlay."""
    if bpy.app.background:
        # Sem laço de janela ninguém reavalia a cena. Sem mudança pendente isto custa 1 µs; com
        # mudança, chama depsgraph_update_post e o servidor sabe que precisa redesenhar.
        bpy.context.view_layer.update()
    _, _, space, region = scene_mod.find_view3d()
    if space is None:
        raise RuntimeError("Nenhuma área 3D encontrada na janela do Blender.")
    r3d, shading, overlay = space.region_3d, space.shading, space.overlay
    sc = bpy.context.scene
    return (
        tuple(r3d.view_location), tuple(r3d.view_rotation), r3d.view_distance, r3d.view_perspective,
        space.lens, shading.type, shading.light, shading.color_type, shading.show_shadows,
        shading.show_cavity, overlay.show_overlays, overlay.show_bones, overlay.show_floor,
        sc.frame_current, scene_mod.rev(), sc.camera.name if sc.camera else "",
        tuple(o.name for o in bpy.context.selected_objects[:20]),
    )


def go_light():
    """Placa que não acompanha: tira sombra e contorno da vista sólida. Render e foto não mudam."""
    _, _, space, _ = scene_mod.find_view3d()
    if not bpy.app.background or space is None or not space.shading.show_shadows:
        return False
    space.shading.show_shadows = False
    space.shading.show_cavity = False
    return True


def _samples(moving):
    """Uma amostra enquanto mexe, a imagem limpa quando para."""
    eevee = bpy.context.scene.eevee
    wanted = 1 if moving else 16
    if bpy.app.background and eevee.taa_samples != wanted:
        eevee.taa_samples = wanted
        bpy.context.view_layer.update()


def _draw_into(offscreen, space, region, width, height):
    view = space.region_3d
    if bpy.app.background:
        # Sem laço de janela ninguém reavalia a cena: sem isto o quadro sai com o que já foi apagado.
        bpy.context.view_layer.update()
        view_matrix, window_matrix = view_matrices(space, width, height)
    else:
        view_matrix, window_matrix = view.view_matrix, view.window_matrix
    with offscreen.bind():
        offscreen.draw_view3d(
            bpy.context.scene,
            bpy.context.view_layer,
            space,
            region,
            view_matrix,
            window_matrix,
            do_color_management=True,
            draw_background=True,
        )
        data = bytes(offscreen.texture_color.read())
    return data


def _flip_rows(data, width, height):
    stride = width * 4
    return b"".join(
        data[y * stride : (y + 1) * stride] for y in range(height - 1, -1, -1)
    )


def capture(width=MIRROR_WIDTH, height=MIRROR_HEIGHT, moving=False):
    """Return (rgba_top_down, elapsed_ms). Must run on the main thread."""
    _, _, space, region = scene_mod.find_view3d()
    if space is None or region is None:
        raise RuntimeError("Nenhuma área 3D encontrada na janela do Blender.")
    if space.shading.type in ("MATERIAL", "RENDERED"):
        _samples(moving)
    t0 = time.perf_counter()
    offscreen = _get_offscreen(width, height)
    raw = _draw_into(offscreen, space, region, width, height)
    ms = (time.perf_counter() - t0) * 1000.0
    if len(raw) != width * height * 4:
        raise RuntimeError(
            f"Buffer inesperado: {len(raw)} bytes para {width}x{height}"
        )
    _last_stats["ms"] = ms
    _last_stats["at"] = time.time()
    return _flip_rows(raw, width, height), ms


def last_capture_ms():
    return round(_last_stats["ms"], 2)


def shutdown():
    if _cache["offscreen"] is not None:
        try:
            _cache["offscreen"].free()
        except Exception:
            pass
    _cache["offscreen"] = None
    _cache["key"] = None


def png_bytes(width, height, rgba):
    stride = width * 4
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        raw.extend(rgba[y * stride : (y + 1) * stride])

    def chunk(tag, payload):
        body = tag + payload
        return struct.pack(">I", len(payload)) + body + struct.pack(
            ">I", zlib.crc32(body) & 0xFFFFFFFF
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        + chunk(b"IEND", b"")
    )


def capture_dir():
    state = os.environ.get("MESHLOOM_STATE_DIR") or os.path.join(
        os.path.expanduser("~"), ".meshloom"
    )
    base = os.path.join(state, "captures")
    os.makedirs(base, exist_ok=True)
    return base


def capture_to_png(width_px=768, view="current"):
    _, _, space, region = scene_mod.find_view3d()
    if space is None or region is None:
        raise RuntimeError("Nenhuma área 3D encontrada na janela do Blender.")
    width_px = max(320, min(1280, int(width_px)))
    aspect = region.height / max(1, region.width)
    height = max(180, min(1280, int(round(width_px * aspect))))
    if view != "current":
        fit = _set_view(space, view, region)
        try:
            bpy.ops.wm.redraw_timer(type="DRAW_WIN", iterations=1)
        except Exception:
            pass
    else:
        fit = None
    rgba, ms = capture(width_px, height)
    name = f"viewport_{int(time.time() * 1000)}.png"
    path = os.path.join(capture_dir(), name)
    data = png_bytes(width_px, height, rgba)
    with open(path, "wb") as fh:
        fh.write(data)
    return {
        "path": path,
        "width": width_px,
        "height": height,
        "bytes": len(data),
        "ms": round(ms, 1),
        "fit": fit,
    }


_VIEWS = {
    "front": ((90.0, 0.0, 0.0), (0.0, -3.0, 0.0)),
    "back": ((90.0, 0.0, 180.0), (0.0, 3.0, 0.0)),
    "left": ((90.0, 0.0, -90.0), (3.0, 0.0, 0.0)),
    "right": ((90.0, 0.0, 90.0), (-3.0, 0.0, 0.0)),
    "top": ((0.0, 0.0, 0.0), (0.0, 0.0, 3.0)),
    "iso": ((65.0, 0.0, 32.0), (0.0, -3.0, 0.0)),
}


def _subject_corners():
    """Cantos, no mundo, da caixa de cada malha do assunto, já com pose e modificadores."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = []
    for obj in scene_mod.subject_objects()[0]:
        if obj.type == "MESH" and not obj.hide_viewport:
            shown = obj.evaluated_get(depsgraph)
            points += [shown.matrix_world @ Vector(corner) for corner in shown.bound_box]
    return points


def _set_view(space, view, region=None):
    spec = _VIEWS.get(view)
    region_3d = space.region_3d
    if spec is None or region_3d is None:
        return
    import math

    from mathutils import Euler, Vector

    rot, offset = spec
    region_3d.view_perspective = "PERSP" if view == "iso" else "ORTHO"
    rotation = Euler(
        (math.radians(rot[0]), math.radians(rot[1]), math.radians(rot[2])), "XYZ"
    ).to_quaternion()
    region_3d.view_rotation = rotation
    points = _subject_corners()
    if not points:
        region_3d.view_location = (0.0, 0.0, 1.0)
        region_3d.view_distance = 12.0
        return {"fallback": True, "distance": 12.0}
    lens = float(getattr(space, "lens", 50.0) or 50.0)
    tan_h = 36.0 / max(1.0, lens)  # sensor de 36 mm com o zoom 2 do editor, como em view_matrices
    aspect = (region.height / max(1, region.width)) if region is not None else 0.58
    tan_v = max(0.05, tan_h * aspect)
    # Enquadra pelo que a vista enxerga: cantos no eixo dela, não a caixa do mundo.
    local = [rotation.inverted() @ point for point in points]
    low = [min(p[i] for p in local) for i in range(3)]
    high = [max(p[i] for p in local) for i in range(3)]
    middle = Vector([(low[i] + high[i]) * 0.5 for i in range(3)])
    center = rotation @ middle
    half = [(high[i] - low[i]) * 0.5 for i in range(3)]
    region_3d.view_location = tuple(center)
    ahead = 1.0 if view == "iso" else 0.0  # em perspectiva o que está à frente ocupa mais
    needed = max(
        max(abs(p.x - middle.x) / tan_h, abs(p.y - middle.y) / tan_v) + ahead * (p.z - middle.z)
        for p in local
    )
    distance = max(0.2, needed * 1.15)
    region_3d.view_distance = distance
    return {
        "lens": round(lens, 1),
        "aspect": round(aspect, 3),
        "distance": round(distance, 2),
        "applied": round(float(region_3d.view_distance), 2),
        "center": [round(value, 2) for value in center],
        "half": [round(value, 2) for value in half],
    }
