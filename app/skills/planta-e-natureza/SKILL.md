---
name: planta-e-natureza
description: Árvore, planta em vaso, flor, pedra e terreno com variação natural, sem cara de repetição.
metadata:
  gatilhos: "árvore, planta, flor, folha, folhagem, galho, arbusto, grama, floresta, jardim, pedra, rocha, montanha, terreno, cacto, coqueiro, palmeira, natureza"
---

# Planta e natureza

- Natureza não tem reta nem cópia exata: todo caule faz curva, e cada cópia muda ângulo, altura e tamanho.
- Tronco e galho são sweep com `radius_m` em lista, grosso na base e fino na ponta. Galho nasce DENTRO do tronco e sobe 30 a 60 graus.
- Copa: 5 a 9 volumes sobrepostos de tamanhos diferentes, assimétricos. Uma esfera só parece pirulito.
- Folha é loft fino que abre no meio e fecha na ponta. Ela arqueia: sobe, dobra e cai.
- Repita com duplicate_object radial e ângulo não redondo (137 graus é o das plantas de verdade), depois mude duas ou três com set_transform.
- Use dois verdes, um mais claro nas partes novas.

Árvore:

```tools
create_material {"name":"SN_Mat_Casca","base_color":"#5B4230","preset":"wood","roughness":0.9}
create_material {"name":"SN_Mat_FolhaA","base_color":"#4C7A3A","preset":"custom","roughness":0.75}
create_material {"name":"SN_Mat_FolhaB","base_color":"#6F9A45","preset":"custom","roughness":0.75}
add_shape {"kind":"sweep","name":"SN_Tronco","material":"SN_Mat_Casca","path":[[0,0,0],[0.03,0.01,0.25],[-0.04,0.03,0.9],[0.05,-0.02,1.6],[0.02,0.02,2.3]],"radius_m":[0.24,0.16,0.12,0.09,0.04],"cap":"flat"}
add_shape {"kind":"sweep","name":"SN_GalhoA","material":"SN_Mat_Casca","path":[[-0.02,0.02,1.05],[0.35,-0.1,1.4],[0.72,-0.15,1.85]],"radius_m":[0.07,0.05,0.025]}
add_shape {"kind":"sweep","name":"SN_GalhoB","material":"SN_Mat_Casca","path":[[0.02,0,1.3],[-0.35,0.12,1.65],[-0.66,0.2,2.05]],"radius_m":[0.06,0.045,0.02]}
add_primitive {"type":"sphere","name":"SN_CopaA","dimensions_m":[1.5,1.4,1.15],"location_m":[0.05,0,2.55]}
add_primitive {"type":"sphere","name":"SN_CopaB","dimensions_m":[1.1,1.0,0.8],"location_m":[0.75,-0.18,2.08]}
add_primitive {"type":"sphere","name":"SN_CopaC","dimensions_m":[1.05,1.1,0.85],"location_m":[-0.68,0.2,2.2]}
add_primitive {"type":"sphere","name":"SN_CopaD","dimensions_m":[0.9,0.85,0.7],"location_m":[0.35,-0.35,2.95]}
add_primitive {"type":"sphere","name":"SN_CopaE","dimensions_m":[0.8,0.8,0.62],"location_m":[-0.35,-0.35,2.72]}
```

```python
# Folhagem: relevo irregular em cada copa, com semente própria para nenhuma sair igual.
import bpy
from mathutils import noise, Vector
for i, letra in enumerate("ABCDE"):
    ob = bpy.data.objects["SN_Copa" + letra]
    m = ob.modifiers.new("Malha", "SUBSURF"); m.levels = m.render_levels = 1
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier=m.name)
    for v in ob.data.vertices:
        d = v.co.normalized()
        v.co += d * (0.11 * noise.noise(v.co * 4 + Vector((i * 7, 0, 0))) + 0.05 * noise.noise(v.co * 13))
```

```tools
assign_material {"object":"SN_CopaA","material":"SN_Mat_FolhaA"}
assign_material {"object":"SN_CopaB","material":"SN_Mat_FolhaA"}
assign_material {"object":"SN_CopaC","material":"SN_Mat_FolhaA"}
assign_material {"object":"SN_CopaD","material":"SN_Mat_FolhaB"}
assign_material {"object":"SN_CopaE","material":"SN_Mat_FolhaB"}
```

Pedra é a mesma ideia: esfera achatada com relevo de ruído maior (0,2 do raio) e base enterrada 10%.
