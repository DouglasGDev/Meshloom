---
name: veiculo
description: Carro, caminhonete, ônibus e outros veículos com carroceria em seções, rodas certas e vidros.
metadata:
  gatilhos: "carro, carrinho, automóvel, veículo, caminhão, caminhonete, ônibus, van, jipe, trator, moto, kart, nave, avião, barco"
---

# Veículo

Proporção manda mais que detalhe. Carro (m): 4,2 × 1,75 × 1,45; roda com 0,64 de diâmetro e 0,2 de largura; entre-eixos 2,55; assoalho a 0,2 do chão. De lado, a roda ocupa quase metade da altura.

1. Carroceria inferior: loft no eixo x, do para-choque traseiro ao dianteiro, baixa e larga. `size_m` é [largura em y, altura em z] e `center_m` sobe ou desce a seção.
2. Cabine: outro loft, mais estreito, em vidro escuro, com teto na cor da carroceria.
3. Caixa de roda: `boolean_op` com cilindro um pouco maior que o pneu, ANTES de pôr a roda.
4. Roda: `add_module` roda já vem com pneu, sulco e aro (`height_m` é o diâmetro, eixo em X; `rotation_deg` 90 num carro que aponta para +x). À mão, pneu e aro são dois lathes, deitados com `rotation_deg` [90,0,0]. Faça uma e espelhe em xy.
5. Faróis, lanternas e para-choque fecham a leitura.

Carro compacto (a frente aponta para +x):

```tools
create_material {"name":"SN_Mat_Lataria","base_color":"#D8462F","preset":"custom","roughness":0.25,"coat":1}
create_material {"name":"SN_Mat_VidroEscuro","base_color":"#10161A","preset":"custom","roughness":0.06}
create_material {"name":"SN_Mat_Pneu","base_color":"#141414","preset":"custom","roughness":0.85}
create_material {"name":"SN_Mat_Aro","base_color":"#C8CBCE","preset":"metal","roughness":0.25}
create_material {"name":"SN_Mat_Farol","base_color":"#FFF4D6","preset":"custom","emission_strength":3}
create_material {"name":"SN_Mat_Lanterna","base_color":"#C4161C","preset":"custom","emission_strength":1.5}
add_shape {"kind":"loft","name":"SN_Carroceria","material":"SN_Mat_Lataria","axis":"x","segments":96,"sections":[{"at_m":-2.05,"size_m":[1.45,0.42],"center_m":[0,0.56],"round":0.3},{"at_m":-1.95,"size_m":[1.66,0.6],"center_m":[0,0.58],"round":0.22},{"at_m":-1.2,"size_m":[1.76,0.7],"center_m":[0,0.57],"round":0.18},{"at_m":0.6,"size_m":[1.76,0.68],"center_m":[0,0.56],"round":0.18},{"at_m":1.5,"size_m":[1.7,0.58],"center_m":[0,0.52],"round":0.22},{"at_m":2.0,"size_m":[1.56,0.42],"center_m":[0,0.47],"round":0.3},{"at_m":2.1,"size_m":[1.3,0.28],"center_m":[0,0.45],"round":0.45}]}
add_shape {"kind":"loft","name":"SN_Cabine","material":"SN_Mat_VidroEscuro","segments":96,"sections":[{"at_m":0.84,"size_m":[2.75,1.6],"center_m":[-0.45,0],"round":0.2},{"at_m":1.1,"size_m":[2.2,1.46],"center_m":[-0.52,0],"round":0.2},{"at_m":1.38,"size_m":[1.55,1.26],"center_m":[-0.6,0],"round":0.22}]}
add_shape {"kind":"loft","name":"SN_Teto","material":"SN_Mat_Lataria","segments":96,"sections":[{"at_m":1.35,"size_m":[1.62,1.3],"center_m":[-0.6,0],"round":0.22},{"at_m":1.4,"size_m":[1.58,1.27],"center_m":[-0.6,0],"round":0.24},{"at_m":1.44,"size_m":[1.3,1.05],"center_m":[-0.6,0],"round":0.35},{"at_m":1.45,"size_m":[0.7,0.6],"center_m":[-0.6,0],"round":0.6}]}
add_primitive {"type":"cylinder","name":"SN_CorteF","dimensions_m":[0.74,0.74,2.2],"rotation_deg":[90,0,0],"location_m":[1.28,0,0.34],"segments":64}
boolean_op {"object":"SN_Carroceria","cutter":"SN_CorteF","operation":"difference"}
add_primitive {"type":"cylinder","name":"SN_CorteT","dimensions_m":[0.74,0.74,2.2],"rotation_deg":[90,0,0],"location_m":[-1.28,0,0.34],"segments":64}
boolean_op {"object":"SN_Carroceria","cutter":"SN_CorteT","operation":"difference"}
add_primitive {"type":"cube","name":"SN_Assoalho","dimensions_m":[3.6,1.3,0.35],"location_m":[0,0,0.45]}
assign_material {"object":"SN_Assoalho","material":"SN_Mat_Pneu"}
add_shape {"kind":"lathe","name":"SN_Pneu","material":"SN_Mat_Pneu","segments":96,"profile":[[0.2,0],[0.29,0],[0.315,0.02],[0.32,0.05],[0.32,0.15],[0.315,0.18],[0.29,0.2],[0.2,0.2],[0.2,0]],"location_m":[1.28,-0.76,0.32],"rotation_deg":[90,0,0]}
add_shape {"kind":"lathe","name":"SN_Aro","material":"SN_Mat_Aro","segments":96,"profile":[[0,0],[0.21,0],[0.21,0.185],[0.195,0.185],[0.18,0.14],[0.06,0.15],[0.05,0.17],[0,0.17]],"location_m":[1.28,-0.76,0.32],"rotation_deg":[90,0,0]}
duplicate_object {"object":"SN_Pneu","mode":"mirror","axis":"xy"}
duplicate_object {"object":"SN_Aro","mode":"mirror","axis":"xy"}
add_primitive {"type":"sphere","name":"SN_Farol","dimensions_m":[0.16,0.36,0.12],"location_m":[2.06,-0.44,0.5]}
assign_material {"object":"SN_Farol","material":"SN_Mat_Farol"}
duplicate_object {"object":"SN_Farol","mode":"mirror","axis":"y"}
add_primitive {"type":"sphere","name":"SN_Lanterna","dimensions_m":[0.12,0.3,0.14],"location_m":[-2.02,-0.5,0.64]}
assign_material {"object":"SN_Lanterna","material":"SN_Mat_Lanterna"}
duplicate_object {"object":"SN_Lanterna","mode":"mirror","axis":"y"}
```

Para animar, deixe as rodas separadas: cada volta completa anda 3,14 × diâmetro.
