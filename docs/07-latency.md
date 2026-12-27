# Latência e feedback visual constante

> Documento 7 de 8. Orçamento por salto, decisões técnicas, truques de pipeline, anti-padrões e instrumentação. Complementa [02-liveness.md](02-liveness.md).

## 1. Orçamento por salto

Metas de projeto em máquina de referência (Ryzen 7 / Apple M3, Blender aberto, cena de ~20 k tris):

| Salto | p50 | p95 | Observação |
|---|---|---|---|
| Tecla → eco na UI | 16 ms | 40 ms | Input local; nunca espera rede |
| Envio → primeiro token (cloud) | 450 ms | 900 ms | Prompt cacheado, modelo sem thinking |
| Envio → primeiro token (local warm) | 250 ms | 700 ms | 7–14B, keep-alive, mesmo prefixo |
| Token → paint | 16 ms | 33 ms | Batching por rAF (30 Hz) |
| Args completos → dispatch | 5 ms | 15 ms | Validação zod + fila |
| Dispatch → addon enfileira | 3 ms | 10 ms | TCP loopback |
| Fila → início do `bpy` | 16 ms | 40 ms | Timer de 60 Hz |
| Operação `bpy` L1 | 20 ms | 120 ms | Primitiva, transform, material |
| Operação `bpy` L2 | 200 ms | 700 ms | Boolean, subdiv, unwrap |
| Mutação → `scene.diff` | 25 ms | 80 ms | Diff incremental |
| Diff → paint | 16 ms | 40 ms | Projeção no store |
| Mutação → frame no espelho | 60 ms | 150 ms | Captura 640×360 + encode |
| Beat → próxima narração | 300 ms | 800 ms | Inclui pacing de 500 ms |
| Pausar → estado pausado | 150 ms | 500 ms | Soft stop |
| Restaurar checkpoint | 300 ms | 1.200 ms | Snapshot da coleção |
| Export GLB + verificação | 1,5 s | 5 s | Com progresso |

**Métrica-mãe:** `narration_to_pixel` — da frase que anuncia a mudança até o frame que a mostra. Meta p50 ≤ 350 ms, p95 ≤ 800 ms para tools L1.

## 2. Onde o tempo vai

Um beat típico de 3 s:

```
LLM pensa + streama texto      ██████████░░░░░░░░░░░░  900 ms
Args da tool streamam          ░░░█████░░░░░░░░░░░░░░  300 ms
Despacho + fila + bpy          ░░░░░░░░███░░░░░░░░░░░  120 ms
Evento + paint                 ░░░░░░░░░░░██░░░░░░░░░   60 ms
Pacing / leitura               ░░░░░░░░░░░░░█████████  900 ms
Próximo turno do LLM           ░░░░░░░░░░░░░░░░░█████  600 ms
```

Conclusões que orientam o design:

1. **O LLM domina.** Qualquer economia de 100 ms no caminho Blender é irrelevante se o turno do modelo leva 1,5 s. Por isso: prompts curtos, cache, tools pequenas, despacho imediato.
2. **O pacing é intencional.** Parte do "tempo" é tempo de leitura. Não é latência a eliminar; é latência a controlar.
3. **O feedback do Blender precisa ser independente do LLM.** Quando o modelo está pensando, o espelho e os eventos continuam vivos.

## 3. Decisões técnicas

### 3.1 Despacho de tool call durante o stream

Não espere `finish_reason`. Assim que o JSON de uma tool call fecha, valide e enfileire. Em provedores que emitem texto e tool calls no mesmo turno, a execução se sobrepõe à geração restante.

- OpenAI: `tool_calls[].function.arguments` chega em deltas; acumule e parseie no fechamento.
- Anthropic: `input_json_delta`; o bloco `tool_use` termina com `content_block_stop`.
- Gemini: `functionCall` normalmente chega completo; dispare na chegada.
- Ollama/llama.cpp: idem, com validação extra de schema.

Custo: uma tool pode começar antes de o modelo "terminar de falar". Se o texto posterior contradizer a ação, o runtime trata como correção narrada e o usuário vê — não esconde.

### 3.2 Cache de prompt

O runner do llama.cpp reutiliza o KV pelo **prefixo comum mais longo**: o primeiro
byte diferente entre duas chamadas invalida tudo o que vem depois dele. O que o app
controla é onde cada coisa está na lista de mensagens — a ordem em que o runner serializa
`tools` e `system` no template é dele, e é por isso que o único byte que muda no turno tem
de ser nosso, na última mensagem:

