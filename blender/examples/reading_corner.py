"""Canto de leitura: cena original feita SÓ com as tools que o agente chama.

  blender --background --factory-startup --python blender/examples/reading_corner.py -- [draft]

Grava render, .blend e .glb em ~/.meshloom/exports (ou MESHLOOM_STATE_DIR).
Nada aqui usa bpy direto: se a cena sai, o agente também consegue.
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("MESHLOOM_FRESH", "1")

from meshloom_addon import scene, tools

DRAFT = "draft" in sys.argv


def call(tool, **args):
    result = tools.HANDLERS[tool](args)
    print(f"[{tool}]", result["summary"])
    return result


def shape(kind, name, material, **args):
    return call("add_shape", kind=kind, name=name, material=material, **args)


def material(name, color, preset, **args):
    call("create_material", name=name, base_color=color, preset=preset, **args)


def materials():
    material("SN_Mat_Nogueira", "#6B4630", "wood", roughness=0.42, texture="none")
    material("SN_Mat_Tecido", "#B4532F", "fabric", texture_scale=140, bump_strength=0.06)
    material("SN_Mat_Creme", "#E9DFCC", "fabric", texture_scale=160, bump_strength=0.05)
    material("SN_Mat_Latao", "#C9974A", "metal", roughness=0.24)
    material("SN_Mat_Esmalte", "#1F5A5C", "plastic", roughness=0.16)
    material("SN_Mat_Ceramica", "#F1ECE2", "plastic", roughness=0.28)
    material("SN_Mat_Parede", "#D8CDBB", "custom", roughness=0.92)
    material("SN_Mat_Piso", "#B79873", "wood", roughness=0.48, texture="none")
    material("SN_Mat_Tapete", "#33484C", "fabric", texture_scale=90, bump_strength=0.15)
    material("SN_Mat_Lampada", "#FFDDA8", "custom", emission_strength=9)
    material("SN_Mat_Folha", "#4F7A4A", "plastic", roughness=0.45)
    material("SN_Mat_Terra", "#3A2A20", "custom", roughness=0.95)
    material("SN_Mat_Papel", "#F4EEDF", "custom", roughness=0.85)
    material("SN_Mat_CapaA", "#2F4858", "custom", roughness=0.6)
    material("SN_Mat_CapaB", "#D19A3C", "custom", roughness=0.6)


def room():
    # Assoalho: uma tábua com quina quebrada, repetida. O vão entre elas é geometria.
    call("add_primitive", type="cube", name="SN_Contrapiso", dimensions_m=[8, 6, 0.1], location_m=[0, -1.6, -0.075])
    call("assign_material", object="SN_Contrapiso", material="SN_Mat_Terra")
    shape("extrude", "SN_Tabua", "SN_Mat_Piso", axis="x", depth_m=8, bevel_m=0.003, location_m=[0, 1.23, -0.0125],
          outline=[[0, 0], [0.156, 0], [0.156, 0.025], [0, 0.025]])
    call("duplicate_object", object="SN_Tabua", mode="linear", count=36, offset_m=[0, -0.159, 0])
    call("add_primitive", type="cube", name="SN_Parede", dimensions_m=[8, 0.1, 3.4], location_m=[0, 1.35, 1.7])
    call("assign_material", object="SN_Parede", material="SN_Mat_Parede")
    # Rodapé com moldura: a seção do sweep é a altura da peça.
    shape("extrude", "SN_Rodape", "SN_Mat_Ceramica", axis="x", depth_m=8, bevel_m=0.004, location_m=[0, 1.285, 0.06],
          outline=[[0, 0], [0.03, 0], [0.03, 0.12], [0.015, 0.12], [0, 0.09]])
    shape("lathe", "SN_Tapete", "SN_Mat_Tapete", segments=96,
          profile=[[0, 0.001], [1.17, 0.001], [1.2, 0.007], [1.17, 0.015], [0, 0.015]], location_m=[0.05, 0.05, 0.008])


def armchair():
    wood, cloth = "SN_Mat_Nogueira", "SN_Mat_Tecido"
    # Uma perna de cada par, afinada e aberta; o espelho faz a outra.
    shape("sweep", "SN_PernaF", wood, path=[[0.30, -0.33, 0.60], [0.315, -0.345, 0.30], [0.33, -0.37, 0.016]],
          radius_m=[0.021, 0.024, 0.014])
    shape("sweep", "SN_PernaT", wood, path=[[0.30, 0.27, 0.60], [0.31, 0.32, 0.30], [0.325, 0.42, 0.016]],
          radius_m=[0.021, 0.024, 0.014])
    # Braço em barra curva, mais largo onde a mão apoia.
    shape("sweep", "SN_Braco", wood, section_m=[0.075, 0.026], radius_m=[0.62, 1, 0.85, 0.6],
          path=[[0.295, -0.40, 0.605], [0.325, -0.22, 0.622], [0.325, 0.10, 0.618], [0.29, 0.36, 0.60]])
    for name in ("SN_PernaF", "SN_PernaT", "SN_Braco"):
        call("duplicate_object", object=name, mode="mirror", axis="x")
    for name, y, z in (("SN_TravessaF", -0.335, 0.30), ("SN_TravessaT", 0.315, 0.27)):
        shape("sweep", name, wood, path=[[-0.31, y, z], [0, y, z], [0.31, y, z]], radius_m=[0.013, 0.018, 0.013])
    shape("sweep", "SN_LateralAssento", wood, path=[[0.31, -0.34, 0.30], [0.31, 0.32, 0.265]], section_m=[0.022, 0.05])
    call("duplicate_object", object="SN_LateralAssento", mode="mirror", axis="x")
    # Montantes e ripas do encosto, inclinados.
    shape("sweep", "SN_Montante", wood, path=[[0.27, 0.27, 0.27], [0.27, 0.36, 0.60], [0.255, 0.50, 0.98]],
          radius_m=[0.018, 0.019, 0.013])
    call("duplicate_object", object="SN_Montante", mode="mirror", axis="x")
    shape("sweep", "SN_Topo", wood, path=[[-0.255, 0.49, 0.965], [0, 0.53, 0.985], [0.255, 0.49, 0.965]], section_m=[0.022, 0.07])
    # Almofadas em loft: barriga no meio e bordas finas, como espuma estofada.
    shape("loft", "SN_Assento", cloth, segments=64, sections=[
        {"at_m": 0.0, "size_m": [0.50, 0.56], "round": 0.34},
        {"at_m": 0.022, "size_m": [0.565, 0.63], "round": 0.28},
        {"at_m": 0.075, "size_m": [0.58, 0.645], "round": 0.28},
        {"at_m": 0.125, "size_m": [0.56, 0.625], "round": 0.32},
        {"at_m": 0.15, "size_m": [0.46, 0.52], "round": 0.45},
        {"at_m": 0.158, "size_m": [0.24, 0.28], "round": 0.7}],
        location_m=[0, -0.03, 0.375], rotation_deg=[-3, 0, 0])
    shape("loft", "SN_Encosto", cloth, segments=64, sections=[
        {"at_m": 0.0, "size_m": [0.46, 0.44], "round": 0.4},
        {"at_m": 0.02, "size_m": [0.53, 0.51], "round": 0.32},
        {"at_m": 0.065, "size_m": [0.545, 0.53], "round": 0.32},
        {"at_m": 0.11, "size_m": [0.52, 0.50], "round": 0.36},
        {"at_m": 0.13, "size_m": [0.40, 0.38], "round": 0.5},
        {"at_m": 0.136, "size_m": [0.2, 0.18], "round": 0.7}],
        location_m=[0, 0.345, 0.70], rotation_deg=[71, 0, 0])
    shape("loft", "SN_Almofada", "SN_Mat_Creme", segments=64, sections=[
        {"at_m": 0.0, "size_m": [0.06, 0.06], "round": 0.8},
        {"at_m": 0.02, "size_m": [0.24, 0.20], "round": 0.6},
        {"at_m": 0.055, "size_m": [0.40, 0.29], "round": 0.2},
        {"at_m": 0.09, "size_m": [0.24, 0.20], "round": 0.6},
        {"at_m": 0.11, "size_m": [0.06, 0.06], "round": 0.8}],
        location_m=[0.03, 0.215, 0.60], rotation_deg=[66, 0, 6])


def side_table(x, y):
    wood = "SN_Mat_Nogueira"
    shape("lathe", "SN_TampoMesa", wood, segments=96, location_m=[x, y, 0.505],
          profile=[[0, 0], [0.20, 0], [0.225, 0.008], [0.23, 0.016], [0.23, 0.026], [0.222, 0.03], [0.215, 0.024], [0, 0.024]])
    # Coluna torneada: colo, anel, bojo e base.
    shape("lathe", "SN_ColunaMesa", wood, smooth=True, segments=64, location_m=[x, y, 0.29],
          profile=[[0.045, 0], [0.04, 0.03], [0.024, 0.06], [0.034, 0.085], [0.024, 0.11], [0.036, 0.19],
                   [0.03, 0.29], [0.019, 0.35], [0.03, 0.375], [0.022, 0.395], [0.05, 0.42]])
    shape("sweep", "SN_PeMesa", wood, path=[[x + 0.03, y, 0.13], [x + 0.10, y, 0.125], [x + 0.17, y, 0.05], [x + 0.215, y, 0.015]],
          section_m=[0.03, 0.034], radius_m=[1, 1, 0.8, 0.75])
    call("duplicate_object", object="SN_PeMesa", mode="radial", count=3, center_m=[x, y, 0])


def kettle(x, y, z):
    enamel, brass = "SN_Mat_Esmalte", "SN_Mat_Latao"
    shape("lathe", "SN_CorpoChaleira", enamel, smooth=True, segments=96, location_m=[x, y, z + 0.055],
          profile=[[0, 0], [0.05, 0], [0.068, 0.008], [0.077, 0.035], [0.07, 0.07], [0.052, 0.096], [0.036, 0.11], [0, 0.11]])
    shape("lathe", "SN_TampaChaleira", enamel, segments=64, location_m=[x, y, z + 0.117],
          profile=[[0, 0], [0.038, 0], [0.039, 0.004], [0.03, 0.011], [0.012, 0.016], [0, 0.017]])
    shape("lathe", "SN_PegaTampa", brass, smooth=True, segments=48, location_m=[x, y, z + 0.137],
          profile=[[0, 0], [0.006, 0.001], [0.004, 0.008], [0.011, 0.016], [0.009, 0.023], [0, 0.026]])
    shape("sweep", "SN_BicoChaleira", enamel, radius_m=[0.02, 0.014, 0.0095, 0.0085], cap="flat", segments=32,
          path=[[x - 0.06, y, z + 0.035], [x - 0.092, y, z + 0.055], [x - 0.108, y, z + 0.09], [x - 0.13, y, z + 0.108]])
    # Boca do bico: um furo de verdade, não uma tampa pintada.
    shape("sweep", "SN_FuroBico", brass, radius_m=0.006, cap="flat",
          path=[[x - 0.115, y, z + 0.097], [x - 0.145, y, z + 0.119]])
    call("boolean_op", object="SN_BicoChaleira", cutter="SN_FuroBico")
    shape("sweep", "SN_AlcaChaleira", brass, radius_m=[0.0045, 0.0055, 0.0055, 0.0045], segments=24,
          path=[[x - 0.05, y, z + 0.098], [x - 0.045, y, z + 0.18], [x + 0.045, y, z + 0.18], [x + 0.05, y, z + 0.098]])


def mug(x, y, z):
    shape("lathe", "SN_Caneca", "SN_Mat_Ceramica", segments=64, wall_m=0.0032, location_m=[x, y, z + 0.0375],
          profile=[[0, 0], [0.026, 0], [0.031, 0.004], [0.034, 0.02], [0.036, 0.075]])
    shape("sweep", "SN_AlcaCaneca", "SN_Mat_Ceramica", section_m=[0.011, 0.006], cap="flat",
          path=[[x + 0.033, y, z + 0.06], [x + 0.055, y, z + 0.058], [x + 0.057, y, z + 0.032], [x + 0.032, y, z + 0.02]])


def floor_lamp(x, y):
    brass = "SN_Mat_Latao"
    shape("lathe", "SN_BaseLuminaria", brass, segments=96, location_m=[x, y, 0.0125],
          profile=[[0, 0], [0.14, 0], [0.145, 0.006], [0.14, 0.013], [0.03, 0.019], [0.016, 0.025], [0, 0.025]])
    # Haste única em arco, da base até o topo da cúpula.
    shape("sweep", "SN_HasteLuminaria", brass, radius_m=0.0085, segments=24,
          path=[[x, y, 0.02], [x, y, 0.8], [x, y, 1.42], [x + 0.09, y - 0.04, 1.63], [x + 0.25, y - 0.11, 1.66], [x + 0.335, y - 0.148, 1.575]])
    shape("lathe", "SN_Cupula", "SN_Mat_Creme", smooth=True, segments=96, wall_m=0.003,
          profile=[[0.165, 0], [0.155, 0.05], [0.11, 0.13], [0.05, 0.175], [0.02, 0.182]], location_m=[x + 0.335, y - 0.148, 1.485])
    call("add_primitive", type="sphere", name="SN_Bulbo", dimensions_m=[0.075, 0.075, 0.085],
         location_m=[x + 0.335, y - 0.148, 1.50], shade_smooth=True)
    call("assign_material", object="SN_Bulbo", material="SN_Mat_Lampada")


def plant(x, y):
    shape("lathe", "SN_VasoPlanta", "SN_Mat_Ceramica", segments=80, wall_m=0.012, location_m=[x, y, 0.15],
          profile=[[0, 0], [0.09, 0], [0.105, 0.012], [0.14, 0.24], [0.15, 0.25], [0.15, 0.30]])
    shape("lathe", "SN_Terra", "SN_Mat_Terra", location_m=[x, y, 0.25], profile=[[0, 0], [0.125, 0], [0.12, 0.012], [0, 0.02]])
    for i, (reach, top, turn) in enumerate([(0.20, 0.86, 8), (0.25, 0.66, 62), (0.17, 0.98, 118), (0.26, 0.58, 165), (0.21, 0.80, 212), (0.27, 0.55, 262), (0.19, 0.92, 305), (0.12, 1.08, 340)], 1):
        a = math.radians(turn)
        points = [(0.012, 0.25), (reach * 0.25, 0.25 + (top - 0.25) * 0.55), (reach * 0.65, top), (reach, top - 0.02)]
        path = [[x + r * math.cos(a), y + r * math.sin(a), z] for r, z in points]
        shape("sweep", f"SN_Talo_{i}", "SN_Mat_Folha", path=path, radius_m=[0.007, 0.004])
        # Folha: chapa fina com contorno curvo, deitada na ponta do talo.
        shape("extrude", f"SN_Folha_{i}", "SN_Mat_Folha", smooth=True, depth_m=0.003, bevel_m=0.001,
              outline=[[-0.12, 0], [-0.08, 0.06], [0, 0.085], [0.08, 0.05], [0.14, 0], [0.08, -0.05], [0, -0.085], [-0.08, -0.06]],
              location_m=[x + (reach + 0.10) * math.cos(a), y + (reach + 0.10) * math.sin(a), top - 0.045],
              rotation_deg=[0, 24, turn])


def books(x, y, z):
    for i, (w, d, h, turn, cover) in enumerate([(0.17, 0.12, 0.022, 14, "SN_Mat_CapaA"), (0.15, 0.108, 0.018, -6, "SN_Mat_CapaB")], 1):
        # Capa em C e miolo recuado, em vez de uma caixa pintada.
        t = 0.0022
        shape("extrude", f"SN_Capa_{i}", cover, axis="x", depth_m=w, bevel_m=0.0006, location_m=[x, y, z + h / 2], rotation_deg=[0, 0, turn],
              outline=[[0, 0], [d, 0], [d, t], [t, t], [t, h - t], [d, h - t], [d, h], [0, h]])
        shape("extrude", f"SN_Miolo_{i}", "SN_Mat_Papel", axis="x", depth_m=w - 0.008, location_m=[x, y, z + h / 2],
              rotation_deg=[0, 0, turn], outline=[[t, t], [d - 0.004, t], [d - 0.004, h - t], [t, h - t]])
        z += h


def stage():
    call("add_light", name="SN_Key", type="area", location_m=[-2.0, -2.2, 2.5], look_at=[0, 0, 0.5], energy=170, size_m=1.8, color="#FFF1E0")
    call("add_light", name="SN_Fill", type="area", location_m=[2.4, -1.8, 1.6], look_at=[0, 0, 0.5], energy=45, size_m=2.2, color="#DCE8FF")
    call("add_light", name="SN_LuzCupula", type="point", location_m=[-0.415, 0.602, 1.40], energy=14, size_m=0.05, color="#FFC98A")
    call("add_camera", name="SN_Camera", location_m=[1.15, -3.15, 1.35], look_at=[0.14, 0.12, 0.76], lens_mm=44)
    call("configure_scene", world_color="#B9C4CE", world_strength=0.45, engine="cycles",
         resolution_px=[960, 960] if DRAFT else [1280, 1280], samples=32 if DRAFT else 96)


def main():
    scene.start_fresh_session()
    materials()
    room()
    armchair()
    side_table(0.72, -0.02)
    kettle(0.74, 0.03, 0.516)
    mug(0.63, -0.10, 0.516)
    floor_lamp(-0.75, 0.75)
    plant(1.12, 0.78)
    books(0.80, -0.13, 0.516)
    stage()
    result = call("render_camera", label="Canto de leitura")
    print("RENDER", result["data"].get("path"))
    if not DRAFT:
        call("export_model", filename="canto-de-leitura", format="glb")
        call("export_model", filename="canto-de-leitura", format="blend")


try:
    main()
except tools.ToolError as error:
    print("TOOL_ERROR", error.code, error.message, error.hint)
    raise
