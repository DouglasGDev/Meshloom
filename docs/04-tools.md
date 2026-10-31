# Tools do agente

> Documento 4 de 7. Contrato das tools, envelope de resultado, classes de latência, JSON Schemas, erros e conjuntos por estágio. As tools são pequenas e incrementais por design: cada chamada deve produzir **uma mudança visível** (ou uma leitura barata).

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
| `frame_view` | câmera | L1 | none | Enquadra objetos/vista, com transição opcional |
| `set_shading` | visual | L1 | none | Sólido/material/render, overlays |
| `ensure_collection` | estrutura | L0 | native | Garante coleção/subcoleção |
| `add_primitive` | criação | L1 | native | Cubo, cilindro, cone, esfera, toro |
| `build_blockout` | criação em lote | L1–L2 | native | N volumes com progresso por peça |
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
| `bake_physics` | física | L2–L3 | none | Simula e grava o point cache |
| `add_camera` | cena | L1 | native | Câmera com lentes, ortho, mira por `look_at`, ativa/olhar pela câmera |
| `add_light` | cena | L1 | native | SUN/AREA/POINT/SPOT com energia, cor, tamanho e mira |
| `configure_scene` | cena | L1 | native | Mundo, engine, resolução, samples, film, fps, faixa |
| `render_camera` | leitura visual | L2–L3 | none | Render pela câmera → PNG artifact, restaura ajustes |
| `add_audio` | áudio | L1 | native | Som na sequência de vídeo, estende o fim da linha do tempo |
| `generate_voice` | áudio (app) | L2 | none | Voz pt-BR do Windows (SAPI) → WAV local |
| `export_asset` | exportação | L3 | none | GLB/FBX/BLEND + verificação de reimportação |
| `save_blend` | exportação | L2–L3 | none | Salva cópia no workspace |
| `checkpoint` | meta | L2 | snapshot | Cria checkpoint manual |
| `restore_checkpoint` | meta | L2 | snapshot | Restaura beat |
| `update_plan` | meta | L0 | none | Plano com exatamente um item ativo |
| `ask_user` | meta | L0 | none | Pergunta bloqueante com opções |
| `python_exec` | escape | variável | native | Código Python restrito e auditado |
| `finish` | meta | L0 | none | Relatório final, com gate de validação |

## 5. Schemas principais

> Convenções: `Vec3 = [number, number, number]`; metros; graus; Z-up. `name` segue `^SN_[A-Za-z][A-Za-z0-9_]{1,63}$`. Todos os schemas são `additionalProperties: false`.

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

Resultado: objeto com `rev`, `scene`, `units`, `objects[]` (nome, tipo, pai, loc, dims, tris, materiais, modificadores), `materials[]`, `actions[]`, `selection[]`, `frame`, e os blocos `render` (engine, resolução, samples, film transparente), `world` (cor e força), `camera` (nome, tipo, lente/ortho) e `audio` (strips com faixa e volume). Acima de `max_objects`, agrega por coleção.

### 5.2 `add_primitive`

