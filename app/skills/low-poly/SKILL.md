---
name: low-poly
description: Cena facetada, leve e de cor chapada, para jogo ou ilustração, de personagem a cidade.
metadata:
  gatilhos: "low poly, lowpoly, low-poly, poucos polígonos, facetado, estilizado, para jogo, jogo mobile, estilo jogo"
---

# Low poly

Low poly bom é silhueta clara, faceta grande e poucas cores. Não é modelo ruim.

- Peça nova: `low_poly` true em `add_module` e `add_vehicle`. Já nasce facetada, com cor chapada.
- Pessoa, animal e modelo importado: crie normal, anime, e no fim `make_low_poly` (pessoa 3000 triângulos, bicho 900). O esqueleto continua.
- Forma própria: `add_shape` com `segments` 6 a 10 e `smooth` false; primitiva com 8 lados.
- Paleta: 5 a 7 cores na cena inteira, um verde, um neutro, um quente e um acento. Repita a mesma cor em peças diferentes.
- Tudo na cena no mesmo estilo: uma peça realista no meio estraga.
- Luz: `set_environment` dia ou estudio_colorido, sombra nítida.

Orçamento para jogo: enfeite 50 a 300 triângulos, personagem 1500 a 3000, carro 4000 a 5000.

Parada de estrada:

```tools
add_module {"name":"SN_Chao","kind":"piso","low_poly":true,"color":"#8CBF6A","width_m":16,"depth_m":12,"height_m":0.3,"location_m":[0,0,-0.3]}
add_module {"name":"SN_Estrada","kind":"piso","low_poly":true,"color":"#565B66","width_m":16,"depth_m":3.6,"height_m":0.04,"location_m":[0,-2.6,0]}
add_vehicle {"name":"SN_Carro","kind":"hatch","low_poly":true,"color":"#F2A541","location_m":[-1.8,-2.6,0.04],"rotation_deg":90}
add_module {"name":"SN_ArvoreA","kind":"arvore","style":"desenho","low_poly":true,"location_m":[-4.6,2.2,0]}
add_module {"name":"SN_ArvoreB","kind":"arvore","style":"pinheiro","low_poly":true,"height_m":4.4,"location_m":[-1.6,3.4,0]}
add_module {"name":"SN_ArvoreC","kind":"arvore","style":"pinheiro","low_poly":true,"height_m":3.4,"count":3,"location_m":[4.8,3.6,0]}
add_module {"name":"SN_Pedra","kind":"pedra","low_poly":true,"location_m":[2.4,1.6,0]}
add_module {"name":"SN_Banco","kind":"tronco","low_poly":true,"location_m":[1.6,0.4,0],"rotation_deg":12}
add_module {"name":"SN_Placa","kind":"placa","low_poly":true,"location_m":[4.2,-0.4,0]}
add_camera {"name":"SN_Camera","location_m":[-9.5,-15,9.5],"look_at":[0,0,0.9],"lens_mm":50}
set_environment {"preset":"dia"}
```
