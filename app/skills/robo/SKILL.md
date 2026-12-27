---
name: robo
description: Robô, brinquedo articulado, luminária de braço e outro personagem de peças rígidas - modelado em blocos, com esqueleto em que cada peça segue um osso só, pronto para animar.
metadata:
  gatilhos: "robô, robo, robôs, androide, mecha, brinquedo articulado, boneco de madeira, marionete, mascote, luminária articulada, braço robótico"
---

# Robô e personagem de peças rígidas

- Peça rígida não dobra: cada uma obedece a UM osso, com peso 1. O modo auto mistura pesos e entorta metal, então use `bind_armature` empty e o script abaixo.
- O osso nasce na junta (centro da bola do ombro, do quadril) e aponta para a ponta do membro. Esconda a junta com uma esfera escura.
- Proporção com carisma: cabeça grande (1/3 da altura), tronco curto, pernas curtas, mãos grandes. Olhos emissivos dão vida.
- Quina arredondada (`bevel_m` 10% da largura), duas cores e um acento.
- Movimento de robô: LINEAR com paradas secas nas juntas, mais uma passagem de 3 graus do ponto. Fofo: BEZIER e cabeça inclinada.
- Sentido dos ossos dos braços que apontam para baixo: X negativo leva para a frente; abrir é Z negativo no L (+x) e Z positivo no R (-x).

Robô de brinquedo acenando (olha para -Y):

```tools
create_material {"name":"SN_Mat_Casco","base_color":"#E9B23B","preset":"plastic","roughness":0.3}
create_material {"name":"SN_Mat_Junta","base_color":"#26292C","preset":"plastic","roughness":0.5}
create_material {"name":"SN_Mat_Claro","base_color":"#EFEBE1","preset":"plastic","roughness":0.35}
create_material {"name":"SN_Mat_Olho","base_color":"#7FE7FF","preset":"custom","emission_strength":4}
add_shape {"kind":"loft","name":"SN_Tronco","material":"SN_Mat_Casco","segments":64,"sections":[{"at_m":0.1,"size_m":[0.09,0.07],"round":0.4},{"at_m":0.108,"size_m":[0.12,0.095],"round":0.3},{"at_m":0.2,"size_m":[0.145,0.11],"round":0.28},{"at_m":0.212,"size_m":[0.12,0.09],"round":0.35},{"at_m":0.215,"size_m":[0.06,0.05],"round":0.6}]}
add_shape {"kind":"loft","name":"SN_Cabeca","material":"SN_Mat_Claro","segments":64,"sections":[{"at_m":0.235,"size_m":[0.11,0.08],"round":0.4},{"at_m":0.245,"size_m":[0.16,0.12],"round":0.3},{"at_m":0.325,"size_m":[0.165,0.125],"round":0.3},{"at_m":0.342,"size_m":[0.12,0.09],"round":0.4},{"at_m":0.345,"size_m":[0.05,0.04],"round":0.7}]}
add_shape {"kind":"extrude","name":"SN_Visor","material":"SN_Mat_Junta","axis":"y","depth_m":0.012,"bevel_m":0.004,"smooth":true,"outline":[[-0.05,-0.026],[0,-0.029],[0.05,-0.026],[0.062,0],[0.05,0.026],[0,0.029],[-0.05,0.026],[-0.062,0]],"location_m":[0,-0.061,0.288]}
add_primitive {"type":"sphere","name":"SN_OlhoL","dimensions_m":[0.022,0.012,0.028],"location_m":[0.026,-0.067,0.29],"shade_smooth":true}
add_primitive {"type":"sphere","name":"SN_OlhoR","dimensions_m":[0.022,0.012,0.028],"location_m":[-0.026,-0.067,0.29],"shade_smooth":true}
assign_material {"object":"SN_OlhoL","material":"SN_Mat_Olho"}
assign_material {"object":"SN_OlhoR","material":"SN_Mat_Olho"}
add_shape {"kind":"lathe","name":"SN_Pescoco","material":"SN_Mat_Junta","segments":48,"profile":[[0,0.205],[0.026,0.205],[0.022,0.225],[0.026,0.245],[0,0.245]]}
add_shape {"kind":"sweep","name":"SN_Antena","material":"SN_Mat_Junta","path":[[0,0,0.335],[0,0,0.375]],"radius_m":0.004}
add_primitive {"type":"sphere","name":"SN_AntenaPonta","dimensions_m":[0.02,0.02,0.02],"location_m":[0,0,0.382],"shade_smooth":true}
assign_material {"object":"SN_AntenaPonta","material":"SN_Mat_Olho"}
add_shape {"kind":"sweep","name":"SN_BracoL","material":"SN_Mat_Junta","path":[[0.068,0,0.19],[0.092,0,0.185],[0.1,0,0.15]],"radius_m":[0.015,0.013,0.011]}
add_shape {"kind":"sweep","name":"SN_AnteL","material":"SN_Mat_Casco","path":[[0.1,0,0.158],[0.101,0,0.128],[0.102,0,0.1]],"radius_m":[0.015,0.02,0.021]}
add_primitive {"type":"sphere","name":"SN_MaoL","dimensions_m":[0.04,0.04,0.04],"location_m":[0.102,0,0.08],"shade_smooth":true}
assign_material {"object":"SN_MaoL","material":"SN_Mat_Claro"}
add_shape {"kind":"sweep","name":"SN_PernaL","material":"SN_Mat_Junta","path":[[0.034,0,0.115],[0.034,0,0.03]],"radius_m":0.014}
add_shape {"kind":"loft","name":"SN_PeL","material":"SN_Mat_Casco","segments":48,"sections":[{"at_m":0,"size_m":[0.05,0.08],"center_m":[0.036,-0.012],"round":0.4},{"at_m":0.006,"size_m":[0.056,0.086],"center_m":[0.036,-0.012],"round":0.4},{"at_m":0.03,"size_m":[0.046,0.066],"center_m":[0.036,-0.006],"round":0.5},{"at_m":0.04,"size_m":[0.03,0.034],"center_m":[0.035,0],"round":0.8}]}
```

