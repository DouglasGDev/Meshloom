# Tools do agente

> Documento 4 de 8. Contrato das tools, envelope de resultado, classes de latência, JSON Schemas, erros e conjuntos por estágio. As tools são pequenas e incrementais por design: cada chamada deve produzir **uma mudança visível** (ou uma leitura barata).
>
> **Estado re-medido em 2026-12-09** (contado nos dois arquivos, não de memória): este catálogo é o contrato-alvo, não a lista do que existe. Hoje o app envia 46 schemas e o addon executa 41 handlers: 36 são compartilhadas, 5 só existem no addon (`orbit_view`, `pick_object`, `drag_begin/move/end`, usadas pela UI) e 10 só no app (`find_texture`, `download_texture`, `web_search`, `web_fetch`, `find_model`, `download_model`, `list_voices`, `generate_voice`, `lip_sync`, `generate_mesh`). A lista executável está em [`TOOLS`](../app/electron/toolschemas.cjs) e em [`HANDLERS`](../blender/meshloom_addon/tools.py); o catálogo implementado e o fluxo para adicionar tools estão em [08-development.md](08-development.md). Tools citadas aqui que não aparecem nesses arquivos são alvo, não código.

> **Atualização de 2026-12-26**: entraram `add_shape`, `boolean_op`, `edit_faces`, `duplicate_object` e `export_model` (§18). O app envia até 51 schemas e o addon executa 46 handlers; pessoas, animação, voz e foto→3D ficam em pacotes que só entram quando o pedido, a imagem ou a cena precisa ([`toolpacks.cjs`](../app/electron/toolpacks.cjs)): o núcleo tem 30 tools e o prompt fixo caiu de ~94 mil para ~52 mil caracteres.

## 1. Princípios

1. **Uma intenção por chamada.** `add_modifier` não aplica material; `create_material` não atribui; `keyframe_channel` não toca playback.
2. **Toda mutação é observável.** Retorna `scene_rev`, lista de objetos alterados e um resumo legível. O addon também emite `scene.diff` por item.
3. **Toda mutação é reversível.** Undo nativo por tool; checkpoint por beat.
4. **Nomes explícitos.** Nunca "objeto ativo" implícito; toda referência por nome.
5. **Escopo fechado.** Só a coleção `Meshloom` e datablocks `SN_*`.
6. **Falha explícita.** Nada de sucesso silencioso com zero efeito. Seleção vazia é erro.
7. **Lote só com progresso.** `build_blockout` é a exceção permitida: uma chamada, N eventos visíveis.
8. **Unidades explícitas no nome.** `_m` para metros, `_deg` para graus, `_px` para pixels, `_ms` para milissegundos.

## 2. Envelope

### 2.1 Chamada

```json
{
  "tool": "add_primitive",
  "args": { "type": "cube", "name": "SN_Seat", "dimensions_m": [0.60,0.55,0.08], "location_m": [0,0,0.40] },
  "toolCallId": "tc_01J9Z3K2",
  "stepId": "st_07",
  "beat": 3,
  "timeoutMs": 10000,
  "checkpoint": true
}
```

### 2.2 Resultado de sucesso

```json
{
  "ok": true,
  "toolCallId": "tc_01J9Z3K2",
  "sceneRev": 128,
  "ms": 42,
  "summary": "SN_Seat criado: 0,60 × 0,55 × 0,08 m, centro z=0,40 m",
  "changed": { "added": ["SN_Seat"], "modified": [], "removed": [] },
  "warnings": [],
  "data": { "polygons": 6, "dims_m": [0.60,0.55,0.08] }
}
```

### 2.3 Resultado de erro

```json
{
  "ok": false,
  "toolCallId": "tc_01J9Z3K2",
  "sceneRev": 128,
  "ms": 8,
  "error": {
    "code": "OBJECT_NOT_FOUND",
    "message": "SN_Seat não existe na coleção Meshloom.",
    "hint": "Chame scene_digest para conferir os nomes atuais antes de repetir."
  }
}
```

Regras: `summary` tem no máximo 160 caracteres, em linguagem natural, e é o que a UI mostra no card. `data` é específico da tool e limitado a ~2 KB. Imagens nunca viajam dentro do resultado; viram `artifacts` e são anexadas ao próximo turno do modelo pelo runtime.

`changed` é a palavra do addon sobre o que mudou na cena, e o app não mantém lista nenhuma de tools mutantes: `sceneMutation` ([`agent.cjs`](../app/electron/agent.cjs)) arma o gate de captura e o `latency.first_pixel` com exatamente esse diff, e `main.cjs` agenda a sincronização da cena pela mesma razão. `snapshot_state` cobre transform, malha, material, modifier, UV e parent; o que ele não enxerga — pose de shape key, canal de animação, UV refeito dentro do mesmo mapa, corpo que só se moveu por física — é declarado pela própria tool em `changed.modified` (`uv_unwrap`, `set_face_pose`, `keyframe_object`, `lip_sync_face`, `pose_bone`, `bake_physics`), e só declara o que realmente tocou: repetir a mesma pose, zerar uma pose que já estava em repouso ou um bake sem deslocamento devolvem diff vazio. `configure_scene`, `add_audio`, `create_material` e `set_frame` devolvem diff vazio porque nenhum objeto do viewport mudou; `set_shading` é a única exceção nomeada no app, já que troca o modo do viewport sem tocar objeto.

## 3. Classes de latência, undo e escopo

| Classe | Faixa | Exemplos | UI |
|---|---|---|---|
| **L0** | < 20 ms | digest, diff, seleção | Instantâneo, sem spinner |
| **L1** | 20–150 ms | primitiva, transform, material, keyframe | Highlight + card rápido |
| **L2** | 150–800 ms | bevel apply, subdiv, unwrap, boolean leve | Progresso se > 300 ms |
| **L3** | > 800 ms | boolean pesado, export, snapshot | Progresso obrigatório + aviso antes |

| Undo | Significado |
|---|---|
| `native` | `undo_push` antes da mutação; Ctrl+Z do usuário funciona |
| `snapshot` | Só restaurável pelo checkpoint do beat |
| `none` | Leitura; não altera estado |

## 4. Catálogo

| Tool | Tipo | Classe | Undo | Descrição |
|---|---|---|---|---|
| `scene_digest` | leitura | L0 | none | Estado compacto da cena |
| `scene_diff` | leitura | L0 | none | Mudanças desde um `rev` |
| `capture_viewport` | leitura visual | L1 | none | Imagem do viewport + métricas |
| `validate_mesh` | leitura | L1–L2 | none | Manifold, normais, escala, contagem, bbox, UV |
| `analyze_mesh` | leitura | L1 | none | Régua de higiene de uma malha `SN_*`: duplicados, ilhas, degeneradas, bordas abertas, não-manifold, uv, shape keys → `issues` + `redo` (17) |
| `refine_mesh` | edição | L1–L2 | native | Ops seguras de shape key sobre a régua (`merge_doubles`, `drop_islands`, `dissolve_degenerate`, …) com antes/depois e o pico do viseme (17) |
| `frame_view` | câmera | L1 | none | Enquadra objetos/vista, com transição opcional |
| `set_shading` | visual | L1 | none | Sólido/material/render, overlays |
| `ensure_collection` | estrutura | L0 | native | Garante coleção/subcoleção |
| `add_primitive` | criação | L1 | native | Cubo, cilindro, cone, esfera, toro |
| `build_blockout` | criação em lote | L1–L2 | native | N volumes com progresso por peça |
| `generate_mesh` | criação (app) | L3 | native via `import_model` | Foto de referência → malha no ComfyUI local (Hunyuan3D), importada como `SN_*` na escala pedida (16) |
| `duplicate_object` | criação | L1 | native | Duplica com offset |
| `mirror_object` | criação | L1 | native | Espelha em X/Y/Z |
| `set_transform` | transformação | L1 | native | Loc/rot/scale com apply |
| `delete_object` | edição | L1 | native | Remove peça errada; filhos soltos |
| `set_origin` | transformação | L1 | native | Origem no chão/centro/cursor |
| `edit_faces` | edição | L1–L2 | native | Inset, extrude, bevel, subdivide, delete, smooth |
| `add_modifier` | modificador | L1–L2 | native | Bevel, subsurf, solidify, array, mirror; `apply` opcional |
| `apply_modifier` | modificador | L1–L2 | native | Aplica um modificador nomeado |
| `boolean_op` | edição | L2–L3 | native | União/diferença/intersecção |
| `shade_smooth` | acabamento | L1 | native | Smooth/auto/flat por ângulo |
| `uv_unwrap` | acabamento | L2 | native | Smart project/cube, margem |
| `create_material` | material | L1 | native | PBR com presets + textura procedural ou imagem |
| `assign_material` | material | L1 | native | Objeto inteiro ou faces por normal/bbox |
| `keyframe_object` | animação | L1 | native | Keys de location/rotação/escala em lote, interpolação e ação única |
| `set_frame` | animação | L0 | none | Frame atual, faixa e fps |
| `control_playback` | animação | L0 | none | Play/pause da linha do tempo |
| `add_rigid_body` | física | L1 | native | ACTIVE/PASSIVE, shape, massa, atrito, restituição |
| `bake_physics` | física | L2–L3 | native | Simula e grava o point cache; os fcurves entram no undo |
| `add_body` | personagem | L2 | native | Bípede humano contínuo numa malha só, com pele de subsurface, juntas e `landmarks_m`; crânio liso ou pescoço aberto para `add_face` |
| `add_hair` | personagem | L2 | native | Casca de cabelo sobre o crânio **medido** na malha do alvo, com `SN_Mat_Cabelo` anisotrópico; `length_m`, `coverage`, `volume`, `curl`, `strands`, `part`, `color` |
| `add_armature` | rig | L1 | native | Esqueleto humanoide de 20 ossos ou bones custom head/tail |
| `bind_armature` | rig | L2 | native | Liga malhas à armadura (auto/envelope/empty) |
| `pose_bone` | rig | L1 | native | Poses por osso em chaves de uma action `SN_*` |
| `add_face` | rosto | L2 | native | Busto humano CC0 com visemes A–H/X, blink, olhos e boca cortada; com `target` encaixa no pescoço **medido** na malha do corpo |
| `set_face_pose` | rosto | L1 | native | Visemes/blink por peso, com reset e chave por frame |
| `lip_sync_face` | rosto | L1 | native | Cues de fala (segundos) → keyframes de visemes |
| `inspect_face` | rosto | L0 | none | Shape keys, valores, peças, ação de fala e enquadramento da câmera |
| `lip_sync` | rosto (app) | L2–L3 | native | Fala WAV/MP3 → Rhubarb → cues → `lip_sync_face` numa chamada |
| `add_camera` | cena | L1 | native | Câmera com lentes, ortho, mira por `look_at`, retrato `portrait_of`, ativa/olhar pela câmera |
| `add_light` | cena | L1 | native | SUN/AREA/POINT/SPOT com energia, cor, tamanho, mira e rig de 3 pontos automático quando `location_m` é omitido |
| `set_light` | cena | L1 | native | Ajusta a lâmpada de uma luz existente: `energy`, `color`, `size_m`, `angle_deg`, `spot_blend` |
| `configure_scene` | cena | L1 | native | Mundo, engine, resolução, samples, film, fps, faixa |
| `render_camera` | leitura visual | L2–L3 | none | Render pela câmera → PNG artifact, restaura ajustes |
| `add_audio` | áudio | L1 | native | Som na sequência de vídeo, estende o fim da linha do tempo |
| `list_voices` | áudio (app) | L1 | none | Catálogo Edge + vozes SAPI por locale/gênero |
| `generate_voice` | áudio (app) | L2 | none | Voz neural Edge (fallback SAPI) ou SAPI → MP3/WAV |
| `export_asset` | exportação | L3 | none | GLB/FBX/BLEND + verificação de reimportação |
| `save_blend` | exportação | L2–L3 | none | Salva cópia no workspace |
| `checkpoint` | meta | L2 | snapshot | Cria checkpoint manual |
| `restore_checkpoint` | meta | L2 | snapshot | Restaura beat |
| `update_plan` | meta | L0 | none | Plano com exatamente um item ativo |
| `ask_user` | meta | L0 | none | Pergunta bloqueante com opções |
| `python_exec` | escape | variável | native | Código Python restrito e auditado |
| `finish` | meta | L0 | none | Relatório final, com gate de validação |

## 5. Schemas principais

> Convenções: `Vec3 = [number, number, number]`; metros; graus; Z-up. `name` segue `^SN_[A-Za-z]\w{1,63}$` — o que a régua exige é o prefixo `SN_`, começar em letra e não ter espaço/slash; acentos do português são válidos (`SN_Voz_Narração`), porque o Blender os aceita e um modelo em pt-BR os escreve. Todos os schemas são `additionalProperties: false`.

### 5.1 `scene_digest`

```json
{
  "title": "scene_digest",
  "description": "Retorna o estado compacto da cena. Use antes de agir quando o contexto estiver vazio, velho ou invalidado. Não usa bpy pesado: lê o índice do addon.",
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "include": {
      "type": "array",
      "items": { "enum": ["objects", "materials", "actions", "hierarchy", "selection", "camera", "render", "world", "audio"] },
      "default": ["objects", "materials", "actions", "hierarchy", "selection"]
    },
    "max_objects": { "type": "integer", "minimum": 1, "maximum": 2000, "default": 300 },
    "detail": { "enum": ["summary", "full"], "default": "summary" }
  }
}
```

Resultado: objeto com `rev`, `scene`, `units`, `objects[]` (nome, tipo, pai, loc, dims, tris, materiais, modificadores, e `light` nas luzes — `kind`, `energy`, `color` em hex sRGB e o tamanho/ângulo do tipo: `size_m` em area/point/spot, `angle_deg` em sun/spot, `spot_blend` só no holofote), `materials[]`, `actions[]`, `selection[]`, `frame`, `lights` (luzes que iluminam o render, dentro e fora da coleção Meshloom, sem `hide_render`), e os blocos `render` (engine, resolução, samples, film transparente), `world` (cor e força), `camera` (nome, tipo, lente/ortho) e `audio` (strips com faixa e volume). Sem luz nenhuma o resumo diz "nenhuma luz: render_camera sairia escuro" em vez de só contar objetos.

`object_count` e `total_tris` são da coleção Meshloom **inteira**, independente do `include` e do `max_objects`; só `objects[]` respeita o recorte pedido. Corrigido em 2026-11-05: no turno do personagem, `scene_digest {"include":["camera"]}` devolveu "5 objeto(s), 0 tris" numa cena com 16 476 tris, porque o total somava a lista detalhada — e o `include` é justamente o que esvazia essa lista. "0 tris" é lido como cena vazia. Agora a frase continua verdadeira e diz o que faltou: `Cena rev 9: 5 objeto(s), 16476 tris, frame 1, 3 luz(es). 0 objeto(s) listados neste include — os nomes vêm com include ["objects"].` Com `max_objects` menor, a lista corta nos primeiros nomes em ordem alfabética e o total continua contando tudo.

### 5.2 `add_primitive`

```json
{
  "title": "add_primitive",
  "description": "Cria uma primitiva com dimensões de bounding box em metros, já com nome e pai. Use rest_on para apoiar a peça sobre outra: a tool calcula o z pelo topo do apoio e cria o parent; com rest_on, location_m define x,y (ex.: pernas nos cantos do assento). Campos omitidos usam padrões: type cube, name SN_<Tipo> único, dimensions_m 1×1×1 m (toro 1×1×0,25), location_m (0,0,altura/2) no chão; o resultado informa \"Padrões aplicados\".",
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "type": { "enum": ["cube", "cylinder", "cone", "sphere", "torus"], "description": "Padrão: cube." },
    "name": { "type": "string", "pattern": "^SN_[A-Za-z]\w{1,63}$", "description": "Padrão: SN_<Tipo> único." },
    "dimensions_m": {
      "type": "array", "minItems": 3, "maxItems": 3,
      "items": { "type": "number", "exclusiveMinimum": 0 },
      "description": "Bounding box desejada. Esfera: [diâmetro, diâmetro, diâmetro]. Cilindro/cone: [diâmetro, diâmetro, altura]. Toro: [diâmetro externo, diâmetro externo, diâmetro do tubo]. Padrão: [1,1,1] (toro [1,1,0.25])."
    },
    "location_m": {
      "type": "array", "minItems": 3, "maxItems": 3,
      "items": { "type": "number" },
      "description": "Centro do bounding box no mundo. Com rest_on, apenas x e y são usados; o z vem do topo do apoio. Padrão sem rest_on: (0, 0, altura/2), apoiado no chão."
    },
    "rest_on": {
      "type": "string",
      "description": "Nome SN_* do apoio. Calcula z = topo do apoio + altura/2 e define o parent. Sem location_m, centraliza em x,y; com location_m, usa o x,y informado."
    },
    "rotation_deg": {
      "type": "array", "minItems": 3, "maxItems": 3,
      "items": { "type": "number" },
      "default": [0, 0, 0]
    },
    "segments": { "type": "integer", "minimum": 8, "maximum": 128, "default": 32 },
    "parent": { "type": ["string", "null"], "default": null },
    "collection": { "type": "string", "default": "Meshloom" },
    "shade_smooth": { "type": "boolean", "default": false }
  }
}
```

Combinações válidas: `location_m` + `parent`; `location_m` + `rest_on` (x,y do location, z do apoio); `rest_on` sozinho (centraliza em x,y). Todos os campos são opcionais, mas o agente deve passar `type`, `name`, `dimensions_m` e `location_m` sempre; os padrões existem para a chamada não falhar por omissão e são reportados em `summary`.

### 5.3 `build_blockout`

```json
{
  "title": "build_blockout",
  "description": "Cria um conjunto de volumes de blockout em uma única chamada, com stagger e progresso por peça. Cada peça gera um scene.diff e um evento de progresso. Use para a primeira silhueta; não use para detalhes.",
  "type": "object",
  "additionalProperties": false,
  "required": ["group", "parts"],
  "properties": {
    "group": { "type": "string", "description": "Nome do grupo/pai, ex.: SN_Chair" },
    "collection": { "type": "string", "default": "Meshloom" },
    "stagger_ms": { "type": "integer", "minimum": 0, "maximum": 300, "default": 120 },
    "reveal": { "enum": ["none", "pop", "scale"], "default": "pop" },
    "parts": {
      "type": "array", "minItems": 1, "maxItems": 40,
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["kind", "name", "size", "at"],
        "properties": {
          "kind": { "enum": ["box", "cylinder", "cone", "sphere"] },
          "name": { "type": "string", "pattern": "^SN_[A-Za-z]\w{1,63}$" },
          "size": {
            "type": "array", "minItems": 3, "maxItems": 3,
            "items": { "type": "number", "exclusiveMinimum": 0 },
            "description": "Mesma semântica de dimensions_m de add_primitive."
          },
          "at": {
            "type": "array", "minItems": 3, "maxItems": 3,
            "items": { "type": "number" }
          },
          "rot": {
            "type": "array", "minItems": 3, "maxItems": 3,
            "items": { "type": "number" }, "default": [0, 0, 0]
          },
          "smooth": { "type": "boolean", "default": false }
        }
      }
    }
  }
}
```

Progresso: `{"toolCallId":"...","pct":0.36,"label":"4/11 SN_Arm_L"}`. Cancelamento é checado entre peças; o resultado informa `applied` e `skipped`.

### 5.4 `set_transform`

```json
{
  "title": "set_transform",
  "description": "Define localização, rotação e/ou escala de um objeto. Por padrão aplica a escala; use apply_scale=false ao animar escala ou usar modificadores dependentes. Use rest_on para apoiar sobre outro objeto.",
  "type": "object",
  "additionalProperties": false,
  "required": ["object"],
  "properties": {
    "object": { "type": "string" },
    "location_m": { "type": "array", "minItems": 3, "maxItems": 3, "items": { "type": "number" } },
    "delta_m": { "type": "array", "minItems": 3, "maxItems": 3, "items": { "type": "number" }, "description": "Deslocamento relativo no mundo, em metros: direita +X, esquerda -X, cima +Z. Não use com location_m nem rest_on." },
    "rest_on": { "type": "string", "description": "Nome SN_* do apoio. Calcula x,y centrados e z = topo do apoio + altura/2; define o parent. Não use junto com location_m." },
    "rotation_deg": { "type": "array", "minItems": 3, "maxItems": 3, "items": { "type": "number" } },
    "scale": { "type": "array", "minItems": 3, "maxItems": 3, "items": { "type": "number", "exclusiveMinimum": 0 } },
    "apply_scale": { "type": "boolean", "default": true },
    "parent": { "type": ["string", "null"] }
  },
  "anyOf": [
    { "required": ["location_m"] },
    { "required": ["delta_m"] },
    { "required": ["rest_on"] },
    { "required": ["rotation_deg"] },
    { "required": ["scale"] },
    { "required": ["parent"] }
  ]
}
```

Resultado inclui `location_m` (centro no mundo), `parent` e `bbox_world` (8 cantos ou min/max) para a UI desenhar o overlay sem recalcular no Blender.

**Um ok que não mudou nada diz que não mudou nada.** Se o objeto já estava exatamente onde foi pedido, `changed` vem vazio (`added`/`modified`/`removed` sem o objeto), a `rev` da cena não sobe, e o resumo fecha com `Nada mudou: SN_Key já estava exatamente aí.` — e quando o objeto é uma luz, ainda `Brilho e cor de uma luz são set_light.`. Medido ao vivo em 2026-11-05: 14 dos 17 `set_transform` "ok" do turno não moveram nada. O modelo mandava `energy` junto com `location_m`, levava `INVALID_PARAM`, derrubava a `energy` e reemitia a posição que já estava lá — cada reemissão contava como avanço, e foi essa falsa sensação de progresso que realimentou o laço até o teto de 52 iterações.

### 5.4.1 `delete_object`

```json
{
  "title": "delete_object",
  "description": "Remove um objeto SN_* da coleção Meshloom. Use para desfazer uma peça criada errada antes de recriar; filhos são soltos mantendo a posição no mundo. Não apaga materiais. Para começar de novo, apague e recrie com nomes novos.",
  "type": "object",
  "additionalProperties": false,
  "required": ["object"],
  "properties": {
    "object": { "type": "string", "description": "Nome SN_* exato do objeto a remover." }
  }
}
```

Retorna `changed.removed` com o nome, `data.children_unparented` e faz `undo_push`. Nome inexistente retorna `OBJECT_NOT_FOUND`. É o caminho para desfazer uma peça errada; `python_exec` não é necessário nem é a via para apagar.

Quando o objeto removido tinha **cabelo do `add_hair`** filiado, o resumo não para em "Filhos soltos: SN_Cabelo": devolve a receita inteira para o cabelo não virar um casca órfã — `SN_Cabelo é cabelo do add_hair e está sem cabeça: refaça com add_hair {"target": "<cabeça nova>", "length_m": 0.8, "coverage": 0.85, "volume": 0.15, "curl": 0.25, "strands": 30, "part": "center", "color": "#2A2118"} apontando o alvo para o corpo ou busto que assumir a cabeça, depois de delete_object {"object":"SN_Cabelo"} para liberar o nome.` Só o `<cabeça nova>` fica em aberto, porque ninguém sabe ainda qual objeto vai ser a cabeça. Ao vivo em 2026-11-05 o redo do `HEAD_EXISTS` passou por este delete, o aviso era só "Filhos soltos" e o turno chegou ao limite com o cabelo fora da cabeça.

### 5.5 `edit_faces`

```json
{
  "title": "edit_faces",
  "description": "Executa UMA operação em uma seleção de faces de um objeto. Predicados de seleção são combinados com AND. Seleção vazia retorna EMPTY_SELECTION (nunca um no-op).",
  "type": "object",
  "additionalProperties": false,
  "required": ["object", "select", "op"],
  "properties": {
    "object": { "type": "string" },
    "select": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "all": { "type": "boolean", "default": false },
        "normal": {
          "type": "array", "minItems": 3, "maxItems": 3,
          "items": { "type": "number", "minimum": -1, "maximum": 1 },
          "description": "Normal média desejada; o addon normaliza."
        },
        "tolerance_deg": { "type": "number", "minimum": 0, "maximum": 90, "default": 15 },
        "bbox_min": { "type": "array", "minItems": 3, "maxItems": 3, "items": { "type": "number" } },
        "bbox_max": { "type": "array", "minItems": 3, "maxItems": 3, "items": { "type": "number" } },
        "material": { "type": "string" }
      },
      "anyOf": [
        { "required": ["all"] },
        { "required": ["normal"] },
        { "required": ["bbox_min", "bbox_max"] },
        { "required": ["material"] }
      ]
    },
    "op": { "enum": ["inset", "extrude", "bevel", "subdivide", "delete", "smooth", "flatten"] },
    "amount_m": { "type": "number", "exclusiveMinimum": 0, "description": "Obrigatório para inset, extrude e bevel." },
    "depth_m": { "type": "number", "description": "Extrusão ao longo da normal. Pode ser negativa." },
    "segments": { "type": "integer", "minimum": 1, "maximum": 12, "default": 1 },
    "delete_mode": { "enum": ["faces", "edges", "vertices"], "default": "faces" }
  }
}
```

