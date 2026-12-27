---
name: monstro
description: Qualquer monstro — dragão, zumbi, golem, slime, criatura inventada — montado em peças, vestido e animado.
metadata:
  gatilhos: "monstro, monstros, criatura, dragão, hidra, ogro, troll, goblin, ciclope, minotauro, demônio, gárgula, lobisomem, zumbi, esqueleto, golem, slime, gosma, fantasma, alienígena, kraken, espantalho, planta carnívora, chefão, besta, quimera"
---

# Monstro

`add_monster` traz 36 prontos e monta qualquer outro.

1. Comece pelo pronto mais parecido. Inédito é `kind` livre com `body`, `head`, `arms`, `legs`, `wings`, `tail`, `back`, `skin`.
2. Uma ideia forte só: silhueta reconhecível de longe. Exagere uma coisa (cabeça, braços, asas) e deixe o resto quieto. `head_size` 1,3 a 1,7 fica cartunesco; 0,8 fica gigante e pesado.
3. Cor: pele escura, barriga (`second_color`) mais clara, um ponto vivo nos olhos. `eyes` brilhante para o que é sobrenatural.
4. Corpo pede perna que combina: quadrupede com digitigrada ou pata e `leg_pairs` 2; aracnideo com inseto e 4; raptor com uma.
5. Peças têm nome: `SN_X_Cabeca`, `SN_X_Mandibula`, `SN_X_AsaE`, `SN_X_BracoD`. `edit_module` muda uma; `edit_monster` muda o conjunto sem perder a peça ajustada.
6. Vestir: `wear_item` com viking, capa, martelo, coroa. Em gigante a peça já sai no tamanho dele.
7. Animar: `animate_monster` com parado, andar, voar, atacar ou rugir, depois `add_sound` com o rugido do `find_sound`. Gigante se move devagar: aumente `cycle_frames`.
8. Mostre a escala: uma pessoa, uma porta ou um carro ao lado.

Guerreiro ogro e um bicho inventado:

```tools
add_monster {"name":"SN_Ogro","kind":"ogro","color":"#8A9A5B","height_m":3}
wear_item {"object":"SN_Ogro","item":"viking"}
wear_item {"object":"SN_Ogro","item":"martelo"}
add_monster {"name":"SN_Bicho","kind":"livre","body":"raptor","head":"alien","horns":"galhada","arms":"lamina","legs":"ave","tail":"escorpiao","back":"cristais","skin":"escama","color":"#4A3A6E","second_color":"#C9A6E0","height_m":2.2,"location_m":[4,0,0]}
edit_monster {"object":"SN_Bicho","head_size":1.4,"eye_color":"#58C8F0"}
animate_monster {"object":"SN_Bicho","action":"rugir"}
```
