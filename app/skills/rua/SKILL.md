---
name: rua
description: Rua completa em módulos — via, cruzamento, rotatória, ponte, semáforo, placa, poste, pintura e o que fica na calçada.
metadata:
  gatilhos: "rua, avenida, estrada, rodovia, cruzamento, rotatória, semáforo, farol de trânsito, placa, calçada, faixa de pedestre, ponte, túnel, passarela, ciclovia, poste, cone, estacionamento, trânsito"
---

# Rua

- Vias que se emendam: `rua` (reta, faixa, cruzamento, t, curva; 10 × 10 m) e `via` (avenida 14 m, rotatoria 30 m, ponte, tunel, ciclovia, estacionamento, lombada, terra, sem_saida). O asfalto fica em Z 0,12 e a calçada em Z 0,27.
- Pintura vai em cima do asfalto: `pintura` em Z 0,12 (pedestre, seta, vaga, cadeirante, texto com `text`).
- Semáforo: `count` 1 vermelho, 2 amarelo, 3 verde. No estilo braco a coluna fica na calçada e o braço sai para -X; gire para atravessar a pista. Ponha um `pedestre` em cada faixa.
- Trocar a luz numa animação: três semáforos no mesmo lugar, um por cor, com `keyframe_object` na escala 0 e 1.
- Placa com texto: `placa` rua, velocidade, seta e painel_rodovia usam `text`.
- Vida: `calcada_item` (cone, cavalete, defensa, banca, relogio, correio, bicicletario), `urbano` (banco, lixeira, hidrante, jardineira), `cobertura` onibus, `poste`, árvores e carros. Nada no meio da faixa.
- Cidade grande é `build_layout`; aqui é o trecho visto de perto.

Cruzamento com avenida:

```tools
add_module {"name":"SN_Cruz","kind":"rua","style":"cruzamento"}
add_module {"name":"SN_RuaA","kind":"rua","style":"faixa","location_m":[0,-10,0]}
add_module {"name":"SN_RuaB","kind":"rua","location_m":[-10,0,0],"rotation_deg":90}
add_module {"name":"SN_Sinal1","kind":"semaforo","style":"braco","count":1,"location_m":[4.4,-4.4,0.27]}
add_module {"name":"SN_Sinal2","kind":"semaforo","style":"pedestre","count":3,"location_m":[-4.4,-5.6,0.27]}
add_module {"name":"SN_Pare","kind":"pintura","style":"texto","text":"PARE","location_m":[1.8,-13.5,0.12]}
add_module {"name":"SN_Placa","kind":"placa","style":"rua","text":"AV. BRASIL","location_m":[-4.5,4.5,0.27]}
add_module {"name":"SN_Banco","kind":"urbano","style":"banco","location_m":[-4.4,-12,0.27],"rotation_deg":90}
add_module {"name":"SN_Poste","kind":"poste","location_m":[4.5,-13,0.27],"rotation_deg":-90}
```