Limitação do MVP: seleção por normal/bbox/material, sem seleção por índice de face. Para operações que exigem topologia exata, o agente usa `python_exec` com `description` e checkpoint.

### 5.6 `add_modifier`

```json
{
  "title": "add_modifier",
  "description": "Adiciona um modificador não destrutivo. Parâmetros são validados por tipo (tabela abaixo). Não aplica por padrão.",
  "type": "object",
  "additionalProperties": false,
  "required": ["object", "type"],
  "properties": {
    "object": { "type": "string" },
    "type": { "enum": ["BEVEL", "SUBSURF", "SOLIDIFY", "ARRAY", "MIRROR", "SIMPLE_DEFORM", "WEIGHTED_NORMAL"] },
    "params": { "type": "object", "description": "Validado por tipo; chaves desconhecidas são rejeitadas." },
    "apply": { "type": "boolean", "default": false }
  }
}
```

| Tipo | Parâmetros |
|---|---|
| `BEVEL` | `width_m` (0,001–0,05), `segments` (1–6), `angle_deg` (0–90, padrão 30), `clamp_overlap` (bool), `harden_normals` (bool) |
| `SUBSURF` | `levels` (1–3), `render_levels` (1–3), `use_creases` (bool) |
| `SOLIDIFY` | `thickness_m`, `offset` (-1 a 1) |
| `ARRAY` | `count` (1–50), `offset_m` (Vec3), `relative` (bool) |
| `MIRROR` | `axis` ("X"|"Y"|"Z"), `use_bisect` (bool) |
| `SIMPLE_DEFORM` | `deform_method` ("BEND"|"TWIST"|"TAPER"|"STRETCH"), `angle_deg` (BEND/TWIST), `factor` (-1 a 1, TAPER/STRETCH). Usa a origem do objeto; ajuste antes com `set_origin`. |
| `WEIGHTED_NORMAL` | `keep_sharp` (bool) |

### 5.7 `create_material`

```json
{
  "title": "create_material",
  "description": "Cria um material PBR SN_Mat_* com Principled BSDF, presets e textura procedural (noise/wave/voronoi) ou imagem. Não atribui; use assign_material depois. Para imagem, image_path precisa ser um arquivo local fornecido pelo usuário e o objeto precisa de UV.",
  "type": "object",
  "additionalProperties": false,
  "required": ["name", "base_color"],
  "properties": {
    "name": { "type": "string", "pattern": "^SN_Mat_\w{2,48}$" },
    "base_color": { "type": "string", "pattern": "^#[0-9A-Fa-f]{6}$", "description": "Cor base sRGB em hex, ex.: #8B5A2B." },
    "preset": { "enum": ["fabric", "wood", "leather", "metal", "glass", "plastic", "skin", "hair", "custom"], "description": "skin = pele humana (subsurface + poros procedurais); hair = cabelo mecha a mecha. O catálogo CC0 não tem textura de pele nem de cabelo." },
    "roughness": { "type": "number", "minimum": 0, "maximum": 1 },
    "metallic": { "type": "number", "minimum": 0, "maximum": 1 },
    "sheen": { "type": "number", "minimum": 0, "maximum": 1 },
    "subsurface": { "type": "number", "minimum": 0, "maximum": 1, "description": "Peso de subsurface. Pele: 0,2 a 0,35." },
    "specular": { "type": "number", "minimum": 0, "maximum": 1 },
    "coat": { "type": "number", "minimum": 0, "maximum": 1, "description": "Verniz. Cabelo brilhante: 0,3 a 0,5." },
    "anisotropic": { "type": "number", "minimum": 0, "maximum": 1, "description": "Alongamento do reflexo no fio de cabelo." },
    "transmission": { "type": "number", "minimum": 0, "maximum": 1 },
    "emission_strength": { "type": "number", "minimum": 0, "maximum": 20 },
    "texture": { "enum": ["none", "noise", "wave", "voronoi", "image"], "description": "Textura do material. Omitida, usa o padrão do preset." },
    "texture_scale": { "type": "number", "exclusiveMinimum": 0 },
    "bump_strength": { "type": "number", "minimum": 0, "maximum": 1 },
    "image_path": { "type": "string", "description": "Caminho local da imagem, obrigatório quando texture=image." }
  }
}
```

Presets definem defaults de roughness/textura/relevo (fabric: noise 80; wood: wave com faixas de cor; leather: voronoi 35; metal: metallic 1; glass: transmission 1 e IOR 1.45; plastic: roughness 0.35). `texture`, `texture_scale` e `bump_strength` sobrescrevem o preset. O material guarda `meshloom_preset`, `meshloom_texture` e `meshloom_base_color` como custom props, que o `scene_digest` devolve em `material_details`.

Os dois presets de gente existem porque o catálogo CC0 não tem pele nem cabelo e, sem eles, `add_body`/`add_face` saíam como plástico cor de pele e o cabelo como um cubo preto:

- **`skin`** — roughness 0,42, specular 0,42, coat 0,06, `subsurface` 0,28 com `Subsurface Radius` `(0,014, 0,005, 0,003)` **em metros** e `Subsurface Scale` 1,0 — foi o acerto que fez a pele do `add_face` deixar de ser plástico na cor `#F5DEB4`. Sobre isso `_apply_skin_detail` monta pele procedural: dois ruídos — mancha larga em `max(1,5, escala/24)` (7,5 na escala padrão 180) e poros em `max(40, escala)` (180) —, um `MapRange` 0→0,32 que mistura a cor base com uma versão quente (R×1,14+0,015, G×0,9, B×0,82) na **Base Color**, outro 0,32→0,56 que liga a **Roughness** aos poros, e bump de poros com `Distance` 0,0012 m (a distância genérica 0,02 levanta a pele inteira como ondulação) e strength no máximo 0,12. O resumo diz "pele procedural (manchas escala 7,5, poros escala 180, subsurface 0,28)".
- **`hair`** — roughness 0,28, sheen 0,45, specular 0,6, coat 0,35 com `Coat Roughness` 0,05 (0,03 nos outros presets), subsurface 0,05 e **anisotropic 0,6**. `_apply_hair_detail` põe um `Wave` em bandas no eixo Y, escala `max(20, escala)` (60), distorção 6, detail 3 e detail scale 1,2; um `MapRange` 0→0,45 clareia a cor (base×1,6+0,02) na crista do fio, outro 0,2→0,45 liga a roughness aos fios, e o bump usa `Distance` 0,0008 m. O resumo diz "cabelo procedural (mechas escala 60, anisotropia 0,6, coat 0,35)".
- Detalhe procedural só entra quando a textura **não** é imagem: `texture: "image"` manda na cor e o preset não atropela. `preset` desconhecido é `INVALID_PARAM` e o hint lista os nove, incluindo `skin` e `hair`.

### 5.8 `assign_material`

```json
{
  "title": "assign_material",
  "description": "Atribui um material SN_Mat_* existente ao objeto inteiro ou a faces filtradas por normal/bbox em coordenadas de mundo. Sem faces, vira o único material do objeto; com faces, pinta só as faces selecionadas. Não cria material.",
  "type": "object",
  "additionalProperties": false,
  "required": ["object", "material"],
  "properties": {
    "object": { "type": "string" },
    "material": { "type": "string", "pattern": "^SN_Mat_\w{2,48}$" },
    "faces": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "normal": { "type": "array", "minItems": 3, "maxItems": 3, "items": { "type": "number" } },
        "tolerance_deg": { "type": "number", "minimum": 0, "maximum": 180 },
        "bbox_min": { "type": "array", "minItems": 3, "maxItems": 3, "items": { "type": "number" } },
        "bbox_max": { "type": "array", "minItems": 3, "maxItems": 3, "items": { "type": "number" } }
      }
    }
  }
}
```

Se o filtro não selecionar nenhuma face, retorna `EMPTY_SELECTION` — nunca sucesso sem efeito.

### 5.9 `uv_unwrap`

```json
{
  "title": "uv_unwrap",
  "description": "Gera UVs de um mesh por smart project (padrão) ou cube project. Use antes de textura de imagem; texturas procedurais não exigem UV.",
  "type": "object",
  "additionalProperties": false,
  "required": ["object"],
  "properties": {
    "object": { "type": "string" },
    "mode": { "enum": ["smart", "cube"] },
    "margin": { "type": "number", "minimum": 0, "maximum": 0.2 }
  }
}
```

### 5.10 `set_shading`

```json
{
  "title": "set_shading",
  "description": "Muda o shading do viewport entre solid, material e rendered. Use material depois de atribuir materiais para ver cores, texturas e relevo no espelho.",
  "type": "object",
  "additionalProperties": false,
  "required": ["mode"],
  "properties": {
    "mode": { "enum": ["solid", "material", "rendered"] },
    "overlays": { "type": "boolean" }
  }
}
```

Ao entrar em `material`/`rendered`, o Blender compila shaders na main thread; o app trata a chamada como alteração visual que pede `capture_viewport` depois.

### 5.11 `keyframe_channel`

```json
{
  "title": "keyframe_channel",
  "description": "Cria/atualiza keys em UM canal (location, rotation_euler ou scale) de UM objeto. Rotação em graus. Cria a ação se não existir.",
  "type": "object",
  "additionalProperties": false,
  "required": ["object", "path", "axis", "keys", "action"],
  "properties": {
    "object": { "type": "string" },
    "path": { "enum": ["location", "rotation_euler", "scale"] },
    "axis": { "enum": ["x", "y", "z", "all"] },
    "keys": {
      "type": "array", "minItems": 2, "maxItems": 24,
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["frame", "value"],
        "properties": {
          "frame": { "type": "integer", "minimum": 1, "maximum": 100000 },
          "value": { "type": ["number", "array"], "description": "Número para x/y/z; Vec3 para all." },
          "interp": { "enum": ["CONSTANT", "LINEAR", "BEZIER", "BACK", "ELASTIC"], "default": "BEZIER" },
          "easing": { "enum": ["AUTO", "EASE_IN", "EASE_OUT", "EASE_IN_OUT"], "default": "EASE_IN_OUT" }
        }
      }
    },
    "action": { "type": "string", "pattern": "^SN_Act_" },
    "fps": { "type": "integer", "minimum": 12, "maximum": 60, "default": 30 }
  }
}
```

### 5.12 `capture_viewport`

```json
{
  "title": "capture_viewport",
  "description": "Captura o viewport e devolve a imagem como artifact + métricas. A imagem é anexada ao próximo turno do modelo pelo runtime (lado maior ≤ 768 px). Use em fronteiras de estágio, não a cada tool.",
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "view": { "enum": ["current", "front", "back", "left", "right", "top", "iso"], "default": "current" },
    "width_px": { "type": "integer", "minimum": 320, "maximum": 1280, "default": 768 },
    "overlays": { "type": "boolean", "default": false },
    "hide_others": { "type": "boolean", "default": false, "description": "Oculta objetos fora de Meshloom durante a captura." },
    "label": { "type": "string", "maxLength": 80 }
  }
}
```

Resultado: `{artifact_id, width, height, objects_in_frame, bbox_fill_ratio}`. A imagem chega por evento `artifact.created` com `toolCallId`.

### 5.13 `validate_mesh`

```json
{
  "title": "validate_mesh",
  "description": "Valida geometria e devolve problemas acionáveis. Não corrige nada. Use antes de concluir um estágio e antes de exportar.",
  "type": "object",
  "additionalProperties": false,
  "required": ["objects"],
  "properties": {
    "objects": {
      "oneOf": [
        { "type": "array", "items": { "type": "string" }, "minItems": 1, "maxItems": 50 },
        { "const": "all" }
      ]
    },
    "checks": {
      "type": "array",
      "items": { "enum": ["manifold", "normals", "degenerate", "scale", "polycount", "bbox", "uv", "material_slots"] },
      "default": ["manifold", "normals", "degenerate", "scale", "bbox"]
    },
    "expected_dimensions_m": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "object": { "type": "string" },
        "dims": { "type": "array", "minItems": 3, "maxItems": 3, "items": { "type": "number" } }
      }
    },
    "tolerance_m": { "type": "number", "exclusiveMinimum": 0, "default": 0.01 }
  }
}
```

Resultado: `{pass, issues:[{code, object, count, hint, sample:[...]}], stats:{tris, verts, objects}}`. Listas de amostra limitadas a 20 itens para não inflar o contexto. **`ok:true` significa que a validação executou; `data.pass` é o resultado da malha.** Um `ok:true` com `pass:false` é uma validação concluída que encontrou problemas — o card da UI é amarelo, não verde.

### 5.14 `python_exec`

```json
{
  "title": "python_exec",
  "description": "Acesso total ao bpy quando nenhuma tool cobre a operação (compositor, sequencer, geometria procedural, modificadores exóticos). imports limitados a math/mathutils/bpy/bmesh, chamadas perigosas bloqueadas. Exige descrição e mudanças esperadas. Pode ser desligado por MESHLOOM_DISABLE_PYTHON=1.",
  "type": "object",
  "additionalProperties": false,
  "required": ["code", "description"],
  "properties": {
    "code": { "type": "string", "minLength": 1, "maxLength": 8000 },
    "description": { "type": "string", "minLength": 10, "maxLength": 200 },
    "expected_changes": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "added": { "type": "array", "items": { "type": "string" }, "default": [] },
        "modified": { "type": "array", "items": { "type": "string" }, "default": [] },
        "removed": { "type": "array", "items": { "type": "string" }, "default": [] }
      }
    }
  }
}
```

Guardas no addon: o AST aceita apenas imports de `math`, `mathutils`, `bpy` e `bmesh` (logo, sem `socket`, `subprocess`, `requests` ou `os`), proíbe chamadas `eval`, `exec`, `compile`, `open`, `__import__`, `exit` e `quit`, e rejeita qualquer nome ou atributo dunder. O app aplica timeout de 15 s à chamada. Resultado inclui `stdout` truncado em 4 KB e o diff real (não o declarado); divergência entre o diff real e o `expected_changes` vira warning. A tool é habilitada por padrão; `MESHLOOM_DISABLE_PYTHON=1` no ambiente do Blender a desliga e toda chamada passa a devolver `POLICY_DENIED`.

### 5.15 `update_plan`

```json
{
  "title": "update_plan",
  "description": "Substitui o plano visível. Exatamente um item in_progress. No máximo 12 itens. Use no início e quando o estágio mudar; não reescreva por correções pequenas.",
  "type": "object",
  "additionalProperties": false,
  "required": ["items"],
  "properties": {
    "items": {
      "type": "array", "minItems": 1, "maxItems": 12,
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["id", "title", "status", "stage"],
        "properties": {
          "id": { "type": "string", "maxLength": 24 },
          "title": { "type": "string", "maxLength": 80 },
          "status": { "enum": ["pending", "in_progress", "done", "blocked"] },
          "stage": { "enum": ["prep", "blockout", "refine", "materials", "animation", "validate", "export"] },
          "note": { "type": "string", "maxLength": 120 }
        }
      }
    }
  }
}
```

### 5.16 `finish`

```json
{
  "title": "finish",
  "description": "Encerra a tarefa com um relatório factual. O runtime rejeita se faltarem validações, capturas ou artefatos.",
  "type": "object",
  "additionalProperties": false,
  "required": ["summary", "dimensions_m", "materials", "validation", "files"],
  "properties": {
    "summary": { "type": "string", "maxLength": 600 },
    "dimensions_m": { "type": "array", "minItems": 3, "maxItems": 3, "items": { "type": "number" } },
    "materials": { "type": "array", "items": { "type": "string" } },
    "animations": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "properties": {
          "name": { "type": "string" },
          "range": { "type": "array", "minItems": 2, "maxItems": 2, "items": { "type": "integer" } },
          "fps": { "type": "integer" }
        }
      }
    },
    "validation": {
      "type": "object",
      "additionalProperties": false,
      "required": ["mesh_ok", "captures"],
      "properties": {
        "mesh_ok": { "type": "boolean" },
        "captures": { "type": "integer", "minimum": 2 },
        "issues": { "type": "array", "items": { "type": "string" } }
      }
    },
    "files": { "type": "array", "items": { "type": "string" } },
    "limitations": { "type": "array", "items": { "type": "string" } }
  }
}
```

### 5.17 Tools meta compactas

| Tool | Argumentos | Resultado |
|---|---|---|
| `ask_user` | `{question: string, options: [{label, description?}] (2–4), allow_free_text?: bool}` | `{answered: bool, choice?, text?}`; pausa o loop |
| `set_frame` | `{frame: int, capture?: bool}` | `{frame, range}` |
| `set_origin` | `{object: string, mode: "floor"\|"center"\|"top"\|"cursor"}` | `{origin_world}` |
| `play_animation` | `{mode: "play"\|"pause"\|"stop", start?: int, end?: int, loop?: bool, speed?: 0.25–2}` | `{state, frame, range}` |
| `export_asset` | `{format: "glb"\|"fbx"\|"blend", path: string (relativo ao workspace), apply_modifiers: bool, include_animations: bool, verify_reimport: bool}` | `{path, bytes, objects, actions, reimport_ok?}` |
| `restore_checkpoint` | `{checkpoint_id: string}` | `{restored: true, rev, objects}` |
| `boolean_op` | `{target, cutter, operation: "UNION"\|"DIFFERENCE"\|"INTERSECT", solver: "EXACT"\|"FAST", delete_cutter?: bool}` | `{polygons, manifold}` |
| `frame_view` | `{objects?: string[], view?: enum, margin?: 0.05–0.4, animate?: bool}` | `{framed: string[], ms}` |
| `set_shading` | `{mode: "solid"\|"material"\|"rendered", overlays?: bool}` | `{mode}` |

## 6. Erros

| Código | Quando | Dica devolvida ao agente |
|---|---|---|
| `OBJECT_NOT_FOUND` | Nome inexistente | Chamar `scene_digest` |
| `NOT_A_LIGHT` | `set_light` num objeto que não é LIGHT (mesh, câmera, armadura) | Ajustar a lâmpada só faz sentido em luz de `add_light`; posição e escala de qualquer objeto são `set_transform` |
| `OBJECT_EXISTS` | Nome duplicado em criação | Escolher outro nome ou usar `duplicate_object`; para luz já na cena, `set_light` (energy/cor/ângulo) ou `set_transform` (posição e mira) em vez de recriar |
| `EMPTY_SELECTION` | Predicado não selecionou faces | Ajustar normal/bbox/material |
| `AMBIGUOUS_SELECTION` | Mais de um objeto para uma operação singular | Nomear explicitamente |
| `INVALID_PARAM` | Tipo/faixa/enum inválidos | Corrigir conforme schema |
| `OUTSIDE_WORKSPACE` | Alvo fora de `Meshloom` | Operar apenas no workspace |
| `POLICY_DENIED` | `python_exec` desligado por `MESHLOOM_DISABLE_PYTHON=1`, ou física negada pelo app | Usar tools ou remover a variável |
| `NO_CAMERA` | `render_camera` sem câmera ativa | Criar com `add_camera` |
| `RENDER_FAILED` | Render falhou ou não gerou PNG | Conferir engine, câmera e caminho |
| `AUDIO_EXISTS` | Nome de strip já usado | Escolher outro nome |
| `FILE_NOT_FOUND` | Áudio inexistente no caminho | Conferir o path devolvido |
| `AUDIO_FAILED` | Sequencer recusou o arquivo/extensão | Usar WAV/MP3/OGG/FLAC válido |
| `VOICE_NOT_FOUND` | Voz pedida não está no catálogo Edge nem no SAPI | Chamar `list_voices` e usar o nome exato |
| `VOICE_FAILED` | Síntese Edge/SAPI falhou ou terminou sem áudio | Tentar provider `"sapi"` ou texto mais curto |
| `NOT_FACE` | Objeto não tem shape keys faciais de visemes/blink | Criar o rosto com `add_face` |
| `ASSET_MISSING` | `assets/face/head_realistic.blend` ausente | Reinstalar o addon completo |
| `ASSET_INVALID` | Asset do rosto incompleto ou inesperado (sem malha, olhos ou corte de boca) | Reinstalar o addon completo |
| `HEAD_EXISTS` | `add_face` num `target` que já tem crânio (14.3) | hint traz o `add_body` pronto com a altura, posição e rotação **medidas** no corpo recusado (`head:false`) e o `add_face {"target":"<novo>"}` correspondente; se o corpo tinha cabelo, a corrente continua até o `delete_object` do fio e o `add_hair` com a receita guardada no objeto (15.7); personagem estilizado usa o crânio liso que já está aí |
| `NECK_NOT_FOUND` | O `target` não tem toco de pescoço aberto na malha (caixa, esfera, busto inteiro) | Passar o corpo do `add_body head:false`, ou `target:"none"` para busto solto |
| `FACE_NOT_FITTED` | Vários corpos sem cabeça na cena e a base pedida não bate com nenhum | Refazer com `add_face {"target":"<nome>"}` |
| `LIP_SYNC_UNAVAILABLE` | Rhubarb ausente ou Blender desconectado no `lip_sync` | Instalar pelo quadro **esta máquina**, em Ajustes, ou abrir o Blender com o addon |
| `LIP_SYNC_FAILED` | Áudio sem fala audível, MP3 inválido, Rhubarb falhou ou devolveu cues inválidos | Conferir o áudio gerado e tentar de novo |
| `MESH_BACKEND_OFFLINE` | Nenhuma porta de ComfyUI respondendo (16.2) | Abrir o ComfyUI Desktop; sem ele, montar com primitivas |
| `MESH_BACKEND_UNSUPPORTED` | Faltam nós de 3D no servidor (16.2) | Atualizar o ComfyUI Desktop (0.22+) |
| `MESH_WEIGHTS_MISSING` | Servidor no ar sem `hunyuan3d-dit-v2_fp16.safetensors` em `models/checkpoints` | Baixar o peso nos Ajustes (16.6) |
| `MESH_MODELS_DIR_UNKNOWN` | Nem o `argv` do servidor nem o config do Desktop dizem a pasta `models` | Rodar o ComfyUI Desktop uma vez |
| `MESH_WEIGHT_DOWNLOAD_FAILED` | Rede caiu, HTTP de erro no Hugging Face ou corpo curto no meio | Refazer o download (recomeça do zero) |
| `MESH_WEIGHT_SIZE_MISMATCH` | `content-length` do Hugging Face ≠ `CHECKPOINT.bytes` gravado | Atualizar `CHECKPOINT.bytes` em `app/electron/meshgen.cjs` |
| `MESH_CUTOUT_UNAVAILABLE` | `remove_background` sem BiRefNet em `models/background_removal` | Reenviar sem `remove_background` com fundo claro |
| `MESH_IMAGE_REQUIRED` | Pedido de última foto anexada sem nenhuma imagem na conversa | Pedir a referência; sem foto, `add_body`/`add_face`/`add_hair` |
| `MESH_IMAGE_NOT_FOUND` | Caminho da referência não existe no disco | Usar o caminho que o Meshloom listou no anexo |
| `MESH_IMAGE_REJECTED` | `/upload/image` recusou a imagem (HTTP ≠ 2xx) | Anexar PNG/JPEG/WebP de até 6 MB |
| `MESH_JOB_REJECTED` | `/prompt` devolveu erro (com `node_errors`) ou sem `prompt_id` | Reenviar com `quality "draft"`; nó citado = ComfyUI desatualizado |
| `MESH_JOB_FAILED` | `/history` terminou com `status_str: "error"` (o nó e a exceção vão na mensagem) | Reenviar com `quality "draft"`; persistindo, ver o log do ComfyUI |
| `MESH_TIMEOUT` | Job acima de `TIMEOUTS.generate_mesh` (600 s) e interrompido no servidor | Reenviar com `quality "draft"` e liberar a GPU |
| `MESH_OUTPUT_MISSING` | Trabalho sem saída, `/view` falhou ou devolveu HTTP ≠ 2xx | Rodar o workflow uma vez no ComfyUI para ver o erro |
| `MESH_OUTPUT_INVALID` | Bytes baixados não começam com `glTF` | Rodar o workflow uma vez no ComfyUI para ver o erro |
| `MESH_IMPORT_FAILED` | GLB gerado, mas o `import_model` recusou (16.5) | hint traz o `import_model` pronto, ou `quality "draft"` quando é `MODEL_TOO_HEAVY` |
| `MESH_ERROR` | Exceção sem código no caminho do app | Ler a mensagem; repetir não ajuda |
| `BLENDER_BUSY` | Fila cheia ou operação anterior em andamento | Aguardar e repetir |
| `TIMEOUT` | Tool excedeu a classe | Reduzir escopo ou fatiar |
| `CANCELLED` | Usuário interrompeu | Retomar do digest |
| `CONTEXT_LOST` | Reconexão/estado inválido | Sincronizar antes de agir |
| `UNSUPPORTED` | Recurso ausente na versão do Blender | Usar alternativa compatível |
| `EXPORT_FAILED` | Exportador/IO | Conferir caminho e modificadores |
| `VALIDATION_FAILED` | Gate do `finish` | Completar itens pendentes |

Erros são **resultados**, não exceções: o agente sempre os vê e deve narrar a recuperação.

## 7. Annotations MCP