```
system estático → histórico (append-only) → bloco de estado vivo   (tools: campo à parte do pedido)
```

- `buildSystemPrompt` (app/electron/prompt.cjs) recebe só `config`, `tools` e `visionOn`. Ele não
  vê o digest nem o texto do pedido: uma cláusula por pedido mudaria o prefixo entre turnos.
- `buildStatePrompt` monta o bloco `ESTADO ATUAL DO BLENDER` (motor 3D, materiais, armaduras,
  elenco de vozes, plano, objetos e a linha `CENA` com rev por último) e o agente o envia como
  **última mensagem** do turno, reescrita a cada iteração. É o único lugar do prompt que muda por
  iteração.
- Dentro do bloco, a ordem vai do menos volátil ao mais volátil; a linha `CENA` com o rev é a última
  coisa viva, e depois dela só vem uma instrução fixa de responder (texto constante, custa o mesmo
  nos dois layouts).
- O `contextCache` do agente guarda o prefixo já compactado e só acrescenta o histórico novo
  (`contextHistory`/`stashContext`, app/electron/agent.cjs), de modo que recompactar não reescreve
  o meio da conversa.
- OpenAI (o outro provedor implementado): prefixo idêntico byte a byte; qualquer aleatoriedade no
  início zera o cache.
- Anthropic `cache_control` no fim do bloco estável e Gemini `cachedContent` explícito: **contrato
  alvo**, nenhum dos dois provedores existe no código hoje — `provider.cjs` fala com Ollama e OpenAI.

**Medido em 2026-11-05** (Ollama 0.40.13, RX 9060 XT, `qwen3-vl:4b-instruct`, `num_ctx` 32 768,
system real de 35 819 caracteres com o estado ainda dentro + 44 schemas; `.probe/ctx77/bench-antes.txt`):

| condição                                        | prefill   | 1º token |
| ----------------------------------------------- | --------- | -------- |
| prefixo frio (26 147 tokens)                    | 19 757 ms | 37 002 ms (com 16 463 ms de carga do modelo) |
| mesmo prefixo repetido                          | 37 ms     | 790 ms   |
| **só o dígito do `rev` trocado no system**      | **14 092 ms** | 15 705 ms |
| bloco de estado na última mensagem, bloco novo  | 338 ms    | 3 057 ms |
| bloco de estado na última mensagem, trocado     | 339 ms    | 1 172 ms |
| `num_ctx` trocado de 32 768 para 24 576         | 16 981 ms + 14 994 ms de recarga do modelo | parede 32 929 ms (a resposta não chegou ao 1º token) |

O par "novo / trocado" é o que o layout novo custa de verdade: a primeira vez que o bloco de
estado aparece, os ~220 tokens dele entram no prefill; nas rodadas seguintes a troca inteira do
bloco — rev, objetos, física, câmera — sai em 339 ms. A decodificação ficou entre **31,2 e 33,9
tok/s** nas seis condições: a queda que o issue #77 registrou nunca foi decodificação, foi
pré-preenchimento completo repetido. Trocar `num_ctx` recarrega o modelo e é o pior caso possível —
por isso ele é fixo por configuração.

Rodada a rodada, com o mesmo conteúdo e a cena mudando a cada passo, nos dois layouts (6 rodadas,
system estático real de 40 633 caracteres + as 44 tools daquele build, antes da régua de higiene; `.probe/ctx77/ab-estado.txt`):

| layout                                     | prefill das rodadas 2–6                            | soma    |
| ------------------------------------------ | -------------------------------------------------- | ------- |
| estado dentro do system (antes)            | 13 303 / 13 702 / 13 959 / 14 217 / 14 447 ms      | 69 628 ms |
| estado na última mensagem (depois)         | 867 / 876 / 908 / 914 / 962 ms                     | 4 527 ms |

A rodada 1 de cada bloco é o prefixo frio (18 072 ms e 13 347 ms) e está fora da soma; o que a
tabela compara é o custo de cada iteração **depois** de o prefixo estar pago, e a diferença é
15,4×. Decodificação: 30,8–31,9 tok/s no layout antigo, 31,2–31,5 no novo.

