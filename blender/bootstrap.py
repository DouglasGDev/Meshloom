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


try:
    import meshloom_addon

    importlib.reload(meshloom_addon)
    meshloom_addon.register()
    print("[meshloom] addon registrado")
except Exception:
    detail = traceback.format_exc()
    print(detail)
    _fail(detail)
