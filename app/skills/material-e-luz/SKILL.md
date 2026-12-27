---
name: material-e-luz
description: Deixar bonito - materiais críveis, luz de estúdio, câmera e render de apresentação.
metadata:
  gatilhos: "render, renderize, renderizar, renderização, iluminação, iluminar, estúdio, realista, realismo, fotorrealista, material, materiais, textura, apresentação, bonito, qualidade, cinematográfico"
---

# Material, luz e câmera

Material: nunca preto #000000 nem branco #FFFFFF (use #141414 e #F1EEE8). O que separa um do outro é a roughness: esmalte 0,15; plástico 0,4; madeira 0,5; tecido 0,9; metal polido 0,2. Duas cores dominantes e um acento.

Luz: três luzes de papéis diferentes. A principal vem de lado e do alto, grande (sombra macia); o preenchimento é 1/4 dela; o contraluz é estreito e recorta a borda. Energia da principal: cerca de 30 × distância² em watts. Objeto dobrou de tamanho e a luz de distância: energia ×4.

Câmera: 50 a 85 mm em produto (24 a 32 em ambiente), a uma distância de 4 a 5 vezes o maior lado, 15 a 25 graus acima. O objeto ocupa uns 70% do quadro.

Estúdio para um objeto de até 0,3 m (multiplique posições e `size_m` por k e energias por k² para outro tamanho):

```tools
create_material {"name":"SN_Mat_Fundo","base_color":"#CFC8BC","preset":"custom","roughness":0.95}
add_shape {"kind":"extrude","name":"SN_FundoInfinito","material":"SN_Mat_Fundo","axis":"x","depth_m":5,"smooth":true,"outline":[[-1.6,0],[0.5,0],[0.8,0.04],[1.0,0.2],[1.1,0.5],[1.1,2.2],[1.13,2.2],[1.13,0.5],[1.03,0.17],[0.82,0.0],[0.5,-0.03],[-1.6,-0.03]]}
add_light {"name":"SN_Key","type":"area","location_m":[-0.7,-0.7,0.9],"look_at":[0,0,0.08],"energy":22,"size_m":0.6,"color":"#FFF1E0"}
add_light {"name":"SN_Fill","type":"area","location_m":[0.9,-0.8,0.5],"look_at":[0,0,0.08],"energy":6,"size_m":0.9,"color":"#E3ECFF"}
add_light {"name":"SN_Rim","type":"area","location_m":[0.5,0.7,0.8],"look_at":[0,0,0.1],"energy":14,"size_m":0.3}
add_camera {"name":"SN_Camera","location_m":[0.42,-0.75,0.36],"look_at":[0,0,0.07],"lens_mm":70}
configure_scene {"world_color":"#B9C2CC","world_strength":0.35}
```

Depois `render_camera`. Olhe a imagem: silhueta recortada do fundo, sombra no chão, nenhuma área estourada. Ajuste com `set_light`, sem criar luz nova.