Ponta a ponta no laço real do `Agent` com o Ollama real, bridge determinística e sem Blender
(`.probe/ctx77/depois.txt`, system de 40 554 caracteres): 12 iterações, **prefill de 414 a 872 ms,
primeiro token de 546 a 1 007 ms, zero iterações acima de 3 s**. O `warm()` daquele registro saiu
em 234 ms porque o prefixo já estava no KV do servidor de uma corrida anterior; o caso frio está na
primeira linha da tabela acima. O mesmo turno antes da correção, lido nos logs de produção do app
(`.probe/live-*/userdata/meshloom.db`, evento `llm.metrics`):

| execução           | iterações | prefill > 3 s | média    | pior      | decodificação < 15 tok/s |
| ------------------ | --------- | ------------- | -------- | --------- | ------------------------ |
| `live-20261104`    | 10        | 7             | 8 783 ms | 18 817 ms | 2: 4,2 e 8,1 tok/s       |
| `live-20261105`    | 52        | 25            | 6 060 ms | 17 393 ms | nenhuma                  |
| `live-20261105b`   | 19        | 16            | 10 743 ms| 18 443 ms | nenhuma                  |

As duas quedas de decodificação do log de 2026-11-04 — 4,2 e 8,1 tok/s, nas iterações 8 e 10 — não
são este efeito: as duas caem logo depois de um `vision.review` (1ª e 2ª revisão do turno), ou seja
são a co-residência do revisor na mesma placa — tratada em #75 — e não o prefixo. Nos outros dois
turnos, com 25 e 16 iterações acima de 3 s de prefill, **nenhuma** decodificação ficou lenta: o que
o usuário via como "a i.a travou no meio do turno" era o pré-preenchimento de ~26 mil tokens
repetido a cada iteração.

### 3.3 Prompts pequenos por construção

- Digest em vez de cena inteira; diffs em vez de digest repetido.
- Últimos 3 resultados de tool verbatim; os anteriores viram uma linha no world model.
- Histórico resumido a cada ~20 turnos por um modelo barato, em background.
- Imagens no máximo 2 por turno, lado maior ≤ 768 px, JPEG/WebP.
- `max_tokens` do executor: 400–700. Plano: até 800. Nunca 4 k "por segurança".

### 3.4 Toolset por estágio

30 tools custam ~3,6 k tokens de schema e degradam modelos locais. 7 tools custam ~800 tokens e melhoram a aderência. O plano carrega `stage`; o runtime troca o conjunto. Modelos com `toolReliability: high` podem receber o catálogo completo; os demais, o subconjunto.

### 3.5 Lote com progresso, não lote invisível

`build_blockout` cria 11 peças em uma chamada, mas emite `tool.progress` por peça e um `scene.diff` por peça, com `stagger_ms` de 120 ms. O usuário vê 11 mudanças; o modelo faz 1 chamada. É o melhor dos dois mundos: menos round-trips, mais eventos visíveis.

Regra: uma tool em lote é aceitável **somente** se emitir progresso e diffs por item. Caso contrário, prefira N tools pequenas.

### 3.6 Frames: capturar barato, transportar cru, encodar fora

> No build atual não há encode WebP/sharp: o frame RGBA cru vai do addon ao renderer por `MessagePort` e é pintado com `ImageData`. O encode em worker Node descrito abaixo é alvo, não implementado.

- `GPUOffScreen` em 640×360, até 24 fps (`MESHLOOM_MIRROR_FPS`, 1–60), sem overlays do Blender. Medido em 2026-12-27 com 39 objetos e 314 mil triângulos, cena parada: de 421 quadros em 20 s para 5; no app, o Electron caiu de 40% para 2% de um núcleo e o Blender de 7% para menos de 1%.
- RGBA cru no socket visual (≈900 KB/frame, 11 MB/s em loopback — irrelevante).
- Encode WebP/JPEG em worker Node (sharp), 4–10 ms; `MessagePort` com `ArrayBuffer` transferível para o renderer.
- Sem fila: se o worker ou o renderer estiver ocupado, descarta. Latência de exibição > throughput.
- Pausa automática quando a janela está minimizada ou o usuário desliga o espelho.

**Nunca** encode JPEG no Python do Blender: bloqueia a thread principal e adiciona 20–80 ms por frame.

### 3.7 Batching de UI

- Deltas de texto acumulados e aplicados a 30 Hz (rAF), não por token.
- Store normalizado (objetos por id) para que um diff atualize só o nó afetado.
- Chaves estáveis; animações apenas em status, nunca em listas inteiras.
- Log de ações virtualizado; o thread tem no máximo ~2.000 nós visíveis.
- Frames em `<canvas>` com `drawImage`; nada de recriar `<img>` a cada frame.