```json
{
  "title": "add_primitive",
  "description": "Cria uma primitiva com dimensões de bounding box em metros, já com nome e pai. Use rest_on para apoiar a peça sobre outra: a tool calcula o z pelo topo do apoio e cria o parent; com rest_on, location_m define x,y (ex.: pernas nos cantos do assento). Campos omitidos usam padrões: type cube, name SN_<Tipo> único, dimensions_m 1×1×1 m (toro 1×1×0,25), location_m (0,0,altura/2) no chão; o resultado informa \"Padrões aplicados\".",
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "type": { "enum": ["cube", "cylinder", "cone", "sphere", "torus"], "description": "Padrão: cube." },
    "name": { "type": "string", "pattern": "^SN_[A-Za-z][A-Za-z0-9_]{1,63}$", "description": "Padrão: SN_<Tipo> único." },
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
          "name": { "type": "string", "pattern": "^SN_[A-Za-z][A-Za-z0-9_]{1,63}$" },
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
    "name": { "type": "string", "pattern": "^SN_Mat_[A-Za-z0-9_]{2,48}$" },
    "base_color": { "type": "string", "pattern": "^#[0-9A-Fa-f]{6}$", "description": "Cor base sRGB em hex, ex.: #8B5A2B." },
    "preset": { "enum": ["fabric", "wood", "leather", "metal", "glass", "plastic", "custom"] },
    "roughness": { "type": "number", "minimum": 0, "maximum": 1 },
    "metallic": { "type": "number", "minimum": 0, "maximum": 1 },
    "sheen": { "type": "number", "minimum": 0, "maximum": 1 },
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
    "material": { "type": "string", "pattern": "^SN_Mat_[A-Za-z0-9_]{2,48}$" },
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
| `OBJECT_EXISTS` | Nome duplicado em criação | Escolher outro nome ou usar `duplicate_object` |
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
| `scene_digest`, `scene_diff`, `capture_viewport`, `render_camera`, `validate_mesh` | true | false | true | false |
| `set_transform`, `set_shading`, `frame_view`, `configure_scene`, `update_plan` | false | false | true | false |
| `add_primitive`, `add_camera`, `add_light`, `add_audio`, `generate_voice`, `create_material`, `assign_material`, `uv_unwrap`, `keyframe_channel` | false | false | false | false |
| `edit_faces`, `boolean_op`, `delete_object`, `python_exec`, `restore_checkpoint` | false | true | false | false |
| `export_asset`, `save_blend` | false | false | false | false |
| `finish`, `ask_user` | true | false | true | false |

Progresso: `build_blockout`, `export_asset`, `save_blend` e `python_exec` (quando > 1 s) emitem `notifications/progress`.

## 8. Toolsets por estágio

| Estágio | Tools |
|---|---|
| `prep` | scene_digest, ensure_collection, frame_view, set_shading, add_camera, add_light, configure_scene, update_plan |
| `blockout` | build_blockout, add_primitive, set_transform, duplicate_object, mirror_object, scene_digest, capture_viewport, update_plan |
| `refine` | edit_faces, add_modifier, apply_modifier, boolean_op, shade_smooth, validate_mesh, capture_viewport, set_origin |
| `materials` | create_material, assign_material, uv_unwrap, set_shading, capture_viewport |
| `animation` | keyframe_object, set_frame, control_playback, frame_view, capture_viewport, generate_voice, add_audio |
| `validate` | validate_mesh, capture_viewport, render_camera, restore_checkpoint |
| `export` | validate_mesh, render_camera, export_asset, save_blend, finish |

Modelos locais: 6–9 tools por estágio, sempre incluindo `scene_digest`, `update_plan` e `capture_viewport`. Modelos `high`: catálogo completo, incluindo `python_exec` (desligável por `MESHLOOM_DISABLE_PYTHON=1`).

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
- Um movimento inteiro vive em UMA ação. Chamadas seguintes com o mesmo `action_name` somam chaves na mesma ação (nunca recriam); chaves no mesmo frame substituem as antigas. Não existe `replace`. `action_name` opcional segue `^SN_[A-Za-z][A-Za-z0-9_]{1,63}$`.
- A faixa da cena é expandida para cobrir as chaves (nunca encolhida). Use `set_frame` com `frame_end` para encurtar o playback.
- No Blender 5.2 as ações são em camadas: a tool lê as curvas por `action.layers[].strips[].channelbags[].fcurves`, não por `action.fcurves` (removido).

### 11.2 `set_frame` e `control_playback`

- `set_frame {frame, frame_start?, frame_end?, fps?}` move a linha do tempo e ajusta a faixa; retorna frame, faixa e fps reais.
- `control_playback {action: "play"|"pause", from_frame?}` usa `screen.animation_play`/`animation_cancel`. Durante o play o espelho mostra a animação ou a simulação ao vivo. O play roda uma vez: um watchdog de frame pausa sozinho no `frame_end` e deixa a cena parada nele, então o agente captura o estado assentado e volta ao frame 1 antes de encerrar o turno.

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

## 12. Implementado: câmera, luz, cena, render e áudio

Fecham o circuito de "modelador completo": o agente enquadra, ilumina, configura o render, renderiza de verdade e coloca voz/trilha na sequência. Todas as tools rodam no addon, exceto `generate_voice`, que roda no app (Node) e entrega um WAV ao `add_audio`.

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

- `look_at` aceita nome `SN_*` (mira no centro do bbox) ou `[x,y,z]`; é incompatível com `rotation_deg`. Sem nenhum dos dois, a câmera nasce mirando o centro da coleção.
- `lens_mm` 8–300 (padrão 50). `type: "ortho"` usa `ortho_scale_m` (0,1–500) em vez de lente.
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
- É leitura visual (não muta a cena), mas o PNG vira `artifact.created` como o `capture_viewport`, então o agente vê o render no turno seguinte. Retorna `artifact_id`, `path`, `camera`, `width`, `height`, `bytes`, `ms`, `engine`. Falha vira `RENDER_FAILED`.

### 12.5 Áudio e voz

```json
{ "path": "C:/Users/<user>/.meshloom/audio/voice-<id>.wav", "name": "SN_Voz", "frame_start": 12, "volume": 0.9 }
```

- `add_audio` exige caminho absoluto existente com extensão WAV/MP3/OGG/FLAC e no máximo 50 MB. Cria o strip na sequência de vídeo (`sequence_editor_create()`), no canal pedido (1–32), com volume 0–1 e frame inicial; estende `scene.frame_end` até `strip.frame_final_end` (nunca encurta). Nome duplicado → `AUDIO_EXISTS`; arquivo ausente → `FILE_NOT_FOUND`; recusa do sequencer → `AUDIO_FAILED`.
- `generate_voice` (app, `app/electron/voice.cjs`) sintetiza texto em pt-BR com o SAPI do Windows (`System.Speech.Synthesis`), voz padrão pt-BR com fallback para a primeira instalada, rate −10..10, texto 1–600 caracteres. O texto vai num arquivo UTF-8 temporário e os argumentos são passados em argv para o PowerShell, sem interpolação de shell. Devolve `path`, duração e voz; o agente encadeia com `add_audio` usando o path exato. Só é anunciada quando o addon anuncia `add_audio`.
- O digest expõe `audio: [{name, frame_start, frame_end, volume}]`, então o agente confere a trilha pelo estado real.

### 12.6 Digest, artefatos e testes

`scene_digest` agora devolve também `render` (engine, resolução, percentage, samples, film transparente), `world` (nome, cor, força), `camera` (nome, tipo, lente/ortho) e `audio`. O evento `artifact.created` é emitido para `render_camera` além de `capture_viewport`, com `pendingImage` para a revisão visual.

[`blender/tests/test_scene.py`](../blender/tests/test_scene.py) cobre câmera (look_at com dot 1.0, lente 85, ortho 2,5, `activate:false`, erros `OBJECT_EXISTS`/`INVALID_PARAM`), luzes area/sun/spot (energia, tamanho, cor, ângulo, blend, look_at), `configure_scene` em Cycles (mundo #202830, força 0,75, 320×180, 16 samples, fps 24, frames 1–48), warning do Workbench para samples, engine inválido, um render Cycles real de 128×72 com PNG no state dir e restauração das configurações, `add_audio` com WAV real (frame 5, volume 0,8, fim da cena estendido), digest com `camera`/`render`/`world`/`audio` e `python_exec` habilitado por padrão, import bloqueado e off-switch por `MESHLOOM_DISABLE_PYTHON=1`. No app, [`app/tests/voice.test.cjs`](../app/tests/voice.test.cjs) cobre o parse de WAV, validações, uma síntese SAPI real, o resumo com o próximo `add_audio` e o anúncio condicional das tools.
