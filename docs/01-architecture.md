# Meshloom — Arquitetura

> Documento 1 de 7. Define componentes, processos, transportes, modelo de eventos, runtime do agente, camada de LLM, MCP, segurança e recuperação. O contrato de experiência ao vivo está em [02-liveness.md](02-liveness.md); os números de latência em [07-latency.md](07-latency.md).

## 1. Objetivo

Meshloom é um workspace desktop de agentes que modela e anima no Blender **aberto na máquina do usuário**, com cada passo visível. A arquitetura é subordinada a três fatos:

1. **O Blender é o palco, não o backend.** O viewport do usuário é a saída principal do produto.
2. **O LLM é o componente mais lento.** Nenhum design pode colocar o LLM no caminho crítico de um feedback visual que o Blender já sabe produzir.
3. **`bpy` é single-thread e não transacional.** Toda execução precisa ser enfileirada, fatiada e reversível.

Não-objetivos do MVP: sculpt de alta densidade, rigging de personagem, simulação de tecido, pintura de textura, colaboração multiusuário, render final em produção. O produto começa por móveis, props e hard-surface orgânico — onde "profundidade" e animação de partes móveis são demonstráveis em minutos.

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
- **Worker thread:** encode WebP dos frames (sharp/libvips) e, opcionalmente, projeção de bounding boxes para anotações. Se o worker atrasar, o frame é descartado — sempre o mais recente vence.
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
3. `bpy.ops.ed.undo_push(message="Meshloom: <tool>")` antes de cada mutação, para o Ctrl+Z do usuário.
4. O addon mantém um contador `scene_rev` monotônico. Toda mutação o incrementa; resultados e diffs carregam o rev.
5. A captura de viewport é opcional e sob demanda. Ela não roda durante uma operação `bpy` longa; o timer espera a fila esvaziar.
6. O addon recusa mutações fora da coleção `Meshloom` e de datablocks com prefixo `SN_`, exceto quando o usuário autoriza explicitamente `allow_outside` (não exposto ao agente por padrão).

## 5. Transportes

### 5.1 Dois sockets, não um

| Canal | Conteúdo | Prioridade | Backpressure |
|---|---|---|---|
| `control` | JSON: comandos, resultados, eventos de cena, progresso, heartbeat | Alta, ordenada | Fila limitada; comando rejeitado se a fila passar de 64 |
| `visual` | Binário: frames RGBA do viewport | Baixa, descartável | Sem fila: se o app não consumir, o addon descarta o frame |

Separá-los evita *head-of-line blocking*: um frame de 600 KB nunca atrasa um `scene.diff` ou um cancelamento.

### 5.2 Handshake e autenticação

O addon escreve um arquivo de descoberta com permissões do usuário:

```json
// %APPDATA%/Meshloom/bridge.json  (macOS: ~/Library/Application Support/Meshloom/)
{
  "protocol": 1,
  "controlPort": 43217,
  "visualPort": 43218,
  "token": "b64url:32bytes",
  "pid": 18344,
  "blender": "4.5.3",
  "scene": "chair.blend",
  "caps": ["gpu_offscreen", "undo_push", "libraries_write", "smooth_by_angle"]
}
```

O app observa o arquivo (chokidar), valida `pid`/versão e conecta. O primeiro frame de cada socket é o handshake com token; qualquer outro comando antes disso é rejeitado. Bind exclusivo em `127.0.0.1`, porta aleatória, token rotativo por sessão do Blender.

Duas formas de conectar:

- **Blender já aberto:** o usuário instala/ativa o addon uma vez. O addon inicia o servidor ao carregar.
- **Blender lançado pelo Meshloom:** o app executa `blender --python bootstrap.py`, que adiciona o addon ao `sys.path`, inicia o servidor e não altera preferências permanentemente. É o onboarding sem instalação.

### 5.3 Framing

```
Control: [u32 length][JSON UTF-8]
Visual:  [magic 0x4D4C4652][u32 rev][u16 w][u16 h][u32 stride][u64 ts_ns][RGBA...]
```

O frame visual não tem correlação com tool call; ele é um espelho contínuo do estado. A correlação vem do `rev`: a UI sabe qual diff já está refletido no frame.

### 5.4 Operações de controle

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

Layout de prompt (ordem importa para cache):

```
[CACHE ESTÁVEL]
  system prompt
  schemas das tools do estágio
  padrões de modelagem (apêndice)
[CACHE SEMI-ESTÁVEL]
  brief da sessão + análise da referência + plano
[DINÂMICO]
  digest/diffs + últimos 3 resultados de tool + mensagem do usuário + 1–2 imagens
```

Nada volátil (timestamp, seq, "tempo decorrido") entra no prefixo. Em Anthropic, `cache_control` no fim do bloco estável e no fim do semi-estável; em OpenAI, prefixo idêntico; em Gemini, cache explícito quando disponível; em llama.cpp, o mesmo prefixo para reutilizar o prompt cache.

