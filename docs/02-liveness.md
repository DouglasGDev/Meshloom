# Vivacidade — o contrato central do Meshloom

> Documento 2 de 8. Define o que "ao vivo" significa de forma operacional, como cada camada garante isso, como a UI se comporta, como o ritmo é ajustado e como o usuário interrompe, corrige e reverte.

## 1. Definição operacional

> **Vivacidade é a capacidade de o usuário reconstruir o que o agente fez, por que fez e o que mudou, sem perguntar nada.**

Três testes de aceitação:

1. **Teste da janela fechada.** O usuário só olha o thread do Meshloom (sem ver o Blender) e entende o que está sendo construído.
2. **Teste do silêncio.** Em qualquer intervalo de 3 segundos durante o trabalho, a tela mostra *o que* está acontecendo e *por quê*.
3. **Teste da interrupção.** O usuário digita uma correção no meio do trabalho; nada do que já foi feito se perde e a próxima ação visível já reflete a correção.

Vivacidade **não** é velocidade bruta. Um agente que constrói a cadeira inteira em 2 segundos é menos ao vivo do que um que a constrói em 3 minutos de forma legível. O produto otimiza **legibilidade por segundo**, não operações por segundo.

## 2. As cinco camadas

| Camada | Mecanismo | Garante |
|---|---|---|
| 1. Narração | Texto do assistente antes de cada ação, com números concretos | Intenção visível antes do efeito |
| 2. Despacho imediato | Tool call executada assim que os args ficam completos, sem esperar o fim do turno | Ação começa enquanto o modelo ainda fala |
| 3. Eventos de cena | `scene.diff` a cada mutação + espelho de viewport | Efeito visível no Blender e na UI |
| 4. Checkpoints visuais | Thumbnail automática por beat + capturas explícitas do agente | História visual reconstruível; agente se vê |
| 5. Transparência de espera | Estado explícito do que está lento (modelo, fila do Blender, operação) | Nenhum spinner mudo; nenhuma caixa preta |

Se qualquer camada falhar, a experiência degrada, mas não vira caixa preta: as guardas de runtime sintetizam narração, capturam thumbnails automaticamente e mostram o motivo da espera.

## 3. Anatomia de um beat

Um **beat** é a unidade que o usuário percebe: narração + 1–4 tools + observação. Alvo: 2–8 segundos. A linha do tempo abaixo é o alvo de projeto (p50), não uma garantia:

```
t+0 ms      primeiro token da narração chega; texto começa a streamar
t+250 ms    card da tool aparece com os argumentos streamando (skeleton)
t+700 ms    argumentos completos → validação → despacho imediato
t+705 ms    bridge enfileira; addon agenda no próximo tick
t+720 ms    overlay no espelho destaca o alvo ("SN_Drawer_Top · chanfro 6 mm")
t+740 ms    bpy executa a mutação
t+760 ms    scene.diff chega; árvore da cena, card e plano atualizam
t+820 ms    frame do espelho mostra a mudança
t+900 ms    próxima narração (se houver) — ou pausa de leitura do beat
```

O intervalo crítico é **narração → pixel**: da frase que descreve a mudança até o frame que a mostra. Meta: p50 ≤ 350 ms, p95 ≤ 800 ms, quando a tool é L1. Para tools L2/L3, a UI mostra progresso e o agente avisa que vai demorar.

### 3.1 Sequência de um beat

```
Usuário      UI             Runtime          LLM          Bridge       Addon
  │           │                │               │             │           │
  │ mensagem  │                │               │             │           │
  ├──────────►│ user.message   │               │             │           │
  │           ├───────────────►│ stream        │             │           │
  │           │                ├──────────────►│             │           │
  │           │ say.delta      │◄──────────────┤             │           │
  │           │◄───────────────┤               │             │           │
  │           │ args.delta     │◄──────────────┤             │           │
  │           │◄───────────────┤               │             │           │
  │           │                │ valida + enfileira          │           │
  │           │                ├────────────────────────────►│ execute   │
  │           │                │               │             ├──────────►│
  │           │                │               │             │           │ bpy
  │           │ scene.diff     │◄────────────────────────────┤◄──────────┤
  │           │◄───────────────┤               │             │           │
  │           │ frame          │◄────────────────────────────┤◄──────────┤
  │           │◄───────────────┤               │             │           │
```

A tool é despachada assim que os args fecham, enquanto o LLM ainda pode estar streamando o resto do turno. O usuário vê a mudança antes do fim da geração.

