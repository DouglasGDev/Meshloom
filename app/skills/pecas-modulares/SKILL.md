---
name: pecas-modulares
description: Peças prontas que se encaixam — parede, porta, escada, móvel, engrenagem, tubo, roda, contêiner, painel — para montar qualquer coisa rápido.
metadata:
  gatilhos: "módulo, modular, peça, peças, kit, engrenagem, engrenagens, parafuso, porca, tubo, tubulação, cano, mola, corrente, esteira, fábrica, indústria, máquina, motor, pistão, treliça, andaime, contêiner, caixote, barril, palete, painel, antena, hélice, asa, trilho, trem, tanque, silo, portão, cerca, coluna"
---

# Peças modulares

Antes de esculpir, decomponha o pedido em peças que já existem. A ordem é:

1. `add_module`: peça em medida real, com textura. Mude medida, estilo, material e cor.
2. `find_part` + `add_part`: coisa variada em desenho de jogo (comida, tesouro, carro, túmulo).
3. `find_model`: objeto único realista do Poly Haven (pedra, vaso, câmera antiga).
4. `add_shape`: só a forma que nenhuma das três tem. Misture: um corpo próprio com rodas, tubos e painéis prontos.

Encaixe sem conta: `attach` na criação ou `snap_to` depois. `side` top empilha; left e right enfileiram; `gap_m` negativo enterra um pouco. Fileira ou grade igual é `repeat`, numa chamada só.

Não misture desenho de jogo com peça realista na mesma cena, a não ser que peçam.

Engrenagens que engrenam: mesmo módulo, ou seja, largura = módulo × (dentes + 2). Distância entre centros = módulo × (dentes A + dentes B) / 2. Gire a segunda meio dente: 180 / dentes B. Ao animar, a menor gira ao contrário e mais rápido, na razão dos dentes.

Linha de produção:

```tools
add_module {"name":"SN_Piso","kind":"piso","material":"concreto","width_m":9,"depth_m":6,"height_m":0.1,"location_m":[0,0,-0.1]}
add_module {"name":"SN_Esteira","kind":"esteira","width_m":5,"location_m":[0,0,0]}
add_module {"name":"SN_Motor","kind":"motor","attach":{"to":"SN_Esteira","side":"right","gap_m":0.15}}
add_module {"name":"SN_Tanque","kind":"tanque","location_m":[-2.6,1.8,0]}
add_module {"name":"SN_Cano","kind":"tubo","height_m":0.12,"path_m":[[-1.9,1.8,2.2],[0.2,1.8,2.2],[0.2,0.1,2.2],[0.2,0.1,1.35]]}
add_module {"name":"SN_Painel","kind":"painel","style":"console","location_m":[2.2,-1.5,0]}
add_module {"name":"SN_Caixa1","kind":"caixa","style":"papelao","attach":{"to":"SN_Esteira","side":"top","shift_m":[-1.5,0,-0.02]}}
add_module {"name":"SN_Caixa2","kind":"caixa","style":"papelao","attach":{"to":"SN_Esteira","side":"top","shift_m":[1.2,0,-0.02]}}
add_module {"name":"SN_Palete","kind":"caixa","style":"palete","location_m":[3.6,1.6,0]}
add_module {"name":"SN_Carga","kind":"caixa","style":"papelao","repeat":{"count":[2,3,2],"gap_m":[0.01,0.01,0]},"attach":{"to":"SN_Palete","side":"top"}}
```

Kit do usuário: pasta ou .zip com .glb, .gltf, .fbx ou .obj em `.meshloom/kits`. O `find_part` acha pelo nome do arquivo.
