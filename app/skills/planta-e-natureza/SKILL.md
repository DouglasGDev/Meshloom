---
name: planta-e-natureza
description: Árvore, flor, arbusto, grama, pedra, montanha, lago e paisagem inteira, com variação natural.
metadata:
  gatilhos: "vaso, horta, trepadeira, hera, cogumelo, samambaia, suculenta, bambu, coral, alga, árvore, planta, flor, folha, folhagem, galho, arbusto, grama, floresta, jardim, pedra, rocha, montanha, terreno, cacto, coqueiro, palmeira, natureza, paisagem, praia, lago"
---

# Planta e natureza

`add_module` tem tudo pronto, com casca, folha e pedra de verdade:

- Peças menores: `planta` (17 espécies em vaso), `folha` (10 formatos, para montar planta própria), `galho`, `trepadeira` na parede, `folhas_soltas` no chão, `horta` (12 verduras e frutas), `cogumelo`, `aquatica` (alga, coral, vitória-régia) e `vaso`.
- `arvore`: carvalho, pinheiro, palmeira, betula, cipreste, seca, desenho. `detail_color` muda a folha (#C8641E é outono).
- `arbusto`: natural, florido, topiaria, cerca_viva. `flor`: margarida, tulipa, girassol, com `count` flores. `capim`: gramado ou trigo.
- `pedra`, `tronco` (tora ou toco), `terreno` (colinas, montanha, dunas, vulcao), `agua` (mar ou lago).

Natureza não tem cópia igual: em cada árvore ou pedra mude `count` (é a semente do formato), altura e `rotation_deg`. Agrupe em números ímpares e deixe clareira. Floresta grande é `build_layout` com `random_turn`.

O terreno tem relevo: peça em cima dele precisa da altura do ponto. Use terreno baixo (`height_m` até 1) sob o assunto e relevo alto só no fundo.

Grama de verdade pesa: um canteiro de 4 × 4 m onde a câmera vê, e `piso` com material grama no resto.

Beira de lago:

```tools
add_module {"name":"SN_Chao","kind":"piso","material":"grama","width_m":40,"depth_m":40,"height_m":0.1,"location_m":[0,0,-0.1]}
add_module {"name":"SN_Serra","kind":"terreno","style":"montanha","width_m":110,"depth_m":60,"height_m":26,"location_m":[10,62,-1]}
add_module {"name":"SN_Lago","kind":"agua","style":"lago","width_m":13,"depth_m":8,"location_m":[2,7,0.02]}
add_module {"name":"SN_ArvoreA","kind":"arvore","style":"carvalho","count":3,"height_m":7.5,"location_m":[-5.5,4,0]}
add_module {"name":"SN_ArvoreB","kind":"arvore","style":"betula","count":5,"height_m":8,"location_m":[-8,8,0],"rotation_deg":70}
add_module {"name":"SN_ArvoreC","kind":"arvore","style":"pinheiro","count":2,"height_m":9,"location_m":[9.5,12,0]}
add_module {"name":"SN_PedraA","kind":"pedra","count":4,"width_m":1.3,"location_m":[-2.6,2.6,0]}
add_module {"name":"SN_PedraB","kind":"pedra","count":9,"width_m":0.6,"location_m":[-1.7,2.2,0],"rotation_deg":40}
add_module {"name":"SN_Moita","kind":"arbusto","style":"florido","location_m":[-3.9,1.4,0]}
add_module {"name":"SN_Capim","kind":"capim","width_m":6,"depth_m":3,"location_m":[0,-0.6,0]}
add_module {"name":"SN_Tora","kind":"tronco","location_m":[2.6,0.6,0],"rotation_deg":24}
add_camera {"name":"SN_Camera","location_m":[1.5,-7.5,1.7],"look_at":[0,4,1.9],"lens_mm":28}
set_environment {"preset":"manha"}
```

Som que combina: `add_sound` natureza/riacho e passaro/canto, volume 0,3.