### 3.2 O que conta como "visível"

- Um `scene.diff` com `added`, `modified` ou `removed` não vazio.
- Um frame de viewport com `rev` novo.
- Um `tool.progress` com mudança de etapa.
- Uma narração nova (texto).
- Um card de checkpoint/validação.

Eventos internos (usage, ping) não contam. A métrica `silent_gap` mede o maior intervalo sem nenhum dos acima durante o estado `RUNNING`.

## 4. Contrato de narração

O system prompt exige que o modelo escreva 1–2 frases antes de agir, com números e propósito. O runtime não confia apenas nisso:

- **Guarda de narração:** se um turno emite tool call sem texto anterior, a UI gera uma narração determinística e marca `synthetic: true`. A cobertura de narração é medida; modelos abaixo de 95% recebem um lembrete de sistema no turno seguinte e entram no relatório de qualidade.
- **Narração nunca é markdown.** Sem títulos, listas, emojis ou blocos de código. É fala.
- **Narração não é plano.** O plano vive no card; a narração diz o que muda *agora*.
- **Narração não é desculpa.** Nada de "vou fazer várias operações para criar sua linda cadeira". Frases como "Vou chanfrar as quatro arestas do assento em 6 mm para pegar luz" são o padrão.

Templates sintéticos (fallback, em PT-BR; o app localiza):

| Tool | Template |
|---|---|
| `add_primitive` | `Criando {name} ({dims} m) em z={z} m.` |
| `build_blockout` | `Bloqueando {n} volumes de {group}.` |
| `set_transform` | `Ajustando {name}: {campo} para {valor}.` |
| `add_modifier` | `Aplicando {type} em {name} ({(params)}).` |
| `edit_faces` | `{op} em {n} faces de {object} ({amount}).` |
| `create_material` | `Criando material {name} ({preset}, {color}).` |
| `assign_material` | `Aplicando {material} em {object}.` |
| `keyframe_channel` | `Animando {object}.{path} entre os frames {first} e {last}.` |
| `capture_viewport` | `Conferindo {view} de {alvo}.` |
| `python_exec` | `Executando ajuste específico: {description}.` |

### 4.1 Raciocínio: honestidade acima de teatro

O painel "Raciocínio" só existe quando o provider entrega um stream de pensamento/summary. Nunca inventamos chain-of-thought. A transparência real vem de um **registro de decisão por beat**:

- plano com status ao vivo;
- narração concreta (o "porquê" da ação);
- argumentos das tools visíveis enquanto streamam;
- diffs de cena (o "o quê");
- inspetor de contexto (o que exatamente foi enviado ao modelo).

Isso é mais auditável do que CoT bruto e funciona com qualquer modelo, inclusive os que não expõem raciocínio.

## 5. Interface

