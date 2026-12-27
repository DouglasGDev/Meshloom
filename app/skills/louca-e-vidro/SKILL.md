---
name: louca-e-vidro
description: Vaso, caneca, xícara, copo, taça, garrafa, tigela e bule torneados, com parede, alça e borda certas.
metadata:
  gatilhos: "vaso, caneca, xícara, copo, taça, garrafa, tigela, prato, bule, chaleira, jarra, cerâmica, porcelana, pote, louça, frasco"
---

# Louça, cerâmica e vidro

- Corpo é lathe com `smooth` true, `segments` 96 e `wall_m`: cerâmica 0,004 a 0,006; vidro 0,002 a 0,003. Diga a altura em `height_m`.
- Perfil de baixo para cima, com um pé menor que o corpo (o objeto ganha sombra embaixo) e a borda levemente aberta.
- Dois pontos bem próximos marcam quina; pontos espaçados fazem curva suave.
- Alça é sweep com `section_m` (barra achatada) ou `radius_m`. As pontas param NA parede: x da ponta = raio externo menos metade da parede. Se passar do raio interno, a alça aparece dentro da caneca.
- Medidas: caneca 0,095 de altura e raio 0,041; taça 0,20; garrafa 0,30 com raio 0,037; vaso 0,20 a 0,35.
- Vidro: preset glass, e sempre com um fundo ou objeto atrás, senão some.

Caneca com alça e café dentro:

```tools
create_material {"name":"SN_Mat_Esmalte","base_color":"#B3261E","preset":"custom","roughness":0.18,"coat":0.6}
create_material {"name":"SN_Mat_Cafe","base_color":"#2A150B","preset":"custom","roughness":0.08}
add_shape {"kind":"lathe","name":"SN_Caneca","material":"SN_Mat_Esmalte","smooth":true,"segments":96,"wall_m":0.004,"height_m":0.095,"profile":[[0.03,0],[0.033,0.002],[0.039,0.012],[0.041,0.03],[0.041,0.08],[0.0415,0.095]]}
add_shape {"kind":"sweep","name":"SN_Alca","material":"SN_Mat_Esmalte","section_m":[0.007,0.013],"segments":32,"path":[[0.039,0,0.078],[0.055,0,0.081],[0.069,0,0.068],[0.07,0,0.048],[0.06,0,0.03],[0.0385,0,0.024]]}
add_shape {"kind":"lathe","name":"SN_Cafe","material":"SN_Mat_Cafe","segments":96,"profile":[[0,0.076],[0.0375,0.076],[0.0375,0.079],[0,0.079]]}
```

Confira de cima: o interior está limpo, sem ponta de alça.
