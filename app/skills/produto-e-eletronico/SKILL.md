---
name: produto-e-eletronico
description: Produto industrial e eletrônico (caixa de som, celular, controle, câmera, eletrodoméstico, ferramenta) com chanfro, painel, botão e tela.
metadata:
  gatilhos: "celular, telefone, notebook, computador, monitor, teclado, mouse, controle, câmera fotográfica, caixa de som, rádio, fone, relógio, eletrodoméstico, geladeira, micro-ondas, ferramenta, produto, embalagem, gadget, máquina"
---

# Produto e eletrônico

- O corpo é um extrude de contorno arredondado (8 a 16 pontos nos cantos) com `bevel_m`. É o raio do canto que dá cara de produto.
- Separe as peças como na fábrica: corpo, frente, tela, botão, pé. Entre elas, uma junta de 0,5 a 1 mm.
- Tela e grade ficam 1 a 2 mm para dentro; botão sai 1 a 3 mm.
- Furo repetido: um cortador e `duplicate_object`, ou só uma peça escura encaixada quando for pequeno.
- Use 2 ou 3 materiais: um fosco dominante (roughness 0,5), um de contraste e um metal ou brilho pequeno.

Caixa de som portátil:

```tools
create_material {"name":"SN_Mat_Corpo","base_color":"#E7E2D8","preset":"plastic","roughness":0.45}
create_material {"name":"SN_Mat_Escuro","base_color":"#1B1D1F","preset":"plastic","roughness":0.6}
create_material {"name":"SN_Mat_Laranja","base_color":"#E2622B","preset":"plastic","roughness":0.35}
create_material {"name":"SN_Mat_Aluminio","base_color":"#C9CCCF","preset":"metal","roughness":0.28}
add_shape {"kind":"extrude","name":"SN_Corpo","material":"SN_Mat_Corpo","axis":"y","depth_m":0.07,"bevel_m":0.006,"outline":[[-0.06,0.006],[0.06,0.006],[0.0725,0.0095],[0.08,0.026],[0.08,0.106],[0.0725,0.1225],[0.06,0.126],[-0.06,0.126],[-0.0725,0.1225],[-0.08,0.106],[-0.08,0.026],[-0.0725,0.0095]],"location_m":[0,0,0.066]}
add_shape {"kind":"lathe","name":"SN_Aro","material":"SN_Mat_Aluminio","segments":96,"profile":[[0.036,0],[0.044,0],[0.044,0.004],[0.041,0.006],[0.036,0.004],[0.036,0]],"location_m":[-0.025,-0.037,0.066],"rotation_deg":[90,0,0]}
add_shape {"kind":"lathe","name":"SN_Cone","material":"SN_Mat_Escuro","smooth":true,"segments":96,"profile":[[0,0.006],[0.008,0.0055],[0.013,0.002],[0.03,0.004],[0.034,0.0055],[0.037,0.003],[0.037,0],[0,0]],"location_m":[-0.025,-0.036,0.066],"rotation_deg":[90,0,0]}
add_shape {"kind":"lathe","name":"SN_Botao","material":"SN_Mat_Laranja","segments":64,"profile":[[0,0],[0.013,0],[0.013,0.008],[0.0115,0.0095],[0,0.0095]],"location_m":[0.05,-0.039,0.094],"rotation_deg":[90,0,0]}
add_shape {"kind":"lathe","name":"SN_BotaoMenor","material":"SN_Mat_Escuro","segments":48,"profile":[[0,0],[0.006,0],[0.006,0.004],[0.005,0.005],[0,0.005]],"location_m":[0.05,-0.037,0.066],"rotation_deg":[90,0,0]}
duplicate_object {"object":"SN_BotaoMenor","mode":"linear","count":2,"offset_m":[0,0,-0.02]}
add_shape {"kind":"sweep","name":"SN_AlcaTopo","material":"SN_Mat_Aluminio","radius_m":0.004,"path":[[-0.055,0,0.122],[-0.055,0,0.148],[-0.04,0,0.158],[0.04,0,0.158],[0.055,0,0.148],[0.055,0,0.122]]}
add_shape {"kind":"lathe","name":"SN_Pe","material":"SN_Mat_Escuro","segments":32,"profile":[[0,0],[0.008,0],[0.009,0.008],[0,0.008]],"location_m":[0.055,-0.022,0.004]}
duplicate_object {"object":"SN_Pe","mode":"mirror","axis":"xy"}
```

`rotation_deg` [90,0,0] vira a peça torneada para a frente (-Y).
