# Roadmap de implementação

> Documento 6 de 8. Fases, escopo, demos, critérios de saída, riscos e estratégia de testes. Premissa: 1 engenheiro full-stack + 1 engenheiro Blender/Python; ~11 semanas até o fim da P3. Solo, ~16–20 semanas.

## 1. Princípio de sequenciamento

A primeira coisa construída é a coisa mais difícil de simular: **o loop ao vivo**. Nada de "depois a gente pluga no Blender". Se o loop não emocionar na P0, o produto não existe; é melhor descobrir em duas semanas do que em três meses.

Ordem de prioridade em todas as fases:

1. Ver acontecer (evento + frame + narração).
2. Ver o que foi feito (card + diff + histórico).
3. Poder interromper e reverter.
4. Qualidade do resultado.
5. Cobertura de modelos/formatos/plataformas.

## 2. P0 — Live Loop (2 semanas)

**Status (2026-10-29):** implementado e executado de ponta a ponta com LLM real; métricas no [README § Estado](../README.md#estado). A meta de 1,5 s não é atendida no primeiro turno com `gemma4` local (13–36 s até a primeira tool); turnos de ajuste ficam em ~1,9 s.

**Objetivo:** provar que um comando em linguagem natural vira geometria visível no Blender aberto, com feedback em menos de 1,5 s e sem caixa preta.

### Escopo

- Addon: handshake, token, dois sockets, fila + `bpy.app.timers`, `undo_push`, `scene_rev`, diff de objetos/transformações, captura `GPUOffScreen` com fallback, arquivo de descoberta.
- App: Electron + React, bridge, event log SQLite, chat com streaming de um provider (OpenAI-compatible), espelho por `MessagePort`, feed de ações.
- Tools: `scene_digest`, `add_primitive`, `set_transform`, `capture_viewport`, `update_plan`, `python_exec` (guardado).
- Guardas mínimas: narração sintética, bloqueio fora do workspace, card para toda tool.
- Interrupção: soft stop com pausa ao fim da tool.

### Demo (roteiro de 3 min)

1. Abrir Blender, conectar.
2. "Faça um cubo de 0,5 m, uma esfera de 0,3 m e um cilindro de 0,4 m; coloque a esfera sobre o cubo."
3. O usuário vê cada peça aparecer, a narração com dimensões, o espelho, o feed, o digest.
4. "Mova o cubo 10 cm para a direita" durante a execução de outra tool → soft stop + retomada.
5. Fechar e reabrir o app → sessão e cena sincronizadas.

### Critérios de saída

| Critério | Meta |
|---|---|
| Primeiro pixel após o envio | p50 ≤ 1,5 s, p95 ≤ 3 s |
| Espelho | ≥ 8 fps em 640×360 |
| Sessão contínua | 30 min / 100 tools sem crash do bridge |
| Cobertura de cards | 100% das tool calls |
| Chamadas `bpy` fora da main thread | 0 (teste estático + runtime assert) |
| Interrupção | pausa ≤ 1 s, sem perda do que já foi aplicado |
| Reconexão | ≤ 3 s, com digest correto |

### Fora de escopo (explícito)

Materiais, animação, visão, checkpoints por beat, MCP externo, múltiplos providers, empacotamento, branching.

### Critério de morte

Se o espelho não passar de 6 fps em hardware de referência **e** a captura via `render.opengl` não estabilizar, trocar a estratégia para captura de janela do SO (Windows Graphics Capture / ScreenCaptureKit / PipeWire) antes de seguir. Não empurrar com um espelho ruim.

## 3. P1 — Agent Workspace (3 semanas)

**Objetivo:** transformar o loop em um workspace legível: plano, beats, checkpoints, interrupção com orientação e o primeiro resultado "de portfólio".

### Escopo

- Runtime: máquina de estados, beat, despacho imediato, orçamento, guardas, fila de orientação.
- Plano visível + `update_plan` com exatamente um item ativo.
- Checkpoint por beat: snapshot da coleção + thumbnail; restaurar; undo nativo por tool.
- `build_blockout` com progresso por peça e `stagger_ms`.
- `add_modifier` (bevel/subsurf), `shade_smooth`, materiais (`create_material`, `assign_material`), `set_shading`.
- Validação básica: `validate_mesh` (manifold, normais, escala, bbox, polycount) + captura.
- Toolset por estágio; narração sintética; inspetor de contexto (versão simples).
- MCP server interno com registry compartilhado (sem exposição externa ainda).

### Demo

Foto de uma cadeira ou mesa → blockout em menos de 2 min, com o usuário interrompendo aos 40 s para mudar uma proporção. O agente absorve, ajusta e conclui o estágio com uma captura validada.

### Critérios de saída

| Critério | Meta |
|---|---|
| `narration_coverage` | 100% (sintéticas ≤ 2%) |
| `silent_gap` p95 | ≤ 3 s |
| Restaurar beat | p50 ≤ 1,5 s |
| Edições fora do workspace | 0 |
| Sessões golden | 20, com 2 modelos (1 cloud, 1 local 14B) |
| Resultado | blockout de cadeira reconhecível em ≤ 2 min |

## 4. P2 — Qualidade e Animação (3 semanas)

**Objetivo:** entregar o walkthrough completo: geometria refinada, materiais, validação visual, animação e export verificado.

### Escopo

- `edit_faces` (inset/extrude/bevel/subdivide/delete), `boolean_op`, `uv_unwrap`, `apply_modifier`, `set_origin`.
- `keyframe_channel`, `set_frame`, `play_animation`; hierarquia para partes móveis; preview no viewport.
- Validação visual: captura anexada ao modelo; comparação com o brief; correções; capturas de frames de animação.
- `export_asset` GLB/FBX + `verify_reimport`; `save_blend`.
- Thumbnails automáticas por beat; storyboard no thread; inspector completo; replay de eventos (sem vídeo).
- Prompt v1.0 + variante local; sessões golden de qualidade.
- Já entregues no build atual, antes do prazo: referências visuais (até 4 imagens + brief), rigging (`add_armature`, `bind_armature`, `pose_bone`), vozes neurais Edge com fallback SAPI e elenco por personagem (`list_voices`, `generate_voice`) e rosto humano com fala (`add_face`, `set_face_pose`, `lip_sync_face`, `inspect_face`, `lip_sync` com Rhubarb).

### Demo

O walkthrough de [05-walkthrough.md](05-walkthrough.md) inteiro: foto → cadeira com gavetas → correção do usuário → materiais → validação → animação → GLB reimportado.

### Critérios de saída

| Critério | Meta |
|---|---|
| Assets aprovados | 3/3 (cadeira, mesa, luminária) |
| Erros de tool | ≤ 5% das chamadas |
| Validação visual | 100% dos estágios com captura comparada |
| Animação | start/mid/end checados; playback visível |
| Export | reimportação ok em 100% dos casos |
| `narration_to_pixel` | p50 ≤ 350 ms |
| Qualidade VLM | nota ≥ 4/5 em silhueta e proporção em 2 de 3 assets |

## 5. P3 — Plataforma (3 semanas)

**Objetivo:** produto instalável, model-agnostic de verdade, recuperável e extensível.

### Escopo

- Providers: OpenAI-compatible, Anthropic, Gemini, Ollama, LM Studio, llama.cpp, vLLM; model doctor; perfis `Cloud Fast`, `Local`, `Quality`, `Demo`, `Instant`.
- Toolsets automáticos por `toolReliability`; decodificação gramatical para locais; reparo de schema.
- MCP externo (stdio + HTTP local), read-only por padrão, token de pareamento.
- Branching, replay, retomada após crash, troca de modelo no meio da sessão.
- Empacotamento: electron-builder, assinatura Windows (Azure Trusted Signing/EV), notarização macOS, AppImage/deb Linux; auto-update.
- Onboarding: instalar addon ou lançar Blender com bootstrap; diagnóstico de conexão.
- Telemetria opt-in, custo/tokens por sessão, export de logs.

### Critérios de saída

| Critério | Meta |
|---|---|
| Providers | 7 endpoints testados; 4 famílias de protocolo (OpenAI-compatible, Anthropic, Gemini, Ollama); matriz de capacidades publicada |
| Modelo local | 14B completa a cadeira em ≤ 2× o tempo cloud |
| Instaladores | Windows, macOS, Linux; atualização funciona |
| Sessão longa | 8 h de uso interativo sem vazamento/crash |
| Recuperação | matar Blender/app no meio de um beat e retomar |
| MCP | cliente externo executa `scene_digest` e `capture_viewport` read-only |

## 6. P4 — Profundidade (contínuo)

Só depois de P3, guiado por uso real:

- Retopo assistido, sculpt de detalhe, normal maps a partir de high-poly.
- Turntable automático e render de sequência de frames (o render still pela câmera com Cycles/EEVEE e a luz em 3 pontos já existem em `render_camera` e `add_light`).
- Templates de categoria (cadeiras, mesas, luminárias) como *pointers*, não como geometria rígida.
- Bibliotecas de materiais do usuário e consistência entre assets.
- Colaboração/export de sessão para revisão.
- Formatos adicionais (USDZ, OBJ, STL) e pipelines de jogo (LOD, colisão).

## 7. Riscos

| Risco | Prob. | Impacto | Mitigação | Sinal precoce |
|---|---|---|---|---|
| `bpy` fora da main thread derruba o Blender | Média | Alto | Fila + timer + assert; teste de estresse | Crash intermitente em P0 |
| Assinatura de `GPUOffScreen` muda entre versões | Alta | Médio | Sem `compat.py`: alvo fixo em Blender 5.x; matriz de testes manual | Captura falha fora de 5.x |
| Modelos locais erram schemas | Alta | Médio | Toolsets, gramática, model doctor, reparo | Erro de tool > 15% |
| Snapshot por beat custa caro | Média | Médio | Snapshot da coleção, poda, a cada 2 beats se > 300 ms | Hitch visível |
| Contexto infla e TTFT sobe | Média | Alto | Digest/diff, resumo, limites, telemetria por bloco | TTFT > 1,5 s |
| Usuário perde trabalho | Baixa | Altíssimo | Escopo, checkpoints, confirmação, snapshots | Qualquer relato |
| LLM cloud instável/cara | Média | Médio | Fallback, perfis, custo visível, local | 429/timeout frequente |
| Empacotamento/assinatura | Média | Médio | Começar cedo na P3, CI de release | Atraso no instalador |
| MCP externo vira vetor de abuso | Baixa | Alto | Read-only padrão, token, auditoria | Chamada não pareada |
| Scope creep (sculpt/retopo) | Alta | Alto | P4 só com uso real; critérios de saída | Pedidos antes da P2 |

## 8. Estratégia de testes

| Nível | O que cobre | Ferramenta |
|---|---|---|
| Unitário | Parsing de protocolo, validação de schema, projeção de diff, orçamento de contexto | Vitest |
| Contrato | JSON Schemas gerados vs espelho Python; fixtures de tool calls | Vitest + pytest |
| Integração Blender | Cada tool, diff, captura, snapshot, cancelamento, em headless | `blender -b --python tests/addon/run.py` |
| E2E | Electron + Blender real + LLM mock determinístico; UI e eventos | Playwright |
| Golden sessions | 12 cenários; eventos, tempo, validação, capturas | Runner próprio |
| Modelos reais | Nightly cloud + local; aderência, latência, qualidade VLM | Runner + juiz VLM |
| Performance | Orçamentos de [07-latency.md](07-latency.md) em CI | Mock de provider + cena fixa |
| Caos | Matar Blender/app, atrasar frames, derrubar provider | Scripts de fault injection |
| Segurança | Prompt injection, escape de `python_exec`, path traversal, SSRF | Fixtures + revisão |

### Teste de contrato do addon

Os schemas de `packages/protocol` geram JSON Schema. Um teste compara cada schema com a implementação Python (nomes, tipos, enums, obrigatórios) e falha o CI em divergência. Sem isso, o agente descobre o erro em produção.

### Teste de vivacidade automatizado

O LLM mock emite uma sequência roteirizada de narração e tools com atrasos fixos. O runner mede `narration_to_pixel`, `silent_gap`, cobertura de cards e fps do espelho. Uma regressão de 20% falha o build.

## 9. Métricas de produto

| Métrica | O que revela | Meta P3 |
|---|---|---|
| Tempo até o primeiro objeto | Onboarding percebido | ≤ 3 s |
| Tempo até um resultado "reconhecível" | Valor antes do detalhe | ≤ 2 min |
| Taxa de conclusão de tarefa | Utilidade | ≥ 80% |
| Interrupções por sessão | Controle percebido | 1–3 (saudável) |
| Reversões por sessão | Segurança percebida | < 1 (não deve ser necessário reverter muito) |
| Sessões com export | Entrega real | ≥ 60% |
| Custo médio por asset | Viabilidade | ≤ US$ 0,50 no perfil Cloud Fast |
| NPS de "eu vi o que aconteceu" | Coração do produto | ≥ 70 |

## 10. Definição de pronto do produto (P3)

Um usuário novo, em uma máquina limpa:

1. instala o Meshloom;
2. conecta o Blender em menos de 2 minutos (instalador ou bootstrap);
3. arrasta uma foto e descreve o objeto;
4. vê o primeiro volume em segundos e o resultado reconhecível em minutos;
5. interrompe uma vez, corrige, e a correção é absorvida;
6. termina com um GLB animado, validado e reimportado;
7. entende o que aconteceu sem abrir um log.

Se qualquer um desses passos falhar, o produto não está pronto — independentemente da qualidade média dos assets.
