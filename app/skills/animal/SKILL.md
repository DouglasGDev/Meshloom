---
name: animal
description: Animal, inseto, peixe, ave ou dinossauro realista, parado ou andando, voando e nadando.
metadata:
  gatilhos: "animal, animais, bicho, bichos, cachorro, cão, gato, cavalo, vaca, boi, pássaro, ave, peixe, inseto, dinossauro, tiranossauro, lobo, onça, leoa, leão, elefante, girafa, urso, cobra, aranha, borboleta, baleia, tubarão, golfinho, coruja, arara, pinguim, coelho, sapo, jacaré, raposa, rato, porco, ovelha, cabra, abelha, tartaruga"
---

# Animal

- `add_animal` traz o bicho em tamanho real, com textura. Nunca esfera e cilindro no lugar dele.
- Os clipes de cada bicho estão em `species`; use só os listados. Sem clipe, o modelo é parado: dê vida com câmera, luz e cenário.
- Andar de verdade é clipe mais percurso: `animation` anda ou corre com `travel_m` e `duration_s`. Não passe `speed`: o passo acompanha o percurso sozinho. Se o retorno avisar que o pé patina, dê mais tempo.
- Ao lado de uma pessoa andando, use o mesmo percurso e a mesma duração nos dois, e `trota` para o cachorro: a perna dele é curta.
- Quem voa ou nada nasce centrado na origem: suba com `location_m`.
- Um animal só parece grande ou pequeno ao lado de algo conhecido. Ponha uma pessoa, uma cerca, uma folha.
- Pedido fora do acervo (tigre, leão de juba, gorila): diga que não há, ofereça o mais próximo ou um .glb do usuário em `path`.
- Se for publicar, repasse o crédito do autor que vem no retorno.

Lobo andando:

```tools
add_animal {"name":"SN_Lobo","species":"lobo","animation":"anda","duration_s":4,"travel_m":3.2,"location_m":[0,1.6,0]}
add_animal {"name":"SN_Corvo","species":"corvo","location_m":[0.9,0.4,0],"rotation_deg":[0,0,-40]}
```
