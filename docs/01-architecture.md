# Meshloom — Arquitetura

> Documento 1 de 8. Define componentes, processos, transportes, modelo de eventos, runtime do agente, camada de LLM, MCP, segurança e recuperação. O contrato de experiência ao vivo está em [02-liveness.md](02-liveness.md); os números de latência em [07-latency.md](07-latency.md). Este é o documento de design-alvo; o mapa do que existe hoje está em [08-development.md](08-development.md).

## 1. Objetivo

Meshloom é um workspace desktop de agentes que modela e anima no Blender **aberto na máquina do usuário**, com cada passo visível. A arquitetura é subordinada a três fatos:

1. **O Blender é o palco, não o backend.** O viewport do usuário é a saída principal do produto.
2. **O LLM é o componente mais lento.** Nenhum design pode colocar o LLM no caminho crítico de um feedback visual que o Blender já sabe produzir.
3. **`bpy` é single-thread e não transacional.** Toda execução precisa ser enfileirada, fatiada e reversível.

Não-objetivos do MVP: sculpt de alta densidade, rigging facial/avançado, simulação de tecido, pintura de textura, colaboração multiusuário, render final em produção. O produto começa por móveis, props e hard-surface orgânico — onde "profundidade" e animação de partes móveis são demonstráveis em minutos. Rigging humanóide básico já está implementado; o que fica fora é a camada facial e avançada.

## 2. Restrições que moldam o design

| Restrição | Consequência arquitetural |
|---|---|
| `bpy` não é thread-safe | Nenhuma chamada `bpy` fora da thread principal. A thread do socket apenas enfileira comandos; um `bpy.app.timers` drena a fila na thread principal. |
| Operadores do Blender são atômicos e bloqueiam a UI | A unidade de cancelamento é a tool call, não o tick. Tools longas (boolean, subdiv) reportam progresso e são agrupadas em beats para não parecerem travamento. |
| O viewport não é um buffer de vídeo acessível por IPC | Captura via `GPUOffScreen` em timer próprio, quadros RGBA crus por socket separado, encode fora do Blender. |
| O undo do Blender é global e opaco | Undo nativo por tool + snapshots da coleção por beat. Restauração só da coleção `Meshloom`, com namespacing de datablocks. |
| LLMs variam em tools, visão, raciocínio e caching | Gateway normalizado + matriz de capacidades + "model doctor" + subconjuntos de tools por estágio. |
| Modelos locais erram schemas com muitas tools | Tools pequenas, 6–9 tools por estágio para modelos locais, decodificação gramatical quando disponível. |
| O usuário pode editar o Blender a qualquer momento | Diff de cena observa mudanças externas; o agente recebe um aviso e o world model é corrigido. |

## 3. Componentes

```
┌────────────────────────────── Electron ──────────────────────────────────┐
│ Renderer (React 19 + TypeScript)                                         │
│   Thread · Plan · Tool timeline · Viewport mirror · Context inspector     │
│        ▲ eventos (seq)                        │ entrada / comandos        │
│        └────────────── IPC + MessagePort ─────┘                          │
│                                                                          │
│ Main process (Node 22)                                                   │
│   Agent Runtime ──── Tool Registry ──── MCP Server (externo, opcional)   │
│        │                  │                                               │
│        │                  └── Blender Bridge ── control TCP ──┐          │
│        ├── LLM Gateway ── HTTP/SSE ── providers                │          │
│        └── Event Log (SQLite WAL) + Artifacts + Checkpoints    │          │
│                                                                │          │
└────────────────────────────────────────────────────────────────┼──────────┘
                                                                 │
                                            visual TCP (RGBA)    │
                                                                 ▼
                                               ┌────────────────────────────┐
                                               │ Blender (Python 3.11+)     │
                                               │  socket thread             │
                                               │    └─ fila ─► timer 60 Hz  │
                                               │  GPUOffScreen timer 12 Hz  │
                                               │  bpy · depsgraph · undo    │
                                               └────────────────────────────┘
```

| Componente | Responsabilidade | Não faz |
|---|---|---|
| Renderer | Renderizar eventos, capturar intenção do usuário, espelhar viewport, mostrar plano e contexto | Não fala com o Blender, não chama LLM, não decide política de tools |
| Agent Runtime | Loop do agente, beat, scheduler, cancelamento, contexto, orçamento | Não executa `bpy`, não renderiza |
| Tool Registry | Schemas, validação, autorização, roteamento, annotations MCP | Não implementa geometria |
| Blender Bridge | Conexão, framing, correlação, backpressure, heartbeat, reconexão | Não interpreta a intenção do agente |
| Blender Addon | Executa comandos na thread principal, emite diffs, captura, snapshots, guarda de escopo | Não fala com LLM, não abre rede externa |
| LLM Gateway | Normaliza streaming, tool calls, visão, usage, retries, perfis | Não executa tools |
| Event Log | Fonte da verdade da sessão, replay, auditoria, métricas | Não é fonte da verdade da cena |
| MCP Server | Expõe as mesmas tools/resources para clientes externos | Não transporta frames de viewport |
| Checkpoint Store | Snapshots da coleção + thumbnails por beat | Não substitui o undo nativo |

**Fonte da verdade:** a cena no Blender é autoritativa para geometria; o event log é autoritativo para a sessão; o world model é um cache derivado e reconstruível. Nunca o contrário.

## 4. Modelo de processos e threads

### 4.1 Electron

