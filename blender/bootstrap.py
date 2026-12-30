"""Abre o Blender com a ponte do Meshloom ativa.

Uso:
  blender --factory-startup --python blender/bootstrap.py
  MESHLOOM_FRESH=1 blender ... (zera a cena antes de subir)
"""

import importlib
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def _fail(message):
    path = os.path.join(os.path.expanduser("~"), ".meshloom", "bootstrap_error.log")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(message + "\n")


def _resume_session():
    """MESHLOOM_SESSION=1: reabre a última cena do app em vez de começar vazia."""
    if os.environ.get("MESHLOOM_SESSION") != "1" or os.environ.get("MESHLOOM_FRESH") == "1":
        return
    import bpy

    state = os.environ.get("MESHLOOM_STATE_DIR") or os.path.join(os.path.expanduser("~"), ".meshloom")
    path = os.environ.get("MESHLOOM_SCENE") or os.path.join(state, "session.blend")
    if not os.path.isfile(path):
        os.environ["MESHLOOM_FRESH"] = "1"
        return
    try:
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=False, use_scripts=False)
        print("[meshloom] sessão reaberta: " + path)
    except Exception:
        # Arquivo corrompido não pode impedir o app de abrir, nem ser perdido.
        os.replace(path, path + ".corrompido")
        os.environ["MESHLOOM_FRESH"] = "1"
        _fail(traceback.format_exc())


try:
    _resume_session()
    import meshloom_addon

    importlib.reload(meshloom_addon)
    meshloom_addon.register()
    print("[meshloom] addon registrado", flush=True)
    import bpy as _bpy

    if _bpy.app.background:
        meshloom_addon.run_headless()
except Exception:
    detail = traceback.format_exc()
    print(detail)
    _fail(detail)
