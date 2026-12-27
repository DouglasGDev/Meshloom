---
name: animar-gesto
description: Personagem parado com vida - acenar, respirar, olhar em volta, apontar, acenar com a cabeça, dançar no lugar.
metadata:
  gatilhos: "acenar, acenando, aceno, tchau, respirar, respirando, olhar para, apontar, cumprimentar, gesto, parado, idle, dançar, dançando, comemorar, sentar, levantar o braço"
---

# Gesto e respiração

- Ninguém fica imóvel: respiração em ciclo de 3 a 4 s (chest 2 a 3 graus, ombros quase nada) por baixo de qualquer gesto.
- O movimento viaja: primeiro o tronco, 2 a 3 frames depois o braço, depois o antebraço, por último a mão. Todas as juntas no mesmo frame viram robô.
- Os olhos e a cabeça vão antes do corpo.
- Antecipação pequena, gesto, repouso. O braço que não gesticula se mexe um pouco.
- Sentido dos ossos: está em `personagem`. Braço para cima pelo lado: `upper_arm.R` Z +110 a +130; `upper_arm.L` com sinal trocado.

Aceno com respiração, a 30 fps:

```tools
add_body {"name":"SN_Pessoa","height_m":1.72}
add_armature {"type":"humanoid","object":"SN_Pessoa","name":"SN_Rig","height_m":1.72}
bind_armature {"armature":"SN_Rig","objects":["SN_Pessoa"],"mode":"auto"}
pose_bone {"armature":"SN_Rig","action_name":"SN_Aceno","poses":[{"bone":"upper_arm.R","frame":1,"rotation_deg":[0,0,7]},{"bone":"upper_arm.R","frame":10,"rotation_deg":[5,0,4]},{"bone":"upper_arm.R","frame":22,"rotation_deg":[-14,0,104]},{"bone":"upper_arm.R","frame":27,"rotation_deg":[-12,0,98]},{"bone":"upper_arm.R","frame":66,"rotation_deg":[-12,0,99]},{"bone":"upper_arm.R","frame":82,"rotation_deg":[0,0,7]},{"bone":"forearm.R","frame":1,"rotation_deg":[-12,0,0]},{"bone":"forearm.R","frame":12,"rotation_deg":[-20,0,0]},{"bone":"forearm.R","frame":25,"rotation_deg":[0,0,84]},{"bone":"forearm.R","frame":33,"rotation_deg":[0,0,48]},{"bone":"forearm.R","frame":41,"rotation_deg":[0,0,86]},{"bone":"forearm.R","frame":49,"rotation_deg":[0,0,48]},{"bone":"forearm.R","frame":57,"rotation_deg":[0,0,86]},{"bone":"forearm.R","frame":65,"rotation_deg":[0,0,60]},{"bone":"forearm.R","frame":84,"rotation_deg":[-12,0,0]}]}
pose_bone {"armature":"SN_Rig","action_name":"SN_Aceno","poses":[{"bone":"hand.R","frame":25,"rotation_deg":[0,0,-14]},{"bone":"hand.R","frame":36,"rotation_deg":[0,0,14]},{"bone":"hand.R","frame":44,"rotation_deg":[0,0,-14]},{"bone":"hand.R","frame":52,"rotation_deg":[0,0,14]},{"bone":"hand.R","frame":60,"rotation_deg":[0,0,-14]},{"bone":"hand.R","frame":86,"rotation_deg":[0,0,0]},{"bone":"spine","frame":1,"rotation_deg":[0,0,0]},{"bone":"spine","frame":19,"rotation_deg":[0,0,5]},{"bone":"spine","frame":66,"rotation_deg":[0,0,4]},{"bone":"spine","frame":84,"rotation_deg":[0,0,0]},{"bone":"head","frame":1,"rotation_deg":[0,0,0]},{"bone":"head","frame":16,"rotation_deg":[-3,0,-8]},{"bone":"head","frame":66,"rotation_deg":[-2,0,-7]},{"bone":"head","frame":86,"rotation_deg":[0,0,0]}]}
pose_bone {"armature":"SN_Rig","action_name":"SN_Aceno","poses":[{"bone":"chest","frame":1,"rotation_deg":[0,0,0]},{"bone":"chest","frame":46,"rotation_deg":[-3,0,0]},{"bone":"chest","frame":91,"rotation_deg":[0,0,0]},{"bone":"upper_arm.L","frame":1,"rotation_deg":[2,0,-8]},{"bone":"upper_arm.L","frame":48,"rotation_deg":[-2,0,-11]},{"bone":"upper_arm.L","frame":91,"rotation_deg":[2,0,-8]},{"bone":"forearm.L","frame":1,"rotation_deg":[-14,0,0]},{"bone":"forearm.L","frame":50,"rotation_deg":[-18,0,0]},{"bone":"forearm.L","frame":91,"rotation_deg":[-14,0,0]}]}
set_frame {"frame":1,"frame_start":1,"frame_end":90}
```

Confira o frame 41 de frente: mão acima do ombro, cotovelo dobrado, cabeça inclinada.
