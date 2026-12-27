---
name: rosto-e-cabelo
description: Criar ou ajustar rostos realistas parte por parte (olhos, nariz, boca, queixo, formato), cabelo em fios com física, barba, pele e cores.
metadata:
  gatilhos: "rosto, rostos, face, faces, cabelo, penteado, barba, bigode, nariz, olhos, boca, queixo, sobrancelha, sardas, batom, retrato, cacheado, crespo, franja, dreads, trança"
---

# Rosto e cabelo

- Rosto novo: `add_human` com outro `face_seed`. Rosto pedido: o mesmo, mais `face_shape` e 4 a 8 traços em `face`. Rosto de gente pronta: `edit_human` só com o que muda.
- Traços vão de -1 a 1. Entre 0,3 e 0,6 já se nota; acima de 0,8 vira caricatura. Mexer em poucos traços fortes dá mais caráter que mexer em todos.
- Traduza a descrição antes de chamar:
  - delicado: `mandibula` -0.5, `queixo_largura` -0.4, `olhos_tamanho` 0.4, `nariz_tamanho` -0.3
  - marcante: `mandibula` 0.6, `queixo_projecao` 0.4, `macas_do_rosto` 0.5, `sobrancelha_projecao` 0.4
  - nariz aquilino: `nariz_curva` 0.6, `nariz_osso` 0.5, `nariz_ponta` -0.3
  - olhos amendoados: `olhos_canto_externo` 0.5, `olhos_abertura` -0.3
  - cansado: `olheiras` 0.7, `palpebra` 0.5, `boca_cantos` -0.3, `bochechas_fundas` 0.4
  - lábios cheios: `labio_superior` 0.6, `labio_inferior` 0.6, `arco_do_cupido` 0.4
- Cabelo combina penteado com textura: `longo` com `cacheado`, `medio` com `ondulado`, `chanel` com `crespo`. `hair_length` encurta ou alonga; `hair_tips_color` faz ombré.
- Cabelo comprido, rabo e trança já balançam. A física só aparece com a cabeça ou o corpo em movimento, tocando a cena do começo.
- Não é para copiar o rosto de uma pessoa real: crie alguém original com os traços descritos.
- Confira de perto: câmera a 1,2 m, na altura dos olhos, lente de 85 mm e luz lateral grande.

```tools
add_human {"name":"SN_Lia","gender":"female","age":26,"skin":"morena","face_seed":305,"face_shape":"coracao","face":{"olhos_tamanho":0.4,"olhos_canto_externo":0.4,"nariz_ponta":0.3,"labio_superior":0.5,"labio_inferior":0.5},"hair":"longo","hair_texture":"ondulado","hair_color":"castanho_escuro","hair_tips_color":"#B9793F","eyes":"verde","lips_color":"#A23B45","freckles":0.4}
edit_human {"object":"SN_Lia","hair":"chanel_franja","hair_color":"ruivo","face":{"macas_do_rosto":0.5}}
```
