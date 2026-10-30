bl_info = {
    "name": "Meshloom Live Loop",
    "author": "Meshloom",
    "version": (0, 1, 0),
    "blender": (5, 0, 0),
    "location": "3D Viewport",
    "description": "Ponte ao vivo entre o agente Meshloom e o Blender.",
    "category": "3D View",
}

from . import scene, server

_server = None


def register():
    global _server
    scene.ensure_collection()
    scene.start_fresh_session()
    if _server is None:
        _server = server.MeshloomServer()
        _server.start()


def unregister():
    global _server
    if _server is not None:
        _server.stop()
        _server = None