```
┌────────────┬──────────────────────────────────────────────┬─────────────────────┐
│ Sessões    │ Thread                                       │ Cena / Ações /      │
│            │  ┌─ Plano ────────────────────────────────┐  │ Contexto / Animação │
│ Assets     │  │ ✓ Preparar cena                        │  │                     │
│            │  │ ● Blockout de volumes                  │  │ SN_Chair            │
│ Blender    │  │ ○ Refinar formas                       │  │  ├ SN_Seat          │
│ ● 5.2.2    │  └────────────────────────────────────────┘  │  ├ SN_Back          │
│ 3 ms RTT   │                                              │  ├ SN_Arm_L         │
│ 12 fps     │  Você: [foto] "Modela… anima as gavetas"     │  └ SN_Drawer_Top    │
│ rev 128    │                                              │                     │
│            │  Agente: "Vou bloquear o assento em 0,60…"    │  [espelho 640×360]  │
│            │  ┌─ Tool: build_blockout ────────────────┐   │  AO VIVO · 12 fps   │
│            │  │ 11 peças · 7/11 · 840 ms · +7 objetos │   │  [Focar Blender]    │
│            │  └───────────────────────────────────────┘   │                     │
│            │  [Checkpoint 🖼 blockout completo]            │                     │
│            │  Agente: "Proporções ok; vou ajustar…"        │                     │
├────────────┴──────────────────────────────────────────────┴─────────────────────┤
│ Composer: "as gavetas precisam ser mais fundas…"           [Enviar]  [Parar]   │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### 5.1 Coluna central — o thread

Tipos de card:

- **Plano:** fixo no topo, atualizado in-place. Item ativo com cronômetro; concluídos com duração; bloqueados com motivo. Nunca duplica o plano no texto.
- **Narração:** texto grande, streaming, sem bolha pesada. É a voz do agente.
- **Tool:** ícone, nome, args formatados (não JSON cru), status (`na fila`, `executando`, `concluída`, `falhou`), duração, chips de diff (`+SN_Seat`, `~SN_Back`, `-SN_Cube`). Args aparecem progressivamente; nunca um bloco JSON que muda de forma abrupta.
- **Progresso em lote:** barra `7/11` com o nome da peça atual. Cada peça concluída vira um micro-risco na barra.
- **Checkpoint:** thumbnail + rev + botões "Reverter para aqui" e "Ramificar daqui".
- **Validação:** imagem + checklist (manifold, normais, escala, proporção) e deltas encontrados.
- **Pergunta:** pergunta + 2–4 opções + campo livre; o agente pausa até a resposta.
- **Final:** resumo, dimensões, materiais, animação, validação, arquivos e "Abrir no Blender".

### 5.2 Coluna direita — o estado real

- **Cena:** árvore ao vivo (nome, tipo, visibilidade, pai, materiais, modificadores). Atualiza por diff, sem piscar a árvore inteira.
- **Ações:** feed append-only de eventos brutos com filtros (tools, cena, LLM, erros). É o "histórico de ações" para quem quer o detalhe.
- **Contexto:** inspeção do último turno — tokens por bloco, cache hit, imagens enviadas, digest, prompt exato. É a prova de que não há caixa preta.
- **Animação:** ações, frame range, scrubber sincronizado com o Blender, botão play/pause.

### 5.3 Espelho do viewport

O usuário pode trabalhar com o Blender em outro monitor; o espelho é para acompanhar dentro do Meshloom.

- 640×360 a 12 fps durante atividade; 4 fps ocioso; pausa quando a janela está minimizada ou o usuário desliga.
- Sempre o frame mais recente; sem fila. Se o encode atrasar, descarta.
- Overlay de anotação no espelho (não no Blender): caixa do objeto alvo, rótulo da operação, cursor do plano. Zero latência adicionada ao `bpy`.
- Sincronização de câmera opcional: o agente enquadra o que está modelando com uma transição suave de 300 ms. É o que faz parecer "um artista trabalhando", mas é desligável (e desligado automaticamente com "reduzir movimento").
- Botão "Focar Blender" traz a janela real para frente.

### 5.4 Estados explícitos

| Estado | Rótulo | Cor | O que mostra |
|---|---|---|---|
| `CONNECTING` | Conectando ao Blender | âmbar | Versão, cena, tentativa |
| `READY` | Pronto | cinza | RTT, rev, fps |
| `THINKING` | Elaborando próximo passo | azul | Tempo decorrido, plano, botão parar |
| `ACTING` | Executando {tool} | verde | Args, progresso, alvo |
| `VERIFYING` | Conferindo resultado | azul | Captura, checklist |
| `PAUSED` | Pausado por você | amarelo | Última ação, retomar/desfazer |
| `ERROR` | Falha em {tool} | vermelho | Código, dica, tentar de novo |
| `DISCONNECTED` | Blender desconectado | vermelho | Reabrir/reconectar |

Nenhum estado usa apenas cor; sempre há rótulo e ícone.

## 6. Ritmo (pacing)

Legibilidade exige tempo de leitura. O Meshloom não desacelera o Blender; ele **espaça o próximo despacho** para que o beat anterior seja percebido.

| Modo | Intervalo mínimo entre beats | Câmera | Uso |
|---|---|---|---|
| `Instantâneo` | 0 ms | não segue | Power user, gravação, cena simples |
| `1×` (padrão) | 500 ms | segue com transição | Uso normal |
| `Cinemático` | 1.200 ms | segue + destaque + pausa dramática | Demonstrações, ensino |

Mecânica:

- O runtime mede o tempo desde o último evento visível. Antes de despachar a próxima tool de um novo beat, espera o restante do intervalo. A narração continua streaming durante a espera.
- O atraso é aplicado ao **início do próximo beat**, nunca ao meio de um lote em andamento.
- O modo `Instantâneo` continua registrando tudo; a UI agrupa cards para não piscar.
- `prefers-reduced-motion`: sem transições de câmera, sem animações de destaque; o pacing de leitura permanece.

**Por que não simplesmente executar tudo rápido?** Porque o usuário perde a autoria percebida. O valor do produto é "eu vi isso acontecer", não "isso apareceu pronto". O pacing é configurável justamente porque é uma preferência, não uma verdade técnica.

## 7. Interrupção, correção e redirecionamento

### 7.1 Dois botões, sem ambiguidade

- **Pausar** (clique): termina a tool atual, cria checkpoint, pausa. É o padrão. Latência alvo < 1 s.
- **Parar agora** (segundo clique / menu): aborta o stream do LLM, limpa a fila, sinaliza cancelamento ao addon, aguarda a operação atômica e restaura o checkpoint do beat se houve mutação parcial. Se a operação demorar, a UI diz "concluindo operação atual — até 8 s" e permite reverter depois.

### 7.2 Orientar sem parar

O composer permanece ativo durante a execução. A mensagem entra numa fila visível ("orientação na fila: …") e é injetada no próximo limite de beat. O agente deve:

1. reconhecer a orientação em uma frase;
2. atualizar o plano;
3. continuar do estado real, sem refazer o que já está correto.

Se a orientação for urgente ("pare", "não faça isso", "agora"), o app oferece "interromper e aplicar agora" com um clique; o usuário não precisa descobrir sozinho.

### 7.3 Máquina de estados da interrupção

```
RUNNING ──Pausar──────────► PAUSING ──tool atual termina──► PAUSED
RUNNING ──Parar agora─────► CANCELLING ──aborta stream──────┐
                                   └─cancela fila───────────┤
                                   └─aguarda bpy atômico────┤
                                   └─restaura checkpoint────┴► PAUSED