### 3.8 Pré-aquecimento

- Ao abrir a sessão: conectar ao Blender, pedir digest, enquadrar a cena, carregar o modelo (keep-alive), enviar um turno vazio? Não — apenas aqueça a conexão HTTP/2 e o cache de prompt com o prefixo estável.
- Ao anexar uma imagem: iniciar a análise de referência imediatamente, em paralelo à digitação.
- Ao selecionar um modelo local: verificar se está carregado; se não, aquecer com uma requisição mínima e mostrar "carregando modelo (2,1 s)".

**Implementado em 2026-10-31** (`agent.warm()` em [`app/electron/agent.cjs`](../app/electron/agent.cjs), chamado no arranque, quando o bridge conecta e quando o modelo muda em Configurações): o aquecimento manda o **system prompt real** (digest + plano + roster de tools, `request: ''`) com `num_predict: 1`, e não uma requisição mínima — funciona porque o pedido do usuário não entra no system prompt, então o prefixo aquecido é idêntico ao da primeira iteração. O status `loading-model` ("Carregando modelo") aparece no espelho. Medido com `qwen3-vl:4b-instruct` e prompt de 18 802 tokens: 34,0 s na primeira chamada (22,2 s de carga do GGUF) → 0,65–0,68 s com o prefixo em cache. No app ao vivo as iterações de um turno com o build aquecido registraram `loadMs` de 10–21 ms; a carga fria equivalente **sem** aquecimento não foi medida ao vivo com este modelo, então quanto o primeiro turno do usuário de fato economiza é conferência pendente. Só o modelo do loop é aquecido, e as chamadas de visão usam `keep_alive: '10s'` e pagam o próprio load — medido ao vivo em **33 474 ms e 31 678 ms nas duas revisões do mesmo turno**: com o revisor não residente, toda revisão é fria, e o "1,2–1,4 s nas seguintes" só vale com ele morando na placa. A correção de residência, porém, **não devolveu a velocidade do turno**: re-medido em 2026-10-31 no par isolado com o código atual, as iterações 1–14 decodificaram a 25,5–40,7 tok/s (mediana 38,1) e as 15–50 a 2,7–6,1 tok/s (mediana 4,7), com o prompt crescendo de 20 106 a 31 019 tokens num `num_ctx` de 32 768. O número é de decodificação mesmo — `evalMs` vem de `eval_duration`, geração apenas ([`app/electron/provider.cjs`](../app/electron/provider.cjs):109) — mas a causa está aberta: o log do Ollama registra `offloaded 37/37 layers to GPU` e o `/api/ps` devolve `size_cpu = 0` para o loop, enquanto o `nvidia-smi` mostra 496 MiB usados na placa inteira, e o pré-preenchimento alterna (6 das últimas 12 iterações calcularam 44–230 tokens, 2 recalcularam 20–21 mil em 22–47 s) com `making room for prompt cache entry, removing oldest entry` aparecendo também antes da primeira revisão. O suspeito nº 1 é o `num_ctx` do loop: `size` no `/api/ps` é peso + KV, e os 8,00 GB do `qwen3-vl:4b-instruct` são sobretudo os 32 768 tokens de cache (em disco são 3,3 GB) — o loop sozinho já preenche a placa, então a queda não precisa do revisor para acontecer, só de contexto suficiente — e o turno seguinte do medidor é o contra-exemplo: abriu com **32 263 tokens e nenhuma revisão ainda** e decodificou 2,7–4,8 tok/s já na primeira iteração. Das duas conferências que faltavam, a primeira está feita: `promptEvalMs` entrou no mapeamento ([`app/electron/provider.cjs`](../app/electron/provider.cjs):107) e a ficha do Inspector separa `prompt` de `geração` em ms com a taxa de decodificação ao lado, enquanto a linha de `llm.metrics` do timeline carrega `4,7 tok/s · prompt 20.418 t em 47,40 s` (testes em [`app/tests/metrics.test.cjs`](../app/tests/metrics.test.cjs)). Nenhum número novo foi lido ao vivo com essa ficha — ela só aparece num turno rodado com este build. Falta a segunda: isolar colocação de cache medindo o mesmo prompt com `MESHLOOM_VISION_REVIEW=0` e `=1` na mesma cena.

### 3.9 Speculative planning (não execução)

