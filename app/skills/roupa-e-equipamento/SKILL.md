---
name: roupa-e-equipamento
description: Vestir pessoa ou monstro, com roupa, chapéu, óculos, capa, armadura, arma de fantasia, e roupa solta de loja.
metadata:
  gatilhos: "roupa, roupas, vestir, camiseta, calça, vestido, saia, jaqueta, tênis, bota, chapéu, boné, óculos, mochila, capa, cachecol, coroa, capacete, armadura, elmo, escudo, espada, cavaleiro, viking, bruxa, mago, guerreiro, uniforme"
---

# Roupa e equipamento

- Roupa de tecido em pessoa: `add_human` ou `edit_human` com `outfit`, ou `top`, `bottom` e `shoes`; `clothes_color` muda a cor. Ela dobra com o corpo.
- Por cima: `wear_item`, uma chamada por peça. O tamanho e o lugar saem do corpo, e a peça segue a pose. `side` escolhe a mão; `scale` corrige.
- Chapéu esconde o cabelo. Com coroa, óculos e tiara ele aparece; com chapéu e cabelo curto use `keep_hair` true.
- Na mão, a arma aponta para a frente. Levante o braço com `pose_bone` depois de vestir.
- Roupa solta (vitrine, cabide, inventário): `add_module` com `roupa`, `acessorio`, `armadura` ou `arma`.
- Conjunto fala uma língua: cavaleiro = elmo, peitoral, ombreira, bracadeira, greva, escudo, espada no mesmo metal. Troque `material` e `second_color` em todas.

Vitrine de fantasia:

```tools
add_module {"name":"SN_Camiseta","kind":"roupa","style":"camiseta","color":"#C2512F","location_m":[-1,0,0.9]}
add_module {"name":"SN_Tenis","kind":"roupa","style":"tenis","location_m":[-1,-0.3,0]}
add_module {"name":"SN_Chapeu","kind":"acessorio","style":"cowboy","location_m":[0,0,0.9]}
add_monster {"name":"SN_Guarda","kind":"esqueleto","location_m":[1.6,0,0]}
wear_item {"object":"SN_Guarda","item":"elmo","second_color":"#2457A8"}
wear_item {"object":"SN_Guarda","item":"capa","color":"#2457A8"}
wear_item {"object":"SN_Guarda","item":"escudo"}
wear_item {"object":"SN_Guarda","item":"espada"}
```
