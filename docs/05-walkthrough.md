# Walkthrough — a cadeira com gavetas

> Documento 5 de 8. Um exemplo completo, cronometrado, do que o usuário vê. Ambiente: Blender 5.2.2 LTS aberto em um segundo monitor, Meshloom em tela cheia, perfil `Cloud Fast`, pacing `1×`, espelho a 12 fps. Tempos de modelo cloud; em local, some 30–60%.

## 0. O pedido

O usuário arrasta uma foto de uma poltrona baixa de madeira com estofado bouclé e dois gavetões sob o assento, e escreve:

> **"Modela com profundidade e anima a abertura das gavetas."**

A foto é um three-quarter de estúdio, fundo neutro. O usuário não deu dimensões.

## 1. Brief de referência (t = 0:00,2 – 0:02,6)

A análise da referência roda em paralelo à digitação e vira um card editável:

```
┌─ Referência ────────────────────────────────────────────────┐
│ [foto]  Poltrona baixa, vista 3/4                           │
│ Partes: 4 pés · corpo/gaveteiro · assento · encosto ·       │
│         2 braços · 2 frentes de gaveta · 2 puxadores         │
│ Materiais: bouclé creme · nogueira · couro escuro            │
│ Proporções (A=1,00): L 0,88 · P 0,74 · assento 0,52          │
│ Dimensões: 0,74 × 0,62 corpo × 0,84 m · assento 0,44 m        │
│ Incerteza: profundidade das gavetas; inclinação do encosto   │
│ [Editar brief]                                              │
└─────────────────────────────────────────────────────────────┘
```

O brief é a primeira prova de transparência: o usuário vê o que o agente *achou* que viu, antes de qualquer geometria. Se a profundidade assumida estiver errada, ele corrige ali — não depois de 40 peças.

## 2. Plano (t = 0:03,4)

O agente começa a falar enquanto o plano se monta:

> "Vejo uma poltrona de 0,74 m de largura, com dois gavetões sob o assento e puxadores de couro. Vou assumir 0,62 m de profundidade e 0,44 m de altura de assento; começo pelo blockout para você conferir as proporções antes do detalhe."

```
┌─ Plano ─────────────────────────────────────────────────────┐
│ ● Preparar cena e câmera                         0:05       │
│ ○ Blockout de volumes                                        │
│ ○ Conferir proporções contra a referência                    │
│ ○ Refinar corpo, assento, braços e pés                       │
│ ○ Construir gavetas e puxadores                              │
│ ○ Materiais PBR                                              │
│ ○ Validar em 3 vistas                                        │
│ ○ Animar abertura das gavetas                                │
│ ○ Exportar GLB + verificar reimportação                      │
└─────────────────────────────────────────────────────────────┘
```

O item ativo tem cronômetro. O usuário não precisa esperar o primeiro objeto para saber o que vai acontecer.

## 3. Preparação (t = 0:05,6)

> "Vou criar a coleção Meshloom, ajustar a unidade para metros e enquadrar a câmera em 3/4. Nada de geometria ainda."

Tools: `ensure_collection` → `set_shading` (solid + grid) → `frame_view` (iso, margem 0,15, animado 300 ms). O espelho mostra o grid e a câmera deslizando para o enquadramento. O usuário vê que o agente sabe onde está trabalhando.

## 4. Blockout (t = 0:06,8 – 0:12,5)

> "Vou bloquear os volumes principais em 11 peças: quatro pés, o corpo, o assento, o encosto, dois braços e as duas caixas de gaveta. As frentes e os puxadores entram depois, como filhos das caixas. Cada peça aparece com 120 ms de intervalo para você acompanhar."