- **Main process (Node):** runtime, bridge, gateway, SQLite. No MVP, tudo no main para reduzir hops. O runtime é escrito sem dependência de estado global para migrar para `utilityProcess` na fase P3, isolando falhas de provider/tool.
- **Renderer:** UI. Eventos de controle chegam por IPC; frames chegam por `MessageChannelMain` com `ArrayBuffer` transferível (sem cópia e sem serialização de 600 KB por frame no IPC comum).
- **Worker thread:** alvo para encode WebP dos frames (sharp/libvips) e, opcionalmente, projeção de bounding boxes para anotações. No build atual não há worker: o RGBA cru segue por `MessagePort` e é pintado no canvas do renderer. Quando existir, se o worker atrasar, o frame é descartado — sempre o mais recente vence.
- **SQLite:** `better-sqlite3` com WAL e `synchronous=NORMAL`. Eventos em transações de lote a cada 50 ms; nunca uma transação por token.

### 4.2 Blender Addon

```
TCP control ──► socket thread ──► queue (thread-safe)
                                     │
                     bpy.app.timers 60 Hz (main thread)
                                     ▼
                          execute → result → diff → socket
GPUOffScreen timer 12 Hz ──► readback RGBA ──► socket visual
depsgraph_update_post ──► marcar dirty (sem custo) ──► diff throttled
```

Regras duras:

1. A thread do socket **nunca** toca em `bpy`. Ela valida o token, desserializa e enfileira.
2. O timer drena **um comando por tick** para não monopolizar a thread principal; comandos declarados como `batch` podem consumir até N ms por tick.
3. `bpy.ops.ed.undo_push` depois de cada mutação (e uma vez antes da primeira), para o Ctrl+Z do usuário e os botões do app.
4. O addon mantém um contador `scene_rev` monotônico. Toda mutação o incrementa; resultados e diffs carregam o rev.
5. A captura de viewport é opcional e sob demanda. Ela não roda durante uma operação `bpy` longa; o timer espera a fila esvaziar.
6. O addon recusa mutações fora da coleção `Meshloom` e de datablocks com prefixo `SN_`, exceto quando o usuário autoriza explicitamente `allow_outside` (não exposto ao agente por padrão).

## 5. Transportes

### 5.1 Dois sockets, não um

| Canal | Conteúdo | Prioridade | Backpressure |
|---|---|---|---|
| `control` | JSON: comandos, resultados, eventos de cena, progresso, heartbeat | Alta, ordenada | Fila limitada a 32; comando rejeitado se a fila encher |
| `visual` | Binário: frames RGBA do viewport | Baixa, descartável | Sem fila: se o app não consumir, o addon descarta o frame |

Separá-los evita *head-of-line blocking*: um frame de ~900 KB nunca atrasa um `scene.diff` ou um cancelamento.

### 5.2 Handshake e autenticação

O addon publica `~/.meshloom/discovery.json` (ou `<MESHLOOM_STATE_DIR>/discovery.json`) de forma atômica:

```json
{
  "schema": 1,
  "addon": "meshloom",
  "pid": 18344,
  "started_at": 1760000000.0,
  "blender": "5.2.2 LTS",
  "protocol": 1,
  "control_port": 43217,
  "visual_port": 43218,
  "token": "<40 hex>",
  "scene": "chair.blend",
  "rev": 1
}
```

O app tenta ler o arquivo a cada 750 ms, valida `pid` e conecta. O primeiro frame de cada socket é o handshake `{"type":"hello","token":"…","client":"controller"|"mirror"}`; qualquer outro comando antes disso é rejeitado. Bind exclusivo em `127.0.0.1`, porta efêmera, token gerado por processo do Blender. Não há `caps` no build atual.

Duas formas de conectar:

- **Blender já aberto:** o addon precisa ter sido carregado por um bootstrap; ele não é instalado nas preferências do Blender.
- **Blender lançado pelo Meshloom:** o app executa `blender --factory-startup --python bootstrap.py`, que adiciona o addon ao `sys.path`, inicia o servidor e não altera preferências permanentemente. É o onboarding sem instalação.

### 5.3 Framing

```
Control: [JSON UTF-8]\n  (uma mensagem por linha)
Visual:  [MSHR][u16 width][u16 height][u32 seq][u32 length][RGBA length]
```

O header visual tem 16 bytes em little-endian (`<4sHHII`). O frame não tem correlação com tool call; ele é um espelho contínuo do estado. O `seq` ordena os frames e a UI correlaciona o estado pelo digest e pelos eventos de cena, não pelo frame.

### 5.4 Operações de controle

> A tabela abaixo é o desenho-alvo. O protocolo atual usa apenas `hello`, `welcome`, `call`, `result`, `cancel`/`cancelled` e `ping`/`pong`; não há `tool.execute`, `checkpoint.create/restore` nem `frame.request`.

| `op` | Direção | Descrição |
|---|---|---|
| `hello` | app → addon | Token, versão de protocolo, capacidades do cliente |
| `ping` / `pong` | ambos | Heartbeat de 2 s; RTT exibido na UI |
| `tool.execute` | app → addon | `{tool, args, toolCallId, stepId, timeoutMs, checkpoint}` |
| `tool.cancel` | app → addon | Cancela o que ainda está na fila; não interrompe um `bpy` em execução |
| `scene.digest` | app → addon | Digest compacto, com limite de objetos |
| `scene.diff` | addon → app | Evento de mudança, com `rev`, `origin` (`agent`/`user`/`external`) |
| `tool.progress` | addon → app | `{toolCallId, pct, label}` para tools em lote/exportação |
| `checkpoint.create` | app → addon | Snapshot da coleção + thumbnail |
| `checkpoint.restore` | app → addon | Substitui a coleção pelo snapshot |
| `view.frame` | app → addon | Enquadra objetos/vista, opcionalmente com animação de câmera |
| `frame.request` | app → addon | Liga/desliga o espelho e define resolução/fps |
| `animation.state` | addon → app | Playback, frame atual, ação ativa |