PAUSED ──mensagem───────► THINKING (replan a partir do digest)
PAUSED ──Reverter───────► RESTORING ──snapshot──► PAUSED
```

Limitação honesta: um operador `bpy` em execução (boolean pesado, subdiv alta) não é interrompível no meio. O produto não finge que é: mostra a operação, o tempo e a opção de reverter o beat.

### 7.4 Replanejamento

Após qualquer interrupção, o runtime monta um contexto de retomada:

```
O usuário interrompeu com: "<mensagem>"
Estado atual: <digest>
Último checkpoint: beat 5 (rev 128)
Sua última ação: <resultado>
Retome a partir do estado real. Não repita ações já aplicadas.
Atualize o plano antes de continuar.
```

O agente responde com uma frase de reconhecimento e um `update_plan`. A UI mostra o card "Plano atualizado" — a correção é visível, não silenciosa.

## 8. Checkpoints, undo e ramificação

| Nível | Mecanismo | Custo | Uso |
|---|---|---|---|
| Tool | `undo_push` nativo do Blender | ~1 ms | Ctrl+Z do usuário |
| Beat | Snapshot da coleção `Meshloom` (+ dependências) para `.blend` temporário + thumbnail | 60–300 ms | Reverter/ramificar; hard stop |
| Sessão | Event log + artefatos | — | Retomar, auditar, replay |

- O snapshot usa `bpy.data.libraries.write` apenas da coleção e seus datablocks `SN_*`, não da cena inteira. Se o custo medido passar de 300 ms, o runtime passa a salvar a cada 2 beats, com aviso.
- Restaurar: apaga a coleção e os datablocks `SN_*`, faz append do snapshot, religa na cena, incrementa `scene_rev` e emite `scene.reset`. A UI limpa o world model e reconstrói a árvore.
- Se o usuário editou objetos do Meshloom depois do checkpoint, a restauração pede confirmação e lista o que será perdido.
- **Ramificar:** restaurar um beat e enviar uma nova mensagem cria um ramo no event log. A UI mostra a bifurcação e permite alternar. Fase P3.

O usuário pode clicar em qualquer beat do histórico e "voltar para aqui". Isso transforma interrupção em algo seguro: o pior caso é perder segundos, não horas.

## 9. Edições do usuário no Blender

O usuário pode mover, apagar ou editar objetos enquanto o agente trabalha. O addon detecta via `depsgraph_update_post` (marcação barata) e emite `scene.diff` com `origin:"external"`, com resumo (nome, bbox, contagem de polígonos) em vez de um diff semântico completo.

- Já implementado, e sem passar pelo modelo: orbitar (`scene:orbit`), clicar para selecionar (`scene:pick`), arrastar peça (`scene:drag-*`) e a linha do tempo no rodapé do espelho — play/pause, arrastar para um quadro e repetir, por `playback:control`/`playback:seek`. O quadro e o `playing` voltam pelo evento `playback` do addon, então a UI também acompanha um play iniciado dentro do próprio Blender.

- O runtime pausa o agente no próximo limite de beat e injeta: "o usuário alterou SN_Seat (movido 3 cm em X)". O agente relê o digest e decide.
- Se a alteração for destrutiva (objeto removido), o agente não recria automaticamente; ele pergunta ou segue o plano, conforme a instrução.
- O inspetor de contexto mostra as edições externas como eventos, não como parte do raciocínio do modelo.

## 10. Inspetor de contexto

Em cada turno, um painel expansível mostra exatamente o que o modelo recebeu:

```
Modelo: qwen3-coder / executor        Temperatura 0.2
Tokens: 7.842 entrada (cache 4.120) · 318 saída · US$ 0,0021
Blocos: sistema 1.612 · tools 1.240 · brief 410 · plano 260 · digest 880
        eventos 940 · resultados 1.100 · imagens 2 (768 px)