```json
{
  "tool": "build_blockout",
  "args": {
    "group": "SN_Chair",
    "stagger_ms": 120,
    "reveal": "pop",
    "parts": [
      {"kind":"cylinder","name":"SN_Leg_FL","size":[0.05,0.05,0.12],"at":[ 0.24,-0.20,0.06]},
      {"kind":"cylinder","name":"SN_Leg_FR","size":[0.05,0.05,0.12],"at":[-0.24,-0.20,0.06]},
      {"kind":"cylinder","name":"SN_Leg_BL","size":[0.05,0.05,0.12],"at":[ 0.24, 0.20,0.06]},
      {"kind":"cylinder","name":"SN_Leg_BR","size":[0.05,0.05,0.12],"at":[-0.24, 0.20,0.06]},
      {"kind":"box","name":"SN_Body","size":[0.60,0.62,0.24],"at":[0,0,0.24]},
      {"kind":"box","name":"SN_Seat","size":[0.60,0.62,0.08],"at":[0,0,0.40]},
      {"kind":"box","name":"SN_Back","size":[0.60,0.10,0.40],"at":[0,0.26,0.64],"rot":[-11,0,0]},
      {"kind":"box","name":"SN_Arm_L","size":[0.07,0.62,0.20],"at":[ 0.335,0,0.54]},
      {"kind":"box","name":"SN_Arm_R","size":[0.07,0.62,0.20],"at":[-0.335,0,0.54]},
      {"kind":"box","name":"SN_Drawer_Top","size":[0.27,0.50,0.16],"at":[ 0.15,-0.06,0.235]},
      {"kind":"box","name":"SN_Drawer_Bottom","size":[0.27,0.50,0.16],"at":[-0.15,-0.06,0.235]}
    ]
  }
}
```

A cada peça, a UI mostra o progresso `4/11 · SN_Body`, a árvore da cena ganha um nó e o espelho mostra o volume com um pop de 120 ms. O card da tool muda de "executando" para "concluída" com `+11 objetos · 2,4 s · rev 23`.

```
┌─ Tool: build_blockout ──────────────────────────────────────┐
│ ██████████████████████████████ 11/11 · 2,4 s · +11 objetos   │
│ SN_Leg_FL ✓  SN_Leg_FR ✓  SN_Body ✓  SN_Seat ✓  SN_Back ✓ …  │
└─────────────────────────────────────────────────────────────┘
```

Ao final, uma thumbnail automática do beat entra no thread com "Blockout completo · rev 23" e os botões **Reverter para aqui** / **Ramificar daqui**.

**O que o usuário viu:** a cadeira nasceu em 5,7 s, peça por peça, com nomes e hierarquia. Mesmo sem entender Blender, ele reconhece a silhueta.

## 5. Verificação de proporções (t = 0:12,8 – 0:16,0)

> "Vou conferir a vista 3/4 contra a foto antes de refinar. Quero comparar largura, profundidade e altura do assento."

Tool: `capture_viewport` (`view: "iso"`, `width_px: 768`, `label: "blockout 3/4"`). O resultado volta em 84 ms; a imagem é anexada ao próximo turno do modelo.

No turno seguinte, o agente já vê a captura:

> "A silhueta está próxima, mas os braços estão 0,01 m grossos demais e o encosto está 2° mais vertical que a foto. Vou ajustar a espessura para 0,06 m e a inclinação para 13°."

```json
{"tool":"set_transform","args":{"object":"SN_Arm_L","scale":[0.86,1,1],"apply_scale":true}}
{"tool":"set_transform","args":{"object":"SN_Arm_R","scale":[0.86,1,1],"apply_scale":true}}
{"tool":"set_transform","args":{"object":"SN_Back","rotation_deg":[-13,0,0]}}
```

Três cards L1, três diffs, três atualizações da árvore. O espelho mostra os braços afinando e o encosto reclinando. A mudança é pequena, mas **nomeada e visível**.

## 6. Refino (t = 0:18,0 – 0:40,0)

O agente entra no estágio `refine` e narra cada beat:

> "Vou chanfrar as arestas do corpo em 3 mm e do assento em 8 mm, com dois segmentos. Isso pega luz nas bordas e tira o aspecto de caixa."

