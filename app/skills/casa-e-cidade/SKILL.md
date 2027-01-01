---
name: casa-e-cidade
description: Casa, prédio, vila, cidade, castelo, masmorra e fase de jogo montados por planta ou mapa em texto, com tudo encaixado.
metadata:
  gatilhos: "casa, casas, sobrado, apartamento, planta baixa, cidade, vila, bairro, rua, ruas, estrada, quarteirão, castelo, muralha, torre, masmorra, labirinto, fase, cenário de jogo, mapa, base espacial, fazenda, condomínio"
---

# Casa, cidade e mapa

Casa com cômodos é `build_house`; prédio visto de fora é `add_building` (habilidade predio); muitas coisas num terreno é `build_layout`. Não levante parede por parede.

- Desenhe a planta antes: cada letra é um cômodo e a última linha é a frente. Com `cell_m` 1: sala 4 × 4, quarto 3 × 3, cozinha 3 × 3, banheiro 2 × 2, corredor de 1. Todo cômodo precisa tocar um corredor ou a sala.
- Dois quartos são duas letras: `"rooms":{"R":"quarto"}`. Planta em L ou em T funciona: cada bloco ganha seu telhado.
- Garagem (G) encostada na rua já sai com portão: faça 3 × 5 para um carro, 6 × 5 para dois, e não corte a parede. `"doors":[{"between":"G.","open_deg":90}]` deixa aberto; se usar `doors`, liste as outras portas também.
- Varanda (V) na frente, telhado de quatro águas, veneziana e uma cor de porta mudam a casa toda. Varie entre casas da mesma rua.
- `"version":"componentes"` deixa cada parede, janela, porta, piso e telhado como peça solta: ajuste uma com `edit_module` ou a casa toda com `edit_house`. Sem ele a casa sai inteira, mais leve para repetir.
- Mobiliar: use o X, Y e o Z do piso que o retorno dá. Encoste o fundo do móvel (+Y) na parede: móvel na parede do fundo sem giro; na da esquerda, 90; na da direita, -90; na da frente, 180. Deixe 0,8 m de passagem e a porta livre.
- Para mostrar o interior, esconda o telhado e filme de cima, a 45 graus.
- Cidade: `cell_m` 10, `#` rua; prédio com `face` virado para a rua e `on` de calçada ou grama. Quebre a repetição com três ou mais prédios, árvores com `random_turn`, postes e carros.
- Prédio próprio na cidade: crie com `build_house`; o corpo dele entra no mapa como `object`, sem telhado nem portas. Para casa completa repetida, chame `build_house` de novo em outro lugar.
- Kits kaykit são desenho de jogo. Pedido realista usa só `kind`.

Casa de campo:

```tools
build_house {"name":"SN_Casa","plan":["QQQQBBB","QQQQHHH","SSSSHCC","SSSSSCC","SSSSSVV"],"cell_m":1.2,"wall_color":"#EFE2C6","window_style":"veneziana","trim_color":"#3E5C4B","door_color":"#7A3B22","roof_pitch_deg":32}
add_module {"name":"SN_Sofa","kind":"sofa","location_m":[-2.6,-0.35,0.15],"rotation_deg":0,"color":"#7C8B7A"}
add_module {"name":"SN_Gramado","kind":"piso","material":"grama","width_m":26,"depth_m":22,"height_m":0.1,"location_m":[0,0,-0.1]}
add_module {"name":"SN_Cerca","kind":"cerca","color":"#F2F0EA","material":"madeira_pintada","width_m":14,"location_m":[0,-7,0]}
```

Quarteirão:

```tools
build_layout {"name":"SN_Bairro","cell_m":10,"map":["A#BPA","#####","B#PAB"],"legend":{"#":{"kind":"rua"},"g":{"kind":"piso","material":"concreto","height_m":0.27},"v":{"kind":"piso","material":"grama","height_m":0.27},"A":{"part":"kaykit_city/building_C_withoutBase","on":"g","face":"#"},"B":{"part":"kaykit_city/building_F_withoutBase","on":"g","face":"#"},"P":{"part":"kaykit_hexagon/trees_A_large","on":"v","random_turn":true}}}
```