### 5.5 Cancelamento

- **Fila:** comandos ainda não iniciados são removidos imediatamente.
- **Em execução:** um operador `bpy` não pode ser morto com segurança. O addon aguarda a conclusão (normalmente < 1 s; booleans podem levar mais) e então para. A UI mostra "concluindo operação atual" com o tempo decorrido, nunca um spinner mudo.
- **Tools em lote** (`build_blockout`, keyframes múltiplos) checam o flag de cancelamento entre itens e param no próximo limite, reportando quantos itens foram aplicados.
- **Hard stop** com operação parcial: o runtime restaura o checkpoint do beat. O usuário vê "beat revertido" e o motivo.

## 6. Event sourcing

Toda entrada e saída vira um evento imutável com `seq` monotônico por sessão. A UI é uma projeção; reconexão e replay usam `seq`. O log permite auditoria, branching e métricas de vivacidade.

```sql
CREATE TABLE sessions (
  id TEXT PRIMARY KEY, title TEXT, created_at INTEGER,
  blender_version TEXT, scene_path TEXT, model_profile TEXT,
  status TEXT CHECK(status IN ('active','paused','done','error'))
);
CREATE TABLE events (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL REFERENCES sessions(id),
  ts INTEGER NOT NULL,
  type TEXT NOT NULL,
  step_id TEXT, tool_call_id TEXT, beat INTEGER,
  payload JSON NOT NULL
);
CREATE INDEX events_session_seq ON events(session_id, seq);
CREATE TABLE checkpoints (
  id TEXT PRIMARY KEY, session_id TEXT, beat INTEGER,
  scene_rev INTEGER, blend_path TEXT, thumb_path TEXT,
  bytes INTEGER, created_at INTEGER
);
CREATE TABLE artifacts (
  id TEXT PRIMARY KEY, session_id TEXT, kind TEXT,
  path TEXT, bytes INTEGER, meta JSON, created_at INTEGER
);
```

Principais tipos de evento (payload mínimo):

```
session.created          user.message            agent.turn.started
agent.say.delta          agent.reasoning.delta   agent.turn.finished
plan.updated             tool.call.started       tool.call.args.delta
tool.call.progress       tool.call.result        tool.call.failed
scene.diff               scene.reset             checkpoint.created
checkpoint.restored      viewport.frame           validation.report
animation.state          agent.ask               agent.paused
agent.done               error                   connection.status
llm.usage                metrics.timing
```

Regras:

- `agent.say.delta` é gravado em lotes (a cada 50 ms), não por token; o replay funde os deltas.
- `scene.diff` é a projeção da cena; se houver lacuna de `rev`, a UI pede um digest completo em vez de adivinhar.
- `viewport.frame` não é gravado por padrão; thumbnails de beat e capturas explícitas viram `artifacts`.
- Eventos de raciocínio só existem se o provider os expuser. Nunca são sintetizados.

Retenção: eventos mantidos por sessão; frames em memória; thumbnails em disco (máx. 20 por sessão, 320 px); snapshots por beat com poda LRU (máx. 30, ou 2 GB).

## 7. World model e contexto do agente

O agente não recebe a cena inteira. Recebe:

1. **Digest** no início da sessão e após mudanças grandes.
2. **Diffs** de cada tool e de edições externas.
3. **Brief de referência** (partes, materiais, proporções, incertezas).
4. **Plano** e último resultado de tool relevante.

Digest compacto (alvo: 500–1.500 tokens para uma cena de cadeira):

```json
{
  "rev": 128, "scene": "chair.blend", "units": "METRIC",
  "collection": "Meshloom",
  "objects": [
    {"name":"SN_Seat","type":"MESH","parent":"SN_Chair",
     "loc":[0,0,0.40],"dims":[0.60,0.55,0.08],"tris":192,
     "mats":["SN_Mat_Boucle"],"mods":["BEVEL"]}
  ],
  "materials":[{"name":"SN_Mat_Boucle","color":"#E8E1D5","preset":"fabric"}],
  "actions":[{"name":"SN_Act_Drawers","range":[1,96],"objects":["SN_Drawer_Top"]}],
  "selection": [], "frame": 1, "mode": "OBJECT"
}
```

- Acima de 300 objetos, o digest agrega por coleção e lista apenas os relevantes ao plano.
- O world model guarda o índice completo; o digest é uma view. Ao receber um `scene.diff` com rev fora de ordem, o runtime descarta o cache e pede digest.
- Edições do usuário chegam como `origin:"external"` e são injetadas como uma nota de sistema no próximo turno: "o usuário moveu SN_Seat; confira antes de continuar". O agente é obrigado a reler o estado, não a sobrescrever.

O layout implementado — medido no #77, com o `qwen3-vl:4b-instruct` sobre os 44 schemas daquele build (são 46 hoje: `analyze_mesh` e `refine_mesh` entraram depois e os tokens extras que eles custam ainda não foram re-mediados):

```
[CACHE ESTÁVEL]
  schemas das tools do estágio (44 na medição, 46 hoje)
  system prompt estático: regras + catálogo + configuração (40 633 caracteres)
  — os dois juntos saem de 25 908 a 28 252 tokens, lidos em prompt_eval_count nas corridas
[APPEND-ONLY]
  histórico do turno, com a compactação escrevendo só no fim
[DINÂMICO — última mensagem]
  bloco ESTADO ATUAL DO BLENDER: motor 3D, materiais, armaduras, elenco de vozes, plano, objetos e
  a linha CENA (rev, contagens, frame, física, câmera, luz, render, mundo, áudio) por último
```