```python
# Lado direito por espelho, esqueleto e cada peça presa a um osso só.
import bpy
pares = ["Braco", "Ante", "Mao", "Perna", "Pe"]
for p in pares:
    a = bpy.data.objects[f"SN_{p}L"]
    b = a.copy(); b.data = a.data.copy(); b.name = f"SN_{p}R"
    a.users_collection[0].objects.link(b)
    centro = a.matrix_world.copy()
    for v in b.data.vertices:
        w = centro @ v.co
        w.x = -w.x
        v.co = centro.inverted() @ w
    b.data.flip_normals()
```

```tools
add_armature {"type":"custom","name":"SN_Rig","bones":[{"name":"corpo","head_m":[0,0,0.1],"tail_m":[0,0,0.2]},{"name":"cabeca","head_m":[0,0,0.225],"tail_m":[0,0,0.33],"parent":"corpo"},{"name":"braco.L","head_m":[0.08,0,0.188],"tail_m":[0.1,0,0.155],"parent":"corpo"},{"name":"ante.L","head_m":[0.1,0,0.155],"tail_m":[0.102,0,0.08],"parent":"braco.L"},{"name":"braco.R","head_m":[-0.08,0,0.188],"tail_m":[-0.1,0,0.155],"parent":"corpo"},{"name":"ante.R","head_m":[-0.1,0,0.155],"tail_m":[-0.102,0,0.08],"parent":"braco.R"},{"name":"perna.L","head_m":[0.034,0,0.11],"tail_m":[0.034,0,0.03]},{"name":"perna.R","head_m":[-0.034,0,0.11],"tail_m":[-0.034,0,0.03]}]}
bind_armature {"armature":"SN_Rig","mode":"empty","objects":["SN_Tronco","SN_Pescoco","SN_Cabeca","SN_Visor","SN_OlhoL","SN_OlhoR","SN_Antena","SN_AntenaPonta","SN_BracoL","SN_AnteL","SN_MaoL","SN_BracoR","SN_AnteR","SN_MaoR","SN_PernaL","SN_PeL","SN_PernaR","SN_PeR"]}
```

```python
import bpy
ossos = {
    "corpo": "Tronco Pescoco", "cabeca": "Cabeca Visor OlhoL OlhoR Antena AntenaPonta",
    "braco.L": "BracoL", "ante.L": "AnteL MaoL", "braco.R": "BracoR", "ante.R": "AnteR MaoR",
    "perna.L": "PernaL PeL", "perna.R": "PernaR PeR",
}
for osso, pecas in ossos.items():
    for peca in pecas.split():
        ob = bpy.data.objects["SN_" + peca]
        ob.vertex_groups.clear()
        ob.vertex_groups.new(name=osso).add(range(len(ob.data.vertices)), 1, "REPLACE")
```

```tools
pose_bone {"armature":"SN_Rig","action_name":"SN_Robo_Aceno","poses":[{"bone":"braco.R","frame":1,"rotation_deg":[0,0,0]},{"bone":"braco.R","frame":8,"rotation_deg":[0,0,-6]},{"bone":"braco.R","frame":18,"rotation_deg":[0,0,78]},{"bone":"braco.R","frame":22,"rotation_deg":[0,0,74]},{"bone":"braco.R","frame":64,"rotation_deg":[0,0,74]},{"bone":"braco.R","frame":78,"rotation_deg":[0,0,0]},{"bone":"ante.R","frame":1,"rotation_deg":[0,0,0]},{"bone":"ante.R","frame":22,"rotation_deg":[0,0,85]},{"bone":"ante.R","frame":30,"rotation_deg":[0,0,45]},{"bone":"ante.R","frame":38,"rotation_deg":[0,0,88]},{"bone":"ante.R","frame":46,"rotation_deg":[0,0,45]},{"bone":"ante.R","frame":54,"rotation_deg":[0,0,88]},{"bone":"ante.R","frame":62,"rotation_deg":[0,0,60]},{"bone":"ante.R","frame":80,"rotation_deg":[0,0,0]},{"bone":"cabeca","frame":1,"rotation_deg":[0,0,0]},{"bone":"cabeca","frame":14,"rotation_deg":[0,0,-9]},{"bone":"cabeca","frame":62,"rotation_deg":[0,0,-9]},{"bone":"cabeca","frame":80,"rotation_deg":[0,0,0]},{"bone":"corpo","frame":1,"rotation_deg":[0,0,0]},{"bone":"corpo","frame":18,"rotation_deg":[0,0,4]},{"bone":"corpo","frame":62,"rotation_deg":[0,0,4]},{"bone":"corpo","frame":80,"rotation_deg":[0,0,0]}]}
set_frame {"frame":1,"frame_start":1,"frame_end":90}
```

Confira o frame 38 de frente: mão acima da cabeça ou ao lado dela, peças sem entortar, juntas sem buraco.