```json
{"tool":"add_modifier","args":{"object":"SN_Body","type":"BEVEL","params":{"width_m":0.003,"segments":2,"angle_deg":30,"clamp_overlap":true,"harden_normals":true},"apply":true}}
{"tool":"add_modifier","args":{"object":"SN_Seat","type":"BEVEL","params":{"width_m":0.008,"segments":3,"angle_deg":30,"clamp_overlap":true,"harden_normals":true},"apply":false}}
{"tool":"add_modifier","args":{"object":"SN_Seat","type":"SUBSURF","params":{"levels":1,"render_levels":2,"use_creases":true},"apply":false}}
```

> "Os pés ficam retos nesta passada; vou arredondar a base em 3 mm para não parecerem tubos cortados."

```json
{"tool":"add_modifier","args":{"object":"SN_Leg_FL","type":"BEVEL","params":{"width_m":0.003,"segments":2,"angle_deg":45,"clamp_overlap":true},"apply":true}}
```

E repete para os outros três pés (quatro cards L1). O estágio de refino termina com uma captura automática e um checkpoint.

## 7. A interrupção (t = 0:42,3)

O usuário está vendo o refinamento e digita:

> **"As gavetas precisam ser mais fundas e com puxador de couro."**

O agente está no meio de um `add_modifier` (bevel de um dos pés, 0,2 s). O composer mostra:

```
┌─ Orientação na fila ────────────────────────────────────────┐
│ "As gavetas precisam ser mais fundas e com puxador de couro."│
│ Será aplicada no fim do beat atual.        [Aplicar agora]   │
└─────────────────────────────────────────────────────────────┘
```

O bevel termina; o runtime injeta a mensagem. O agente responde no próximo turno:

> "Entendido: gavetas mais fundas e puxadores de couro. Vou aumentar a profundidade da gaveta de 0,50 para 0,56 m e do corpo de 0,62 para 0,68 m, sempre estendendo para trás para a frente das gavetas não sair do lugar. Os puxadores ficam para a etapa de materiais. O resto do plano continua."

O card do plano atualiza o item de refino com a nota "gavetas 0,56 m · puxadores de couro" e o de materiais ganha "couro". Um novo checkpoint é criado antes das mudanças. O usuário vê a cadeira ficar 6 cm mais funda e o encosto se reposicionar; o espelho mostra o corpo crescendo para trás. Nada do trabalho anterior é perdido.

**Esse é o momento de produto:** a correção não interrompe a sessão, não exige reiniciar e não fica escondida num changelog. Ela vira uma frase, um item de plano e uma mudança visível.

## 8. Gavetas e puxadores (t = 0:52,0 – 1:15,0)

> "Primeiro o corpo: vou estender a face traseira em 6 cm, e o assento junto, para o corpo ir de 0,62 para 0,68 m. O encosto acompanha para trás. As gavetas ganham os mesmos 6 cm no fundo, não na frente — assim a frente e os puxadores não saem do lugar. Depois refaço o chanfro do corpo, porque o anterior estava aplicado."

```json
{"tool":"edit_faces","args":{"object":"SN_Body","select":{"normal":[0,1,0],"tolerance_deg":10},"op":"extrude","depth_m":0.06}}
{"tool":"edit_faces","args":{"object":"SN_Seat","select":{"normal":[0,1,0],"tolerance_deg":10},"op":"extrude","depth_m":0.06}}
{"tool":"set_transform","args":{"object":"SN_Back","location_m":[0,0.32,0.64]}}
{"tool":"edit_faces","args":{"object":"SN_Drawer_Top","select":{"normal":[0,1,0],"tolerance_deg":10},"op":"extrude","depth_m":0.06}}
{"tool":"edit_faces","args":{"object":"SN_Drawer_Bottom","select":{"normal":[0,1,0],"tolerance_deg":10},"op":"extrude","depth_m":0.06}}
{"tool":"add_modifier","args":{"object":"SN_Body","type":"BEVEL","params":{"width_m":0.003,"segments":2,"angle_deg":30,"clamp_overlap":true,"harden_normals":true},"apply":true}}
```

