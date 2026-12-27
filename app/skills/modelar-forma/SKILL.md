---
name: modelar-forma
description: Método para modelar qualquer objeto com boa silhueta - qual tool usar em cada peça, proporção, bordas e conferência. Use quando nenhuma habilidade mais específica servir.
metadata:
  gatilhos: "modele, modelar, modelagem, crie um objeto, construa, esculpa, peça 3d"
---

# Modelar qualquer forma

1. Decida o tamanho real em metros e liste as peças da maior para a menor. Silhueta primeiro, detalhe por último.
2. Escolha a tool pela forma da peça, não pelo hábito:
   - redonda em volta de um eixo (vaso, perna, roda, botão): `add_shape` lathe
   - chapa ou recorte com contorno (placa, encosto, moldura): extrude com `bevel_m`
   - tubo, alça, cabo, galho, arame: sweep, com `radius_m` em lista para afinar
   - volume que muda de seção (almofada, carroceria, cabo anatômico): loft
   - vão, janela, encaixe: `boolean_op` difference com o cortador atravessando a peça
   - rebaixo ou painel: `edit_faces` inset e depois extrude negativo
3. Nada no mundo tem quina viva: `bevel_m` de 1 a 3% da menor medida em toda chapa.
4. Modele uma peça e repita com `duplicate_object` (mirror xy = 4 pernas; radial = pétalas, raios).
5. Peças que se tocam entram 1 a 3 mm uma na outra; nunca deixe fresta nem peça flutuando.
6. Três tamanhos de detalhe: volume grande, divisões médias, acabamento pequeno (friso, parafuso, pé). Sem o terceiro, parece brinquedo.

Exemplo, um pote com tampa e puxador:

```tools
create_material {"name":"SN_Mat_Barro","base_color":"#B5653C","preset":"custom","roughness":0.7}
add_shape {"kind":"lathe","name":"SN_Pote","material":"SN_Mat_Barro","smooth":true,"segments":96,"wall_m":0.006,"profile":[[0.05,0],[0.058,0.004],[0.085,0.05],[0.088,0.09],[0.07,0.13],[0.066,0.14]]}
add_shape {"kind":"lathe","name":"SN_Tampa","material":"SN_Mat_Barro","smooth":true,"segments":96,"profile":[[0,0.139],[0.07,0.139],[0.073,0.143],[0.07,0.148],[0.03,0.158],[0.01,0.162],[0.008,0.168],[0.016,0.178],[0.012,0.188],[0,0.191]]}
```

Confira com `capture_viewport` em iso e de frente: a silhueta sozinha já diz o que é? Se não, corrija o perfil antes de detalhar.
