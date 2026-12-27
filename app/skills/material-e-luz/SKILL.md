---
name: material-e-luz
description: Deixar bonito - materiais críveis, luz de estúdio, câmera e render de apresentação.
metadata:
  gatilhos: "render, renderize, renderizar, renderização, iluminação, iluminar, estúdio, realista, realismo, fotorrealista, material, materiais, textura, apresentação, bonito, qualidade, cinematográfico"
---

# Material, luz e câmera

Material: nunca preto #000000 nem branco #FFFFFF (use #141414 e #F1EEE8). O que separa um do outro é a roughness: esmalte 0,15; plástico 0,4; madeira 0,5; tecido 0,9; metal polido 0,2. Duas cores dominantes e um acento.

Luz: `set_environment` monta a luz inteira no tamanho da cena. dia, manha, por_do_sol, nublado e noite para fora; interior para cômodo com janela; estudio para produto; estudio_escuro para carro, joia e metal; estudio_colorido com `background_color` para peça divertida. Escuro ou estourado? Mexa em `exposure` (0.3 por vez), não crie luz nova.

Luz à mão só quando o pedido foge disso: a principal vem de lado e do alto, grande; o preenchimento é 1/4 dela; o contraluz recorta a borda. Energia da principal: cerca de 30 × distância² em watts.

Câmera: 50 a 85 mm em produto (24 a 32 em ambiente), a uma distância de 4 a 5 vezes o maior lado, 15 a 25 graus acima. O objeto ocupa uns 70% do quadro.

Peça pronta na bancada, do material ao quadro:

```tools
create_material {"name":"SN_Mat_Esmalte","base_color":"#2F6F73","preset":"custom","roughness":0.18,"coat":1}
add_shape {"kind":"lathe","name":"SN_Vaso","material":"SN_Mat_Esmalte","smooth":true,"segments":96,"profile":[[0,0],[0.055,0],[0.062,0.012],[0.085,0.09],[0.074,0.16],[0.038,0.205],[0.042,0.235],[0.036,0.235],[0.032,0.205],[0.066,0.155],[0.076,0.09],[0.05,0.015],[0,0.012]]}
set_environment {"preset":"estudio","background_color":"#CFC8BC"}
add_camera {"name":"SN_Camera","location_m":[0.42,-0.85,0.36],"look_at":[0,0,0.115],"lens_mm":70}
```

Depois `render_camera`. Olhe a imagem: silhueta recortada do fundo, sombra no chão, nenhuma área estourada.