> "Agora as frentes, como filhas das caixas para animarem junto. Cada frente fica 2 mm menor que a abertura, com 4 mm de folga entre elas."

```json
{"tool":"add_primitive","args":{"type":"cube","name":"SN_Drawer_Top_Front","dimensions_m":[0.296,0.018,0.17],"location_m":[0.15,-0.319,0.235],"parent":"SN_Drawer_Top"}}
{"tool":"add_primitive","args":{"type":"cube","name":"SN_Drawer_Bottom_Front","dimensions_m":[0.296,0.018,0.17],"location_m":[-0.15,-0.319,0.235],"parent":"SN_Drawer_Bottom"}}
```

Depois, os puxadores:

> "Os puxadores serão tiras de couro de 0,12 × 0,025 × 0,035 m, presas 16 mm à frente de cada gaveta. Vou criar a alça como um cubo arredondado por bevel e parental à frente."

```json
{"tool":"add_primitive","args":{"type":"cube","name":"SN_Handle_Top","dimensions_m":[0.12,0.025,0.035],"location_m":[0.15,-0.335,0.29],"parent":"SN_Drawer_Top_Front"}}
{"tool":"add_modifier","args":{"object":"SN_Handle_Top","type":"BEVEL","params":{"width_m":0.008,"segments":3,"angle_deg":30,"clamp_overlap":true},"apply":true}}
```

E repete para o puxador de baixo. A árvore agora mostra a hierarquia:

```
SN_Chair
├ SN_Body
├ SN_Seat
├ SN_Back
├ SN_Arm_L / SN_Arm_R
├ SN_Drawer_Top
│  └ SN_Drawer_Top_Front
│     └ SN_Handle_Top
└ SN_Drawer_Bottom
   └ SN_Drawer_Bottom_Front
      └ SN_Handle_Bottom
```

A hierarquia é visível e é o que garante que a animação funcione depois. O usuário vê a intenção estrutural, não só a geometria.

## 9. Materiais (t = 1:20,0 – 1:52,0)

> "Vou criar três materiais: bouclé creme no assento, encosto e braços; nogueira no corpo, pés e frentes; couro escuro nos puxadores. O bouclé leva um bump de ruído fino para pegar a luz."

```json
{"tool":"create_material","args":{"name":"SN_Mat_Boucle","preset":"fabric","base_color":"#E8E1D5","roughness":0.88,"sheen":0.5,"bump":{"type":"noise","scale":180,"strength":0.18}}}
{"tool":"create_material","args":{"name":"SN_Mat_Walnut","preset":"wood","base_color":"#5A3A26","roughness":0.45,"bump":{"type":"wave","scale":24,"strength":0.12}}}
{"tool":"create_material","args":{"name":"SN_Mat_Leather","preset":"leather","base_color":"#2B2320","roughness":0.55,"sheen":0.2,"bump":{"type":"noise","scale":90,"strength":0.1}}}
```

Depois, as atribuições (uma por grupo, cards L1). O agente muda o shading para `material` e o espelho passa de cinza para creme, madeira e couro em menos de um segundo. Uma thumbnail automática entra no thread: "Materiais aplicados · rev 61". O usuário vê a cadeira ganhar vida sem precisar abrir o Blender.

> "Vou conferir a vista 3/4 com materiais antes de validar a geometria."

Captura. No turno seguinte, o agente observa:

> "O bouclé está legível, mas o assento está muito plano: a foto mostra uma compressão de 1 cm no centro. Vou aumentar a altura do assento para 0,09 m e baixar o centro 0,005 m, mantendo o topo em 0,44 m."

Dois ajustes L1. O usuário vê o assento ganhar volume. É uma correção estética baseada em imagem, não um chute.

## 10. Validação (t = 1:55,0 – 2:30,0)