[Ver prompt exato]  [Ver imagens]  [Ver schemas]
```

Isso cumpre três funções: confiança do usuário, depuração de qualidade e prova de que o agente não está operando com informação inventada. Nenhum segredo é exibido; chaves nunca entram no prompt.

## 11. Métricas de vivacidade

Coletadas por sessão e agregadas no dashboard de qualidade:

| Métrica | Definição | Meta |
|---|---|---|
| `narration_coverage` | tool calls precedidas por narração / total | 1,00 (sintéticas contam como falha) |
| `silent_gap_p95` | p95 do maior intervalo sem evento visível em `RUNNING` | ≤ 3 s |
| `first_visible_p50` | envio → primeiro pixel/diff | ≤ 1,2 s (cloud), ≤ 900 ms (local) |
| `narration_to_pixel_p50` | frase → frame com a mudança | ≤ 350 ms |
| `beat_duration_p50` | duração de um beat | 2–8 s |
| `capture_coverage` | estágios com captura de verificação | ≥ 1 por estágio |
| `interrupt_resume_p50` | pausar → estado retomável | ≤ 1 s |
| `restore_p50` | reverter beat | ≤ 1,5 s |
| `mirror_fps_active` | fps do espelho sob atividade | ≥ 10 |
| `tool_error_visible_rate` | erros exibidos com código/dica | 1,00 |
| `synthetic_narration_rate` | narrações sintéticas / total | ≤ 0,02 |

O app de desenvolvimento tem um HUD com esses números em tempo real e um relatório ao final da sessão. A fase P1 só é considerada concluída com 20 sessões golden dentro das metas.

## 12. Falhas típicas que destroem a sensação de "ao vivo"

| Sintoma | Causa provável | Correção |
|---|---|---|
| "Ele ficou parado" | LLM lento sem estado explícito | `agent.waiting` com motivo e cronômetro; prompt mais curto; despacho imediato |
| "Apareceu tudo de uma vez" | tool em lote sem progresso | `tool.progress` por item; pacing de beat; stagger no addon |
| "Não sei o que ele mudou" | diff agregado demais | chips por objeto, card de resultado, thumbnail automática |
| "A tela pisca" | re-render por token | batching de deltas a 30 Hz; chaves estáveis; animação CSS só em status |
| "O Blender travou" | operação longa na thread principal | aviso antes, progresso, operação fatiada |
| "Ele ignorou meu pedido" | mensagem não injetada no limite do beat | fila de orientação visível + confirmação do agente |
| "Ele desfez meu trabalho" | restauração sem checar edições externas | confirmação + lista de perdas |
| "O agente está inventando" | contexto sem digest atualizado | sync obrigatório antes de retomar; inspetor de contexto |

## 13. Acessibilidade

- `prefers-reduced-motion` desliga transições de câmera, pops de geometria e animações de destaque; o pacing textual permanece.
- Narração e mudanças de status são anunciadas por `aria-live="polite"`; erros, por `assertive`.
- Contraste mínimo AA em todos os estados; cor nunca é o único sinal.
- Atalhos: `Espaço` pausa/retoma; `Esc` interrompe; `Ctrl+Z` desfaz a última tool; `Ctrl+Shift+Z` ramifica do último beat.
- Modo "somente texto": o espelho pode ser desligado sem perder a narrativa; thumbnails continuam no histórico.
