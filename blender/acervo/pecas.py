"""Monta o pacote de peças prontas (pecas-N.zip) com os kits CC0 do KayKit.

Uso: blender --background --factory-startup --python blender/acervo/pecas.py -- <pasta com os .zip> <saída>
Os .zip vêm de https://github.com/KayKit-Game-Assets (Code → Download ZIP de cada pacote).
"""

import json
import os
import re
import shutil
import sys
import zipfile

import bpy
from mathutils import Vector

# pedaço do nome do .zip: (kit, metros por unidade do arquivo)
KITS = {
    "City": ("kaykit_city", 5.0),
    "Dungeon": ("kaykit_dungeon", 0.75),
    "Furniture": ("kaykit_furniture", 0.75),
    "Halloween": ("kaykit_halloween", 0.75),
    "Hexagon": ("kaykit_hexagon", 5.0),
    "Prototype": ("kaykit_prototype", 0.75),
    "Restaurant": ("kaykit_restaurant", 0.75),
    "Space": ("kaykit_space", 4.0),
}


def main(source, out):
    kits = {}
    for file in sorted(os.listdir(source)):
        found = next((v for k, v in KITS.items() if k in file), None)
        if found is None or not file.endswith(".zip"):
            continue
        kit, scale = found
        home = os.path.join(out, kit)
        shutil.rmtree(home, ignore_errors=True)
        os.makedirs(home)
        names = {}
        with zipfile.ZipFile(os.path.join(source, file)) as z:
            for item in z.infolist():
                base = os.path.basename(item.filename)
                low = item.filename.lower()
                licence = "license" in base.lower() and base.lower().endswith(".txt")
                if not licence and not ("/gltf/" in low and low.endswith((".gltf", ".glb", ".bin", ".png"))):
                    continue
                target = os.path.join(home, "LICENSE.txt" if licence else base)
                data = z.read(item)
                if os.path.exists(target) and not licence:
                    with open(target, "rb") as fh:
                        if fh.read() != data:
                            raise SystemExit(f"{kit}: dois arquivos diferentes chamados {base}")
                with open(target, "wb") as fh:
                    fh.write(data)
                if low.endswith((".gltf", ".glb")):
                    names[re.sub(r"(\.gltf)?\.(gltf|glb)$", "", base)] = base
        if not os.path.isfile(os.path.join(home, "LICENSE.txt")):
            raise SystemExit(f"{kit}: sem arquivo de licença")
        pieces = {}
        for name, base in sorted(names.items()):
            bpy.ops.wm.read_factory_settings(use_empty=True)
            bpy.ops.import_scene.gltf(filepath=os.path.join(home, base))
            bpy.context.view_layer.update()
            pts = [o.matrix_world @ Vector(c) for o in bpy.data.objects if o.type == "MESH" and not o.name.startswith("Icosphere") for c in o.bound_box]
            if not pts:
                print("SEM MALHA", kit, name)
                continue
            size = [round((max(p[i] for p in pts) - min(p[i] for p in pts)) * scale, 3) for i in range(3)]
            pieces[name] = [base, size]
            print("PECA", kit, name, size)
        kits[kit] = {"escala": scale, "licenca": "CC0 1.0", "autor": "Kay Lousberg (kaylousberg.com)", "pecas": pieces}
    with open(os.path.join(out, "pecas.json"), "w", encoding="utf-8") as fh:
        json.dump({"kits": kits}, fh, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(out, "pecas-1.txt"), "w", encoding="utf-8") as fh:
        fh.write("Peças prontas do Meshloom, versão 1. Kits KayKit, de Kay Lousberg, em domínio público (CC0 1.0).\n")
    print("TOTAL", sum(len(k["pecas"]) for k in kits.values()))


main(*sys.argv[sys.argv.index("--") + 1 :][:2])
