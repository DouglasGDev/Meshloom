---
name: personagem
description: Pessoa ou personagem com corpo, rosto, cabelo, esqueleto e pose natural.
metadata:
  gatilhos: "personagem, pessoa, homem, mulher, menino, menina, humano, humana, avatar, boneco, astronauta, herói, heroína, corpo humano"
---

# Personagem

Ordem que evita retrabalho: corpo, rosto, cabelo, esqueleto, ligação, pose. Nunca cubo e esfera no lugar de gente.

- Realista: `add_body` com `head` false, depois `add_face` com `target`. Estilizado: `add_body` com a cabeça lisa.
- Boneco parado de braços colados parece manequim. Ponha sempre uma pose: peso numa perna, um ombro mais baixo, cotovelos dobrados, cabeça levemente virada.
- Para que lado cada osso gira (o personagem olha para -Y):
  - `thigh`, `upper_arm`: X negativo leva para a frente, positivo para trás
  - `shin`: X positivo dobra o joelho. `forearm`: X negativo dobra o cotovelo
  - `spine`, `chest`, `neck`, `head`: X positivo inclina para a frente, Y vira para os lados
  - abrir o braço: `upper_arm.L` com Z negativo, `upper_arm.R` com Z positivo
  - `hips` com `location_m`: Y sobe, Z vai para a frente

Pessoa estilizada em pose relaxada:

```tools
add_body {"name":"SN_Pessoa","height_m":1.72}
add_hair {"name":"SN_Cabelo","target":"SN_Pessoa","length_m":0.3,"color":"#3A2418"}
add_armature {"type":"humanoid","object":"SN_Pessoa","name":"SN_Rig","height_m":1.72}
bind_armature {"armature":"SN_Rig","objects":["SN_Pessoa","SN_Cabelo"],"mode":"auto"}
pose_bone {"armature":"SN_Rig","action_name":"SN_Pose","poses":[{"bone":"hips","frame":1,"rotation_deg":[0,0,-3]},{"bone":"spine","frame":1,"rotation_deg":[2,0,5]},{"bone":"head","frame":1,"rotation_deg":[4,16,-3]},{"bone":"upper_arm.L","frame":1,"rotation_deg":[8,0,-14]},{"bone":"forearm.L","frame":1,"rotation_deg":[-24,0,0]},{"bone":"upper_arm.R","frame":1,"rotation_deg":[-6,0,12]},{"bone":"forearm.R","frame":1,"rotation_deg":[-38,0,0]},{"bone":"thigh.R","frame":1,"rotation_deg":[-9,0,6]},{"bone":"shin.R","frame":1,"rotation_deg":[14,0,0]}]}
```

Para mover, siga com `animar-caminhada` ou `animar-gesto`.
