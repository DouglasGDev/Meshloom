---
name: personagem
description: Pessoa ou personagem com corpo, rosto, cabelo, roupa, esqueleto e pose natural, realista ou estilizado.
metadata:
  gatilhos: "personagem, pessoa, homem, mulher, menino, menina, humano, humana, avatar, boneco, astronauta, herói, heroína, corpo humano, idoso, idosa, criança, casal, família"
---

# Personagem

- Realista é `add_human`: uma chamada traz corpo, rosto único, pele, cabelo em fios, roupa, dedos, esqueleto e bocas de fala. Não use `add_body`, `add_face`, `add_hair` nem `bind_armature` junto.
- Em grupo, varie de verdade: `face_seed`, idade, pele, altura, peso, cabelo e roupa. Duas pessoas iguais denunciam o truque.
- Rosto, cabelo ou cor específicos: habilidade `rosto-e-cabelo`. Mudar uma pessoa pronta: `edit_human`.
- Parada de braços colados parece manequim. Ponha sempre uma pose: peso numa perna, um ombro mais baixo, cotovelos dobrados, cabeça virada, e uma `expression` leve.
- Mova e pose pelo `<nome>_Rig`. Para que lado cada osso gira (a pessoa olha para -Y):
  - `thigh`, `upper_arm`: X negativo leva para a frente, positivo para trás
  - `shin`: X positivo dobra o joelho. `forearm`: X negativo dobra o cotovelo
  - `spine`, `chest`, `neck`, `head`: X positivo inclina para a frente, Y vira para os lados
  - abrir o braço: `upper_arm.L` com Z negativo, `upper_arm.R` com Z positivo
  - `hips` com `location_m`: Y sobe, Z vai para a frente

Duas pessoas conversando:

```tools
add_human {"name":"SN_Ana","gender":"female","age":31,"skin":"parda","hair":"longo","hair_texture":"cacheado","face_seed":14,"expression":"sorriso","clothes_color":"#A8432F","location_m":[-0.45,0,0],"rotation_deg":[0,0,55]}
add_human {"name":"SN_Joao","gender":"male","age":44,"skin":"negra","beard":"curta","face_seed":27,"top":"polo_m","bottom":"calca_social","clothes_color":"#2F5D50","location_m":[0.45,0,0],"rotation_deg":[0,0,-55]}
pose_bone {"armature":"SN_Ana_Rig","action_name":"SN_Pose_Ana","poses":[{"bone":"hips","frame":1,"rotation_deg":[0,0,-3]},{"bone":"head","frame":1,"rotation_deg":[4,6,-3]},{"bone":"upper_arm.R","frame":1,"rotation_deg":[-22,0,8]},{"bone":"forearm.R","frame":1,"rotation_deg":[-70,0,0]},{"bone":"forearm.L","frame":1,"rotation_deg":[-16,0,0]}]}
pose_bone {"armature":"SN_Joao_Rig","action_name":"SN_Pose_Joao","poses":[{"bone":"spine","frame":1,"rotation_deg":[2,0,3]},{"bone":"head","frame":1,"rotation_deg":[3,-6,2]},{"bone":"forearm.L","frame":1,"rotation_deg":[-34,0,0]},{"bone":"forearm.R","frame":1,"rotation_deg":[-20,0,0]},{"bone":"thigh.R","frame":1,"rotation_deg":[-6,0,4]},{"bone":"shin.R","frame":1,"rotation_deg":[10,0,0]}]}
```

Boneco estilizado, liso, de desenho: `add_body`, `add_hair`, `add_armature` (humanoid) e `bind_armature`, nessa ordem.

Para mover, siga com `animar-caminhada` ou `animar-gesto`, trocando `SN_Rig` pelo esqueleto da pessoa.