O estado vivo **não** entra no prefixo. Ele mora na última mensagem porque o cache do llama.cpp é o maior prefixo comum de tokens e o system é o token 0: um dígito trocado em `(rev N)` ali custa ~14 s de pré-preenchimento, contra ~0,34 s com o mesmo dígito trocando no fim. `buildSystemPrompt` só recebe `config`, `tools` e `visionOn` — nem o texto do pedido, nem o digest — e as seções que dependem de capability (avançadas, motor 3D, voz) entram exatamente na condição de anúncio da tool. O `buildStatePrompt` ordena o bloco do menos volátil ao mais volátil de propósito, porque dentro dele a mesma regra vale: um `add_primitive` só altera a contagem de objetos e a linha `CENA`, que são a última coisa viva do bloco.

Nada volátil (timestamp, seq, "tempo decorrido") entra no prefixo. Em llama.cpp e OpenAI — os dois provedores que existem no código hoje ([`provider.cjs`](../app/electron/provider.cjs)) — a regra é a mesma: prefixo byte a byte idêntico. `cache_control` do Anthropic e `cachedContent` do Gemini são contrato-alvo, nenhum dos dois provedores está implementado.

Orçamento alvo: 3 k tokens de sistema+tools, 1 k de brief/plano, 4 k de dinâmico, 1,5 k de imagens. Executor com `max_tokens` 400–700 por passo. O medido hoje é outro número, e ele só é pago uma vez por turno porque está no prefixo: com as 44 tools anunciadas daquele build o `prompt_eval_count` do turno vai de 25 908 a 28 252 tokens — 40 633 caracteres são só do `buildSystemPrompt` real —, e o bloco de estado vivo na última mensagem tem 1 110 caracteres. Diminuir o catálogo por estágio continua sendo a alavanca para a carga fria ([07-latency.md §3.4](07-latency.md)), mas o preço é de arranque e de RAM de KV, não de tempo por iteração.

## 8. Agent Runtime

### 8.1 Máquina de estados

```
IDLE ──user.message──► PLANNING ──plan.updated──► THINKING
  ▲                        │                         │
  │                        └─────────────┐           ▼
  │                                      │      DISPATCHING
  │                                      │           │
  │                                      │           ▼
  │                                      │       EXECUTING ──► OBSERVING
  │                                      │           ▲           │
  │                                      │           └───────────┘
  │                                      │                 │
  └──── PAUSED ◄──pause/cancel───────────┴──────► THINKING (próximo beat)
                                                 │
                                                 ▼
                                             DONE / ERROR
```

- **Turno:** uma resposta do modelo, com texto e zero ou mais tool calls.
- **Beat:** unidade visível de trabalho — narração + 1–4 tools + observação. Alvo de 2–8 s. É a unidade de checkpoint e de pacing.
- **Estágio:** bloco do plano (blockout, refino, materiais, animação, validação, export).

### 8.2 Despacho imediato

O runtime não espera o fim do turno para executar uma tool. Ele consome o stream do provider, monta os argumentos incrementalmente e, no instante em que o JSON de uma tool call fica completo, valida e enfileira. Isso reduz a latência percebida em 300–1.500 ms por passo, porque a execução se sobrepõe ao restante da geração.

```ts
for await (const ev of gateway.stream(request, signal)) {
  if (ev.type === 'text') emitSayDelta(ev.delta);
  if (ev.type === 'tool_end') {
    const call = validate(ev.name, ev.args);
    emitToolStarted(call);
    scheduler.enqueue(call);          // mutações: fila serial
  }
}
await scheduler.drain();
const diff = await world.sync();
```

- Mutações são serializadas na ordem de emissão. Leituras (digest, captura, validação) podem ficar em voo simultaneamente (limite de 3), mas o addon as executa uma por tick na thread principal.
- Cada tool call recebe um `toolCallId`; resultados, progresso, diffs e eventos de UI carregam esse id.
- O scheduler aplica timeout por classe (L1 10 s, L2 60 s, L3 300 s) e transforma timeout em erro estruturado com dica, não em exceção opaca.

### 8.3 Guardas de runtime (não dependem do modelo)

| Guarda | Comportamento |
|---|---|
| Narração ausente | Se o turno emite tool call sem texto anterior, a UI sintetiza uma narração determinística a partir da tool e dos args. O evento registra `synthetic: true` para métricas. |
| Tool fora do workspace | Bloqueia no addon e devolve `OUTSIDE_WORKSPACE` com a lista de alvos. |
| `python_exec` sem descrição | Rejeita antes de enviar. Exige `description` e `expected_changes`. |
| `finish` prematuro | Rejeita se não houver `validate_mesh` ok recente e ao menos duas capturas da etapa final. Devolve ao agente o que falta. |
| Silêncio > 8 s | Emite `agent.waiting` com o motivo (modelo, fila do Blender, operação longa) e botão de cancelar. |
| Excesso de tools por beat | Após 6 tools sem observação, injeta uma nota para o agente capturar e verificar. |
| Plano sem item em progresso | Rejeita `update_plan`; exige exatamente um `in_progress`. |

### 8.4 Interrupção e orientação

