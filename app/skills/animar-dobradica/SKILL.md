---
name: animar-dobradica
description: Porta, tampa, gaveta, alavanca e braço mecânico girando no eixo certo, sem atravessar o batente.
metadata:
  gatilhos: "porta, portão, tampa, gaveta, abrir, abrindo, fechar, fechando, dobradiça, alavanca, baú, janela abrindo, braço mecânico, pistão, engrenagem, mecanismo"
---

# Dobradiça e mecanismo

`keyframe_object` gira no CENTRO da peça: uma porta animada assim atravessa a parede. Dobradiça é um osso deitado sobre o eixo de giro:

1. `add_armature` custom com um osso que corre AO LONGO do eixo (vertical na porta, horizontal na tampa).
2. `bind_armature` com a peça e tudo o que anda junto (puxador, vidro). Uma dobradiça, uma armadura.
3. `pose_bone` só no eixo Y do osso: é o giro da dobradiça. Se abrir para o lado errado, troque o sinal.

Gaveta e pistão só deslizam: `keyframe_object` com `location_m`.
Engrenagens: a menor gira mais rápido (razão dos dentes) e ao contrário, em LINEAR.

Tempo: porta 0,8 a 1,2 s. Começa devagar, passa 3 a 5 graus do ponto e volta. Batendo: acelera até o fim e treme 2 graus.

Baú que abre:

```tools
create_material {"name":"SN_Mat_Bau","base_color":"#7A4E2D","preset":"wood","roughness":0.5,"texture":"none"}
create_material {"name":"SN_Mat_Ferro","base_color":"#C7A04A","preset":"metal","roughness":0.35}
add_shape {"kind":"extrude","name":"SN_Bau","material":"SN_Mat_Bau","axis":"z","depth_m":0.3,"bevel_m":0.006,"outline":[[-0.35,-0.2],[0.35,-0.2],[0.35,0.2],[-0.35,0.2]],"location_m":[0,0,0.15]}
add_primitive {"type":"cube","name":"SN_Vazio","dimensions_m":[0.64,0.34,0.3],"location_m":[0,0,0.18]}
boolean_op {"object":"SN_Bau","cutter":"SN_Vazio","operation":"difference"}
add_shape {"kind":"extrude","name":"SN_TampaBau","material":"SN_Mat_Bau","axis":"x","depth_m":0.7,"bevel_m":0.004,"outline":[[-0.2,0.303],[0.2,0.303],[0.2,0.35],[0.15,0.4],[0.06,0.43],[-0.06,0.43],[-0.15,0.4],[-0.2,0.35]]}
add_primitive {"type":"cube","name":"SN_Fecho","dimensions_m":[0.07,0.02,0.09],"location_m":[0,-0.207,0.33]}
assign_material {"object":"SN_Fecho","material":"SN_Mat_Ferro"}
add_armature {"type":"custom","name":"SN_Dobradica","bones":[{"name":"eixo","head_m":[-0.35,0.2,0.302],"tail_m":[0.35,0.2,0.302]}]}
bind_armature {"armature":"SN_Dobradica","objects":["SN_TampaBau","SN_Fecho"],"mode":"auto"}
pose_bone {"armature":"SN_Dobradica","action_name":"SN_Bau_Abre","poses":[{"bone":"eixo","frame":1,"rotation_deg":[0,0,0]},{"bone":"eixo","frame":12,"rotation_deg":[0,0,0]},{"bone":"eixo","frame":16,"rotation_deg":[0,1.5,0]},{"bone":"eixo","frame":36,"rotation_deg":[0,-108,0]},{"bone":"eixo","frame":42,"rotation_deg":[0,-101,0]},{"bone":"eixo","frame":47,"rotation_deg":[0,-104,0]}]}
set_frame {"frame":1,"frame_start":1,"frame_end":65}
```

Confira a peça aberta no último frame: a borda da dobradiça não pode ter saído do lugar.