| Tool | readOnly | destructive | idempotent | openWorld |
|---|---|---|---|---|
| `scene_digest`, `scene_diff`, `capture_viewport`, `render_camera`, `validate_mesh`, `list_voices`, `inspect_face` | true | false | true | false |
| `set_transform`, `set_shading`, `frame_view`, `configure_scene`, `update_plan` | false | false | true | false |
| `add_primitive`, `add_body`, `add_camera`, `add_light`, `add_audio`, `generate_voice`, `generate_mesh`, `add_armature`, `bind_armature`, `pose_bone`, `add_face`, `set_face_pose`, `lip_sync_face`, `lip_sync`, `create_material`, `assign_material`, `uv_unwrap`, `keyframe_channel` | false | false | false | false |
| `edit_faces`, `boolean_op`, `delete_object`, `python_exec`, `restore_checkpoint` | false | true | false | false |
| `export_asset`, `save_blend` | false | false | false | false |
| `finish`, `ask_user` | true | false | true | false |

Progresso: `build_blockout`, `export_asset`, `save_blend` e `python_exec` (quando > 1 s) emitem `notifications/progress`. `generate_mesh` não usa esse canal: o progresso dele são eventos do app (`mesh.progress` por passo do ComfyUI e `mesh.weights` pelo download do peso), porque o trabalho roda fora da fila do Blender (16.6).

## 8. Toolsets por estágio

| Estágio | Tools |
|---|---|
| `prep` | scene_digest, ensure_collection, frame_view, set_shading, add_camera, add_light, configure_scene, update_plan |
| `blockout` | build_blockout, add_primitive, set_transform, duplicate_object, mirror_object, scene_digest, capture_viewport, update_plan |
| `refine` | edit_faces, add_modifier, apply_modifier, boolean_op, shade_smooth, validate_mesh, capture_viewport, set_origin |
| `materials` | create_material, assign_material, uv_unwrap, set_shading, capture_viewport |
| `animation` | keyframe_object, set_frame, control_playback, frame_view, capture_viewport, add_body, add_armature, bind_armature, pose_bone, add_face, set_face_pose, lip_sync_face, inspect_face, lip_sync, list_voices, generate_voice, add_audio |
| `validate` | validate_mesh, capture_viewport, render_camera, restore_checkpoint |
| `export` | validate_mesh, render_camera, export_asset, save_blend, finish |

Modelos locais: 6–9 tools por estágio, sempre incluindo `scene_digest`, `update_plan` e `capture_viewport`. Modelos `high`: catálogo completo, incluindo `python_exec` (desligável por `MESHLOOM_DISABLE_PYTHON=1`).

**O que roda hoje:** nenhum filtro por estágio existe. `getTools()` ([`agent.cjs`](../app/electron/agent.cjs):1983) manda o catálogo inteiro e corta apenas por **disponibilidade**: a tool precisa estar no `welcome` do addon, ou pertencer a um grupo de app condicionado a ele — texturas exigem `create_material`, voz exige `add_audio`, lip sync exige `lip_sync_face` **e** Rhubarb no disco, `generate_mesh` exige `import_model`; as de catálogo/internet (`find_model`, `web_search`…) passam sempre. O `MESHLOOM_DISABLE_PYTHON=1` não esconde `python_exec` do catálogo — ele é lido no processo do Blender e a recusa acontece na execução, com `POLICY_DENIED` ([`tools.py`](../blender/meshloom_addon/tools.py):6841). `stage` aparece no código só como rótulo de passo de plano ([`prompt.cjs`](../app/electron/prompt.cjs):488), não como seleção de tools. A tabela acima é alvo.

## 9. Exemplos de resultado

```json
{
  "ok": true, "toolCallId": "tc_01J9Z4A1", "sceneRev": 131, "ms": 118,
  "summary": "Chanfro de 3 mm aplicado em SN_Body (2 segmentos, 17 arestas)",
  "changed": { "added": [], "modified": ["SN_Body"], "removed": [] },
  "warnings": ["Aresta SN_Body:14 recebeu 2,4 mm por clamp de sobreposição"],
  "data": { "modifier": "BEVEL", "segments": 2, "applied": true, "polygons": 4820 }
}
```

```json
{
  "ok": true, "toolCallId": "tc_01J9Z5C7", "sceneRev": 140, "ms": 64,
  "summary": "SN_Drawer_Top animado: location.y 0 → -0,30 m (frames 1–24), retorno em 60",
  "changed": { "added": ["SN_Act_Drawers"], "modified": ["SN_Drawer_Top"], "removed": [] },
  "warnings": [],
  "data": { "action": "SN_Act_Drawers", "fcurves": 1, "range": [1, 96], "fps": 30 }
}
```

```json
{
  "ok": false, "toolCallId": "tc_01J9Z6D2", "sceneRev": 140, "ms": 11,
  "error": {
    "code": "EMPTY_SELECTION",
    "message": "Nenhuma face de SN_Seat tem normal +Z com tolerância de 15°.",
    "hint": "Confira a orientação; o assento pode estar rotacionado. Use capture_viewport iso ou aumente tolerance_deg."
  }
}
```

## 10. O que deliberadamente não existe como tool

- **`generate_chair` / `make_anything`.** Uma tool que faz tudo esconde o processo e destrói a vivacidade.
- **`run_script` irrestrito.** O escape é `python_exec`, auditado e com checkpoint.
- **`set_material_color`.** Material é um objeto com nodes; meia-tool gera estados inconsistentes.
- **`undo` genérico do agente.** O agente não desfaz o trabalho do usuário; ele restaura checkpoints nomeados, com confirmação.
- **`wait`.** Espera é estado do runtime, não uma ação do modelo.

## 11. Implementado: animação, física e modificadores

As tools abaixo existem no addon real ([`blender/meshloom_addon/tools.py`](../blender/meshloom_addon/tools.py)) e são anunciadas no handshake; o app só mostra ao modelo as tools que o addon conectado anuncia. Todas operam em objetos `SN_*` da coleção `Meshloom`.

### 11.1 `keyframe_object`

```json
{
  "object": "SN_Bola",
  "keys": [
    { "frame": 1, "location_m": [0, 0, 1.2] },
    { "frame": 12, "location_m": [0, 0, 0.3], "scale": [1.2, 1.2, 0.8] },
    { "frame": 24, "location_m": [0, 0, 1.2] }
  ],
  "interpolation": "BEZIER"
}
```

- `location_m` é o centro do bounding box no mundo, a mesma convenção de `set_transform`; `rotation_deg` é a rotação local em graus (modo XYZ); `scale` é fator.
- Cada chave informa só os canais que mudam; canais omitidos não recebem chave nova.
- `interpolation` vale para as curvas da ação: `LINEAR` para movimento mecânico, `BEZIER` para orgânico, `CONSTANT` para passos.
- Um movimento inteiro vive em UMA ação. Chamadas seguintes com o mesmo `action_name` somam chaves na mesma ação (nunca recriam); chaves no mesmo frame substituem as antigas. Não existe `replace`. `action_name` opcional segue a mesma régua de `name`.
- A faixa da cena é expandida para cobrir as chaves (nunca encolhida). Use `set_frame` com `frame_end` para encurtar o playback.
- No Blender 5.2 as ações são em camadas: a tool lê as curvas por `action.layers[].strips[].channelbags[].fcurves`, não por `action.fcurves` (removido).

### 11.2 `set_frame` e `control_playback`

- `set_frame {frame, frame_start?, frame_end?, fps?}` move a linha do tempo e ajusta a faixa; retorna frame, faixa e fps reais.
- Para conferir um instante (boca aberta de um viseme, pose, cena assentada) use só `frame`. `frame_start`/`frame_end` são recusados (`INVALID_PARAM`) quando deixariam a cena com um único frame ou jogariam toda a animação existente — ações da coleção e trilhas de áudio — fora do playback; encurtar para uma sub-faixa que ainda cobre parte da animação é permitido.
- `control_playback {action: "play"|"pause", from_frame?, loop?}` usa `screen.animation_play`/`animation_cancel` e devolve `NO_SCREEN` quando `bpy.context.screen` é `None` — o Blender em lote do addon tem tela de contexto, e a suíte headless exercita play/pause/loop pela flag `tools._PLAYBACK["armed"]`. Com `loop` falso (o padrão), um watchdog de frame pausa sozinho no `frame_end` e deixa a cena parada nele — é o que o agente usa para capturar o estado assentado antes de voltar ao frame 1. Com `loop` verdadeiro o watchdog fica desarmado e a linha do tempo do próprio Blender repete; trocar `loop` com a reprodução já rodando só rearma/desarma o watchdog, sem blip visual. Durante o play o espelho mostra a animação ou a simulação ao vivo e o evento `playback` mantém a linha do tempo da UI no mesmo quadro.
- A linha do tempo no rodapé do espelho ([`Timeline.jsx`](../app/src/components/Timeline.jsx)) é o mesmo `control_playback`/`set_frame` chamados pelo app via IPC (`playback:control`, `playback:seek`), sem passar pelo modelo: play/pause, arrastar para um quadro, repetir e ler a duração em `fps`/quadros. `loop` é argumento dessa chamada de UI; no schema do modelo ele não existe, então o agente sempre roda uma vez.

### 11.3 Física

- `add_rigid_body {object, type: "ACTIVE"|"PASSIVE", shape, mass, friction, restitution, margin, kinematic}` cria o mundo de física se não existir (`rigidbody.world_add`) e adiciona/atualiza o corpo. `PASSIVE` é chão/apoio; `ACTIVE` cai e colide; `kinematic` em PASSIVE permite animar um apoio que empurra corpos. Sem `type`, o addon infere pela massa: 0 kg ou `kinematic` vira `PASSIVE`; massa positiva vira `ACTIVE` (o resultado traz `type_inferred`).
- O `type` no schema é `string` com `enum`: campos só com `enum`, sem `type`, sumiam do function calling do Ollama/gemma e o modelo omitia o argumento.
- Peça apoiada com `rest_on` tem pai; `add_rigid_body` desvincula mantendo a posição no mundo e informa `unparented`. Um corpo `ACTIVE` numa peça achatada (altura ≤ 30% da maior dimensão e base ≥ 1,2 m) é rejeitado: piso é sempre `PASSIVE`.
- `bake_physics {frame_start?, frame_end?, fps?}` define a faixa, chama `ptcache.bake_all(bake=True)` e confirma `point_cache.is_baked`. Ao terminar, volta ao frame inicial. O bake roda na main thread do Blender e por isso o espelho congela durante a simulação. O resultado traz `moves` com o deslocamento de cada corpo ACTIVE entre o frame inicial e o final e `impacts` com a menor distância entre cada esfera ACTIVE e cada caixa ACTIVE (`penetration_m` positiva = contato, `frame` do toque) — o agente usa os dois para confirmar que a esfera realmente acertou a torre antes de capturar o depois.
- Corpo `ACTIVE` ignora keyframes de transform: a simulação sobrescreve a posição. O digest expõe `rigid_body` por objeto e um bloco `physics` com corpos, faixa e `baked`.

### 11.4 `add_modifier`

- Tipos: `SUBSURF` (`levels`, `render_levels`), `BEVEL` (`width`, `segments`, `limit_method`, `angle_limit_deg`, `harden_normals`), `ARRAY` (`count`, `offset`), `MIRROR` (`axis`, `clip`, `merge_threshold`), `SOLIDIFY` (`thickness`, `offset`).
- `apply: true` aplica na malha e remove o modificador; sem `apply`, o modificador fica ativo e aparece em `modifiers` no digest.

### 11.5 Estado no digest

`scene_digest` passou a devolver `frame`, `frame_range`, `fps`, `action_details` (`name`, `frame_range`), por objeto `action`/`action_range`/`rigid_body` quando existirem, e `physics` (`bodies`, `baked`, `enabled`, `frame_range`). O prompt do agente lista esses dados em cada objeto e no cabeçalho do estado, então ele confere a animação e a simulação pelo estado real, não por suposição.

### 11.6 Testes

[`blender/tests/test_advanced.py`](../blender/tests/test_advanced.py) cobre: criação de ação com curvas em camadas, interpolação, avaliação no meio do arco, acúmulo de chaves entre chamadas na mesma ação, rename, digest de ações, bevel aplicado, array ativo, erros de parâmetro, corpos PASSIVE/ACTIVE, bake com queda real (z 1,2 → 0,35 m), digest de física e play/pause.

### 11.7 Rig

- `add_armature` com `type: "humanoid"` (padrão) monta 20 ossos bípedes — root, hips, spine, chest, neck, head, shoulder/upper_arm/forearm/hand L/R e thigh/shin/foot L/R — ajustados ao bbox da malha `object`; sem `object`, usa `height_m` (0,2–10 m, padrão 1,8). `height_m` com `object` **sobrescreve** a altura e é medido do chão do objeto até o topo da cabeça, então um `add_body head:false` + `add_face` (cujo bbox para no pescoço) ainda recebe os ossos do crânio no lugar certo. O nome padrão é `<malha>_Rig` e a armadura fica `show_in_front`.
- `type: "custom"` aceita `bones` com `name`, `head_m` e `tail_m` em metros do mundo e `parent` opcional; o pai precisa aparecer antes do filho.
- `bind_armature` exige `armature` e `objects` (1–64 malhas MESH); `mode: "auto"` usa pesos automáticos e cai para envelope quando o cálculo falha, `envelope` liga por envelopes e `empty` deixa sem pesos para pintar via `python_exec`. Chamar de novo remove o vínculo anterior. O resultado devolve `vertex_groups`, `fallback` e `warning` por malha.
- `pose_bone` aplica `poses` (1–120) com `bone` e um de `rotation_deg`/`location_m`/`scale`; com `keyframe: true` (padrão) o frame é obrigatório e, com `action_name`, as chaves entram numa action `SN_*`, com `interpolation` (padrão BEZIER) e faixa de cena estendida. `clear: true` zera a pose antes de medir ou capturar.
- O digest expõe `armatures` (ossos, pose atual e ação), e cada malha ligada mostra `armature` e `vertex_groups`. O prompt proíbe `keyframe_object` no personagem ligado: a animação vem dos ossos.
- [`blender/tests/test_rig.py`](../blender/tests/test_rig.py) cobre união do personagem, rig de 20 ossos, bind automático com grupos, pose sem chave e com chave, ação nomeada e faixa, digest, rig custom, erros (`INVALID_PARAM`, `OBJECT_EXISTS`, `BONE_NOT_FOUND`, `ACTION_EXISTS`) e descoberta condicional das tools.

## 12. Implementado: câmera, luz, cena, render e áudio

Fecham o circuito de "modelador completo": o agente enquadra, ilumina, configura o render, renderiza de verdade e coloca voz/trilha na sequência. Todas as tools rodam no addon, exceto `list_voices` e `generate_voice`, que rodam no app (Node) e entregam um MP3/WAV ao `add_audio`.

### 12.1 `add_camera`

```json
{
  "name": "SN_Camera_Frontal",
  "location_m": [0, -3.2, 1.6],
  "look_at": "SN_Cadeira",
  "lens_mm": 85,
  "type": "persp",
  "activate": true,
  "look_through": true
}
```

Retrato de rosto (a câmera se posiciona e mira sozinha):

```json
{
  "name": "SN_Retrato",
  "portrait_of": "SN_Face",
  "lens_mm": 100
}
```

- `look_at` aceita nome `SN_*` (mira no centro do bbox) ou `[x,y,z]`; é incompatível com `rotation_deg`. Sem nenhum dos dois, a câmera nasce mirando o centro da coleção.
- `portrait_of: "SN_Face"` é o retrato de rosto: a tool calcula sozinha a posição (na frente do busto, na direção `-Y` local, distância pela altura do bbox, lente e proporção do render) e mira a boca (`mins.z + 0,56 × altura`). Padrão `lens_mm` 100 nesse modo. É incompatível com `location_m`, `look_at` e `rotation_deg` e exige `type: "persp"` e um sujeito que seja malha. O resultado traz `portrait_of`.
- `look_at` num `MESH` com a câmera pedida **dentro da caixa mundial** daquele malha não é recusado — um plano interno (POV) é legítimo —, mas o resumo avisa e o `data` traz `inside_subject` com o nome do alvo: o render vai ver o avesso da malha, que nenhuma luz de fora alcança, e o aviso já emenda o `location_m` do enquadramento externo (`_fit_shot`, a mesma conta de lente/sensor/altura do retrato). Um `look_at` em `[x,y,z]` não aponta malha nenhuma, então não dispara. Os números prontos de `add_camera` e de `render_camera` saem por `_json_point` — ponto decimal, três casas — porque a prosa brasileira de `_fmt` (`2,559`) não é colável dentro de um JSON e o agente copia o hint à letra.
- Toda a validação de `add_camera` e `add_light` (campos desconhecidos, `look_at` + `rotation_deg`, alvo inexistente, câmera em cima do alvo, retrato mal configurado) roda ANTES de qualquer mutação: uma chamada recusada não deixa objeto órfão na cena, o que evita o `OBJECT_EXISTS` em cascata que levava o agente a "consertar" a câmera com `set_transform` e rotação zerada (vista de topo).
- `lens_mm` 8–300 (padrão 50, 100 com `portrait_of`). `type: "ortho"` usa `ortho_scale_m` (0,1–500) em vez de lente.
- `activate: true` (padrão) vira a câmera da cena; `look_through: true` põe o viewport em modo câmera. O resultado devolve `look_at` resolvido, `scene_camera` e `viewport_camera`.
- Default de posição sem `location_m`: centro + (0, −d, 0,55·d), com `d = max(2, 2,2 × maior dimensão da coleção)` — um 3/4 que enquadra o modelo.

### 12.2 `add_light`

```json
{
  "name": "SN_Key_Area",
  "type": "area",
  "location_m": [2.2, -2.6, 3.0],
  "look_at": "SN_Cadeira",
  "energy": 320,
  "color": "#FFF1E0",
  "size_m": 1.6
}
```

- Tipos: `sun`, `area`, `point`, `spot` (padrão `area`). Energia padrão por tipo quando omitida: 3 W (sun), 150 W (area), 100 W (point), 200 W (spot).
- `area` usa shape quadrada com `size_m`; `point`/`spot` usam `shadow_soft_size`; `sun` usa `angle_deg` (padrão 0,526°); `spot` usa `spot_size` (padrão 45°) e `spot_blend` (padrão 0,3).
- `color` é hex sRGB e é convertido para linear. Aceita `look_at`/`rotation_deg` como a câmera.
- **Sem `location_m` a luz entra no próximo slot de um rig de três pontos** (`LIGHT_RIG`): o índice é `_light_count() % 3`, então pedir key, fill e rim seguidas sem posição já distribui as três. O vão é medido sobre o centro e a maior dimensão da coleção (`_collection_center`): `spread = max(2, 1,8·dim)`, raio `= spread·1,4142·mult`, posição `(center.x + raio·sin(az), center.y − raio·cos(az), center.z + max(1,5, 1,6·dim)·elev)`.

  | slot | azimute | elevação | distância |
  | --- | --- | --- | --- |
  | `SN_Key` | 45° (frente à direita) | 1,00 | 1,00 |
  | `SN_Fill` | −40° (frente à esquerda) | 0,55 | 1,25 |
  | `SN_Rim` | 170° (atrás) | 0,85 | 1,10 |

  A elevação soma 0,35 por ciclo completo, então uma quarta luz não volta para o ponto da key. Medido no headless (posições devolvidas em `data.location_m`; pelo vão da cena do teste saem `spread` 2,0 e centro z 0,775): key `(2, −2, 2,275)`, fill `(−2,273, −2,708, 1,6)`, rim `(0,540, 3,064, 2,05)` — separações de 4,383 / 5,275 / 6,437 m e raios no plano de 2,828 / 3,536 / 3,111 m, com a key acima da rim e a fill por baixo das duas.
- O `data` devolve `auto_rig` com o papel ocupado (`SN_Key`/`SN_Fill`/`SN_Rim`) ou `null` quando a posição veio de `location_m`, e o resumo diz "Posição automática de 3-pontos (…)". Era esse o defeito do rosto chato: as três luzes do agente saíam todas no mesmo `(2, −2, 1,75)` e três luzes no mesmo ponto são uma só.
- Os rótulos do rig são nomes `SN_*` porque, medido ao vivo em 2026-11-05, o agente copiava o papel que o resumo e o schema mostravam (`key`, `fill`, `rim`) para dentro de `name` e levava três `INVALID_PARAM` antes de adivinhar `SN_Key`. Quem lê o papel já lê um nome aceito pela régua `^SN_[A-Za-z]\w{1,63}$`; o papel nu continua inválido.

### 12.2.1 `set_light`

```json
{ "object": "SN_Key", "energy": 600, "color": "#FFE0B2" }
```

- Ajusta a lâmpada de uma luz `SN_*` que já existe, sem criar outra: `energy` (watts; W/m² no `sun`), `color` hex sRGB, `size_m` (a mancha de `area` via `size`, de `point`/`spot` via `shadow_soft_size`), `angle_deg` (`sun` 0,01–45°, `spot` 1–180°) e `spot_blend` (0–1, só `spot`). Só o que for enviado muda; `data.changes` traz `{before, after}` por chave, e o resumo cita a unidade do tipo.
- Posição, rotação e mira continuam sendo `set_transform`; `location_m` aqui é `INVALID_PARAM`, junto com `size_m` no sol (aponta `angle_deg`) e `spot_blend` fora do holofote (cita o tipo da luz). Alvo que não é luz devolve `NOT_A_LIGHT`; nome ausente, `OBJECT_NOT_FOUND`; chamada sem nenhuma chave ajustável, `INVALID_PARAM` "nada para mudar".
- Existe porque o aviso de quadro escuro mandava "suba a energy" e não havia como subir: `set_transform` recusava `energy` (6× `INVALID_PARAM`) e `add_light` com o mesmo nome devolvia `OBJECT_EXISTS` (13×), fechando o turno em realce 0,373 sem caminho de conserto.
- O `object_state` do addon passou a listar a lâmpada (`kind`, `energy`, `color`, `size_m`, `angle_deg`, `spot_blend`) nas luzes. Duas consequências medidas: mexer só na lâmpada aparece em `changed.modified` (antes o diff não via, porque só comparava transform e malha), e o `scene_digest` mostra ao agente a energy atual de cada luz — ele parou de ver um ponto sem brilho e recriar a luz. O `color` é lido de volta com a codificação sRGB (`_linear_to_hex`), então o hex que o agente mandou é o hex que ele lê; antes a string era o valor linear multiplicado por 255 e `#FFE0B2` voltava como `#FFBE72`.

### 12.3 `configure_scene`

```json
{
  "world_color": "#2E3138",
  "world_strength": 0.6,
  "engine": "eevee",
  "resolution_px": [1280, 720],
  "samples": 64,
  "film_transparent": false,
  "fps": 24,
  "frame_start": 1,
  "frame_end": 96
}
```

- `engine`: `eevee` (tenta `BLENDER_EEVEE_NEXT` e cai para `BLENDER_EEVEE`), `cycles`, `workbench`. Chave desconhecida retorna `INVALID_PARAM`; engine que o Blender não oferece retorna `UNSUPPORTED`.
- `samples` vale para Cycles (`sc.cycles.samples`) ou Eevee (`taa_render_samples`/`taa_samples`); no Workbench é ignorado e o resultado traz um warning explícito.
- `world_color`/`world_strength` (força 0–50) criam um mundo `SN_World` com Background node se a cena não tiver um. `resolution_px` 64–4096 por eixo, `samples` 1–4096, `film_transparent` booleano, `fps` 1–120, faixa de frames 1–100000.
- Retorna o estado real (`render`, `world`, `fps`, `frame_range`) e `warnings`.

### 12.4 `render_camera`

```json
{ "camera": "SN_Camera_Frontal", "width_px": 960, "samples": 128, "label": "render final" }
```