Enquanto o usuário digita, o planner pode preparar um rascunho de plano a partir do brief (se já houver um). O rascunho só é mostrado quando o usuário envia; nunca executa tools. Custo: uma chamada barata; ganho: plano visível ~1 s mais cedo.

Execução especulativa de mutações é proibida: o custo de desfazer e a confusão visual não compensam.

### 3.10 Backpressure e cancelamento

- Fila de controle limitada a 64 comandos; acima disso, rejeita com `BLENDER_BUSY` (o agente recebe o erro e espera).
- Frames sem fila.
- Cancelamento checado entre itens de lote; operação atômica aguardada.
- Timeouts por classe, com resultado estruturado — nunca uma promise pendurada.

## 4. Anti-padrões

| Anti-padrão | Efeito | Substituto |
|---|---|---|
| Esperar o turno inteiro para executar tools | +0,5–1,5 s por passo | Despacho no fechamento dos args |
| Capturar viewport a cada tool, em alta resolução | +150–400 ms por passo | Thumbnail automática por beat; captura explícita só para verificação |
| Enviar a cena inteira a cada turno | 5–20 k tokens extras, TTFT alto | Digest + diff |
| Modelo de raciocínio no executor | TTFT 1–3 s, ritmo destruído | Modelo sem thinking; reasoning opcional no planner |
| 30 tools para um modelo 7B | Erros de schema, loop | Toolset de 6–9 por estágio |
| JSON pretty-print re-renderizado a cada delta | UI travada | Skeleton + campos que aparecem |
| Recriar a árvore da cena a cada diff | Pisca e perde seleção | Store normalizado + patch |
| Salvar `.blend` completo a cada tool | 100–300 ms de hitch | Snapshot por beat + undo nativo |
| JPEG no Python | Bloqueia a thread do Blender | RGBA + MessagePort (encode em worker é alvo) |
| Chamar `bpy` da thread do socket | Crash intermitente | Fila + timer na main thread |
| Espelho com fila de frames | Atraso crescente | Latest-frame-wins |
| Retry automático depois de mutação parcial | Duplicação de objetos | Idempotência + checkpoint + erro narrado |

## 5. Perfis de execução

| Perfil | Modelo | Toolset | Frame | Pacing | Uso |
|---|---|---|---|---|---|
| `Cloud Fast` | Multimodal sem thinking, cloud | Completo | 12 fps | 1× | Padrão |
| `Local 7–14B` | Ollama/LM Studio | 6–9 tools | 10 fps | 1× | Privacidade/offline |
| `Quality` | Planner forte + executor rápido | Completo | 12 fps | 1× | Assets complexos |
| `Demo` | Cloud Fast | Completo | 15 fps | Cinemático | Gravação/apresentação |
| `Instant` | Qualquer | Completo | 12 fps | 0 ms | Power user |

O perfil é uma configuração nomeada, não um modo escondido. A UI mostra qual está ativo e permite trocar no meio da sessão (com aviso de que o próximo turno usa o novo modelo). No build atual os perfis ainda não estão implementados: há um provedor/modelo ativo e o espelho roda a 24 fps por padrão, ajustável por `MESHLOOM_MIRROR_FPS`.

## 6. Instrumentação

Cada tool call carrega um `traceId` (= `toolCallId`). Spans mínimos:

```
turn.llm            {ttft_ms, stream_ms, tokens_in, tokens_out, cached}
tool.dispatch       {queue_wait_ms, validate_ms}
bridge.roundtrip    {rtt_ms}
bpy.exec            {tool, ms, class}
scene.diff          {ms, rev, added, modified}
frame.capture       {capture_ms, readback_ms, encode_ms, dropped}
ui.paint            {event_to_paint_ms}
beat                {duration_ms, tools, visible_events, silent_gap_ms}
checkpoint          {save_ms, bytes}
```

- Dev HUD mostra `ttft`, `dispatch`, `bpy`, `diff`, `frame`, fps e frames descartados.
- Cada sessão grava um `metrics.report` no event log ao terminar.
- CI de performance: provider mock com atrasos fixos + Blender headless + cena de referência; falha se `narration_to_pixel` p95 ou `silent_gap` p95 passarem do orçamento em 3 execuções consecutivas.
- Teste de caos: matar o Blender no meio de um beat; derrubar o provider; atrasar o worker de frames. O app deve continuar legível e recuperável.

## 7. Degradação