> "Vou validar a malha e capturar frente e 3/4. Quero conferir manifold, normais, escala, contagem de polígonos e as dimensões externas."

```json
{"tool":"validate_mesh","args":{"objects":["all"],"checks":["manifold","normals","degenerate","scale","polycount","bbox","uv","material_slots"],"expected_dimensions_m":{"object":"SN_Chair","dims":[0.74,0.76,0.84]},"tolerance_m":0.01}}
```

Resultado:

```json
{
  "ok": true, "toolCallId": "tc_01J9ZA12", "sceneRev": 74, "ms": 212,
  "summary": "15 objetos válidos; 3 avisos (2 UVs não abertas, 1 face degenerada em SN_Handle_Bottom)",
  "changed": {"added":[],"modified":[],"removed":[]},
  "warnings": ["SN_Handle_Bottom: 1 face degenerada", "SN_Drawer_Bottom_Front: UV não aberta"],
  "data": {"pass": false, "stats": {"tris": 18420, "verts": 9410, "objects": 24}}
}
```

O agente corrige a face degenerada (dissolve) e faz o unwrap dos dois objetos; depois captura frente e 3/4.

```
┌─ Validação ─────────────────────────────────────────────────┐
│ [frente 768px]  [3/4 768px]                                 │
│ ✓ manifold   ✓ normais   ✓ escala   ✓ 18.420 tris          │
│ ✓ dims 0,74 × 0,76 × 0,84 m (tolerância 1 cm)               │
│ ⚠ 2 UVs abertas na correção · resolvido                     │
│ Deltas vs referência: braços +8% · assento -1 cm · ok resto │
└─────────────────────────────────────────────────────────────┘
```

O agente ajusta os braços e o assento, captura de novo e fecha o estágio. **O usuário vê o agente olhar para o próprio trabalho e mudar de ideia.** Isso é o que separa "gerador" de "modelador".

## 11. Animação (t = 2:40,0 – 3:20,0)

> "Agora a animação. Vou animar a gaveta de cima abrindo 0,30 m em 23 frames, segurando aberta e voltando; a de baixo entra 8 frames depois. Uso BACK na saída para dar peso e EASE_IN_OUT no retorno. 30 fps, frames 1 a 96."

```json
{"tool":"keyframe_channel","args":{
  "object":"SN_Drawer_Top","path":"location","axis":"y","action":"SN_Act_Drawers","fps":30,
  "keys":[
    {"frame":1,"value":0,"interp":"BEZIER","easing":"EASE_IN_OUT"},
    {"frame":24,"value":-0.30,"interp":"BACK","easing":"EASE_OUT"},
    {"frame":44,"value":-0.30,"interp":"BEZIER","easing":"EASE_IN_OUT"},
    {"frame":64,"value":0,"interp":"BEZIER","easing":"EASE_IN_OUT"}
  ]}}
```

```json
{"tool":"keyframe_channel","args":{
  "object":"SN_Drawer_Bottom","path":"location","axis":"y","action":"SN_Act_Drawers","fps":30,
  "keys":[
    {"frame":9,"value":0,"interp":"BEZIER","easing":"EASE_IN_OUT"},
    {"frame":32,"value":-0.30,"interp":"BACK","easing":"EASE_OUT"},
    {"frame":52,"value":-0.30,"interp":"BEZIER","easing":"EASE_IN_OUT"},
    {"frame":72,"value":0,"interp":"BEZIER","easing":"EASE_IN_OUT"}
  ]}}
```

> "Vou tocar a animação no viewport para você ver o movimento."

```json
{"tool":"play_animation","args":{"mode":"play","start":1,"end":96,"loop":true}}
```

O espelho mostra as duas gavetas abrindo com o atraso de 8 frames; o puxador de couro acompanha porque é filho da frente. O painel de animação mostra o scrubber e o frame atual; o usuário pode pausar e arrastar o scrubber ali, e o espelho acompanha.