Orçamento típico: 3 k tokens de sistema+tools, 1 k de brief/plano, 4 k de dinâmico, 1,5 k de imagens. Executor com `max_tokens` 400–700 por passo.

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
| `executor` | Loop interno, uma tool por vez | Modelo multimodal **sem thinking**, rápido |
| `planner` | Plano inicial e replanejamento | Opcional; pode ser mais forte/lento |
| `vision` | Validação contra referência | Opcional; multimodal |
| `summarizer` | Compressão de histórico | Opcional; barato/local |

Um modelo só é o padrão — menos configuração, menos falha. Papéis são overrides. **Nunca** um modelo de raciocínio no executor: o TTFT alto e os tokens de pensamento destroem o ritmo. Se o usuário quiser raciocínio, ele vai para o planner, com a UI mostrando "planejando" de forma explícita.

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
apps/desktop/src/main/
  runtime/       loop.ts beat.ts scheduler.ts cancel.ts budget.ts
  llm/           gateway.ts providers/ capabilities.ts doctor.ts
  bridge/        client.ts frames.ts protocol.ts discovery.ts
  events/        store.ts schema.sql replay.ts
  checkpoints/   snapshots.ts restore.ts
  mcp/           server.ts auth.ts
  ipc/           channels.ts frames-port.ts
apps/desktop/src/renderer/
  app/ components/ panels/ stores/ mirror/ inspector/
packages/protocol/src/
  events.ts messages.ts tools/*.ts (zod → JSON Schema)
packages/core/src/
  context/ world-model/ plan/ prompts/ validation/
addon/meshloom_bridge/
  __init__.py bridge.py queue.py ops.py diff.py capture.py snapshots.py guard.py compat.py
prompts/meshloom-agent.md
docs/
tests/
  protocol/ addon/ golden-sessions/ perf/
```

`packages/protocol` é a única fonte de schemas: gera JSON Schema para o LLM, validação para o runtime e tipos para a UI. O addon tem um espelho mínimo em Python, validado por testes de contrato contra os schemas gerados.

## 14. Decisões (ADRs resumidos)

| # | Decisão | Alternativa descartada | Motivo |
|---|---|---|---|
| 1 | Electron + React/TS | Tauri + Rust | Um único runtime para UI, agente, MCP e protocolo; ecossistema Node maduro; o gargalo é o LLM e o `bpy`, não o frontend. Tauri seria menor, não mais rápido no que importa. |
| 2 | TCP loopback com framing próprio | WebSocket/MCP no addon | Zero dependências no Python do Blender, frames binários e backpressure separada. WS fica para clientes externos. |
| 3 | MCP na camada de tools, não no fio do Blender | MCP ponta a ponta | MCP não tem canal de vídeo nem revisão de cena; o agente interno não deve pagar JSON-RPC por passo. |
| 4 | Dois sockets (controle e visual) | Um socket multiplexado | Evita que um frame atrase um cancelamento ou diff. |
| 5 | Snapshot por beat + undo por tool | Snapshot por tool | Salvar a cena a cada micro-passo custa 100–300 ms e trava a UI; o beat é a unidade que o usuário percebe. |
| 6 | Frames RGBA crus + encode no Node | JPEG no Python | Encode no Blender bloqueia a thread principal; o Node faz em worker com sharp. |
| 7 | Narração como texto nativo do assistente | Tool `say` obrigatória | Texto streama sem round-trip e é universal entre providers; a guarda sintética cobre modelos preguiçosos. |
| 8 | Um modelo por padrão, papéis opcionais | Roteador multi-modelo desde o início | Complexidade e custo sem ganho no MVP; papéis entram quando há necessidade medida. |
| 9 | Toolsets por estágio | Todas as tools sempre | Modelos locais degradam com 30 tools; 6–9 por estágio aumentam aderência e reduzem tokens. |
| 10 | World model por digest + diff | Cena inteira no prompt | Custo, latência e confusão; o agente precisa do que muda e do que é relevante ao plano. |

## 15. Compatibilidade com Blender

- Alvo: **4.2 LTS, 4.5 LTS e 5.x** (Python 3.11+). A camada `compat.py` isola diferenças e o handshake declara `caps`; o app desabilita recursos ausentes em vez de falhar.
- Pontos conhecidos de adaptação: `use_auto_smooth` removido (usar "Smooth by Angle"/`shade_smooth_by_angle`), assinatura de `GPUOffScreen.draw_view3d` variável, opções do exportador glTF, mudanças em `bpy.ops.object.modifier_apply` e no contexto de operadores.
- Captura tem fallback em cascata: `GPUOffScreen` → render de viewport (`render.opengl`) → captura de janela do SO (fase P3). O handshake informa qual caminho está ativo.
- Um teste de fumaça roda headless (`blender -b --python tests/addon/smoke.py`) em cada versão suportada, em CI, com um mock de LLM.

## 16. O que este documento não resolve

- O texto exato do prompt: [../prompts/meshloom-agent.md](../prompts/meshloom-agent.md) e [03-system-prompt.md](03-system-prompt.md).
- A experiência de acompanhar cada passo, pacing e interrupção: [02-liveness.md](02-liveness.md).
- Contratos de tools: [04-tools.md](04-tools.md).
- Cronograma e critérios de saída: [06-roadmap.md](06-roadmap.md).