- Sem `camera`, usa `scene.camera`; sem câmera na cena retorna `NO_CAMERA` com hint para `add_camera`.
- `width_px` 64–2048; `height_px` omitido sai da proporção da cena. `samples` sobrescreve só para esse render.
- Salva e restaura resolução, percentage, filepath, formato de imagem e câmera da cena; com `samples`, restaura o valor do Cycles ao final. Grava `render_<timestamp>.png` em `<MESHLOOM_STATE_DIR>/captures` e confere que o arquivo existe e tem bytes.
- É leitura visual (não muta a cena), mas o PNG vira `artifact.created` como o `capture_viewport`, então o agente vê o render no turno seguinte. Retorna `artifact_id`, `path`, `camera`, `frame`, `width`, `height`, `bytes`, `ms`, `engine`, `device` (quem calculou, só no Cycles), `lights`, `brightness`, `highlight`, `frame_highlight`, `highlight_scope` (`"subject"` ou `"frame"`), `subject`, `dark`, `dark_cause` (`"camera"`, `"lights"` ou `null`), `label`. Falha vira `RENDER_FAILED`.
- **Placa:** o Cycles procura sozinho a placa ([`card.py`](../blender/meshloom_addon/card.py)): OptiX e depois CUDA na NVIDIA, HIP na AMD, oneAPI na Intel. Placa de verdade passa na frente do vídeo embutido no processador. Se um modo falha, tenta o próximo e termina no processador; memória cheia não conta como defeito e é tentada de novo no render seguinte. `MESHLOOM_RENDER=cpu` deixa a placa de fora (é como os testes rodam). A vista e o EEVEE não dependem de marca.
- `_render_exposure(path, sample_width=64, region=None)` mede o PNG salvo em espaço de exibição, sobre uma amostra de 64 px de largura, **ponderada pelo alfa** (com `film_transparent` o fundo sai RGB preto e alfa 0; somar esses pixels como tinta derrubaria a média de um retrato aceso — medido num PNG meio transparente: 0,5 sem o peso, 0,916 com ele) e devolve `(brightness, frame_highlight, area_highlight)`. `realce` é a média dos 10% pixels mais claros visíveis, alfa-pesada; o mesmo cálculo é feito sobre todo o quadro (`frame_highlight`) e só dentro da `region` (`area_highlight`), um retângulo normalizado `(x0, y0, x1, y1)` com `(0,0)` no canto **inferior esquerdo** — a mesma origem de `image.pixels[0]` e de `world_to_camera_view`. Uma região com menos de 2 pixels amostrados devolve `None`, porque um recorte vazio não pode virar veredito; um quadro todo transparente mede `0,0` na média e no realce do quadro, com `area_highlight` `None` — nada visível não é um render claro. `lights` vem de `scene.light_count`, que conta toda `LIGHT` da cena sem `hide_render` — dentro ou fora da coleção Meshloom.
- **Quem decide se o quadro está escuro é o realce do assunto, não a média e não o quadro inteiro.** Duas medições entraram nessa régua, cada uma com um falso positivo medido. A média: no mesmo retrato a 2,4 m sobre fundo cinza, o render sem luz deu média 0,154 / realce 0,169 (escuro de verdade), o retrato com uma key area de 300 W deu média 0,243 / realce 0,804 (o retrato bom, que a régua antiga de média 0,25 chamava de escuro), e o mundo #606060 a força 1,0 sem luz nenhuma deu média 0,342 / realce 0,369 (quadro lavado, que a régua de média aprovava). O quadro inteiro: um fundo grande lavado pelo mundo sobe o realce do quadro enquanto o rosto continua no escuro. Esse caso é pinçado no headless com PNG sintético 4×2 metade branco e metade preto — realce do quadro acima de 0,45 com realce dentro da caixa do lado escuro em 0,05 ou menos — porque num retrato apertado os dois escopos concordam: na 4ª execução ao vivo o mesmo PNG do primeiro render mede, sem região, realce de quadro 0,231 — igual ao realce do assunto que a mensagem citou. O que a execução confirmou foi o caminho: sem luz, média 0,211 / realce do assunto 0,231 → o `add_light` de 270 W que o resumo sugere é copiado à letra → render seguinte sem aviso, com realce do assunto **0,858** e realce do quadro 0,783, enquanto a média do quadro só foi de 0,211 a 0,245 (o fundo continua escuro atrás de um rosto aceso — é exatamente por isso que a média não decide nada). Veredito: `highlight = area_highlight if area_highlight is not None else frame_highlight`, `dark = highlight < DARK_RENDER_HIGHLIGHT` (0,45). A caixa vem de `_frame_subject` (o `MESH` da coleção `SN_*` sem `hide_render` com o menor ângulo fora do eixo da câmera, medido em `bound_box`) e `_subject_region` (os 8 cantos projetados por `world_to_camera_view`, descartando `uvw.z <= 0` e recortando a [0,1]); `frame_highlight`, `highlight_scope` e `subject` continuam no `data` como diagnóstico e a mensagem diz o escopo — "realce 0,231 do assunto SN_Face" — e, quando o quadro passa e o assunto não, "O fundo está claro (realce do quadro …) e não ilumina o assunto".
- **Antes de culpar a luz, o veredito olha a câmera.** Um `dark` com `cam_obj.matrix_world.translation` dentro da `_world_box` do assunto (`_box_contains`) sai `dark_cause: "camera"`, não `"lights"`: a câmera vê só o avesso da malha, face que nenhuma luz de fora alcança, e nenhum `energy` muda isso. O resumo diz que o motivo não é a luz e entrega o recuo pronto — `set_transform {"object":"<câmera>","location_m":[x, y, z]}` com a distância que fecha o assunto inteiro na lente atual — mais o `add_camera {"portrait_of":"…"}` para o rosto emoldurado. Medido no turno ao vivo de 2026-11-05: `add_camera {"location_m":[0,0,1,5],"look_at":"SN_Face"}` pousou a câmera a 0,051 m do centro do busto (caixa mundial y −0,132…0,132) e os três renders seguintes deram realce 0,041 com a energia dobrada 400 → 600 → 800 W; no PNG, média 0,0395, desvio 0,0017, 15 cores distintas e 62–64% do quadro numa só (`rgb(16,9,7)`) — uma superfície interna desacesa preenchendo o quadro. `clip_start` em 0,01 deu 0,046 e o render sem o cabelo deu o mesmo número: nem o plano perto nem o cabelo explicavam o escuro; só recuar a câmera levou o quadro a 0,119.
- Abaixo disso o resumo avisa e o agente não deixa o turno encerrar: sem luz nenhuma ele embute o JSON pronto de um `add_light` key area (`_light_suggestion`), posicionado a ~45° do eixo da câmera a 62% do caminho até o assunto do quadro, com `look_at` no nome desse mesh (ou num ponto `[x,y,z]` quando o quadro não tem assunto) e com `energy` escalada pelo quadrado da distância — 300 W a 2,4 m, o caso medido, 100–5000 W fora dela; com luz presentes ele diz para aproximar e apontar a key e afirma explicitamente que `world_strength` lava o fundo sem iluminar o assunto. O app não re-deriva a régua: `missingSteps` só olha `turn.renderDark === true` (o número continua em `renderBrightness`/`renderHighlight`, com `renderSubject` para a mensagem dizer de quem é o realce), exceto quando o pedido pede cena escura/noite/silhueta/dramática. Medir e não medir são casos diferentes: `measured()` trata `null` como "sem medição" para que um render antigo sem o campo não conte como brilho 0.
- O mesmo veredito aparece como estado no card do render, no app: `renderMeter(item)` (`src/lib/format.js`) lê `item.result.data` e o `ToolCard` pinta um selo no canto inferior direito da imagem — `realce 0,858 · SN_Face` em verde, `realce 0,231 · SN_Face · sem luz` em vermelho — sem texto de explicação, só o número, o assunto e o motivo. O motivo tem três casos, na mesma ordem de `format.js`: com `dark_cause: "camera"` o selo diz `câmera dentro` — mesmo com luz na cena (o realce do turno medido foi 0,041 com quatro luzes); fora desse caso, com `lights: 0` diz `sem luz`; e escuro com luz na cena diz `escuro`. Um `capture_viewport`, um render em andamento ou um render antigo sem `highlight` não ganham selo nenhum. Coberto por [`app/tests/render-meter.test.cjs`](../app/tests/render-meter.test.cjs) (6 testes).
- O `--background` do Blender 5.2 não ilumina: no headless o EEVEE devolve o quadro na cor do mundo, e `add_light` de 300 W a 3000 W não mexeu no PNG (0,145 nas sete medições), enquanto o mundo mexeu (0,145 → 0,29). A régua de luz só é calibrada no editor aberto; o headless cobre a estatística (PNG sintético) e o veredito, não a fotometria.

### 12.5 Áudio e voz

```json
{ "path": "C:/Users/<user>/.meshloom/audio/voice-<id>.wav", "name": "SN_Voz", "frame_start": 12, "volume": 0.9 }
```

- `add_audio` exige caminho absoluto existente com extensão WAV/MP3/OGG/FLAC e no máximo 50 MB. Cria o strip na sequência de vídeo (`sequence_editor_create()`), no canal pedido (1–32), com volume 0–1 e frame inicial; estende `scene.frame_end` até `strip.frame_final_end` (nunca encurta). Nome duplicado → `AUDIO_EXISTS`; arquivo ausente → `FILE_NOT_FOUND`; recusa do sequencer → `AUDIO_FAILED`.
- `list_voices` (app) consulta o catálogo de vozes neurais Edge e as vozes SAPI instaladas, filtra por locale (padrão pt-BR; `*`/`all` lista todas) e gênero, devolve nome, locale, gênero, provedor e o elenco atual. Se o catálogo Edge falhar, mantém vozes de reserva e devolve `edge_error` em vez de derrubar a listagem.
- `generate_voice` (app, `app/electron/voice.cjs` + `edge.cjs`) sintetiza com o Edge neural (MP3 24 kHz, rate/pitch/volume) e cai para o SAPI do Windows (`System.Speech.Synthesis`, WAV) no modo `auto`; `provider: "edge"`/`"sapi"` torna a escolha explícita. Texto 1–600 caracteres, rate/pitch −10..10, volume 0–100. O mesmo `character` reusa a voz fixada em `<state>/voice-cast.json`; sem `character`, a narração usa a voz pt-BR padrão. O protocolo Read Aloud é implementado em `edge.cjs` (token v2 CS64/SHA-256 e WebSocket via `ws`), sem código GPL do `edge-tts`. No SAPI, o texto vai num arquivo UTF-8 temporário e os argumentos em argv, sem interpolação de shell. Devolve `path`, duração, bytes, voz, provedor e elenco; o agente encadeia com `add_audio` usando o path exato. As duas tools só são anunciadas quando o addon anuncia `add_audio`.
- O digest expõe `audio: [{name, frame_start, frame_end, volume}]`, então o agente confere a trilha pelo estado real.
- `requestWantsSpeech(text)` (`agent.cjs`) decide se o pedido pedia fala: reconhece `voz`, `áudio`, `fala`/`falando`, `narra*`, `dublagem`, `diálogo`, `TTS`, `lábios` e os nomes literais das tools (`add_audio`, `generate_voice`, `lip_sync`), e recua diante de "sem voz/áudio/fala/narração/dublagem/legendas". Com o pedido reconhecido, as tools de voz disponíveis e `data.audio` vazio, `missingSteps` devolve o gap "gerar a fala com generate_voice … e adicionar o path com add_audio" — a régua é o estado da cena, não o que o modelo afirmou ter feito. A forma negativa é só "sem X": "muda a cor" é verbo e não silencia o gate.
- Nomes de objeto e material aceitam acentos (`SN_Voz_Narração`): a regex compartilhada é `^SN_[A-Za-z]\w{1,63}$` / `^SN_Mat_\w{2,48}$`, com `NAME_PATTERN` exportado por `toolschemas.cjs` e os mesmos literais em `tools.py`. Um `add_audio` recusado por nome no turno ao vivo de 2026-10-31 ficou sem retratação e o `turn.end` saiu `gaps: []` com a fala fora da timeline — daí o par regra + gate, e não só a regra. Na reexecução do mesmo prompt, no mesmo par isolado, `add_audio {"name":"SN_Voz_Narração"}` saiu ok em 5,3 ms (faixa nos frames 1–127) e o `turn.end` fechou `done` com `gaps: []`.

### 12.6 Digest, artefatos e testes

`scene_digest` agora devolve também `render` (engine, resolução, percentage, samples, film transparente), `world` (nome, cor, força), `camera` (nome, tipo, lente/ortho), `lights` (quantidade de luzes que iluminam o render) e `audio`. Cada luz da lista `objects[]` traz o bloco `light` com a lâmpada atual (`kind`, `energy`, `color` hex sRGB, `size_m`/`angle_deg`/`spot_blend` conforme o tipo), que é a mesma leitura que o `diff_state` compara — por isso mexer só na energia de uma luz conta como mutação. Sem nenhuma luz, o resumo do digest diz "nenhuma luz: render_camera sairia escuro" em vez de só listar números. O evento `artifact.created` é emitido para `render_camera` além de `capture_viewport`, com `pendingImage` para a revisão visual.