- **Soft stop:** termina a tool atual, cria checkpoint e pausa. Latência alvo < 1 s.
- **Hard stop:** aborta o stream do LLM, limpa a fila, sinaliza cancelamento ao addon, aguarda a operação atômica e restaura o checkpoint do beat se houve mutação parcial. Se a operação passar de 5 s, a UI informa e oferece aguardar ou reverter depois.
- **Orientação em execução:** mensagens digitadas enquanto o agente trabalha entram numa fila. O runtime injeta no próximo limite de beat como mensagem de usuário com `interrupt:false`. Se o usuário acionar "interromper e orientar", o fluxo é hard stop + replan.
- Após interrupção, o agente recebe digest atual + "o usuário interrompeu com: …" + o checkpoint atual. Ele deve reconhecer em uma frase e ajustar o plano, não recomeçar.

### 8.5 Cortes de turno que já existem

Os dois mecanismos abaixo estão em [`agent.cjs`](../app/electron/agent.cjs) e são de runtime — não dependem da boa vontade do modelo. Ambos nasceram de turnos ao vivo que morriam no meio, queimando contexto sem mudar a cena.

**Orçamento de contexto, medido antes de chamar o provedor.** `estimateTokens` soma os caracteres do histórico (incluindo o JSON dos `toolCalls`), o JSON das schemas e 1 200 tokens por imagem, dividindo tudo por 3,2 caracteres por token (`CONTEXT_CHARS_PER_TOKEN`, `CONTEXT_IMAGE_TOKENS`). `contextBudget` é `num_ctx − 2 048` (`CONTEXT_OUTPUT_RESERVE`; os 2 048 são a reserva da **resposta**, que ocupa o mesmo vão), com piso de 1 024. Antes de cada iteração o `context.snapshot` publica `contextTokens`, `contextBudget` e, quando houve compactação, `contextCompacted` (`estimate`, `freed`, `shrunkResults`, `shrunkNarration`, `droppedNudges`, `summarized`).

Quando a estimativa passa do orçamento, `compactMessages` executa quatro passos na ordem, parando assim que cabe:

1. `tool.result` antigos viram `{ok, sceneRev, summary≤180}` — ou `{ok, sceneRev, error:{code, message≤160}}` — preservando os 6 mais recentes (`CONTEXT_KEEP_TOOLS`); JSON que não parseia é cortado em 240 caracteres. `toolCallId` e `name` ficam intactos, porque a estrutura `assistant(tool_calls) → tool` precisa continuar de pé para o template aceitar.
2. Narração `assistant` com mais de 200 caracteres é cortada em 200.
3. Mensagens `user` de nudge são removidas — elas já cumpriram o papel.
4. Ainda não cabendo, a cauda de 12 mensagens fica e o meio vira **uma** mensagem de usuário (`contextSummary: true`) com a contagem do que já foi chamado (`add_face (erro)×2`) e a frase "o estado real da cena está no digest desta mensagem e ele é a verdade; não repita um passo que o resumo já lista como feito". Se já havia uma nota naquele ponto, a nova **soma** o `covered` e o `tally` dela: recompactar sem isso faria o modelo esquecer os passos já executados e refazer o trabalho — e é o que a nota existe para evitar.

O corte do passo 4 só acontece num índice aceito por `isSafeCutIndex`, que nunca separa um `assistant` com `tool_calls` das suas respostas — o template rejeita e o turno morreria na chamada seguinte. Tudo é feito **por cópia**: `this.history` fica intacto e o resumo do turno continua legível no log de eventos. No modo duro (`hard`, usado na segunda tentativa) os recentes caem para 2 e a cauda para 6.

