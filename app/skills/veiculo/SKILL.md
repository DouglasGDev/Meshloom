---
name: veiculo
description: Carro, moto, scooter, ônibus e caminhão em peças separadas, com roda girando, porta abrindo e som.
metadata:
  gatilhos: "carro, carrinho, automóvel, veículo, sedã, hatch, SUV, picape, caminhão, caminhonete, ônibus, van, jipe, táxi, viatura, moto, motocicleta, scooter, lambreta, corrida"
---

# Veículo

`add_vehicle` já entrega o veículo em tamanho real e em peças. Sua parte é escolher bem e animar.

- Modelos: sedan, hatch, suv, esportivo, picape, jipe, classico, van, onibus, caminhao, moto, moto_esportiva, moto_custom, moto_trail, scooter.
- Viatura: sedan branco com `extras` ["sirene"]. Táxi: sedan amarelo com ["taxi"]. Corrida: esportivo com ["asa","listras"]. Trilha: jipe ou picape com ["snorkel","farol_milha","quebra_mato","estribo"].
- Caminhão: `body` bau, cacamba, tanque ou plataforma.
- Mudou de ideia? `edit_vehicle` troca só o que você pedir. O que o usuário mexeu à mão continua.
- Uma peça só: as filhas chamam SN_Carro_PortaDE, _RodaTD (D frente, T trás; depois E esquerda, D direita), _Capo, _PortaMalas. Use set_transform, assign_material ou keyframe_object nelas.
- Jogo ou desenho: `low_poly` true.

Trator, trem, avião e barco não existem prontos: monte com `add_module` (roda, asa, helice, tanque, motor, painel) sobre um corpo em `add_shape` loft.

Andar é `drive_vehicle`: uma chamada arranca, faz a curva, gira as rodas e põe o som. `door` true bate a porta antes de sair; `to_stop` true freia no fim; `turn_deg` faz a curva (positivo é a esquerda do motorista). Ele sai na direção em que a frente aponta.

Conta rápida: 50 m em 110 quadros (30 fps) chegam a uns 80 km/h.

Carro que bate a porta, arranca e some:

```tools
add_vehicle {"name":"SN_Carro","kind":"esportivo","color":"#C8102E","extras":["escapamento_duplo"]}
add_module {"name":"SN_Rua","kind":"rua","style":"reta","depth_m":70,"location_m":[0,-25,-0.12]}
add_camera {"name":"SN_Camera","location_m":[-6.5,-9,1.5],"look_at":[0,-1.5,0.7],"lens_mm":35}
set_environment {"preset":"por_do_sol","sun_height_deg":9}
configure_scene {"fps":30,"frame_start":1,"frame_end":210}
drive_vehicle {"object":"SN_Carro","distance_m":52,"frame_start":1,"frame_end":210,"door":true}
```

O asfalto da `rua` fica 0,12 m acima da base dela: por isso o Z -0,12.

Foto de vitrine: `set_environment` estudio_escuro, câmera a 1,2 m do chão, lente 45 a 60 mm, de três quartos.