[`blender/tests/test_scene.py`](../blender/tests/test_scene.py) (182 checks) cobre câmera (look_at com dot 1,0, lente 85, ortho 2,5, `activate:false`, erros `OBJECT_EXISTS`/`INVALID_PARAM`), luzes area/sun/spot (energia, tamanho, cor, ângulo, blend, look_at) e o rig de três pontos (criar key, fill e rim sem `location_m` cai nos três slots do ciclo `LIGHT_RIG` com papéis distintos, as posições ficam separadas por mais de 0,5 m — medido 4,383 / 5,275 / 6,437 m —, a key fica na frente à direita e é a mais alta, a fill na frente à esquerda e a mais baixa com raio maior que o da key, a rim atrás do assunto, o `data.auto_rig` e o resumo anunciam o slot, `location_m` explícita devolve `auto_rig: null` e o rig de teste é desmontado sem sobra), `configure_scene` em Cycles (mundo #202830, força 0,75, 320×180, 16 samples, fps 24, frames 1–48), warning do Workbench para samples, engine inválido, um render Cycles real de 128×72 com PNG no state dir e restauração das configurações, o régua de exposição nos dois sentidos (mundo apagado e luzes com `hide_render` → `lights: 0`, `dark: true`, realce abaixo de 0,45, resumo com o `add_light` sugerido que o teste decodifica, reemite como `add_light` de verdade, confere que cai a 45° na frente da câmera, que a luz mira o assunto do quadro (`highlight_scope` `"subject"`, `look_at` no nome) e que um assunto mais longe pede key mais forte; três luzes zeradas → o aviso fala em `suba energy` e não inventa `add_light`, e o próprio resumo nomeia `set_light` com o JSON de `energy`; mundo branco força 1 → `dark: false` sem aviso; PNG sintético separa as duas estatísticas — 2 pixels brancos entre 8 dão média 0,25 e realce 1,0, porque assunto aceso sobre fundo escuro não é quadro escuro, e um quadro todo em cinza 0,35 tem realce igual à média, porque quadro lavado não tem realce nenhum; e o realce que decide é o da caixa do assunto — PNG metade branca e metade preta com região `(0.62, 0, 1, 1)` dá realce do quadro acima de 0,45 e realce do assunto `≤ 0.05` (fundo claro não aprova assunto escuro), a região espelhada devolve o lado claro, uma região na base confere que `y` conta de baixo para cima como o quadro, uma região de 1% sem pixel amostrado devolve `None` em vez de veredito, e uma cena sem mesh na frente da câmera cai para `highlight_scope: "frame"` com `subject: null`; filme transparente com metade do quadro em alfa 0 → 0,916 com o alfa pesado, 0,5 sem pesar, e quadro todo transparente → 0,0), `set_light` na lâmpada (energy 300 → 900 W com `changes` de antes e depois e a luz aparecendo em `changed.modified`; cor `#FFE0B2 → #FF8000`, lida de volta em sRGB; sol com `angle_deg` e a energy medida em W/m²; holofote com `angle_deg` + `spot_blend`; as recusas `NOT_A_LIGHT`, `OBJECT_NOT_FOUND` e os cinco `INVALID_PARAM` — `location_m`, `size_m` no sol (aponta `angle_deg`), `spot_blend` fora do holofote (cita o tipo), `color` fora do hex e a chamada sem nada para mudar — cada uma deixando a lâmpada exatamente como estava; e o bloco `light` do digest com `kind`, `energy`, `color` e `size_m` da luz ajustada), regra de nomes com acento (`SN_Voz_Narração` aceita no `add_audio` e no material; sem prefixo, com espaço, com `/` e longo demais recusados), digest com `camera`/`render`/`world`/`audio`/`lights`, o `include` estreito (com `{"include":["camera"]}` o `total_tris` continua contando a coleção inteira e a frase diz que foram 0 os objetos listados, nunca "0 tris"; `max_objects: 1` corta a lista sem cortar a geometria contada) e o `set_transform` que não move nada (`Nada mudou: … já estava exatamente aí`, `changed` vazio, `rev` parada, luz reemitida no mesmo ponto ouvindo `Brilho e cor de uma luz são set_light`, e o mesmo comando com 0,5 m a mais saindo sem essa frase e aparecendo em `changed.modified`), `python_exec` habilitado por padrão, import bloqueado e off-switch por `MESHLOOM_DISABLE_PYTHON=1` (182 checks). No app, [`app/tests/voice.test.cjs`](../app/tests/voice.test.cjs) cobre o parse de WAV e MP3, o vetor do token v2, o SSML escapado, o catálogo Edge filtrado, a escolha e persistência do elenco, uma síntese SAPI real, o reuso da voz fixada, o resumo com o próximo `add_audio`, o gate de fala no agente e o anúncio condicional das tools; a síntese Edge real roda com `MESHLOOM_EDGE_LIVE=1`.

## 13. Implementado: rosto humano e fala

Rosto com expressão e fala é o primeiro caminho do produto que combina geometria real, shape keys, áudio e análise de fala numa única ação visível. O addon traz o busto, as poses e as chaves; o app traz a análise da fala (Rhubarb) e encadeia tudo com `add_audio`.

### 13.1 `add_face`

```json
{
  "name": "SN_Rosto",
  "target": "SN_Corpo",
  "location_m": [0, 0, 1.2],
  "rotation_deg": [0, 0, 0],
  "scale": 1,
  "skin_color": "#C08A6E",
  "lip_color": "#A9574F",
  "eye_color": "brown",
  "brows": true
}
```

- `target` é o contrato do encaixe (14.3): o corpo do `add_body head:false` em cujo pescoço o busto entra. A tool **mede o pescoço na malha do alvo** e ignora `location_m`/`scale` do pedido; `target:"none"` pede o busto solto e, sem `target`, um único corpo sem cabeça na cena é escolhido sozinho.
- O asset é o busto CC0 do Human Base Meshes (Blender Studio) em [`blender/meshloom_addon/assets/face/head_realistic.blend`](../blender/meshloom_addon/assets/face/head_realistic.blend), carregado com `bpy.data.libraries.load`; só a cabeça e as malhas de esclera e íris ficam do arquivo. O addon aplica as transformações, aplica SUBSURF nível 1 (51.965 vértices), deixa o shading suave e cria pupilas, sobrancelhas e a cavidade da boca.
- O rosto é um busto: `location_m` é a base, o busto olha para −Y e nasce na coleção `Meshloom`. `scale` é uniforme (0,2–5, padrão 1). Na escala 1 ele mede 0,370 m de altura, com o ponto mais largo — a gola dos ombros, 0,272 m de lado a lado — em 20% dessa altura e o pescoço, o mais estreito (0,114 m), em 40%. Com um `target`, `location_m` e `scale` não vêm do pedido nem do `add_body`: `_fit_face_to_body` mede o pescoço na malha do corpo e devolve a base, a escala e a rotação (14.3); o resumo diz quais números usou e o `data.fit` traz a medição. As peças filhas seguem o nome do rosto (`<nome>_Sclera_L`, `_Iris_R`, `_Pupil_L`, `_Brows`, `_MouthCavity`…), então dois rostos na mesma cena não colidem.
- 10 shape keys: `viseme_A`…`viseme_H` (bocas Preston Blair; A é boca fechada), `viseme_X` (neutra/fechada) e `blink`. Os pesos das bocas foram calibrados contra os landmarks do asset (mandíbula, lábio superior/inferior, cantos), não são expressões genéricas.
- A boca é um corte real: `_face_cut_mouth` remove as faces dentro da faixa do lábio (z≈0,6947 no espaço do asset), encaixa os vértices na linha e cria a cavidade escura. As paredes do corte recebem o material da boca pela normal (`abs(normal.z) > 0,6`), o que mantém a linha do lábio limpa com a boca fechada e o interior escuro quando ela abre — sem essa separação, a pele do canto aparecia como riscos escuros.
- Materiais: pele com as cores de pele e lábio gravadas numa camada de cor de vértice (`skin_color`/`lip_color`), boca escura, esclera, íris (cor por nome — `brown`, `hazel`, `green`, `blue`, `gray` — ou hex), pupila e sobrancelha. A pele usa `Subsurface Weight` 0,3 com `Subsurface Radius` (0,012, 0,0045, 0,0025) m e `Subsurface Scale` fixado em 1,0 — o padrão 0,05 do Blender multiplicaria o raio por vigenta e derrubaria a difusão para meio milímetro, e a pele continuaria plana. Esclera, íris e pupila recebem `Coat Weight` 1 com `Coat Roughness` 0,03 (o verniz do olho); a cavidade da boca fica com `Specular IOR Level` 0. Os nomes dos sockets são resolvidos por `_set_node_input` com aliases (`Subsurface Weight`/`Subsurface`, `Specular IOR Level`/`Specular`) para o mesmo código valer no Blender 4.x e 5.x. O resultado devolve `parts`, `shape_keys`, `vertices`, `tris`, `dimensions_m`, `mouth` (`cut_faces`, `snapped_vertices`) e `blink_vertices`.
- Erros: `OBJECT_EXISTS` para nome repetido, `INVALID_PARAM` para hex/escala/olho/brows inválidos, `ASSET_MISSING`/`ASSET_INVALID` quando o asset embutido falta ou está diferente, com hint de reinstalar o addon. Do encaixe: `HEAD_EXISTS` se o `target` já tem crânio medido (duas cabeças no mesmo pescoço), `NECK_NOT_FOUND` se a malha do `target` não tem toco de pescoço (caixa, esfera, busto inteiro — os guardas estão em 14.3) e `FACE_NOT_FITTED` se há mais de um corpo sem cabeça e a base pedida não bate com nenhum; as três recusam antes de criar objeto, então não sobra rosto na cena. O `HEAD_EXISTS` não se limita a descrever o conserto: `_head_exists_error` mede a altura, a posição e a rotação do corpo recusado, escolhe um nome livre e devolve no hint o `add_body {"head":false, "height_m":…, "location_m":…, "rotation_deg":…}` pronto para copiar com o `add_face {"target":"<novo>"}` correspondente (e, quando a altura cai fora da faixa que `add_body` aceita, volta a prosa de sempre: estilizar o crânio liso que já está aí). Medido ao vivo em 2026-11-05: sem o redo pronto o agente refazia o corpo por chute, e cada corpo errado chamado de novo custava um `HEAD_EXISTS` antes do acerto.
- O resultado devolve `crown_m` (topo do crânio no mundo, do `world_bounds` do busto) e `fit` — `null` no busto solto, senão `target`, `location_m`, `scale`, `height_m`, `crown_m`, `neck_open_m` (a abertura medida), `shoulder_m` (a banda mais larga da silhueta do corpo) e `rotation_deg`. É o que a UI e o agente conferem: `fit.target` diz em qual corpo encaixou e `crown_m` deve bater na altura que o `add_body` prometeu.

### 13.2 `set_face_pose`

```json
{ "object": "SN_Rosto", "visemes": { "D": 1.0, "X": 0 }, "blink": 0, "reset": true, "frame": 12, "action_name": "SN_Rosto_Expressao" }
```

- `visemes` aceita letras A–H e X com peso 0–1 (também aceita a forma `viseme_D`); `blink` é 0–1; `reset` zera visemes e blink antes de aplicar a pose. Sem `frame` a pose só fica no estado atual; com `frame` todas as 10 chaves são gravadas na mesma ação (shape-key action), com `interpolation` (padrão `LINEAR`) e `action_name` opcional (`SN_*`).
- `action_name` sem `frame` é recusado: pose sem chave não cria ação. Ação de outro rosto com o mesmo nome retorna `ACTION_EXISTS`.
- É a tool de expressão e bocas isoladas; para fala com muitos cues o caminho é `lip_sync_face`/`lip_sync`.

### 13.3 `lip_sync_face`

```json
{
  "object": "SN_Rosto",
  "cues": [
    { "start_s": 0.0, "end_s": 0.12, "viseme": "H" },
    { "start_s": 0.12, "end_s": 0.28, "viseme": "C" }
  ],
  "frame_start": 1,
  "fps": 24,
  "interpolation": "LINEAR"
}
```

- Converte cada cue (`start_s`, `end_s`, viseme A–H/X, `weight` opcional) em frames com `frame_start + round(segundos × fps)`; cues sobrepostas, invertidas ou com menos de um frame retornam `INVALID_PARAM`. `fps` omitido usa o fps da cena.
- Semântica das curvas: o viseme do cue é segurado com o peso cheio do início até o frame anterior ao fim, fecha no frame final e zera os demais visemes em cada chave. Antes de um cue que começa depois de uma pausa (ou antes do primeiro cue quando ele não começa no frame 1), a tool grava um zero no frame anterior — sem isso a curva do próximo viseme interpolava desde a última vez em que apareceu e misturava bocas nos cues alheios. O meio do cue fica em peso 1,0, não em rampa.
- A ação é shape-key action do rosto: `action_name` opcional, senão `<nome>_Talk` único; chamadas com o mesmo nome somam chaves. O resultado devolve `cues`, `fps`, `action`, `action_range`, `frames`, `interpolation`, `suggested_frame` e `suggested_viseme` (o frame do cue de mandíbula mais aberta, no meio do hold, para renderizar a boca aberta), `blink_frames` e o diff; o resumo cita o frame sugerido e quantas piscadas gravou.
- Piscadas: por padrão a mesma ação recebe chaves no `blink` a cada ~3 s dentro do intervalo falado — 0 → 1 em `max(1, round(0,06 × fps))` frames e 1 → 0 em `max(1, round(0,07 × fps))`, o que dura 130 ms a 24 fps. `blink: false` desliga e `blink_every_s` (1–10) muda o ritmo; o passo nunca é menor que fechar + abrir + 1 frame. Antes de gravar uma piscada o tool compara o frame do olho fechado com o `suggested_frame` e empurra a piscada para o próximo ciclo quando ela cairia ali: o retrato que o agente renderiza é o frame herói da fala e sair de olho fechado faria o rosto parecer morto. Por isso `blink` e `blink_every_s` também entram na allowlist de `_reject_unknown`.
- A cena não é esticada pela fala (diferente de `add_audio`); use `set_frame`/`add_audio` para o fim da timeline coincidir com o áudio.

### 13.4 `inspect_face`

Leitura barata (L0): shape keys e valores atuais, visemes presentes, blink, vértices, tris, peças filhas, a ação de fala com faixa (`action`, `action_range`) e o `framing` da câmera ativa (`camera`, `distance_m`, `mouth_uv`, `mouth_in_frame`, `face_height_fraction`, `facing`, `frontal`). `frontal` é o que pega a câmera de topo: `facing` é o produto escalar entre a direção que o rosto olha (`-Y` local) e a direção boca→câmera, e o resumo manda refazer o enquadro com `add_camera {"portrait_of": …}` quando a boca está fora do quadro, vista de topo/costas ou quando o rosto ocupa menos de 25% da altura. É como o agente confere a animação depois de `lip_sync_face` e como a UI mostra o estado do rosto.

### 13.5 `lip_sync` (app)

```json
{ "object": "SN_Rosto", "audio": "C:/Users/<user>/.meshloom/audio/voice-…mp3", "frame_start": 1, "fps": 24 }
```

- Tool de app ([`app/electron/lip.cjs`](../app/electron/lip.cjs) + [`rhubarb.cjs`](../app/electron/rhubarb.cjs)): valida `object`/`audio`/`frame_start`/`fps`/`action_name`/`blink`/`blink_every_s` (booleano e 1–10, respectivamente; omitido não chega a enviar, o addon decide), decodifica o MP3 do Edge para WAV PCM 16-bit mono com `mpg123-decoder` (WAV entra direto), roda o Rhubarb 1.14.0 embutido (`-f json -r phonetic --extendedShapes GHX`, timeout de 120 s, áudio até 40 MB), valida os cues (1–2000, tempos crescentes, visemes A–H/X) e chama `lip_sync_face` com os cues em frames, `interpolation: LINEAR` e o `frame_start` informado. O offset de frames é aplicado uma única vez.
- O Rhubarb vive em `~/.meshloom/programas/rhubarb/`, baixado pelo app (MIT; `res/sphinx` com o modelo acústico en-US e o dicionário). `MESHLOOM_RHUBARB_DIR` troca o diretório do binário. O modo de análise é `phonetic` com as formas estendidas GHX porque o rosto tem visemes A–H (A é boca fechada).
- Erros: `LIP_SYNC_UNAVAILABLE` sem binário/conexão, `LIP_SYNC_FAILED` para áudio sem fala, MP3 indecifrável, Rhubarb com erro ou cues inválidos, `INVALID_PARAM` para formato, tamanho e path. O resumo e o `data` repassam o `suggested_frame`/`suggested_viseme` e o `blink_frames` do addon e dizem o próximo passo no frame certo (`set_frame {"frame":N}` + `render_camera`); sem frame sugerido o passo pedido é câmera, `add_light` e render.
- Medição real: 6,6 s de fala Edge → 41 cues em 864 ms, 865 ms no total, ação `SN_Rosto_Talk` em frames 1–159 a 24 fps com 9 curvas LINEAR (os nove visemes `viseme_A`…`viseme_H` + `viseme_X`; a curva do `blink` só aparece quando a fala é longa o bastante para caber uma piscada no intervalo).

### 13.6 Digest e testes

O `scene_digest` expõe por objeto `shape_keys` (quantidade sem a Basis), `shape_key_action` e a faixa da ação; o agente usa isso para saber se o rosto já tem fala. O prompt recebe a seção **ROSTO HUMANO E FALA** com a cadeia `list_voices → generate_voice → lip_sync → add_audio`, fps coerente e divisão de falas longas em trechos de até 600 caracteres.

[`blender/tests/test_face.py`](../blender/tests/test_face.py) (145 checks, `RESULT PASS`) cobre o asset, corte da boca, peças, materiais (pele com `Subsurface Weight`/`Radius`/`Scale` e boca sem specular, esclera com `Coat`), poses com e sem chave, hold no meio do cue, pausa (boca fechada), `suggested_frame` do `lip_sync_face`, as piscadas automáticas (contagem padrão, `blink_every_s`, `blink=false`, a curva na ação, olho fechado no meio da piscada e nunca no frame herói), retrato `portrait_of` (posição frontal, lente, boca no quadro e `frontal` na inspeção, câmera de topo pega pela inspeção), o encaixe medido de 14.3.1 (base e escala batendo com `face_base_m`/`face_scale` a menos de 1 mm num corpo deslocado em x=3, `crown_m` = 1,75, `neck_open_m` = 1,505, corpo girado 90° herdando a rotação e fechando em 1,70, o `location_m [0,0,0,37]` vencido pela malha, `target:"none"` obedecendo a posição pedida, `HEAD_EXISTS`, `FACE_NOT_FITTED` com dois corpos — e a base que bate num deles sendo escolhida sozinha — e `NECK_NOT_FOUND` no cubo e na esfera), o `add_body` pronto que o `HEAD_EXISTS` devolve no hint — `"head": false` com a altura medida 1,75, o `location_m [12.0, 0.0, 0.0]` e o `rotation_deg` do corpo recusado, um nome ainda livre na cena e o `add_face {"target":"<esse nome>"}` que o segue, além da saída estilizada ("crânio liso") — e, com um `add_hair` montado sobre o corpo recusado, a receita `meshloom_hair` gravada no fio, o `add_hair` do redo com os números dela (`length_m 0,62`, `strands 18`, `part "left"`, `color #8A5A2B`) apontando para o nome que o próprio hint deu ao busto novo, o `delete_object` que libera esse nome, e o resumo do `delete_object` no corpo devolvendo a mesma receita sem apagar o cabelo —, as recusas que não deixam objeto órfão, ação nomeada, digest e erros (`NOT_FACE`, `OBJECT_EXISTS`, `INVALID_PARAM`). [`app/tests/lip.test.cjs`](../app/tests/lip.test.cjs) (28 testes) cobre conversão de segundos para frames, colapso de cues sub-frame, sucesso e falha do `callBlender`, defaults, passagem do `suggested_frame` e do `blink_frames` para o resumo, o repasse e a validação de `blink`/`blink_every_s`, WAV PCM 16-bit (RIFF/canais/mixdown), schemas espelhados, gate de disponibilidade (Rhubarb presente), os gates de `inspect_face`, do render na boca aberta e do render escuro (inclusive "sem medição" ≠ brilho 0 e o pedido de cena escura), o prompt do rig de três pontos (criar `SN_Key`/`SN_Fill`/`SN_Rim` sem `location_m`, o slot devolvido no `data`, o aviso de que repetir o ponto empilha, os três papéis casando a régua de nomes e o papel nu `key` continuando inválido), o schema e o bloco condicional de `set_light` — que só aparece no prompt quando o addon anuncia a tool — e a lâmpada no estado vivo (`luz area: 900 W, cor #FFE0B2, mancha 1.5 m`, sol em W/m², mesh sem a linha de luz); a análise Rhubarb real roda com `MESHLOOM_LIP_LIVE=1` e `MESHLOOM_LIP_AUDIO=<arquivo>`.

## 14. Implementado: corpo humano (`add_body`)

Gente no Meshloom é uma malha contínua, não uma pilha de primitivas. `add_body` monta o bípede com o modificador SKIN a partir de juntas em fração da altura total, congela a pilha de modificadores numa malha só e renormaliza o Z para a altura pedida; o `add_face` entra no pescoço que ele **mede** nessa malha (14.3.1).

### 14.1 Chamar

```json
{
  "name": "SN_Corpo_1",
  "height_m": 1.75,
  "location_m": [0, 0, 0],
  "rotation_deg": [0, 0, 90],
  "head": false,
  "skin_color": "#E0B8A8",
  "subdivision": 1
}
```

- `height_m` (0,30–2,60, padrão 1,75) é a altura anatômica total — do chão ao **topo da cabeça** — mesmo com `head:false`; `location_m` é o ponto do chão onde a sola pisa; a frente do corpo é −Y, como em `add_face`, e a orientação se faz com `rotation_deg` da própria tool (um `set_transform` depois gira em torno do pivot e desloca a sola). `parent` aceita um objeto da coleção `Meshloom`.
- `head:true` (padrão) fecha o corpo com um crânio liso — 25 juntas, personagem estilizado; `head:false` deixa o pescoço aberto em 0,860·`height_m` — 23 juntas — para receber o busto de `add_face`. O resumo do corpo sem cabeça emite o passo já no formato do encaixe (`add_face {"target":"SN_Corpo"}`) e cita a base e a escala que a medição daquele corpo devolve — hoje 1,391 m e 1,107 num de 1,8 m. `head:true` + `add_face` não é mais um aviso no texto: o `add_face` recusa com `HEAD_EXISTS` (14.3.1).
- `subdivision` 0–2 (padrão 1) é o nível de SUBSURF aplicado antes de `_bake_modifier_stack` congelar tudo com `bpy.data.meshes.new_from_object` (malha avaliada pelo depsgraph, sem operator): 290 faces / 568 tris em 0 e 4592 faces / 9184 tris em 1 (`head:true`; com `head:false` são 4464 / 8928, porque o crânio é o topo fechado). O corpo de 1,75 m mede 0,4939 × 0,2484 × 1,75 m.
- Pele: o material é o `SN_Mat_Pele` **compartilhado** com `add_face`, criado por `create_material {"preset": "skin"}` na primeira chamada; `skin_color` (hex sRGB, padrão `#E0B8A8`) só vale quando o material ainda não existe. A malha inteira sai com `use_smooth = True`.
- Erros: `INVALID_PARAM` para nome fora de `SN_*`, altura fora de 0,30–2,60, `head` não booleano, hex inválido, `subdivision` > 2 e argumento desconhecido; `OBJECT_EXISTS` para nome repetido; `OBJECT_NOT_FOUND` para `parent` inexistente; `UNSUPPORTED` se a pilha não gerar faces. Toda falha desfaz o objeto e a malha criados no mesmo passo (nada órfão).

### 14.2 Altura exata, com `use_limit_surface = False`

Catmull-Clark encolhe a malha em direção ao casco: medido com o limite ligado, 1,75 m pedido gerava 1,697 m com os pés 2 cm acima do chão — o personagem saía nanico e flotando. Duas coisas fecham a conta:

- o SUBSURF recebe `use_limit_surface = False`;
- a malha congelada é renormalizada em Z por `z_floor`/`scale_z`, de modo que a sola fica em z local 0 e o topo no vão pedido — `target_span = height_m` com cabeça, `0,860 · height_m` sem cabeça.

Consequência medida: a normalização desloca ~1,6% as frações internas, então landmark que vira **posição de outro objeto** é lido no espaço final (`final_point`), e os que só descrevem a anatomia vêm do espaço das juntas (`world_point`). Por isso `face_base_m` e `top_m` saem da malha normalizada, e `hips_m`, `chest_m`, `neck_top_m` e os punhos, das juntas.

### 14.3 `landmarks_m` e o encaixe do rosto

A tool devolve `landmarks_m` (`hips_m`, `chest_m`, `neck_top_m`, `top_m`, `face_base_m`, `wrist_L_m`, `wrist_R_m`) em metros do mundo e `face_scale`.

- O busto de `add_face` mede 0,370 m na escala 1 (ponta a ponta, `location_m` é a base), o ponto mais largo dele é a gola dos ombros — 0,272 m de lado a lado, em 20% da própria altura — e o pescoço, o mais estreito (0,114 m), está em 40%.
- `BODY_FACE_FRACTION = 0,7725` é a fração da altura do corpo que pousa essa gola na linha dos ombros (0,824·`height_m`) e `BODY_FACE_SCALE = (1 − 0,7725) / 0,37 = 0,6149` é o que fecha o crânio em `height_m`: `face_scale = round(height_m · 0,6149, 3)`.
- Medido: `add_body head:false height_m:1.8` devolve `face_base_m` z = 1,391 e `face_scale` 1,107, com o pescoço terminando em 1,548; o par passado a `add_face` num corpo de 1,75 m fecha o crânio em 1,7505 (prometido 1,75) e a gola cai em 1,4315 — `BODY_FACE_COLLAR_FRACTION`·altura — contra a linha dos ombros em 0,824·altura = 1,4420, 10,5 mm abaixo, dentro dos 20 mm do check. Sem o par o busto flutua acima do pescoço ou afunda no tronco — e é por isso que, desde 14.3.1, quem monta o par é a própria tool, a partir da malha.

### 14.3.1 O pescoço é medido na malha (`_measure_neck`)

Desde 2026-11-05 o par acima deixou de ser trabalho de quem chama. Num turno ao vivo, um corpo de 1,75 m recebeu `add_face {"location_m":[0,0,0,37]}` — um número inventado — e o rosto ficou encaixado na virilha; o turno fechou dizendo "completo". O `add_face` agora faz com o pescoço o que o `add_hair` já fazia com o crânio: **mede na malha do alvo** e usa o que mediu.

- `_measure_neck(obj)` fatia os vértices **locais** em 64 bandas em Z (mesma travessia inversa de `_measure_skull`, em [`tools.py`](../blender/meshloom_addon/tools.py)) e toma a silhueta de cada banda como `half_x + half_y`, com ≥ 4 vértices para contar. A abertura do pescoço é a última banda viva no topo; descendo a partir dela, a linha dos ombros é a banda mais larga antes do primeiro recuo maior que `max(0,004; 0,035·largura)`. Em coordenadas locais, a escala e a rotação do objeto já estão dentro da conta.
- Oito recusas saem de `_measure_neck`, todas como `NECK_NOT_FOUND` e cada uma com o número na mensagem: menos de 64 vértices (medido: um cubo → "a malha tem 8 vértices"), altura total < 0,05 m, nenhuma banda com 4 vértices, abertura sem largura, silhueta que não alarga nada abaixo da abertura, `ombro < 1,25·pescoço` (não há pescoço mais estreito que o ombro), `abertura − ombro > 0,30·altura` (medido: uma esfera de 1 m → "o ombro está a 0,492 m abaixo da abertura de um corpo de 1 m: isso é uma bola, não um pescoço") e menos de 0,25 m do pé à abertura. Essa última é o chão do `add_body`: `height_m` mínimo 0,30 dá abertura em 0,258 m, e um toco de malha menor que isso não é bípede nenhum. Os dois guardas de proporção (e o de 0,25 m) existem porque `_headless_bodies()` percorre **toda** a coleção `Meshloom` atrás de corpos sem cabeça quando o `target` é omitido: sem eles, uma bola de 1 m ou uma peça do rosto entraria na lista de candidatos.
- `_fit_face_to_body(obj)` primeiro chama `_measure_skull` — crânio no alvo é `HEAD_EXISTS`, porque `add_face` por cima faria a segunda cabeça que este fixo existia para evitar — e depois converte a medição nas frações anatômicas: `height = (z_open − z_floor) / 0,860`, `base = z_floor + 0,7725·height`, `scale = 0,6149·height·(escala z do objeto)`, centro no baricentro das bandas do pescoço. `location_m`, `crown_m`, `neck_open_m` e `shoulder_m` saem de `matrix_world`, então um corpo deslocado ou girado encaixa no lugar certo.
- O `HEAD_EXISTS` sai de `_head_exists_error(obj, skull)`, que aproveita a própria medição para devolver o conserto pronto: `dimensions.z` e `matrix_world` do corpo recusado viram `height_m`, `location_m` e `rotation_deg` no `add_body {"head":false}` do hint, com um nome livre (`_unique_name`) e o `add_face {"target":"<novo>","name":"<cabeça>"}` que o segue — o `name` do busto é sugerido justamente para o passo seguinte ter um alvo concreto. Quando o corpo recusado tem cabelo, a corrente não para no `add_face`: `_hairs_of` lê a receita que o `add_hair` gravou no objeto (15.7) e o hint emparelha `delete_object` do fio com o `add_hair` refeito na cabeça nova. Só quando a altura cai fora de `BODY_MIN_HEIGHT`/`BODY_MAX_HEIGHT` (0,30–2,60 m) o hint volta a ser prosa — estilizar o crânio liso que já está aí — porque nesse caso o `add_body` recusaria o número medido.
- Medido na suíte: `add_face {"target":"SN_Corpo_Encaixe"}` num corpo de 1,75 m em x = 3 devolve base 1,3519 — o `face_base_m` do próprio `add_body`, a menos de 1 mm — e escala 1,076, o `face_scale`; a abertura medida cai em 1,505 (= 0,860·1,75) e o `crown_m` em 1,75 (malha avaliada: 1,7505). Um corpo de 1,70 m girado 90° em Z herda a rotação e fecha o crânio em 1,7004. Sem `target` e com um corpo só, a mesma medição vence o `location_m [0,0,0,37]` do pedido e o resumo avisa "O location_m/scale do pedido não foram usados".
- Ambiguidade não é adivinhação: com dois ou mais corpos sem cabeça e `target` omitido, a base pedida é comparada com cada medição (`_face_fits`, 2 cm e 3 %) — uma bate, escolha; nenhuma bate, `FACE_NOT_FITTED` com a lista de `add_face {"target":"…"}` possíveis. `target:"none"` é o busto solto legítimo (1,2 m com escala 0,8 fecha o crânio em 1,496, como o pedido).

### 14.4 Pés, braços e o rig

- O tornozelo bifurca em `heel` (+Y) e `toe` (−Y), os dois com raio vertical pequeno, então a sola apoia horizontal — sem isso o pé saía em ponta de bailarina. O teste mede vértices abaixo de z 0,02 com y > 0,02 e y < −0,10.
- A cadeia do braço (ombro 0,092 → cotovelo 0,104 → punho 0,112 → mão 0,114 em X, raios ≤ 0,040) cabe dentro do deltoide sem atravessar o tronco e fecha a largura total em 0,4939 m para 1,75 m de altura.
- Rig: `add_armature {"object": "<corpo>", "height_m": <o mesmo height_m>}`. `height_m` da armadura é ancorado no chão e mede a altura anatômica, então num corpo sem cabeça os ossos ainda sobem até o topo que o `add_face` completa. Depois `bind_armature {"objects": ["<corpo>"], "mode": "auto"}` — e o `add_face` fica fora do bind, porque anima por shape keys.

### 14.5 App: gate, roteamento e prompt

- `TIMEOUTS.add_body = 60 000` ms e `TIMEOUTS.add_hair = 60 000` ms em [`agent.cjs`](../app/electron/agent.cjs); os schemas espelhados estão em [`toolschemas.cjs`](../app/electron/toolschemas.cjs).
- `missingSteps`: `wantsPerson` (`personagem`, `gente`, `humano`, `homem`, `mulher`, `menino/a`, `criança`, `corpo`, `pessoa`) com `add_body` anunciado e nenhum `SN_Corpo*` nem malha com `SN_Mat_Pele` na cena abre a lacuna "criar o corpo com add_body … nunca empilhe cubos e esferas". A lacuna de **rosto** é calculada sobre a mesma lista de corpos: havendo um `SN_Corpo*` sem cabeça na cena, o gap pede `add_face {"target":"<corpo>"}` — nunca `location_m` — e sem corpo nenhum pede o busto na frase antiga. `wantsPerson && wantsAnimation` também liga o gate de rig, então "anime o personagem" cobra `add_armature`/`bind_armature`/`pose_bone` e nunca `keyframe_object`. `wantsHair` (`cabelo`, `mecha`, `madeixa`, `cachead*`, `franja`, `coque`, `hair` como palavra) com `add_hair` anunciado abre "criar o cabelo com add_hair {"target":"<alvo>"}" **somente** quando já existe na cena uma malha de cabeça (`SN_Corpo*`, `SN_Face*` ou malha com `SN_Mat_Pele`) — sem alvo não se cobra cabelo, e um `SN_Cabelo*` ou malha com `SN_Mat_Cabelo` fecha a lacuna.
- `TOOL_INTENTS` roteia tool inventada: as de rosto (`face`, `rosto`, `boca`, `lábio`, `viseme`, `busto`) caem em `add_face` com o socket do corpo no hint, as de cabelo (`cabelo`, `mecha`, `madeixa`, `cacheado`, `ondulado`, `franja`, `coque`, `hair`) caem em `add_hair` antes de qualquer outra, e as de gente (`create_human`, `add_personagem`, `build_avatar`) caem em `add_body`. Antes as duas esbarravam no intent genérico de `add_primitive` — a pilha de cubos que o pedido reclamava. Osso continua em `pose_bone`, que vem antes na lista.
- Prompt: a seção **PERSONAGEM HUMANO** só entra com `add_body` no catálogo anunciado — gente é `add_body` + `add_face`; altura/chão/−Y; o pescoço aberto de `head:false` e o `add_face {"target":"<corpo>"}` que encaixa nele, com a frase "Não mande números chutados" e o caso real de 2026-11-04 (um `z=0,37` inventado enfiou a cara na virilha de um corpo de 1,75 m e o turno fechou dizendo "completo"); `head:true` + `add_face` = `HEAD_EXISTS`, e a saída é refazer o `add_body` com `head:false` seguindo a corrente que a recusa devolve pronta — corpo, busto e, se havia cabelo, o `add_hair` na cabeça nova — sem mover rosto nem cabelo à mão e sem deixar mecha solta na cena; rig com o mesmo `height_m` e sem o rosto no bind; e o que `add_body` não faz (armadura, roupa larga, criatura não humana) vem de `find_model` + `import_model`. A de rosto (**ROSTO HUMANO E FALA**) corrige a altura do busto para 0,37 m com a gola em 20% e ensina o `target` (corpo) e o `"none"` (busto solto). A de cabelo (**CABELO**, seção 15) só entra com `add_hair` anunciado; sem ela, a linha de roupa do **PERSONAGEM HUMANO** diz que o addon não anunciou a tool de cabelo, em vez de mandar esferar a cabeça.
- A receita de plano (`buildPlanRecipe`) e a etiqueta de atividade do `add_face` também mudaram: o passo de rosto é `{"target": "<nome do corpo sem cabeça>"}`, com a nota "com target a base e a escala saem da malha do corpo, nunca de chute de altura", e a linha do thread diz "Criando o rosto … encaixado em SN_Corpo".

### 14.6 O que cerca o corpo: material, luz e a barreira do catálogo

- **Pele é preset, cabelo é malha.** `add_body` e `add_face` usam o `SN_Mat_Pele` criado por `create_material {"preset": "skin"}` (subsurface 0,28 com raio em metros e poros procedurais). O preset `hair` (anisotropia 0,6, coat 0,35, mechas em wave) continua existindo, mas quem o aplica é o `add_hair` na casca de cabelo — o agente não precisa criar material de cabelo antes (seção 15). Os valores estão em [5.7](#57-create_material).
- **Luz em três pontos sem empilhar.** Com `add_light` no catálogo, o agente cria `SN_Key`, `SN_Fill` e `SN_Rim` **sem `location_m`** e cada chamada cai no próximo slot do rig (ver [12.2](#122-add_light)); o prompt diz isso explicitamente ("Luz em 3 pontos: crie SN_Key, SN_Fill e SN_Rim SEM location_m") porque as três luzes do agente saíam todas no mesmo `(2, −2, 1,75)` e um rosto iluminado de um único ponto sai chato. Os papéis do rig são nomes `SN_*` válidos de propósito: até 2026-11-05 o texto mostrava `key`/`fill`/`rim` e o agente copiava o papel nu para `name`, levando `INVALID_PARAM`.
- **Quadro escuro se conserta com `set_light`, não com a quarta luz.** O aviso de `render_camera` (realce do assunto abaixo de 0,45) nomeia a tool e o argumento — `set_light {"object":"SN_Key","energy":600}` — e o prompt só entra com essa linha quando o addon anuncia `set_light` (12.2.1). Sem ela, o mesmo conselho gerou 6 `INVALID_PARAM` de `set_transform` com `energy` e 13 `OBJECT_EXISTS` de `add_light` repetido num turno que terminou em realce 0,373.
- **O catálogo CC0 não tem gente, e a busca barra antes da rede.** `tokenizeQuery` traduz o termo do português para inglês e `humanTerms` compara com um conjunto de 29 palavras (`pele`/`skin`, `cabelo`/`hair`, `humano`, `pessoa`, `personagem`, `character`, `rosto`/`face`, `mulher`, `homem`, `menina`, `crianca`, `bebe`, `anatomia`…). Se qualquer token bater, `find_texture` e `find_model` respondem `CATALOG_HAS_NO_HUMAN_ASSET` sem tocar na rede — o hint manda montar o corpo com `add_body`, o rosto com `add_face`, o cabelo com `add_hair` e a pele com `create_material` preset `skin`, e proíbe expressamente importar madeira, pedra ou animal no lugar de gente. `rankTextures`/`rankModels` devolvem `[]` pelos mesmos tokens, então nem uma chamada direta ao catálogo aceita o assunto.
- A comparação é **por palavra, nunca por substring**: `matchesToken` corta `WoodenChair_01` em CamelCase/snake_case, desconta plural (`stem`) e dá 2 para palavra igual, 1 para começo de palavra (mínimo 4 letras). Foi isso que parou o "pele" que casava com a madeira **sapele** e o "hair" que casava com **chair** — o agente descia textura de madeira para um rosto.

### 14.7 Testes

[`blender/tests/test_body.py`](../blender/tests/test_body.py) (64 checks, `RESULT PASS`) cobre malha contínua sem primitivas soltas, altura preservada em 1,75, sola no ponto informado, `head:false` terminando em 0,860·altura com `face_base_m`/`face_scale` coerentes (o busto sugerido fecha na altura anatômica e a gola pousa na linha dos ombros), os três números do `_measure_skull` no corpo de produção — vale do pescoço em 1,5586, altura da calota em 0,0957 e calota mais alta que larga —, a sugestão no formato `add_face {"target":"SN_Corpo_Sem_Cabeca"}` com a base e a escala medidas citadas no resumo, pescoço entre peito e topo, ombro dentro do deltoide, `rotation_deg` [0,0,90] girando o braço para +Y com o punho no lugar certo, calcanhar e ponta apoiando no chão, `subdivision` 0, material `SN_Mat_Pele` no digest, `landmarks_m` deslocados junto com `location_m`, os sete erros — nenhum deles deixando objeto órfão — e o anúncio no `HANDLERS`/`MUTATING`/manifest. [`app/tests/character.test.cjs`](../app/tests/character.test.cjs) (21 testes) cobre o schema de `add_body`, o de `add_hair` (required, faixas, enum da partição, hex da cor) e o texto de `add_face` (0,37 m, gola, `target` com `"none"` do busto solto, "Só vale sem encaixe" no `location_m`/`scale`, "mede o pescoço" e `HEAD_EXISTS` na descrição), as lacunas de gente com e sem corpo — a de rosto pedindo `add_face {"target":"SN_Corpo"}` quando já há corpo sem cabeça na cena —, com pele, com cubos no lugar, sem o addon de corpo, a de cabelo com alvo, com cabelo na cena, sem `add_hair` e sem cabeça, personagem animado pedindo ossos em vez de keyframe, o prompt com `add_body`, com `add_hair`, sem `add_hair` e sem `add_body`, e as tools inventadas de gente, rosto, cabelo e osso. O material humano é medido em [`blender/tests/test_materials.py`](../blender/tests/test_materials.py) (51 checks, `RESULT PASS`): preset `skin` com `Subsurface Weight` 0,28, `Radius` `(0,014, 0,005, 0,003)` e `Scale` 1, Base Color e Roughness **ligadas** por mix/map range, os dois ruídos de mancha e poro, bump em 0,0012 m e o resumo "pele procedural"; preset `hair` com anisotropia acima de 0,5, coat acima de 0,3, wave de fios e "cabelo procedural"; `custom` com `subsurface` explícito; e uma textura de imagem que continua mandando na cor sem o detalhe procedural por cima. A barreira do catálogo está em [`app/tests/textures.test.cjs`](../app/tests/textures.test.cjs) (`matchesToken` devolvendo 0 para `skin`×`sapele` e `chair`×`armchair`, 2 para `wood`×`woods` e 1 para `wood`×`wooden`; `humanTerms` de "pele humana" → `['skin','humana']`, "cabelo cacheado" → `['hair']`, "cadeira de madeira" → `[]`; `rankTextures` vazio para consulta de gente enquanto `madeira` ainda acha a madeira sapele; e `find_texture` recusando com `CATALOG_HAS_NO_HUMAN_ASSET`, citando `termo: skin, humana`, apontando `"preset":"skin"` e `add_hair` no hint e deixando a lista de URLs chamada **vazia**, com um `fetchImpl` que registraria qualquer URL) e em [`app/tests/models.test.cjs`](../app/tests/models.test.cjs) (`rankModels` vazio para "cabeça humana realistic head" e `find_model` recusando "corpo humano feminino" com hint de `add_face`/`add_body`/`add_hair`/`preset "skin"`, também sem nenhuma URL chamada). O rig de três pontos é ensaiado no addon (12.2/12.6) e coberto no prompt por [`app/tests/lip.test.cjs`](../app/tests/lip.test.cjs).

## 15. Implementado: cabelo (`add_hair`)

Cabelo no Meshloom é uma casca contínua assentada sobre o crânio **medido** na malha do alvo, com o material anisotrópico do preset `hair` já montado. Não existia tool de cabelo: num turno ao vivo que pedia 1,2 m de cabelo escuro ondulado, o agente chamava `add_face` (ok), recebia `OBJECT_EXISTS`, chamava `delete_object` e recomeçava — o laço de criação repetida que o freio da [arquitetura 8.5](01-architecture.md#85-cortes-de-turno-que-já-existem) derruba só parou de verdade quando ele ganhou `add_hair`, porque aí deixou de haver motivo para o passo se repetir. É a única resposta a cabelo, mecha, madeixa, franja, coque, cacheado: `add_body` e `add_face` não criam fio nenhum e esfera achatada em cima da cabeça não é cabelo.

### 15.1 Chamar

```json
{
  "target": "SN_Corpo",
  "length_m": 1.2,
  "coverage": 0.9,
  "volume": 0.35,
  "curl": 0.6,
  "strands": 34,
  "part": "left",
  "color": "#2A2118"
}
```

- `target` (obrigatório) é o objeto que tem a cabeça — o corpo do `add_body` com `head:true` ou o busto do `add_face`. A tool não faz cópia nem esconde o alvo; o cabelo nasce filho dele.
- `length_m` (0–1,60, padrão 0,30) é contado do **topo da cabeça** até a ponta da mecha, não do couro cabeludo para baixo: é assim que se descreve um comprimento ("até o ombro" ≈ 0,45, "na cintura" ≈ 1,2) e é o que se confere no render. Medido no corpo de 1,75 m: com 0,30 pedidos a ponta fica em 1,459 m (queda de 0,291), `length_m: 0` desce 0,1542 (calota) e `0,9` desce 0,9975.
- `coverage` (0,35–1, padrão 0,85) é a linha do cabelo; `volume` (0–1, 0,15) o quanto a massa sai do crânio, de rente a afro; `curl` (0–1, 0,25) a onda mecha a mecha; `strands` (6–60, 26) as mechas ao redor da cabeça; `part` `"center"`, `"left"` ou `"right"`, a risca; `color` hex sRGB, padrão `#2A2118` (castanho escuro).
- `name` segue `SN_*` e o padrão é `SN_Cabelo` único. Um `OBJECT_EXISTS` **nesse nome** não é sinal para apagar o rosto — o resumo manda `delete_object` no cabelo e chamar de novo, e o prompt repete a regra.
- Erros: `INVALID_PARAM` para `target` ausente ou vazio, argumento desconhecido, nome fora de `SN_*`, `length_m` > 1,60, `coverage`/`volume`/`curl` fora de faixa, `strands` fora de 6–60, `part` inválido e `color` que não é `#RRGGBB`; `OBJECT_NOT_FOUND` para alvo inexistente; `OBJECT_EXISTS` para nome repetido; `UNSUPPORTED` para alvo que não é malha (câmera, luz, armadura) e para o caso extremo em que a casca não gera faces; `HEAD_NOT_FOUND` quando a malha não tem crânio para casar. Toda recusa desfaz o objeto e o material criados no mesmo passo — nada órfão.

### 15.2 A cabeça é medida na malha, não chutada

`_measure_skull` trabalha em coordenadas **locais** do alvo, então escala e rotação do objeto já estão dentro da conta — é isso que faz o mesmo código valer para o corpo de `add_body`, para o busto de `add_face` colocado em `face_scale` qualquer e para uma malha importada. São 64 bandas em Z; cada banda guarda meia-largura em X, meia-largura em Y e contagem de vértices, e a silhueta é `half_x + half_y`.

- **O pescoço é o vale, descendo da calota.** Da banda mais alta para baixo a silhueta alarga até a bochecha, afina no pescoço e volta a alargar no ombro; o vale desse percurso é a base da cabeça. Duas regras ingênuas já falharam: o ponto mais estreito do busto inteiro é a **cintura**, e o mínimo acima do ombro é a **calota**, mais fina que o pescoço. O passeio começa no topo e, enquanto não acha vale, só aceita um candidato quando a largura cai mais que `jump(v) = max(0,004; 0,035·v)` do maior valor visto; **achado o vale a descida passa a ser monotônica** — qualquer banda mais baixa que o fundo (0,5 mm de folga) vira o fundo novo, e o passeio só para na primeira banda acima de `fundo + jump(fundo)`, que é o ombro. O passo proporcional na descida foi o que quebrou o pescoço afinado do `add_body`: ele exigia 3,78 mm onde o pescoço real afina 1,3 mm por banda, o passeio parava na bochecha e a razão caía para 1,1992 — "tubo, não calota" (`.probe/mesh-quality/skull_profile.log`, e a comparação das duas regras banda a banda em `.probe/mesh-quality/skull_walk.log`).
- **Guardas.** Malha com menos de 64 vértices, menos de 0,05 m de altura, sem banda com 4 vértices, sem vale, vale que não é estreito (`fundo > 0,85·cabeça_mais_larga`) ou sem cabeça acima do vale viram `HEAD_NOT_FOUND`. Depois do vale, a região que sobra tem de ter `0,02 ≤ rz ≤ 0,45` e **ser mais alta que larga**: `rz < 0,8·max(rx, ry)` é ombro, não crânio. Foi essa checagem que parou um toco de pescoço que formava um vale falso entre o ombro e o corte de cima; na cadeia de hoje o corpo `head:false` cai um guarda antes, pelo piso de 0,85 — medido na produção: vale em 282,5 mm contra os 301,3 mm da banda mais larga, e os 316,9/328,5 mm da cadeia antiga que ficou como controle (`.probe/mesh-quality/skull_walk.log`), com a mensagem que o agente lê sendo "não há pescoço estreito abaixo da cabeça" (`.probe/mesh-quality/suite/test_hair.log`). O `rz < 0,8·max` continua cobrado, só que pelo lado que aceita: o corpo de 1,75 m tem calota 0,0957 contra o piso 0,0646 de `0,8·max(0,0695; 0,0808)` (`.probe/mesh-quality/suite/test_body.log`). O `add_face` usa o mesmo aparelho no sentido contrário (14.3.1): num corpo sem cabeça a calota é a abertura do topo e o vale é o ombro — e é `_measure_skull` que diz, antes de encaixar, que aquele alvo já tem crânio.
- **O que sai da medição.** Centro ponderado pelas bandas da cabeça, `rx`/`ry` a maior meia-largura de cada eixo, `rz = (z_max − z_neck)/2`. Medido em `add_body head:true height_m:1,75`: centro `(0, 0,0182, 1,6543)`, raios `(0,0695; 0,0808; 0,0957)`, topo 1,750 m, nuca 1,559 m.

### 15.3 A casca: linha do cabelo, mechas e o leque frontal

`_build_hair_geometry` constrói um elipsóide inflado (`r = raio medido + lift`, com `lift = rz·(0,05 + 0,55·volume)`) cortado pela **linha do cabelo** de cada azimute, e dali para baixo as mechas caem. Ângulos contados da calota (0 = topo, π/2 = orelha, π = nuca), interpolados com smoothstep entre frente → lado → nuca: `(0,46 + 0,34c, 1,05 + 0,62c, 1,30 + 0,72c)`. Com `coverage 0,85` isso é 0,749 rad na testa, 1,577 na orelha e 1,912 na nuca — alta no meio da cara, descendo pela lateral, bem abaixo atrás.

- Cada coluna tem 48 segmentos de polilinha amostrados sobre o elipsóide, com comprimento acumulado; o anel `row` é posicionado por `_polyline_at`, então a casca sai contínua, sem furo interno — a única borda aberta é a da ponta, e é ela que o aro do Solidify fecha. `columns = min(96, max(32, 4·strands))` e `rows = 40` (30 quando o comprimento é ≤ 0,05 m).
- **`length_m` é arco, não Z.** O alvo de cada coluna é `length_local = length_m / scale_z` (a escala Z do alvo, para o comprimento sair em metros do mundo mesmo num rosto escalado), multiplicado por `uneven = 1 + 0,10·sin(3φ+1,7) + 0,05·sin(7φ)` — ninguém tem mechas do mesmo tamanho; 10% de variação ao redor da cabeça, com piso 0,7.
- **O leque frontal (`HAIR_FRONT_SWEEP = 0,95 rad).** Passado da calota, o arco extra só entra fora de ±0,95 rad da frente, e ainda em rampa smoothstep. Sem isso, 1,2 m de cabelo cairia reto sobre a cara. Medido: na faixa central da testa (`|x| < 0,35·rx`, `y < −0,5·ry`) o cabelo mais baixo está em 0,0588 acima do centro da cabeça, contra os 0,0287 do meio da testa (0,30·rz) — em mundo, a mecha da frente termina em **1,717 m**, acima da sobrancelha, e o comprimento passa ao lado da cara e por trás do ombro.
- Da borda da calota para baixo a direção é interpolada entre a tangente do elipsóide e a vertical em `rz·0,30`, então a mecha sai do crânio e depois cai. `curl` ondula em `1 + curl·0,085·(0,35+0,65·t)·sin(strands·φ + 6t)` (mecha a mecha, mais forte na ponta), os últimos 20% afinam até 0,80, e a **risca** empurra a casca para dentro por `exp(−((sin(φ−part)/0,17)²))` com `groove = clamp(0,55·lift; 0,012·rz; 0,10·rz)`, sumindo abaixo de 55% da calota — `part` muda a malha sem mudar o número de vértices.
- Espessura: `SOLIDIFY` com `thickness = clamp(0,45·lift; 0,0012; 0,10·rz)`, `offset = −1` (a casca nova cresce para o lado de fora da superfície construída) e aro na ponta; `_bake_modifier_stack` congela a pilha, `recalc_face_normals` uniformiza e cada polígono sai `use_smooth`. O topo final é calota + lift + espessura, e medido ele passa do crânio em 0,0183 m — a conta, com `rz` 0,0957 e `volume` 0,15, dá lift 0,0127 e espessura 0,0057 — abaixo do teto de 0,05 m do teste, o "champignon" que fazia o cabelo parecer chapéu. Na chamada padrão (26 mechas, `length_m 0,30`) são 3 744 faces de casca (96 do leque + 38×96 entre os anéis) → **7 584 faces / 14 976 tris** depois do Solidify; 6 mechas dão 2 498 vértices e 60 dão 7 490, porque as colunas saturam em 96. A casca mede 0,179 m de largura contra 0,494 m dos ombros.

### 15.4 Material: um só, e retintido

`SN_Mat_Cabelo` é compartilhado. Se não existe, `add_hair` chama `create_material {"preset": "hair"}` com a cor pedida — anisotropia 0,6, coat 0,35 com `Coat Roughness` 0,05, sheen 0,45 e mechas em `wave` no eixo Y ([5.7](#57-create_material)). Se já existe, a cor nova é aplicada **nele** (`material_retint` no resultado) em vez de criar `SN_Mat_Cabelo.001`: o preset liga o Base Color por um MixRGB (mecha clara/mecha escura), então `_retint_hair_material` escreve o hex linear em `Color1` e o realce `min(1, c·1,6 + 0,02)` em `Color2`, e atualiza `meshloom_base_color` — mexer só no BSDF deixaria a cor antiga. Reaproveitar também fecha o laço de `MATERIAL_EXISTS`/`OBJECT_EXISTS` que o agente realimentava; o teste cria um cabelo ruivo por cima dos que já existem e mede `['SN_Mat_Cabelo']` como o único material de cabelo na cena, com `material_retint` `#B87A3A` reportado e gravado em `meshloom_base_color`.

### 15.5 O cabelo segue o osso da cabeça

`_hair_head_bone` varre o modificador `ARMATURE` do alvo e aceita osso cujo radical (antes do `.`, minúsculo) seja `head`, `skull`, `crown`, `cabeca` ou `cabeça`. Achando: grupo de vértices único com peso 1 em todos os vértices, `parent` para a armadura e modificador `MLHairRig`. Não achando, o cabelo fica filiado ao próprio alvo com `matrix_parent_inverse` identidade — mover o personagem move o cabelo. A deformação só aparece no `evaluated_get(depsgraph)`, e é assim que o teste mede: girar `head` 45° desloca em média **0,0571 m por vértice** e o `pose_bone {"clear": true}` devolve 0,0.

### 15.6 O que a tool devolve

Além do `changed` do `scene.diff`: `name`, `target`, os parâmetros normalizados (`length_m`, `coverage`, `volume`, `curl`, `strands`, `part`, `color`), `material`, `material_created`, `material_retint`, `bone`, `vertices`/`polygons`/`tris`, `skull_m` (`center_local`, `radius_m`, `top_m`, `neck_m`), `landmarks_m` (`hair_top_m`, `hair_tip_m`, `head_center_m`) e `bounds_m`. O resumo diz o comprimento **do topo da cabeça até a ponta**, o crânio medido (topo e nuca), onde a mecha da frente termina, se acompanha osso ou só o alvo, e fecha com o caminho de troca de estilo. Essa frase é o que o agente lê para conferir sem chamar outra tool.

### 15.7 A receita fica no próprio cabelo

`add_hair` grava nos custom properties do objeto o `meshloom_hair` com `target`, `length_m`, `coverage`, `volume`, `curl`, `strands`, `part` e `color` (o hex já round-tripado, igual ao `data.color` que a tool devolve). Não é enfeite: de uma casca já solidificada **não se recupera** nenhum desses números, e sem eles trocar de corpo é perder o cabelo. `_hair_recipe(obj)` lê o bloco de volta e `_hairs_of(obj)` acha os fios de um corpo pela receita (pela filiação sozinha não dá: com rig, `add_hair` filia a mecha à armatura, não ao corpo). Com isso:

- **`HEAD_EXISTS` devolve a corrente inteira, não só o corpo.** Quando o corpo recusado tem cabelo, o hint continua depois do `add_face` e entrega o redo do fio: `O cabelo montado sobre este crânio (SN_Cabelo) fica solto, sem cabeça, quando o corpo sai: refaça-o na cabeça nova com delete_object {"object":"SN_Cabelo"} e add_hair {"target": "SN_Face", "length_m": 0.8, "coverage": 0.85, "volume": 0.15, "curl": 0.25, "strands": 30, "part": "center", "color": "#2A2118"}.` O alvo é o **nome que o próprio hint sugeriu para o `add_face`** — a cabeça nova — e o `delete_object` vem antes porque é o fio velho que está ocupando o nome. Vários cabelos viram vários pares na mesma frase.
- **`delete_object` entrega a mesma receita** no resumo, quando o objeto removido deixa um cabelo órfão (5.4.1).

Medido ao vivo em 2026-11-05, no turno de 78 chamadas que fechou em `reason: "limit"`: o `HEAD_EXISTS` mandou refazer o corpo, o agente fez `delete_object SN_Corpo` e o resumo disse apenas `SN_Corpo removido. Filhos soltos: SN_Cabelo.` — sem receita não havia como refazer o fio, e o personagem chegou ao teto de iterações com a casca de 14 976 tris pendurada sem cabeça, `parent: null`.

### 15.8 App: schema, gate, roteamento e prompt

- O schema espelhado está em [`toolschemas.cjs`](../app/electron/toolschemas.cjs) (`required: ["target"]`, `additionalProperties: false`, faixas idênticas às da tool) e `TIMEOUTS.add_hair = 60 000` ms em [`agent.cjs`](../app/electron/agent.cjs); `add_hair` já estava em `OBJECT_CREATORS`.
- `missingSteps`: `wantsHair` (`cabelo`, `mecha`, `madeixa`, `cachead`, `franja`, `coque`, `hair` como palavra) abre a lacuna "criar o cabelo com `add_hair {"target":"<alvo>"}`" **somente** com `add_hair` anunciado, sem `SN_Cabelo*`/`SN_Mat_Cabelo` na cena e com uma malha de cabeça disponível (`SN_Corpo*`, `SN_Face*` ou malha com `SN_Mat_Pele`). Sem alvo não se cobra cabelo; sem a tool no catálogo nada se cobra — a linha de roupa da seção **PERSONAGEM HUMANO** passa a dizer que o addon não anunciou a tool, em vez de mandar esferar a cabeça.
- `TOOL_INTENTS` põe as tools inventadas de cabelo (`add_cabelo`, `create_hair`, `hair_style`…) em `add_hair` **antes** do intent de rosto, que era o que desviava o pedido para `add_face`. O hint de `CATALOG_HAS_NO_HUMAN_ASSET` de [`models.cjs`](../app/electron/models.cjs) e [`textures.cjs`](../app/electron/textures.cjs) aponta `add_hair` para cabelo (e `preset "skin"` para pele).
- O prompt monta a seção **CABELO** só com `add_hair` no catálogo anunciado: cabelo é `add_hair` e só `add_hair`, a casca mede o crânio do alvo, a mecha não cai na frente da orelha, `OBJECT_EXISTS` no nome do cabelo não é sinal para apagar o rosto, e a linha de material condiciona o preset `hair` à ferramenta (sem ela, cabelo continua sendo preset `hair` numa malha que o agente teria de criar). A assinatura da tool vai para a lista de argumentos com as faixas.

### 15.9 Testes

[`blender/tests/test_hair.py`](../blender/tests/test_hair.py) roda no 5.2.2 headless e fecha com 70 checks `RESULT PASS`: existência e topologia da casca, material único anisotrópico criado na primeira chamada, `skull_m`/`bounds_m`/`landmarks_m` coerentes com o topo do corpo, sem champignon (≤ 0,05 m acima do crânio), nada de vértice na zona da cara, coroa coberta, linha do cabelo acima do meio da testa, filiação ao alvo com `parent_inverse` identidade e **zero modificador** sobrando, digest com `SN_Mat_Cabelo`, os comprimentos (padrão 0,30 com a ponta 0,291 abaixo do topo, `0` → 0,154, `0,9` → 0,9975 e `0,45` no busto de `add_face`, encostando em 0,393 contra o topo 0,370 do rosto escalado), `coverage` 0,35 contra 1,0, `volume` 0 contra 0,8 (e o afro sem encostar no chão), 6 contra 60 mechas, partição deslocando a malha sem mudar a contagem, retint sem duplicar material, osso `head` com grupo, modificador e pai da armadura, pose 45° levando o cabelo (0,0571 m por vértice) e o reset devolvendo (0,0), e as 16 recusas — `INVALID_PARAM` ×11, `OBJECT_NOT_FOUND`, `OBJECT_EXISTS`, `UNSUPPORTED` numa câmera e dois `HEAD_NOT_FOUND` (caixa de 8 vértices e pescoço sem cabeça) — com nenhuma delas deixando objeto ou material órfão. Fecha com o anúncio em `HANDLERS`/`MUTATING`/`SCHEMAS`/`tool_names()` e o schema de `add_hair` com `required ["target"]` e as nove propriedades fechadas. [`app/tests/character.test.cjs`](../app/tests/character.test.cjs) cobre o schema espelhado (required, faixas, enum da partição, hex da cor), a descrição como "única tool de cabelo" com o comprimento contado do topo da cabeça, a lacuna de cabelo no alvo que já tem cabeça, os três negativos (cabelo já na cena, `add_hair` não anunciado, cabeça inexistente), a seção **CABELO** do prompt com a tool e, sem ela, a linha de roupa admitindo a falta em vez de mandar esferar a cabeça, e o hint de tool inventada de cabelo apontando `add_hair` e não `add_face`.

## 16. Implementado: foto → malha (`generate_mesh`)

`generate_mesh` é a tool que lê a foto anexada e devolve uma malha de verdade na cena. Já existia o outro lado do caminho — `find_model`/`download_model`/`import_model` buscam um asset **pronto** de um catálogo CC0, e `capture_viewport` com revisão visual faz o agente **olhar** a referência. O que faltava era o meio: o pedido "a partir dessa foto, faça o modelo 3D" terminava em cubo com material porque nada no Meshloom transformava imagem em geometria. A tool fecha isso com um motor de geração local — ComfyUI servindo Hunyuan3D — e o resultado entra pela porta que já existia: o `import_model` do addon, com undo nativo, `scene.diff` e `sceneRev`.

Código: [`app/electron/meshgen.cjs`](../app/electron/meshgen.cjs) (cliente completo, 955 linhas, nenhuma dependência nova), schema em [`toolschemas.cjs`](../app/electron/toolschemas.cjs), dispatch e gates em [`agent.cjs`](../app/electron/agent.cjs), IPC em [`main.cjs`](../app/electron/main.cjs), UI em [`Settings.jsx`](../app/src/components/Settings.jsx), [`ToolCard.jsx`](../app/src/components/ToolCard.jsx), [`format.js`](../app/src/lib/format.js) e [`state.js`](../app/src/state.js). O addon não mudou uma linha.

### 16.1 O motor escolhido, e a troca que precisa ficar clara

A pergunta "qual motor?" foi delegada (*"nao tem como adaptar, sla, ve o que fica melhor pra gente"*). A escolha: **ComfyUI local servindo o workflow Hunyuan3D nativo do próprio ComfyUI**, com o Meshloom falando HTTP com ele — não embutir difusão no Electron.

- **Por que o ComfyUI e não um pipeline próprio.** A placa dele é RDNA4 — **medido no log do servidor**: `Device: cuda:0 AMD Radeon RX 9060 XT : native`, `Total VRAM 16304 MB, total RAM 32693 MB`, `pytorch version: 2.9.1+rocm7.2.1`, `ComfyUI version: 0.26.0` ([`E:\confuy\user\comfyui_8000.log`](file:///E:/confuy/user/comfyui_8000.log), boot de 2026-08-06 22:34). Rodar a DiT de imagem→3D direto no Node significaria embutir torch + ROCm, e o problema de RDNA4 é exatamente esse: quem resolve compatibilidade de backend é o ComfyUI, que já está instalado e já acende a placa em modo nativo. O Meshloom manda o grafo e recebe o `.glb`.
- **A troca em cima da opção marcada.** A resposta no questionário foi *"≈3 GB Hunyuan3D-2mini primeiro"*. O que foi embarcado **não é o mini**: é `hunyuan3d-dit-v2_fp16.safetensors` do repositório `Comfy-Org/hunyuan3D_2.0_repackaged`, **4 928 151 562 bytes = 4,59 GiB** (4,93 GB decimais). O motivo é o contrato dos nós: o grafo nativo usa `ImageOnlyCheckpointLoader`, que devolve modelo, `clip_vision` e VAE **de um único arquivo** — as três saídas que o grafo consome (`['3', 0]`, `['3', 1]`, `['3', 2]`). O mini do repositório original vem partido (DiT + image encoder) e só entra no ComfyUI por custom node. O tamanho ficou acima dos ≈3 GB da opção, e é ele que a tela de download mostra antes de começar. Trocar de volta para o mini é um `CHECKPOINT` novo mais um par de custom nodes — deixa de ser o caminho "zero dependência".
- **Zero custom node é o que segura a escolha.** `CORE_NODES` lista os 10 nós nativos (`LoadImage`, `CLIPVisionEncode`, `ImageOnlyCheckpointLoader`, `ModelSamplingAuraFlow`, `EmptyLatentHunyuan3Dv2`, `Hunyuan3Dv2Conditioning`, `KSampler`, `VAEDecodeHunyuan3D`, `VoxelToMesh`, `SaveGLB`) e `missingNodes()` confere um a um contra `/object_info`, recusando com `MESH_BACKEND_UNSUPPORTED` e a lista dos que faltam — em vez de deixar o trabalho morrer no meio.

### 16.2 Descoberta: o servidor diz onde vive

Não se pede caminho de ComfyUI ao usuário e não se caça nada no disco. `discover()` tenta endereços e lê tudo do servidor:

- **Ordem** (`candidateUrls`): `MESHLOOM_COMFY_URL` → `config.comfyUrl` → `http://127.0.0.1:8000`, `8001`, `8188`, deduplicados por URL completa. O default do config já é `http://127.0.0.1:8000` ([`config.cjs`](../app/electron/config.cjs):19), então a porta 8000 não é tentada duas vezes; o campo é editável nos Ajustes com validação de URL (`http:`/`https:` apenas, vazio volta ao default). A primeira que responder `/system_stats` com `system` vence; sem resposta, `ok: false` com `tried` trazendo tudo que foi tentado — é essa lista que aparece no erro, no chip e no prompt.
- **O retrato lido** (`probeUrl`): `/system_stats` dá versão, torch, python, OS, `argv` e `devices`; `/object_info` dá o catálogo de nós e a combo de `ImageOnlyCheckpointLoader.ckpt_name` (com fallback para `/models/checkpoints`); `bg_removal_name` de `LoadBackgroundRemovalModel` diz se existe BiRefNet. `normalizeDevices` **descarta `type: "cpu"`** e ordena por `vram_total`: a placa maior é a que o ComfyUI usa e é ela que define as faixas.
- **Cache e dedupe**: TTL de 15 000 ms e uma sondagem em voo por vez (`discoveryPending`) — o aquecimento do turno e a chamada do agente chegariam juntos pelas mesmas três portas. O teste prova o dedupe pelo contador de probes (2 → 2 → 4 → 6).
- **A pasta `models` vem do `argv` do servidor**: `--models-directory`, `--base-directory` ou `--data-directory`, aceitando `--flag valor` e `--flag=valor`; sem flag, cai para o `basePath` do `%APPDATA%\ComfyUI\config.json` (servidor parado). JSON quebrado ou campo ausente devolve `''`, e `''` vira `MESH_MODELS_DIR_UNKNOWN` em vez de chute.

### 16.3 O grafo, e por que o recorte de fundo existe

```
1 LoadImage → 2 CLIPVisionEncode ← 3 ImageOnlyCheckpointLoader (ckpt_name)
3 → 4 ModelSamplingAuraFlow (shift 1) ─┐
6 Hunyuan3Dv2Conditioning (pos/neg)  ─┼→ 7 KSampler (euler · normal · denoise 1)
5 EmptyLatentHunyuan3Dv2 (3072)      ─┘        8 VAEDecodeHunyuan3D (num_chunks · octree_resolution)
                                              → 9 VoxelToMesh (surface net · threshold 0,6)
                                              → 10 SaveGLB (mesh/Meshloom_<nome>)
```

- `Hunyuan3Dv2Conditioning` não tem prompt de texto: a imagem **é** a condição. Por isso existe o `remove_background` — o condicionador vê só RGB e um fundo de quarto entra na forma gerada. Com o flag entram os nós 11–15 (`LoadBackgroundRemovalModel` → `RemoveBackground`; `GetImageSize` → `EmptyImage(color 0xffffff)` → `ImageCompositeMasked`) e a única aresta que muda é `graph[2].inputs.image = ['15', 0]`: o recorte alimenta a visão, o `LoadImage` original continua no grafo.
- O prefixo `mesh/Meshloom_<safeName>` faz o arquivo cair em `output/mesh/` com o nome do pedido — o grafo fica reconhecível para quem abrir o ComfyUI.
- `phaseForNode` traduz o nó corrente do `/ws` em fase legível: `KSampler` → **amostra**, `VAEDecodeHunyuan3D` → **decodificação**, `VoxelToMesh` → **malha**, `RemoveBackground` → **recorte**, `SaveGLB` → **glb**; qualquer outro nó mostra o próprio `class_type`.

### 16.4 Qualidade, e o teto que a VRAM impõe

| `quality` | steps | cfg | `octree_resolution` | `num_chunks` |
|---|---|---|---|---|
| `draft` | 20 | 6 | 128 | 4 000 |
| `standard` (padrão) | 30 | 6 | 256 | 8 000 |
| `high` | 40 | 6 | 384 | 12 000 |

O que come VRAM na decodificação do VAE é `octree_resolution`, e é o parâmetro que faz um trabalho de minutos morrer no meio numa placa menor. `OCTREE_BY_VRAM_GIB` sobe o teto com a memória **medida** no `system_stats`: ≥12 GiB → 512, ≥7 GiB → 384, abaixo disso → 256; sem placa detectada, 256. `clampQuality` corta o preset contra esse teto e marca `octree_clamped` quando corta — número que vai no `data`, no card (`octree 256 (limitado)`) e no resumo que o agente lê. Na placa de 16 304 MB dele o teto é 512, então nenhum preset é cortado; o corte em 256 numa placa de 8 GB é aritmética da mesma tabela, **não** caso executado. `steps` aceita override explícito (o teste confere `'12'` e `0`), `cfg` não.

### 16.5 O caminho de uma chamada, com as portas na ordem certa

`runMeshTool('generate_mesh', args, opts)` valida antes de tocar na rede (`name` em `SN_*`, `quality` conhecida, `size_m` em 0–50, `location_m` `[x,y,z]`, `seed` inteiro — omitido sorteia em 31 bits), resolve a imagem e roda `generate()`:

1. **Gates, nesta ordem** — servidor (`MESH_BACKEND_OFFLINE`, com `tried`), `remove_background` sem BiRefNet (`MESH_CUTOUT_UNAVAILABLE`), nós faltando (`MESH_BACKEND_UNSUPPORTED`), peso ausente (`MESH_WEIGHTS_MISSING`, com 4,59 GB na dica), arquivo da foto inexistente (`MESH_IMAGE_NOT_FOUND`). Uma máquina sem o motor não gasta GPU nem rede antes de reclamar.
2. **`resolveImageArg`** aceita omitir `image` ou escrever `ultima`, `última`, `last`, `anexada`, `referencia` — os acentos são normalizados (NFD + stripping), porque o modelo em pt-BR escreve `última` e é o mesmo pedido. Sem foto na conversa: `MESH_IMAGE_REQUIRED` com a dica de montar com `add_body`/`add_face`/`add_hair`.
3. **`uploadImage`** faz `POST /upload/image` multipart — parte `image` com `Content-Type` pela extensão, mais `overwrite: true` e `type: input` — com o corpo montado byte a byte (determinístico, e é isso que o teste confere).
4. **`submitWorkflow`** faz `POST /prompt?clientId=meshloom_…` mandando o grafo **e** `client_id` no corpo (o `/ws` precisa do mesmo id para filtrar). 4xx vira `MESH_JOB_REJECTED` com `error.message` e `node_errors` concatenados em no máximo 220 caracteres.
5. **`watchJob`** consulta `/history/<prompt_id>` a cada 2 s, teto de 600 s (`TIMEOUTS.generate_mesh`). O `/ws` é **só progresso**: a verdade sobre o fim vem do histórico, porque mensagem perdida entre o submit e a conexão não muda o arquivo em disco. `status_str: "error"` → `MESH_JOB_FAILED` com nó, tipo e exceção lidos da `messages` (`execution_error`); estouro de tempo ou cancelamento → `POST /interrupt` com o `prompt_id` e `MeshError CANCELLED`. Não se abandona um job de GPU na placa.
6. **`downloadFile`** pega `/view?filename&subfolder&type`, confere os 4 bytes `glTF` **antes** de gravar e escreve por `.part` + `rename` — um GLB truncado nunca aparece na pasta `generated`.
7. **`glbBounds`** lê o chunk JSON do GLB e junta `min`/`max` dos acessores de `POSITION` de todas as primitivas, contando triângulos pelo acessor de `indices` quando existe e pelo de posição quando o GLB é não-linearizado. Devolve `size`, `center`, `max_extent`, `parts`, `triangles` — a escala em metros é **medida no arquivo**, não chutada.
8. **Importação**: `scale = size_m / max_extent` e `import_model {path, name, location_m, scale}` — a tool filha herda `changed`, `sceneRev` e o undo nativo. Sem Blender conectado a chamada ainda devolve `ok: true` com `imported: false` e o resumo dizendo que não havia a quem importar; o card marca `cena: não importado` em warn.

O teto do viewport fica no addon ([`tools.py`](../blender/meshloom_addon/tools.py):82): `MAX_MODEL_BYTES = 64 MB` e `MAX_MODEL_TRIS = 300 000`, e `MODEL_TOO_HEAVY` desfaz o import. Um `MESH_IMPORT_FAILED` genérico mandaria o agente repetir `import_model` **idêntico** sobre um arquivo já recusado — o laço que este catálogo bana. O hint agora ramifica: com `MODEL_TOO_HEAVY` ele cita os tris medidos e manda reenviar `generate_mesh` com `quality "draft"` (octree menor), sem mencionar `import_model`; nos demais casos traz o `import_model` pronto, com `JSON.stringify(path)` e a escala em 4 decimais.

O resumo de sucesso é autoconferível: `Foto → 3D: SN_Cadeira importado em … (312 KB, 1,00 × 1,50 × 1,00 m, ~3 tris, 42 s na AMD Radeon RX 9060 XT, quality high, octree 384, fundo preservado)`. A etiqueta da placa vem de `labelDevice` (`Radeon`/`AMD` → `AMD`, `RTX`/`GeForce`/`Quadro` → `NVIDIA`, `Arc`/`Intel` → `Intel`, `CPU` → `CPU`, resto → `GPU`) e o texto nunca sai "na AMD AMD": usa `device` quando existe e `device_label` só como reserva.

### 16.6 Progresso na tela e o download dos 4,59 GB

Três eventos transitórios — persistido só o `tool.result`, como no resto do sistema:

- `mesh.status` — o `statusBrief` de 17 campos (`online`, `ready`, `url`, `version`, `pytorch`, `device`, `device_label`, `vram_total_mib`, `vram_free_mib`, `octree_max`, `checkpoint_present`, `checkpoint_name`, `checkpoint_bytes`, `bg_model`, `models_dir`, `missing_nodes`, `tried`). É o mesmo objeto que entra no prompt.
- `mesh.progress` — `{callId, tool, phase, value, max}`, com `device` e `vram_free_mib` extras no primeiro passo (`envio`). O reducer atualiza apenas o card do `callId` correspondente, então duas tools em voo não se misturam; fase com `max ≤ 1` vira barra **indeterminada**, não 0%.
- `mesh.weights` — `phase: "peso" | "pronto" | "erro"`; cancelamento chega como `erro` com `code: "CANCELLED"` e a UI separa as duas etiquetas.

`ensureCheckpoint` é o que permite baixar 4,59 GB sem travar a janela e sem deixar pela metade:

- **Um aviso a cada 8 MiB** (`PROGRESS_STEP_BYTES`): o arquivo inteiro são ~590 eventos de IPC, não dezenas de milhares.
- **`content-length` tem de bater** com `CHECKPOINT.bytes`, senão `MESH_WEIGHT_SIZE_MISMATCH` com a dica de atualizar a constante — a régua pega o arquivo trocado no repositório, não um número qualquer.
- **Escrita assíncrona** (`fs.promises.open` + `await handle.write`): o download roda no processo principal, que também serve o espelho, e `writeSync` de vários gigabytes travaria a janela inteira.
- **Atomicidade**: sempre `.part` + `rename`; queda no meio apaga o `.part`, corpo curto apaga o `.part`, `abort` apaga o `.part` e o alvo nunca é criado. Recomeça do zero (sem resume). Arquivo presente com o tamanho exato devolve `{downloaded: false}` sem nenhuma requisição — o teste prova com um `fetchImpl` que registraria a URL.
- Nos Ajustes, `mesh:weights:download` exige servidor respondendo e `models_dir` lido, recusa download duplo, emite o passo inicial com `dir`, re-sonda o motor forçado depois de instalar, e o `app.on('quit')` chama `abort()` no controlador.

### 16.7 UI: três superfícies, sem prosa explicativa

- **Chip no cabeçalho** (`meshChip`): `3D off`, `3D sem nós`, `3D sem peso` ou `foto→3D`, com o `title` trazendo o retrato — `ComfyUI fora do ar · http://127.0.0.1:8000 · http://127.0.0.1:8001 · http://127.0.0.1:8188`, `faltam nós no ComfyUI: …`, `hunyuan3d-dit-v2_fp16.safetensors não está em models/checkpoints` ou `AMD Radeon RX 9060 XT · 15100/16304 MiB livres · octree até 512` (números crus do `statusBrief`, não medidas desta máquina). O tom é `chip-live` com `ready` e `chip-warn` sem.
- **Bloco "motor 3D" nos Ajustes** (`mesh-box`): pílula de estado (`lendo…` / `offline` / `sem peso` / `nós faltando` / `pronto`), botão de re-sondar (`meshStatus(true)`, com spinner) e o campo `comfyUrl`; as linhas de `motorRows` são servidor, placa (`sem GPU detectado` em warn), `vram livre` com `fmtInt`, `octree máx`, peso (`instalado · 4,59 GB` / `faltando · 4,59 GB`), `recorte` (`não instalado` quando falta BiRefNet), nós faltando e versão + torch. O botão de download diz `baixar 4,59 GB`, fica desabilitado sem servidor ou sem `models_dir`, vira o nome do arquivo quando o peso já está instalado, e enquanto baixa mostra a barra de `meshWeightsProgress` (`baixando` / `pronto` / `cancelado` / `erro`) com `1,02 GB / 4,59 GB` e um botão de cancelar.
- **Card da tool**: `meshFacts` traz `medidas` (já escaladas por `scale_applied`), `tris`, `glb`, `gpu` (tempo medido), `placa`, `qualidade` (`high · octree 384 (limitado)`), `fundo` (`removido` / `preservado`) e `cena: não importado` em warn; `describeCall` resume a chamada antes de o resultado chegar, com o que foi pedido (`SN_Cadeira · high · 0,9 m · recorte`; sem qualidade nem tamanho, só `SN_Caneca`).
- **Feed**: `mesh.status` vira a linha `motor 3D` (`AMD Radeon RX 9060 XT · octree até 512 · recorte`, `em http://… sem o peso instalado` ou `offline (portas…)`, em warn quando não está `ready`); `mesh.weights` vira `peso 3D` com `peso · 1,02 GB de 4,59 GB` durante o download, `peso instalado · 4,59 GB` no fim e `CODE · mensagem` no erro. Nenhum desses textos ensina caminho de pasta ou como usar — isso fica aqui, não na tela.

### 16.8 App: gate, roteamento e prompt

- **Anúncio**: `MESH_TOOLS = {generate_mesh}` e `getTools()` só expõe a tool quando o addon anuncia `import_model` (`if (MESH_TOOLS.has(name)) return canImport`). Motor fora do ar **não** esconde a tool: o `MESH_BACKEND_OFFLINE` diz ao usuário o que abrir, e o prompt já carrega o retrato da sondagem.
- **Timeout e dispatch**: `TIMEOUTS.generate_mesh = 600 000` ms, o maior do catálogo; `appToolKind('generate_mesh') = 'mesh'` cai em `runMeshCall`, que injeta `references: this.turnImages`, o `signal` do turno, `callBlender` para o `import_model` e `onProgress` por `callId`.
- **Aquecimento**: um turno que chega com imagem dispara `warmMeshStatus()` **enquanto** o modelo lê a referência — um `generate_mesh` não pode pagar a descoberta inteira depois de minutos de GPU.
- **Freio de laço**: `generate_mesh` está em `OBJECT_CREATORS` (vale como criação, e o corte criar-apagar-criar se aplica) e **fora** de `retryableRead` — repetir a chamada idêntica é relançar um job de GPU de minutos sobre o mesmo erro. Qualidade diferente muda o `callKey` e então é reenvio legítimo; o schema diz "um `generate_mesh` por objeto".
- **`TOOL_INTENTS`**: o par `(mesh|malha|glb|hunyuan|to_?3d|2_?3d|sculpt|triangul)` roteia tool inventada para `generate_mesh {"name": "SN_<Nome>", "quality": "standard"}` com a nota explícita de **não** chamar `import_model` nem `group_objects` depois.
- **Prompt**: a seção **MOTOR 3D — FOTO → MALHA** só entra com a tool anunciada e fixa quem decide (objeto, peça, cenário, ferramenta, criatura ou produto vindo de foto → `generate_mesh`; rosto e corpo humanos → `add_face`/`add_body`, porque o gerador não entrega face humana utilizável), que omitir `image` usa a última foto, que `size_m` é o **maior lado** (pessoa 1,8; cadeira 0,9; caneca 0,12), que é trabalho de GPU a narrar antes de chamar, que o GLB entra unido sem recriar peças, e que erro `MESH_*` se repassa como informação — nunca como "não tenho como fazer". O bloco `meshLive` tem três estados e é o único lugar onde o agente lê o hardware; desde a mudança de #77 ele mora no **`MOTOR 3D AGORA` do bloco de estado vivo** (a última mensagem), não no system prompt, que é prefixo de cache: `ready` diz placa, VRAM livre, octree máximo e se há recorte; `online` sem peso ou sem nós anuncia qual `MESH_*` vai voltar e manda avisar em uma frase e entregar com primitivas; offline lista as portas tentadas e proíbe prometer malha gerada.

### 16.9 O que está medido e o que é alegação

**Medido** (lido de arquivo, porta ou API em 2026-11-04): o retrato da placa no log do ComfyUI (RX 9060 XT nativo, 16 304 MB, torch 2.9.1+rocm7.2.1, ComfyUI 0.26.0); `content-length: 4928151562` do checkpoint conferido por HEAD contra `CHECKPOINT.bytes` — bate dígito a dígito; `models/checkpoints` sem o arquivo (só `ltx-2.3-22b-dev-fp8` e `v1-5-pruned-emaonly`) e `models/background_removal` **vazia**; as três portas recusando `ECONNREFUSED` agora; e a suite — `node --test tests/meshgen.test.cjs` com **31/31** e `npm test` com **295 testes, 293 passando, 0 falhas, 2 pulados** (antes: 264/262).

**Alegação, não executado**: o tempo real de um `generate_mesh` em RDNA4 (600 s é orçamento, não medição), que `octree` 384/512 caibam nos 15,92 GB dele, o corte em 256 numa placa de 8 GB, a disponibilidade do BiRefNet (pasta vazia hoje ⇒ `MESH_CUTOUT_UNAVAILABLE`), a qualidade visual da malha gerada contra a foto e se um GLB em `high` estoura o orçamento de 300 000 tris do addon. Nada disso roda sem o ComfyUI aberto e o peso baixado — e **nenhum** dos dois foi iniciado sem o aval dele. Os 31+15 testes cobrem o contrato HTTP, o grafo, as portas de segurança, a medição do GLB e a UI, com `fetchImpl`/`wsImpl` falsos apenas.

### 16.10 Testes

[`app/tests/meshgen.test.cjs`](../app/tests/meshgen.test.cjs) (31 testes, todos offline): `labelDevice` nas quatro famílias; `normalizeDevices` jogando `cpu` fora e ordenando por VRAM sem perder o `index` original; os três degraus de `octreeCeilFor` com `octree_clamped` em `high` a 6 GiB; `systemInfo`/`modelsRootFromArgv` nas formas de flag e na precedência; `desktopBasePath` contra um `APPDATA` temporário (nunca lê o config real dele) com JSON quebrado e campos ausentes; `candidateUrls` com env primeiro e dedupe; `comboOptions` nas duas formas que o ComfyUI devolve; `probeUrl` no retrato completo, no fallback `/models/checkpoints`, com nome em subpasta, sem `system` e com `fetch` estourando; `discover` com TTL, force, dedupe em voo e `tried` das três portas; `missingNodes` só cobrando recorte quando o recorte foi pedido; o `statusBrief` de 17 chaves exatas e a matriz de `ready`; `buildWorkflow` com e sem recorte; `phaseForNode`; `multipartBody` byte a byte e determinístico; `uploadImage` (sucesso, corpo sem JSON caindo no basename, 415, rede caída); `submitWorkflow` (id ecoado, 400 com `node_errors`, 500 sem JSON, sem `prompt_id`, rede, teto de 220 caracteres); `watchJob` (concluído, só `outputs`, `status_str: "error"` com o `describeJobError` de fallback, abort com `/interrupt` conferido, timeout, `onerror`); `/ws` produzindo exatamente `[{envio,3,30}, {amostra,5,30}, {decodificação,1,4}, {recorte,0,0}]`, ignorando `prompt_id` alheio, fechando o socket no `finally` e sem abrir socket quando não há `onProgress`; `pickOutputFiles` com `downloadFile` (query com `%2F`, atômico sem `.part`, 404, não-GLB, rede); `glbBounds` (todos os números, chunk BIN, não-GLB, <20 bytes, malha sem primitivas, accessor pendurado); `humanBytes` (`4,59 GB`, `1,00 GB`, `5120 KB`, `0 KB`), `safeName`, `generatedDir`; `resolveImageArg` com os sete alias acentuados, referência por caminho, lista de caminhos crus e `MESH_IMAGE_REQUIRED` para `[]`, `undefined` e não-array; `seedFrom`/`locationFrom`; `ensureCheckpoint` com `CHECKPOINT.bytes` trocado por 10 MiB num `try/finally` (pasta vazia, truncado re-baixado e renomeado, exatamente dois avisos pelos 8 MiB, presente sem tocar na rede, `content-length` +1024, rede caída, abort antes e no meio, HTTP 403, queda no meio e corpo curto apagando o `.part`); todas as validações e os guardas de `runMeshTool`; `generate` ponta a ponta com o GLB escrito sob `MESHLOOM_STATE_DIR` e o grafo submetido conferido parâmetro a parâmetro; `generate_mesh` escalando, importando e contando o resultado; `MESH_IMPORT_FAILED` nos dois ramos, inclusive o `MODEL_TOO_HEAVY`, que proíbe a palavra `import_model` no hint; e `summarize` isolado com os fallbacks (`dimensões não lidas no GLB`, `tris não contados`, `na AMD,`, `fundo preservado`). [`app/tests/mesh-ui.test.cjs`](../app/tests/mesh-ui.test.cjs) (15 testes) cobre a barra do card seguindo o passo do nó, fase sem passos virando indeterminada, card concluído sem barra, as fichas de malha com medidas escaladas, tris e placa, `octree limitado` e `não importado`, card de outra tool não virando ficha de malha, o download dos pesos em bytes contra o total, pronto/cancelado/falha se distinguindo, bytes em pt-BR, `mesh.status` preenchendo estado e feed, os três estados do motor no feed, progresso entrando só no card do próprio `callId`, o grupo `foto → 3D` na ficha da tool e o `describeCall` resumindo o pedido.

## 17. Implementado: higiene de malha (`analyze_mesh` / `refine_mesh`)

O que o mercado de foto→3D (Modly, Rodin, Meshy, Hunyuan3D) entrega é a malha — quase nunca o diagnóstico dela. Aqui o caso era doméstico e pior: medido em `.probe/mesh-quality/defect_where.log` e `prod_tools.log`, o busto que sai do `add_face` tem **17 vértices duplicados a 0,042 mm**, **uma ilha órfã de 8 vértices** e **6 faces degeneradas** grudadas no plano do lábio (z 0,185) onde `_face_cut_mouth` corta. Nenhuma outra tool da cena dizia isso: o agente declarava o personagem pronto, exportava, e o respingo aparecia no render. As duas tools fecham esse buraco — uma lê, a outra limpa sem tocar no que o rosto precisa.

CPU puro, sem dependência nova, sem peso: `bmesh`, `bpy.ops.mesh.*` e o numpy 2.3.4 que o próprio Blender 5.2 traz. Roda igual em AMD, NVIDIA e Intel porque não toca em GPU.

### 17.1 `analyze_mesh` — a régua

`analyze_mesh {"object":"SN_..."}` é leitura (fora de `MUTATING`) e devolve em `data` a medição inteira — 22 campos: `verts`, `faces`, `diag_m`, `dist_m`, `tris`, `ngons`, `open_edges`, `free_edges`, `multi_edges`, `degenerate_faces`, `duplicates`, `loose_verts`, `islands`, `island_sizes`, `doomed_islands`, `doomed_island_verts`, `volume_m3`, `inside_out`, `uv_layers`, `vertex_groups`, `shape_keys`, `modifiers` — mais `object`, `issues` (frases) e `redo` (a lista de ops). A lista é cobrada por check em `test_refine.py` ("a régua expõe os 22 campos do doc"), e `vertex_groups` é cobrado como leitura viva (um grupo criado no objeto some na contagem do analyze) — sem isso o número publicado no doc podia encolher sem ninguém ver. No busto do `add_face`, lido em `prod_tools.log`: 51965 vértices, 51887 faces, diagonal 0,52112 m, distância de merge 4,17e-05 m, 189 bordas abertas, 6 degeneradas, 17 duplicados, ilhas `[51957, 8]` com 1 condenada, 136 triângulos, 107 ngons, volume 0,006038 m³, 1 mapa UV, 11 shape keys.

Três decisões de régua que não são óbvias:

- **Bordas abertas só contam como defeito quando a malha não tem shape keys.** As 189 arestas do rosto são a boca cortada, não um buraco; contá-las como defeito mandaria o agente colar o lábio. Na caixa sem tampa (4 arestas, nenhuma chave) o issue sai como `4 bordas abertas (buraco, não costura)`.
- **`merge_factor` padrão = 0,00008 da diagonal**, i.e. **0,042 mm** no busto de 0,52 m. Medido em `merge_sweep.log`: a 0,052 mm o `remove_doubles` tirava os 24 duplicados e **criava** 1 aresta não-manifold; a 0,042 mm tira 17 e não cria nada. O teto interno é 0,005 da diagonal, para um fator pedido não virar colapso de face.
- **`max_island_verts` padrão = 16.** Condena o respingo de 8 do rosto e preserva as cascas do corpo, medidas em `[1834, 1834, 802]` no `SN_Corpo` (`prod_tools.log`) — que ainda assim sai com `doomed_island_verts: 0` porque `drop_islands` nunca toca na maior ilha.

Read-only é cobrado por teste: o mesmo `analyze_mesh` duas vezes devolve `{'verts': 51965, 'faces': 51887}` idênticos, `changed` com as três listas vazias e a `rev` da cena inalterada.

### 17.2 `refine_mesh` — o redo vem da régua, não do modelo

Nove ops (`MESH_REFINE_OPS`): `merge_doubles`, `dissolve_degenerate`, `drop_islands`, `delete_loose`, `recalc_normals`, `tris_to_quads`, `fill_holes`, `auto_smooth`, `smooth`. Default `[merge_doubles, drop_islands, dissolve_degenerate]` — a ordem é medida, não arbitrária: `keysig_perf.log` mostra que `dissolve_degenerate` **antes** do `drop_islands` deixa sobras do respingo, e cada uma das três é cobrada individualmente no teste.

No rosto de produção (`prod_tools.log`): **51965→51940 vértices, 51887→51860 faces, 189→183 bordas abertas, a ilha de 8 fora, 0 duplicados, 0 degeneradas, nenhuma não-manifold criada (`created: []`), 11 shape keys intactos com o pior vértice de viseme movido 0,0202 mm** (a soma das chaves variou 0,41%). `key_peak_delta_mm` é a grandeza física cobrada: o pico em milímetros, não a contagem de vértices tocados.

Idempotência medida: a segunda chamada devolve `51940→51940 vértices, 51860→51860 faces, nada havia a fazer` e `applied: ['merge_doubles: nada a fazer', 'drop_islands: nada a fazer', 'dissolve_degenerate: nada a fazer']`. Cada op de topologia só roda se a régua da **entrada** acha o defeito dela — sem esse gate o `dissolve_degenerate` come 1 face por chamada num mesh limpo (re-medido em `.probe/mesh-quality/nogate_proof.log` sobre a malha que o próprio default acabou de limpar: 51860→51859→51858, com o fator de 0,000042 m) e o agente repetiria `refine_mesh` numa malha pronta; com o gate, a mesma cena fecha em 51858→51858, `nada havia a fazer` e os 11 shape keys intactos.

Duas ops são recusadas em malha com shape keys, com o motivo medido no `UNSUPPORTED`:

- `fill_holes`: as bordas abertas do rosto são a boca que `_face_cut_mouth` abre — colar o lábio mata o lip-sync.
- `smooth`: mover a base desloca o encaixe da gola medido na #112 junto com todos os visemas.

Fora de uma malha com chaves as duas funcionam e são cobradas: na caixa sem tampa `fill_holes` devolve `8→8 vértices, 5→6 faces, bordas abertas 4→0`; `auto_smooth` no rosto devolve `arestas vivas por ângulo, malha intacta` com 51940→51940 e **0,000 mm** de viseme — sombra dura por ângulo é a única forma de "suavizar" permitida ali.

### 17.3 O resumo conta o que a op fez, inclusive quando ela não fez nada

`bpy.ops.mesh.*` responde `{'FINISHED'}` também quando não junta um único par de faces, e o `remove_doubles`/`dissolve_degenerate`/`fill_holes` operam na **seleção** — o operador não devolve métrica nenhuma. Então cada op anota o que a contagem diz:

| Op | Nota no `applied` / no resumo | De onde vem o número |
|---|---|---|
| `merge_doubles` | `Removed 17 vertices` vira o delta de `verts` (51965→51940) | `_mesh_health` antes/depois |
| `drop_islands` | `drop_islands: 8 vértices` | `_island_indices` recondenado **depois** do merge (o `remove_doubles` reordena os índices de vértice) |
| `dissolve_degenerate` | delta de faces (51887→51860) | `_mesh_health` |
| `recalc_normals` | `normais viradas para fora` | `inside_out` caindo junto do volume negativo (−0,004122 → +0,004122 em `prod_tools.log`) |
| `tris_to_quads` | `32 → 0 triângulos` **ou** `136 triângulos intactos a 40°` | `_tri_count` (uma passada em `me.polygons`) |
| `fill_holes` | `bordas abertas 4→0` | `open_edges` antes/depois |
| `auto_smooth` / `smooth` | `arestas vivas por ângulo, malha intacta` / `posições suavizadas, contagem intacta` | as duas escrevem fora das seis contagens de defeito — dizer "nada mudou" negaria o efeito pedido |

É a mesma classe de engano que o `scene_digest` com `include` estreito cometia ("0 tris" numa cena de 16 476): o operador disse `FINISHED`, e o texto afirmava sucesso.

### 17.4 `tris_to_quads` serve na malha importada, não na do Meshloom

`tri2quad.log`, lido face a face no Blender 5.2.2: o operador declara `face_threshold` e `shape_threshold` com default **0,6981316804885864 rad = 40°** (mais `topology_influence`, `uvs`, `vcols`, `seam`, `sharp`, `materials`, `deselect_joined`), e `MESH_QUAD_ANGLE` é esse 40° — não um chute. Uma grade 4×4 triangulada (32 tris, todos coplanares) perde **32 de 32** triângulos já a 5°. Uma UV sphere (64 tris de 512 faces) não perde **nenhum** a 15° nem a 40°, e só cede 60 a 89°. O rosto do addon (136 tris de 51887) não converte **nenhum** a 15° ou 40° e 4 a 89°. Triângulo de polo e de borda de costura não é par coplanar; prometer a conversão neles era apontar o agente para um operador que volta `FINISHED` sem nada. Por isso o `_mesh_redo` só oferece `tris_to_quads` quando o triângulo é **maioria** (`tris * 2 >= faces`), e o resumo diz quantos sobraram quando não sobraram.

### 17.5 Custo, e por que os timeouts são 30 s e 60 s

`tool_perf.log`, no mesmo 5.2.2 do par dele:

| Chamada | Tempo |
|---|---|
| `analyze_mesh` no rosto de 52 mil vértices | **0,42 s** |
| `analyze_mesh` depois do refine (malha limpa) | 0,38 s |
| `analyze_mesh` do corpo | 0,02 s |
| `refine_mesh` default no rosto | **1,34 s** |
| `refine_mesh` repetido (nada a fazer) | 1,07 s |
| `analyze_mesh` numa malha de 251 001 vértices / 500 000 tris | **2,34 s** |
| `refine_mesh merge_doubles` na mesma | 4,54 s |
| `refine_mesh tris_to_quads` na mesma | **5,72 s** |

Daí `TIMEOUTS.analyze_mesh = 30 000` e `TIMEOUTS.refine_mesh = 60 000` ms: a régua lida uma malha foto→3D de meio milhão de tris em 2,3 s e o pior caso de limpeza medida 5,7 s, com folga para um GLB maior que o proxy usado no teste. A assinatura de shape keys tem dois caminhos deliberados: numpy **0,110 s** contra laço puro **0,676 s**, com as duas assinaturas **idênticas** (`prod_tools.log`) — o numpy é o bundled do Blender, então nenhum caminho depende de pacote instalado fora.

### 17.6 App: schema, gate, prompt

- **Espelho 1:1**: `analyze_mesh` e `refine_mesh` entram em `TOOLS` de [app/electron/toolschemas.cjs](../app/electron/toolschemas.cjs) com os mesmos limites do addon (`merge_factor` 0,000001–0,01, `max_island_verts` 1–4096, `quad_angle_deg` 1–89, `smooth_angle_deg` 1–179, `max_hole_sides` 0–32) e o `ops.items.enum` batendo com `MESH_REFINE_OPS` — o teste compara as nove strings, não um número solto.
- **Anúncio**: `getTools()` deixa passar qualquer nome que o addon anunciou, então nenhuma lista nova foi preciso tocar; as duas só aparecem com o addon conectado.
- **Leitura do turno**: `meshAuditTurn(audit, call, envelope)` ([app/electron/agent.cjs](../app/electron/agent.cjs)) grava `{issues, redo}` por objeto no `analyze_mesh` ok e **derruba** a entrada do objeto no `refine_mesh` ok. O `after` do refine traz contagens brutas, não o `redo` que a régua calcula — reimplementar a regra no app seria manter duas fontes da verdade — e deixar a leitura suja no lugar faria o gate cobrar de novo o `refine_mesh` que acabou de rodar, que é o laço de chamada idêntica do #87.
- **Gate** (`missingSteps`): com as duas tools anunciadas e o pedido sendo gente (`wantsPerson`) ou rosto (`wantsFace`), toda malha vestida do personagem (`^SN_Corpo`, `^SN_Face`, `^SN_Cabelo` ou material `SN_Mat_Pele`) sem leitura vira lacuna `analyze_mesh`; com leitura e `redo` cheio, a lacuna carrega **o JSON pronto que a régua devolveu** (`refine_mesh {"object":"SN_Face","ops":["merge_doubles"]}`) e manda reconferir. Uma cadeira não passa por essa porta; sem as tools, a porta fecha.
- **Prompt**: a seção **HIGIENE DA MALHA** só entra com as duas anunciadas e fixa o custo (0,38 s), os três defeitos que ela pega no rosto, que o `redo` é chamada pronta ("emita o JSON como ele veio"), que `fill_holes`/`smooth` não se pedem num rosto com chaves, e que `tris_to_quads` é para malha triangulada importada — se o resumo disser `intactos`, insistir com ângulo maior deforma. O prefixo continua byte a byte estável (teste dedicado), porque o estado vivo mora na última mensagem desde a #77.

### 17.7 Testes

[`blender/tests/test_refine.py`](../blender/tests/test_refine.py) — **111 checks, `RESULT PASS []`**: os três defeitos nomeados no `issues`, o `redo` pronto, a lista dos 22 campos conferida chave a chave e o `vertex_groups` recontado depois de criar um grupo no objeto (chutar o número fica vermelho), read-only com `rev` intacta, o fator velho (0,052 mm) criando a não-manifold que o padrão não cria, cada op do default cobrada uma a uma, o pico de viseme em milímetros, o `nada havia a fazer` da segunda chamada, as duas recusas `UNSUPPORTED` com o lábio e a gola no texto, `fill_holes`/`recalc_normals`/`auto_smooth`/`smooth` no que cada um **conta** no resumo, e o `tris_to_quads` nos dois lados (grade 32→0 com a chamada pronta no `redo`, esfera `intactos` e fora do `redo`). [`app/tests/mesh-quality.test.cjs`](../app/tests/mesh-quality.test.cjs) — **21 testes**: schemas e limites espelhados, o número medido dentro da descrição (não a promessa), `TIMEOUTS`, o gate cobrando a régua e devolvendo o JSON do redo, o refine derrubando a leitura e o gate passando a cobrar a conferência, a porta fechada sem as tools e uma cadeira fora dela, a seção do prompt nos dois lados e o prefixo estável.

## 18. Implementado: modelagem de forma

Schemas em [`modeling_schemas.json`](../blender/meshloom_addon/modeling_schemas.json), lidos pelo addon e pelo app; código em [`modeling.py`](../blender/meshloom_addon/modeling.py). Sem `location_m`, os pontos valem como coordenadas do mundo.

| Tool | O que faz |
|---|---|
| `add_shape` | `lathe` gira um perfil (vaso, pé torneado) e `height_m` fixa a altura final, `extrude` dá altura a um contorno, `sweep` passa uma seção por um caminho (tubo, alça), `loft` costura seções |
| `boolean_op` | recorta, une ou intersecta com o solver exato; se o resultado sair vazio ou igual, desfaz e responde erro |
| `edit_faces` | extrude, inset, bevel, scale, subdivide e delete nas faces escolhidas |
| `duplicate_object` | espelho (inclusive `xy`), radial e linear; o espelho é gravado na malha, sem escala negativa |
| `export_model` | GLB (relido do disco para conferir), STL em mm, OBJ, FBX ou `.blend`, em `<estado>/exports`; nunca sobrescreve e avisa quando textura procedural não vai para o GLB |

[`blender/tests/test_modeling.py`](../blender/tests/test_modeling.py) — 89 checks. Cena completa só com tools: [`reading_corner.py`](../blender/examples/reading_corner.py).

## 19. Implementado: pessoas e animais

Schemas em [`people_schemas.json`](../blender/meshloom_addon/people_schemas.json) e [`animals_schemas.json`](../blender/meshloom_addon/animals_schemas.json). As quatro tools leem o acervo baixado pelo app; sem ele respondem `LIBRARY_MISSING`.

| Tool | O que faz |
|---|---|
| `add_human` | pessoa vestida, com esqueleto, a partir de idade, altura, peso, pele, 53 traços de rosto, cabelo, barba, olhos, roupa e expressão; `face_seed` sorteia um rosto e o mesmo número repete o mesmo rosto |
| `edit_human` | muda só o que veio na chamada e mantém o resto, inclusive a animação |
| `add_animal` | um dos 61 animais, por espécie; toca um clipe e, com `travel_m`, percorre a distância com o passo no ritmo |
| `animate_animal` | troca o clipe, a velocidade ou o percurso; avisa quando a pata vai patinar |

- **Cabelo** ([`hair.py`](../blender/meshloom_addon/hair.py)): curvas de verdade, 22 penteados e 4 texturas. Com `hair_physics`, os fios-guia usam o nó Hair Dynamics do Blender 5.2 e o resto acompanha. Na exportação vira faixas de malha; o STL sai sem cabelo.
- **Animais** ([`animals.py`](../blender/meshloom_addon/animals.py)): cada clipe tem a altura da sola e a velocidade do passo medidas na montagem do acervo, então a pata toca o chão e o percurso escolhe o ritmo.
- **Crédito**: animal CC BY devolve autor e link no resultado, e o agente repassa.

[`blender/tests/test_living.py`](../blender/tests/test_living.py) cobre as quatro. Precisa do acervo em `~/.meshloom/programas/acervo` ou em `MESHLOOM_ACERVO_DIR`; aceita seções: `pessoas fisica penteados1 penteados2 andar animais`.

## 20. Implementado: peças modulares

Schema em [`modules_schemas.json`](../blender/meshloom_addon/modules_schemas.json), gerado das tabelas de peças por [`manual_pecas.py`](../blender/acervo/manual_pecas.py); rode-o ao criar peça, estilo ou material (o teste acusa se esquecer).

| Tool | O que faz |
|---|---|
| `add_module` | uma das 56 peças paramétricas, com medida, estilo, material e cor; `openings` abre vãos na parede, `repeat` faz fileira ou grade, `attach` encosta em outra peça |
| `snap_to` | encosta um objeto existente em outro, de qualquer lado, sem sobrepor |
| `build_house` | casa ou prédio pela planta em texto: paredes, portas ligando todos os cômodos à rua, janelas, pisos, laje e um telhado por bloco; a varanda fica aberta, com guarda-corpo e passagem, e a parede atrás dela é fachada |
| `build_layout` | cenário por mapa e legenda; rua, trilho, muralha, parede, cerca e guarda-corpo escolhem reta, curva, T ou cruzamento pelos vizinhos; as cópias dividem a malha |
| `find_part` | busca em português nos kits KayKit e na pasta `kits` do usuário |
| `add_part` | põe a peça achada, com material, na escala do kit ou na altura pedida |

- **Peças** ([`modules_build.py`](../blender/meshloom_addon/modules_build.py), [`modules_things.py`](../blender/meshloom_addon/modules_things.py)): origem no centro da base, frente para -Y. Peça nova é uma função e uma linha em `KINDS`; medida própria de um estilo vai em `STYLES`.
- **Materiais** ([`surfaces.py`](../blender/meshloom_addon/surfaces.py)): 29, com textura gerada em numpy e UV em metros. São imagens, então vão no GLB.
- **Kit do usuário** ([`parts.py`](../blender/meshloom_addon/parts.py)): o `.zip` é aberto só com malha e textura, sem sair da pasta, com limite de quantidade e tamanho. `.blend` fica de fora porque pode levar script.

[`blender/tests/test_modules.py`](../blender/tests/test_modules.py) monta cada peça em cada estilo e confere medida, faces do avesso, encaixe, vãos, cobertura do telhado, caminho até a rua e continuidade das ruas.

## 21. Implementado: veículos, natureza, som, luz e ajuste à mão

Schema em [`catalog_schemas.json`](../blender/meshloom_addon/catalog_schemas.json), gerado pelo mesmo [`manual_pecas.py`](../blender/acervo/manual_pecas.py).

| Tool | O que faz |
|---|---|
| `add_vehicle` / `edit_vehicle` | 15 modelos em peças filhas de uma raiz; `edit_vehicle` troca só o pedido e guarda o que o usuário mexeu |
| `edit_module` | refaz uma peça do `add_module` no lugar, com outra medida, estilo ou cor |
| `set_environment` | céu, interior ou estúdio no tamanho da cena; substitui a luz anterior |
| `make_low_poly` | refaz veículo e módulo na versão leve; simplifica pessoa, animal e malha importada |
| `find_sound` / `add_sound` / `edit_sound` | biblioteca CC0 e arquivos do usuário na linha do tempo |
| `add_motion_sound` | lê a animação de um objeto e monta a faixa de som dele |
| `export_video` | MP4 com som, renderizado noutro Blender escondido |

- **Carroceria** ([`bodywork.py`](../blender/meshloom_addon/bodywork.py)): uma casca contínua por curvas ao longo do carro, recortada por campos de distância (vidro, porta, farol, grade, caixa de roda). [`cars.py`](../blender/meshloom_addon/cars.py) tem a tabela de modelos: carro novo é uma linha em `MODELS`. [`bikes.py`](../blender/meshloom_addon/bikes.py) faz o mesmo para motos, com a direção no eixo inclinado do garfo.
- **Receita e mão do usuário**: a raiz guarda a receita; cada peça guarda como saiu do molde. Peça movida mantém o lugar, peça com malha ou material trocado é mantida e avisada; `reset` refaz tudo. Módulo editado à mão responde `EDITED_BY_HAND`.
- **Low poly** (`buildkit.low_poly`): a mesma função da peça, com menos lados, sem chanfro e com cor chapada. Decimar um carro pronto destruía roda e grade.
- **Motor** ([`engine_sound.py`](../blender/meshloom_addon/engine_sound.py)): explosões de cada cilindro no compasso do virabrequim, pelo câmbio e pela carga que saem da velocidade da cena. Gravação pronta não acerta o quadro da troca de marcha.
- **Painel Ajustar**: `object_form` devolve os campos da peça e o app edita pelas mesmas tools, com lista fechada em [`main.cjs`](../app/electron/main.cjs). `scene_sound` entrega a mixagem, que o app toca em sincronia com o quadro.

Testes: [`test_vehicles.py`](../blender/tests/test_vehicles.py) e [`test_sound_stage.py`](../blender/tests/test_sound_stage.py). Os de som pulam sem a biblioteca.

## 22. Implementado: conjuntos em componentes, prédios, monstros e roupa

| Tool | O que faz |
|---|---|
| `add_building` / `edit_building` | 21 tipos de prédio, com fachada, térreo, cobertura e acessórios trocáveis |
| `build_house` com `version` componentes / `edit_house` | a mesma planta com cada parede, janela, porta, piso e telhado solto |
| `add_monster` / `edit_monster` / `animate_monster` | 36 monstros e o tipo livre; ciclo de parado, andar, voar, atacar e rugir |
| `wear_item` | veste acessório, armadura ou arma em pessoa ou monstro, no tamanho do corpo |
| `make_version` | junta um conjunto numa malha só ou separa em componentes |

- **Conjunto** ([`assembly.py`](../blender/meshloom_addon/assembly.py)): uma raiz com a receita e peças que são módulos comuns do `add_module`. Tipo novo é uma `Family` com `check` (valida e completa), `plan` (devolve as `Piece`) e `fields` (painel). Cada peça guarda a receita que veio do conjunto (`meshloom_own`) e a atual (`meshloom_spec`): ao refazer, a diferença entre as duas é o que a pessoa mudou, e é somada ao molde novo. Lugar, malha editada e animação também ficam; `reset` refaz tudo.
- **Prédio** ([`buildings.py`](../blender/meshloom_addon/buildings.py)): tipo novo é uma linha em `KINDS`. A peça `fachada` ([`modules_facade.py`](../blender/meshloom_addon/modules_facade.py)) cobre vários andares com `floors` e `count`, então uma torre de 24 andares são 17 objetos.
- **Carne** ([`organic.py`](../blender/meshloom_addon/organic.py)): bolas, membros e cortes num campo de distância, virando quads lisos por rede de superfície em numpy. Roupa é a mesma pele cortada nas aberturas e engrossada para dentro (`hollow`, `open`).
- **Monstro** ([`monsters.py`](../blender/meshloom_addon/monsters.py), [`modules_monster.py`](../blender/meshloom_addon/modules_monster.py)): a origem de cada peça é a junta. `BODY` e `HEAD` dizem onde cada uma se prende; cabeça nova é um ramo em `cabeca` e uma linha em `HEAD`. A raiz é o corpo, no alto das pernas; `location_m` continua sendo o chão (`lift`).
- **Vestir** ([`wear.py`](../blender/meshloom_addon/wear.py)): em pessoa, mede a malha presa a cada osso, com a roupa, porque a pele coberta não existe; em monstro, usa a peça. `edit_human` refaz a pessoa e veste tudo de novo.
- **Versões** ([`houses.py`](../blender/meshloom_addon/houses.py)): ao juntar, cada face guarda de que peça veio, e separar devolve as mesmas peças. Malha sem essa marca se separa por ilhas soltas, ou por material se passar de 160 ilhas.
- **Rua e plantas**: [`modules_street.py`](../blender/meshloom_addon/modules_street.py) usa as alturas da `rua` (asfalto 0,12, calçada 0,27); [`modules_plants.py`](../blender/meshloom_addon/modules_plants.py) tem folha solta para montar planta própria.

Testes: [`test_sets.py`](../blender/tests/test_sets.py) (`-- predios`, `-- monstros` ou `-- resto` roda uma parte).