| Condição | Degradação | O que o usuário vê |
|---|---|---|
| GPU fraca / captura lenta | 6 fps, 480×270 | Badge "espelho reduzido" |
| `GPUOffScreen` indisponível | Fallback para `render.opengl` | Badge "captura em modo compatível" |
| Modelo local lento | Toolset menor, menos imagens | "Modelo local: 14 tok/s" |
| Provider cloud instável | Retry + fallback | "Tentando novamente (2/3)" |
| Blender ocupado | Fila limitada, erros `BLENDER_BUSY` | "Blender ocupado — aguardando" |
| Memória baixa | Menos thumbnails, snapshots a cada 2 beats | Aviso no card de checkpoint |

## 8. Metas de aceitação do MVP

- `narration_to_pixel` p50 ≤ 500 ms; p95 ≤ 1,2 s.
- Primeiro objeto visível ≤ 2,5 s após o envio (cloud), ≤ 2 s (local warm).
- `silent_gap` p95 ≤ 3 s.
- Nenhuma tool call sem card na UI (100%).
- Nenhum crash de bridge em sessão de 60 min com 300 tools.
- Espelho ≥ 10 fps durante atividade em hardware de referência.
- Interrupção → retomável ≤ 1 s (soft) e ≤ 6 s (hard, incluindo operação atômica).
- Retomar após fechar o app ≤ 3 s, com a cena sincronizada.

Esses números são o contrato de engenharia da fase P0/P1; qualquer regressão é bug de produto, não detalhe técnico.

## 9. Medido no P0 (2026-10-29)

Ambiente: Windows 10.0.26200, Blender 5.2.2 LTS, Ollama `gemma4:latest` local (~23 tok/s), Electron 39, espelho 640×360, cena com 9 objetos / 1.168 tris.

| Métrica | Medido | Meta |
|---|---|---|
| Envio → primeira tool visível (turno de ajuste) | 1,88–2,04 s (p50 1,95 s, n=3) | P0: p50 ≤1,5 s / p95 ≤3 s |
| Envio → primeira tool visível (turno inicial de modelagem) | 13,3 s e 35,5 s (12,4–17,5 s em sessões anteriores) | P0: p95 ≤3 s |
| Primeira tool no addon | 2–10 ms (`add_primitive`), 2–5 ms (`set_transform`) | L1 20–120 ms |
| `scene_digest` | 0,5–1,0 ms | — |
| Captura de viewport | 35–48 ms no addon; 76–100 ms de RTT | — |
| `generate_voice` (Edge neural) | 1,78 s para 4,15 s de fala (24.912 bytes, MP3 24 kHz), medido em 2026-10-30 | L2, fora da fila do Blender |
| Espelho | 11,4–12 fps; captura de frame 3–6 ms. Com o padrão de 24 fps (`MESHLOOM_MIRROR_FPS`), medido no par isolado em 2026-10-30: 22,0–22,5 fps, captura 1–2 ms | P0: ≥8 fps; MVP: ≥10 fps |
| Interrupção | 4 ms (fila) / 205 ms (stop) até `turn.end`; nada aplicado se perde | ≤1 s |
| Reconexão | 2,45 s após reiniciar o Blender | ≤3 s |
| `bpy` fora da main thread | 0 avisos; fila em `bpy.app.timers` + guard em `server.py:421` | 0 |
| Cards de tool | 139/139 chamadas na sessão (inclui erro) | 100% |
| Sessão contínua (soak) | 86 tools em 30,03 min; 139 na sessão; turno p50 77,7 s, máx 220 s | 30 min / 100 tools sem crash |

A meta de 1,5 s não é atendida no primeiro turno local: o `gemma4` passa 13–36 s planejando antes da primeira tool call. Em turnos de ajuste o modelo emite a tool em ~1,9 s e o Blender responde em milissegundos. A correção é modelo/prompt, não protocolo.

No soak, o bridge e o espelho ficaram estáveis (0 crashes, 0 desconexões, 11,5–12 fps) e as 139 chamadas tiveram card. A partir de ~80 tools na mesma sessão, o `gemma4` local começou a encurtar pedidos e a inventar chaves (`object_name`, `translation`); o runtime exibiu o erro e o nudge forçou a correção, mas o primeiro pixel foi de 9 s a 77,6 s e os turnos desaceleraram (p50 77,7 s, máx 220 s). O soak não completou 100 tools dentro da janela de 30 min. Compactação de contexto é P1.
