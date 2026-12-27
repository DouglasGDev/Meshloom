---
name: predio
description: Prédio, loja, hospital, igreja, galpão, posto e outros edifícios por fora, em componentes que se trocam um a um.
metadata:
  gatilhos: "prédio, prédios, edifício, arranha-céu, torre comercial, hotel, hospital, escola, igreja, shopping, galpão, fábrica, celeiro, estufa, posto, bombeiros, obra, loja, fachada, letreiro, elevador, marquise, componentes"
---

# Prédio

`add_building` traz 21 tipos prontos. Escolha o mais próximo e mude: `floors`, `width_m`, `facade`, `ground`, `color`, `roof`, `extras`, `sign`.

- Cada parte é uma peça com nome: `SN_X_AndaresFrente`, `SN_X_TerreoFrente`, `SN_X_Cobertura`, `SN_X_Letreiro`. Ajuste uma só com `edit_module`; o prédio todo com `edit_building`, que respeita o que já foi mudado na peça.
- Só um andar diferente: `split_floors` true e depois `edit_module` em `SN_X_Andar4Frente`.
- Fachada própria, do zero: `fachada` do `add_module` com `count` janelas e `floors` andares; `estrutura` faz as lajes; `platibanda` ou `telhado_industrial` fecha em cima.
- Por dentro: `forro`, `divisoria`, `revestimento`, `rodape`, `elevador`, `escada_rolante`, `porta_automatica`. Prédio com cômodos de verdade é `build_house` com `floors`.
- Rua inteira: varie tipo, altura e cor; dois prédios iguais lado a lado denunciam. Deixe 3 m de calçada até a rua.
- `make_version` com `inteira` junta tudo numa malha só para exportar; `componentes` separa de novo.

Esquina:

```tools
add_building {"name":"SN_Loja","kind":"sobrado_loja","sign":"PADARIA","color":"#E8B98A","location_m":[-12,0,0]}
add_building {"name":"SN_Torre","kind":"predio_comercial","floors":7,"facade":"brise","location_m":[6,3,0]}
edit_module {"object":"SN_Loja_Toldo1","color":"#2E7D5B"}
edit_building {"object":"SN_Torre","extras":["ar_condicionado","calcada","letreiro"],"sign":"BANCO"}
add_module {"name":"SN_Rua","kind":"rua","width_m":10,"depth_m":44,"rotation_deg":90,"location_m":[0,-14,-0.12]}
add_module {"name":"SN_Sinal","kind":"semaforo","style":"braco","count":3,"location_m":[-3.5,-8.2,0]}
```
