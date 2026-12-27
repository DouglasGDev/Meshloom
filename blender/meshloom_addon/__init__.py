bl_info = {
    "name": "Meshloom Live Loop",
    "author": "Meshloom",
    "version": (0, 1, 0),
    "blender": (5, 0, 0),
    "location": "3D Viewport",
    "description": "Ponte ao vivo entre o agente Meshloom e o Blender.",
    "category": "3D View",
}

import os

from . import scene, server

_server = None


def register():
    global _server
    scene.ensure_collection()
    scene.start_fresh_session()
    if os.environ.get("MESHLOOM_SESSION") == "1" and os.environ.get("MESHLOOM_FRESH") != "1":
        scene.frame_session()
    if _server is None:
        _server = server.MeshloomServer()
        _server.start()


def run_headless():
    """Blender sem janela: segura o processo e atende o app até ele fechar."""
    import gpu

    try:
        gpu.init()
    except Exception as exc:  # sem GPU as tools funcionam; só o espelho e o EEVEE não
        server.log(f"GPU indisponível sem janela: {exc}")
    _server.run_headless()


def unregister():
    global _server
    if _server is not None:
        _server.stop()
        _server = None