**Compactação grudenta (#108).** Compactar reescreve o meio do histórico, e o meio reescrito é justamente o prefixo do cache do llama.cpp: cada recompactação custava um re-pré-preenchimento do que já estava pago. `contextHistory(toolsKey)` devolve o prefixo já compactado da conversa atual, `stashContext(messages, toolsKey)` o guarda depois de cada `streamChat`, e a iteração seguinte parte dele em vez de recompor a partir do `this.history` cru — só o histórico novo é acrescentado. A chave é o `toolsKey`, porque trocar o conjunto de tools troca o byte 0 do prompt e o cache vai junto; aí o prefixo é refeito do zero, que é o custo correto.

Se, mesmo compactado, o Ollama recusar (`isContextOverflow` reconhece "exceeds the available context size", "context length/window too long" e "maximum context length"), o turno **não** para: sai `agent.nudge` com `kind: context`, `contextRetries` sobe (até 2) e a mesma iteração é refeita já em modo duro, com o status "Compactando o contexto". Na terceira recusa o turno encerra com erro de escopo `llm` dizendo o teto real (`contextBudget`) e sugerindo `num_ctx` maior ou uma etapa menor.

**Laço por falta de progresso, não por erro.** A sequência de erros consecutivos já cortava o turno (`FAILED_STREAK_LIMIT = 12`, `loopBreakerHit`, `reason: 'loop'`), e ela sozinha não salvava nada: o laço real do turno ao vivo foi **sucesso, erro, delete, sucesso, erro, delete** — o `delete_object` zerava a contagem de erros, o `OBJECT_EXISTS` seguinte realimentava o mesmo passo e o objeto era recriado três vezes. `createdNames` conta, por nome, as chamadas de criação que deram **ok** (`countsAsCreate` aceita só criadores — `add_primitive`, `add_body`, `add_face`, `add_hair`, `add_armature`, `add_camera`, `add_light`, `add_audio`, `import_model`, `create_material`; `delete_object` fica fora, senão o primeiro delete legítimo viraria "laço"). Com 2 criações do mesmo nome (`CREATE_STEPS`) sai `agent.nudge kind: churn`, que manda avançar com outra tool ou parar e dizer o que falta, em vez de apagar e recriar; com 3 (`CREATE_STOP`) o turno encerra `endReason: 'loop'` citando o objeto e quantas vezes foi criado. `repeatedNarration` com `NARRATION_STOP = 3` faz o mesmo com a frase idêntica repetida, que é o outro jeito de queimar contexto sem tocar na cena.

**Testes.** [`app/tests/context.test.cjs`](../app/tests/context.test.cjs) (13 testes) cobre a estimativa com as schemas dentro, o orçamento com a reserva, suave contra duro, o corte que nunca separa `tool_calls` das respostas, o `tool.result` resumido sem perder a chamada, os resultados recentes íntegros, o reconhecimento do 400 do Ollama, a cópia que deixa o histórico original intacto, a detecção de narração, `countsAsCreate`, e três casos ponta a ponta: criar-apagar-criar cortado antes do estouro, 400 que compacta e refaz a chamada, e `num_ctx` pequeno onde o prompt já sai compactado com o resumo no lugar da cauda.

## 9. Camada de LLM

### 9.1 Interfaces

```ts
interface Provider {
  readonly capabilities: ProviderCapabilities;
  listModels?(): Promise<ModelInfo[]>;
  stream(req: LLMRequest, signal: AbortSignal): AsyncIterable<LLMEvent>;
}

type LLMEvent =
  | { type: 'text'; delta: string }
  | { type: 'reasoning'; delta: string }          // só se o provider expõe
  | { type: 'tool_start'; id: string; name: string }
  | { type: 'tool_args'; id: string; delta: string }
  | { type: 'tool_end'; id: string; args: unknown }
  | { type: 'usage'; input: number; output: number; cached?: number }
  | { type: 'done'; reason: 'stop' | 'tool_calls' | 'length' }
  | { type: 'error'; error: ProviderError };
```

Adaptadores: **OpenAI-compatible** (OpenAI, Groq, DeepSeek, xAI, OpenRouter, LM Studio, llama.cpp server, vLLM), **Anthropic** nativo (blocos `tool_use`/`thinking`), **Gemini** nativo (`functionCall`, `thoughts`), **Ollama** nativo (para gestão de modelos e keep-alive). O formato interno é sempre o mesmo.

### 9.2 Capacidades e "model doctor"

Na configuração de um modelo, o app executa um teste curto e grava um perfil:

| Teste | Mede |
|---|---|
| Conectividade e listagem | Endpoint, chave, modelos |
| Tool call simples | Schema válido, nome correto |
| Tool call com 8 campos e enum | Aderência a schema |
| Duas tools paralelas | Suporte a parallel calls |
| Imagem de teste | Visão |
| TTFT e tokens/s | Latência real |
| Prefixo repetido | Cache funcionando (quando observável) |

O perfil inclui `toolReliability: 'high' | 'medium' | 'low'` e `contextBudget`. Modelos `low` recebem subconjunto de tools, prompts mais curtos e, quando o runtime suporta, decodificação gramatical (GBNF no llama.cpp, `format: json` no Ollama, guided decoding no vLLM).

### 9.3 Papéis e estágios

| Papel | Uso | Padrão |
|---|---|---|
| `executor` | Loop interno, uma tool por vez | Padrão `qwen3-vl:4b-instruct`: multimodal **sem thinking** |
| `planner` | Plano inicial e replanejamento | Opcional; pode ser mais forte/lento |
| `vision` | Revisão da captura e brief da referência | Padrão `qwen3-vl:8b-instruct`, com `num_ctx` 8192 e `keep_alive` 10 s |
| `summarizer` | Compressão de histórico | Opcional; barato/local |

Dois modelos são o padrão desde 2026-10-31: `executor` no loop e `vision` na revisão/brief. O critério era a própria cláusula "papéis entram quando há necessidade medida" — medida, ela entrou: na captura de ground truth o executor rápido (um modelo de visão pequeno) fez 2/5 e o revisor fez 5/5. `planner` e `summarizer` seguem opcionais e sem implementação. **Nunca** um modelo de raciocínio no executor: o TTFT alto e os tokens de pensamento destroem o ritmo. Se o usuário quiser raciocínio, ele vai para o planner, com a UI mostrando "planejando" de forma explícita. O preço do segundo modelo é real e medido, e não é a residência dele que paga a conta sozinha: com o revisor residente (`keep_alive` 30 m) o turno decodificou a 3,3–4,7 tok/s; re-medido em 2026-10-31 com ele **não** residente, as iterações 1–14 foram a 25,5–40,7 tok/s e as 15–50 caíram para 2,7–6,1 — a mesma queda. E o contra-exemplo que pesa contra a revisão como causa veio do turno seguinte, aberto com **32 263 tokens e nenhuma revisão ainda**: 2,7–4,8 tok/s já na primeira iteração. O que acompanha a queda é o tamanho do prompt, não a chamada de visão. A causa está aberta: o log do Ollama diz `offloaded 37/37 layers to GPU` e o `/api/ps` diz `size_cpu = 0`, enquanto o `nvidia-smi` mostra 496 MiB usados na placa inteira, e o pré-preenchimento alterna entre ~150 e ~21 000 tokens por iteração com `removing oldest entry` no meio. O que já está decidido é o desenho: o revisor roda com `keep_alive` de 10 s para não morar na placa e paga load frio em **cada** revisão (33 474 ms e 31 678 ms nas duas do mesmo turno, com teto de duas por turno).

Toolsets por estágio (o plano carrega `stage`):

| Estágio | Tools expostas |
|---|---|
| `prep` | scene_digest, ensure_collection, frame_view, set_shading, add_camera, add_light, configure_scene, update_plan |
| `blockout` | build_blockout, add_primitive, set_transform, duplicate_object, mirror_object, scene_digest, capture_viewport, update_plan |
| `refine` | edit_faces, add_modifier, boolean_op, apply_modifier, shade_smooth, validate_mesh, capture_viewport, set_origin |
| `materials` | create_material, assign_material, uv_unwrap, set_shading, capture_viewport |
| `animation` | keyframe_object, set_frame, control_playback, frame_view, capture_viewport, generate_voice, add_audio |
| `validate` | validate_mesh, capture_viewport, render_camera, restore_checkpoint |
| `export` | validate_mesh, render_camera, export_asset, save_blend, finish |

Modelos `high` podem receber o catálogo completo. A troca de toolset é feita pelo runtime, não pelo modelo.

### 9.4 Retry e fallback

- Retry somente antes do primeiro token; depois, o erro é exposto ao agente para recuperação narrada.
- 429/5xx: backoff exponencial com jitter (3 tentativas). Se configurado, fallback para modelo secundário com o mesmo schema.
- Erro de schema de tool: uma tentativa de reparo determinístico (coerção de tipos, remoção de chaves extras, fechamento de JSON). Se falhar, devolve erro com o schema e um exemplo mínimo.
- Streaming interrompido: se já houve tool calls completas, elas valem; o runtime continua a partir do estado real, sem repetir mutações. Idempotência é responsabilidade das tools de criação (`ensure_*`, nomes explícitos).

## 10. MCP

Meshloom roda um **MCP server interno** cujo registry é o mesmo do agente. Ele existe por três motivos: padroniza o contrato das tools, permite testes sem UI e expõe o Blender para clientes externos (Claude Desktop, Cursor, scripts).

- Transporte externo: stdio e HTTP local com token de pareamento. Padrão **read-only**; mutações exigem que o usuário habilite a sessão.
- Tools: as mesmas, com annotations (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint:false`).
- Resources: `meshloom://scene/digest`, `meshloom://session/{id}/plan`, `meshloom://session/{id}/events?since=`.
- Progress: tools L2/L3 emitem `notifications/progress` mapeadas de `tool.progress`.
- O agente interno **não** passa por MCP: chama o registry em processo. Serializar cada tool call em JSON-RPC adicionaria latência e perderia o streaming de frames.

**Por que não usar MCP como protocolo do addon?** MCP é request/response com notificações; não define canal de vídeo, backpressure de frames nem revisão de cena. O contrato de tools é MCP; o transporte Blender é um protocolo binário interno, versionado, com dois sockets. A exigência "MCP Server + Addon Python" é satisfeita na camada de tools, não no fio de 12 fps.

## 11. Segurança e isolamento

| Vetor | Mitigação |
|---|---|
| Acesso remoto ao bridge | Bind em `127.0.0.1`, token de 32 bytes por sessão, handshake obrigatório, porta aleatória, arquivo de descoberta com permissão do usuário |
| `python_exec` malicioso/errado | AST limita imports a `math`/`mathutils`/`bpy`/`bmesh`, bloqueia `eval`/`exec`/`compile`/`open`/`__import__` e dunder, timeout, `description` obrigatória; habilitado por padrão, desligável com `MESHLOOM_DISABLE_PYTHON=1` |
| Prompt injection em imagem/site | Conteúdo de referência é dado, não instrução (regra explícita no system prompt); `web_fetch` devolve texto marcado como externo e o fetch é fechado contra SSRF (IPs privados, redirects revalidados, 2 MB) |
| Exfiltração | Addon sem rede; web tools só enviam a consulta/URL pedida, nunca a cena ou arquivos; logs redigem chaves; nenhuma telemetria de conteúdo por padrão |
| Chaves de API | `safeStorage`/keychain do SO; nunca em SQLite ou logs |
| SSRF ao ingerir links | Resolver DNS e bloquear faixas privadas/loopback; somente HTTP(S); limite de tamanho; screenshot via BrowserWindow isolada |
| Escrita destrutiva | Coleção `Meshloom` + prefixo `SN_`; snapshots por beat; undo nativo; confirmação para exportar/sobrescrever |
| Cliente MCP externo | Token de pareamento, read-only por padrão, auditoria de cada chamada no event log |

## 12. Falhas e recuperação

| Falha | Detecção | Comportamento | UI |
|---|---|---|---|
| Blender fecha | socket close / 2 heartbeats perdidos | Pausa após a tool atual; não reenvia comandos | Card "Blender desconectado" com Reabrir/Reconectar |
| Blender travado em operação | heartbeat responde mas a fila não drena | Marca "Blender ocupado"; oferece aguardar/cancelar | Tempo decorrido + operação |
| App fecha | processo encerra | Eventos persistidos; ao reabrir, retoma a sessão | "Retomar sessão" |
| Provider cai | erro/timeout | Retry com backoff; fallback se configurado | Status do modelo + motivo |
| Tool falha | resultado `ok:false` | Agente narra, corrige e tenta de novo (máx. 2) | Card vermelho com código e dica |
| Snapshot falha | erro de I/O | Continua com undo nativo; avisa que o beat não é reversível | Aviso no card do beat |
| Versão incompatível | handshake | Recusa conectar e explica a matriz suportada | Card de atualização |

## 13. Estrutura do repositório

```
app/
  electron/        main.cjs preload.cjs config.cjs provider.cjs agent.cjs prompt.cjs
                   toolschemas.cjs bridge.cjs mirror.cjs eventlog.cjs references.cjs
                   textures.cjs models.cjs web.cjs voice.cjs edge.cjs
  src/             renderer React (App, Thread, Mirror, Inspector, Settings…)
  scripts/         start.js (build do Vite + spawn do Electron)
  tests/           testes Node do agente, assets, web, voz, referências e rig
  vite.config.cjs
blender/
  bootstrap.py     carrega o addon via sys.path
  meshloom_addon/  __init__.py server.py scene.py tools.py capture.py
  tests/           testes headless (--background --factory-startup)
prompts/meshloom-agent.md
docs/              01–08
prototype/         demonstração Three.js; não é o runtime
vibe_images/       imagem de referência do protótipo (fora do runtime)
```

As fontes de verdade dos contratos são o addon e o app, não um pacote compartilhado: `SCHEMAS`/`HANDLERS`/`MUTATING` em [`tools.py`](../blender/meshloom_addon/tools.py) definem o que o Blender executa; `TOOLS` em [`toolschemas.cjs`](../app/electron/toolschemas.cjs) define o que o LLM vê; `server.py`, `bridge.cjs` e `mirror.cjs` definem o protocolo. Os testes de contrato conferem a exposição das tools, não uma geração de schemas. `packages/protocol`, `compat.py`, servidor MCP, checkpoints e snapshots por beat existem apenas como design.

## 14. Decisões (ADRs resumidos)

| # | Decisão | Alternativa descartada | Motivo |
|---|---|---|---|
| 1 | Electron + React/TS | Tauri + Rust | Um único runtime para UI, agente, MCP e protocolo; ecossistema Node maduro; o gargalo é o LLM e o `bpy`, não o frontend. Tauri seria menor, não mais rápido no que importa. |
| 2 | TCP loopback com framing próprio | WebSocket/MCP no addon | Zero dependências no Python do Blender, frames binários e backpressure separada. WS fica para clientes externos. |
| 3 | MCP na camada de tools, não no fio do Blender | MCP ponta a ponta | MCP não tem canal de vídeo nem revisão de cena; o agente interno não deve pagar JSON-RPC por passo. |
| 4 | Dois sockets (controle e visual) | Um socket multiplexado | Evita que um frame atrase um cancelamento ou diff. |
| 5 | Snapshot por beat + undo por tool | Snapshot por tool | Salvar a cena a cada micro-passo custa 100–300 ms e trava a UI; o beat é a unidade que o usuário percebe. |
| 6 | Frames RGBA crus + pintura no renderer | JPEG no Python | Encode no Blender bloqueia a thread principal; hoje o buffer cru segue por `MessagePort` e é pintado com `ImageData`. O encode em worker Node (sharp) é alvo, não implementado. |
| 7 | Narração como texto nativo do assistente | Tool `say` obrigatória | Texto streama sem round-trip e é universal entre providers; a guarda sintética cobre modelos preguiçosos. |
| 8 | Executor + revisor de visão por padrão; planner/summarizer opcionais | Roteador multi-modelo desde o início | Começou com um modelo só ("papéis entram quando há necessidade medida"); a necessidade chegou medida em 2026-10-31, quando o revisor fez 5/5 na cena de ground truth contra 2/5 do executor. Continuar com um único modelo obrigaria o loop a ser o modelo grande, e o loop grande foi medido pior no tool calling (2/3 vs 6/6). |
| 9 | Todas as tools sempre (hoje) | Toolsets por estágio | O catálogo completo é enviado a cada chamada, filtrado só por **disponibilidade** — a tool vem do `welcome` do addon ou é um grupo de app condicionado a ele (`generate_mesh` exige `import_model`, `lip_sync` exige Rhubarb) — e nunca por estágio: `getTools()` em [`app/electron/agent.cjs`](../app/electron/agent.cjs) não conhece estágio, e `stage` só existe como rótulo de passo de plano no prompt. Os toolsets de estágio seguem **alvo, não implementados**: a aposta de que 6–9 tools por estágio rendem mais aderência e menos tokens que as 43 atuais continua aberta (docs/04, seção 8). |
| 10 | World model por digest + diff | Cena inteira no prompt | Custo, latência e confusão; o agente precisa do que muda e do que é relevante ao plano. |

## 15. Compatibilidade com Blender

- Alvo declarado: **Blender 5.x** (`bl_info` = `(5, 0, 0)` no addon). A única versão validada é **5.2.2 LTS**; 4.2 LTS e 4.5 LTS não fazem parte do alvo deste build.
- Não existe camada `compat.py` nem `caps` no handshake. O addon usa as APIs que o build 5.x expõe e devolve erro explícito quando uma tool não está disponível; o app filtra o toolset pelo que o `welcome` anuncia.
- A captura usa exclusivamente `gpu.types.GPUOffScreen` em 640×360 ([`capture.py`](../blender/meshloom_addon/capture.py)); não há fallback para `render.opengl` nem captura de janela do SO.
- Os testes headless são executados manualmente com `--background --factory-startup`; não há CI nem matriz de versões do Blender.

## 16. O que este documento não resolve

- O texto exato do prompt: [../prompts/meshloom-agent.md](../prompts/meshloom-agent.md) e [03-system-prompt.md](03-system-prompt.md).
- A experiência de acompanhar cada passo, pacing e interrupção: [02-liveness.md](02-liveness.md).
- Contratos de tools: [04-tools.md](04-tools.md).
- Cronograma e critérios de saída: [06-roadmap.md](06-roadmap.md).
- Estrutura real, setup, variáveis, protocolo e testes: [08-development.md](08-development.md).
