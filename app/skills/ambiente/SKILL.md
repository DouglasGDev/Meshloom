---
name: ambiente
description: Canto de sala, quarto ou loja feito à mão, para close, com paredes, vãos de porta e janela, piso e luz de janela.
metadata:
  gatilhos: "sala, quarto, cozinha, banheiro, parede, janela, fachada, cenário, ambiente, cômodo, escritório, corredor, interior, arquitetura"
---

# Ambiente e arquitetura

Medidas (m): pé-direito 2,6 a 2,8; parede 0,15; porta 0,80 × 2,10; janela 1,2 × 1,1 com peitoril a 0,95; rodapé 0,10; degrau 0,18 de altura por 0,28.

Casa inteira, prédio ou vários cômodos: habilidade `casa-e-cidade` (`build_house`). Parede com porta e janela já prontas: `add_module` parede com `openings`. O que segue é para um canto só, visto de perto.

- Mostre só duas ou três paredes: a câmera entra pelo lado aberto (-Y).
- Vão é `boolean_op` com cubo atravessando a parede. Depois vêm batente e vidro.
- Rodapé, batente e peitoril são o detalhe que transforma caixa em cômodo.
- Luz de janela: area do lado de fora, do tamanho do vão, energia 200 a 400, levemente azul; por dentro, uma luz quente fraca.
- Encha com as habilidades `moveis` e `planta-e-natureza`, encostando os móveis nas paredes.

Canto de sala com janela:

```tools
create_material {"name":"SN_Mat_Parede","base_color":"#DAD0C0","preset":"custom","roughness":0.9}
create_material {"name":"SN_Mat_Madeira","base_color":"#A67C52","preset":"wood","roughness":0.5,"texture":"none"}
create_material {"name":"SN_Mat_Branco","base_color":"#F3F0EA","preset":"custom","roughness":0.5}
create_material {"name":"SN_Mat_Vidro","base_color":"#DDEBF0","preset":"glass","roughness":0.02}
add_shape {"kind":"extrude","name":"SN_Tabua","material":"SN_Mat_Madeira","axis":"x","depth_m":4,"bevel_m":0.003,"outline":[[0,0],[0.186,0],[0.186,0.025],[0,0.025]],"location_m":[0,-1.4,-0.0125]}
duplicate_object {"object":"SN_Tabua","mode":"linear","count":16,"offset_m":[0,0.19,0]}
add_primitive {"type":"cube","name":"SN_ParedeFundo","dimensions_m":[4.15,0.15,2.7],"location_m":[-0.075,1.575,1.35]}
add_primitive {"type":"cube","name":"SN_ParedeLado","dimensions_m":[0.15,3,2.7],"location_m":[-2.075,0,1.35]}
add_primitive {"type":"cube","name":"SN_Vao","dimensions_m":[1.3,0.5,1.2],"location_m":[0.5,1.575,1.55]}
boolean_op {"object":"SN_ParedeFundo","cutter":"SN_Vao","operation":"difference"}
assign_material {"object":"SN_ParedeFundo","material":"SN_Mat_Parede"}
assign_material {"object":"SN_ParedeLado","material":"SN_Mat_Parede"}
add_shape {"kind":"extrude","name":"SN_Batente","material":"SN_Mat_Branco","axis":"y","depth_m":0.18,"bevel_m":0.004,"outline":[[-0.66,0.94],[0.66,0.94],[0.66,2.16],[-0.66,2.16]],"holes":[[[-0.6,1.0],[-0.03,1.0],[-0.03,2.1],[-0.6,2.1]],[[0.03,1.0],[0.6,1.0],[0.6,2.1],[0.03,2.1]]],"location_m":[0.5,1.56,1.55]}
add_primitive {"type":"cube","name":"SN_Vidraca","dimensions_m":[1.22,0.006,1.12],"location_m":[0.5,1.6,1.55]}
assign_material {"object":"SN_Vidraca","material":"SN_Mat_Vidro"}
add_shape {"kind":"extrude","name":"SN_Peitoril","material":"SN_Mat_Branco","axis":"z","depth_m":0.03,"bevel_m":0.006,"outline":[[-0.72,0],[0.72,0],[0.72,0.14],[-0.72,0.14]],"location_m":[0.5,1.44,0.935]}
add_shape {"kind":"extrude","name":"SN_RodapeFundo","material":"SN_Mat_Branco","axis":"x","depth_m":4,"bevel_m":0.003,"outline":[[0,0],[0.018,0],[0.018,0.1],[0,0.085]],"location_m":[0,1.492,0.05]}
add_shape {"kind":"extrude","name":"SN_RodapeLado","material":"SN_Mat_Branco","axis":"y","depth_m":2.98,"bevel_m":0.003,"outline":[[0,0],[0.018,0],[0.018,0.085],[0,0.1]],"location_m":[-1.991,0,0.05]}
add_light {"name":"SN_LuzJanela","type":"area","location_m":[0.9,2.9,3.3],"look_at":[0,0,0.4],"energy":320,"size_m":1.3,"color":"#E6F0FF"}
add_light {"name":"SN_LuzQuente","type":"area","location_m":[1.2,-2.2,2.4],"look_at":[-0.4,0.6,0.8],"energy":90,"size_m":1.6,"color":"#FFE2BF"}
configure_scene {"world_color":"#C4DAEE","world_strength":0.6}
```

Câmera a 1,3 a 1,6 m do chão, lente 24 a 32 mm, olhando reto (linhas verticais ficam em pé).