Depois de 4 s de playback, o agente pausa:

> "Vou conferir três frames: fechado (1), aberto (24) e meio do retorno (52)."

`set_frame` + `capture_viewport` por frame. As três imagens entram no thread lado a lado. O agente confirma 2 mm de folga por lado, nenhuma interseção com o corpo e o puxador acompanhando a frente; o curso de 0,30 m está ok.

## 12. Exportação e fechamento (t = 3:25,0 – 3:45,0)

> "Vou exportar GLB com animações, aplicar os modificadores e reimportar em uma cena temporária para conferir objetos e ações. Depois salvo uma cópia do .blend no workspace."

```json
{"tool":"export_asset","args":{"format":"glb","path":"exports/SN_Chair.glb","apply_modifiers":true,"include_animations":true,"verify_reimport":true}}
```

Resultado:

```json
{
  "ok": true, "toolCallId": "tc_01J9ZB44", "sceneRev": 88, "ms": 1840,
  "summary": "SN_Chair.glb exportado (15 objetos, 1 ação, reimportação ok)",
  "changed": {"added":[],"modified":[],"removed":[]},
  "warnings": [],
  "data": {"path":"exports/SN_Chair.glb","objects":24,"actions":1,"reimport_ok":true,"tris":18420}
}
```

O card final:

```
┌─ Concluído ─────────────────────────────────────────────────┐
│ Poltrona com gavetas · 0,74 × 0,76 × 0,84 m · assento 0,44 m │
│ Materiais: bouclé, nogueira, couro                          │
│ Animação: SN_Act_Drawers · 1–96 · 30 fps                    │
│ Validação: manifold ✓ · normais ✓ · 18.420 tris             │
│ Arquivos: [SN_Chair.glb] [SN_Chair.blend] [3 capturas]      │
│ [Abrir no Blender] [Rever sessão] [Nova variação]           │
└─────────────────────────────────────────────────────────────┘
```

## 13. O que o usuário viu, em ordem

1. O que o agente entendeu da foto (brief editável).
2. O que ele pretende fazer (plano).
3. A cadeira nascendo peça por peça (blockout com progresso).
4. O agente conferindo a própria silhueta e corrigindo.
5. Cada chanfro, cada folga, cada material — nomeado e localizado.
6. Sua própria correção sendo absorvida sem reiniciar.
7. O agente percebendo que o assento estava plano e consertando.
8. A animação acontecendo no viewport, com hierarquia correta.
9. A validação numérica e visual, com deltas honestos.
10. O arquivo exportado, verificado por reimportação.

Nenhum desses passos dependeu de o usuário abrir o Blender, ler um log ou confiar em uma promessa. **Esse é o produto.**

## 14. Variantes e falhas previstas

| Situação | O que muda |
|---|---|
| Usuário corrige a profundidade no brief antes do blockout | O agente usa a dimensão corrigida desde a primeira peça; nenhum retrabalho |
| Usuário pede "mais alto" durante a animação | Soft stop no fim do beat; o agente ajusta o encosto e refaz o enquadramento; a animação das gavetas é preservada porque está em outra hierarquia |
| `boolean_op` demora 4 s | A UI mostra "boolean em execução (4,1 s)"; o agente avisa antes; o usuário pode pausar, mas a operação termina |
| Blender fecha no meio do material | O agente pausa; o app oferece reabrir; ao reconectar, digest + retomada do checkpoint; nada é reenviado às cegas |
| Modelo local erra o schema de `keyframe_channel` | O runtime devolve `INVALID_PARAM` com exemplo mínimo; o agente corrige; o usuário vê o card falhar e a correção |
| Usuário edita o assento manualmente | O addon detecta `origin:"external"`; o agente relê o digest e pergunta se deve manter a edição ou aplicar a proporção da referência |
| Usuário quer outra variação | "Ramificar daqui" no checkpoint do blockout; nova mensagem; o histórico antigo permanece navegável |
