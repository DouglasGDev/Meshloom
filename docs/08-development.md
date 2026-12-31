# Desenvolvimento

> Documento 8 de 8. Mapa do código que existe hoje: requisitos, estrutura, configuração, protocolo, tools implementadas, fluxo para adicionar uma tool, testes e depuração. Os documentos 1–7 descrevem o contrato de design; quando um deles divergir do código, a fonte de verdade é o código e este documento registra a diferença.

## 1. Fontes de verdade

| Assunto | Onde ler |
|---|---|
| Tools executadas no Blender | [`blender/meshloom_addon/tools.py`](../blender/meshloom_addon/tools.py): `SCHEMAS`, `HANDLERS`, `MUTATING` |
| Tools anunciadas ao LLM | [`app/electron/toolschemas.cjs`](../app/electron/toolschemas.cjs): `TOOLS` |
| Protocolo e ciclo de vida | [`server.py`](../blender/meshloom_addon/server.py), [`bridge.cjs`](../app/electron/bridge.cjs), [`mirror.cjs`](../app/electron/mirror.cjs) |
| Configuração | [`config.cjs`](../app/electron/config.cjs) |
| Agente, gates e despacho | [`agent.cjs`](../app/electron/agent.cjs), [`prompt.cjs`](../app/electron/prompt.cjs) |
| Estado em disco | `~/.meshloom/` e `<userData>/meshloom.db` |
| Design-alvo | documentos [1](01-architecture.md)–[7](07-latency.md) |

Contagens atuais (2026-10-31), verificadas no código:

| Camada | Quantidade | Observação |
|---|---|---|
| Schemas no app | 41 | enviados ao LLM |
| Handlers no addon | 37 | `HANDLERS` |
| Schemas no addon | 34 | `SCHEMAS`; o `welcome` anuncia estes |
| Tools compartilhadas | 32 | app e addon |
| Tools só no app | 9 | textura, modelo, web, voz e `lip_sync` rodam em Node |
| Handlers só no addon | 7 | `orbit_view`, `pick_object`, os três `drag_*`, `undo` e `redo`; os dois primeiros têm schema, os outros não |

O app monta o toolset a partir do `welcome`: começa nas 31 compartilhadas, acrescenta as 9 de app quando a capacidade existe e descarta `orbit_view`/`pick_object`, que são chamadas pela UI e não pelo modelo. `find_texture`, `download_texture`, `generate_voice` e `list_voices` só aparecem quando o addon anuncia `create_material`/`add_audio`; `lip_sync` só aparece quando o addon anuncia `lip_sync_face` e o Rhubarb embutido existe; `find_model`, `download_model`, `web_search` e `web_fetch` aparecem sempre ([`agent.cjs`](../app/electron/agent.cjs), `getTools`).

## 2. Requisitos

| Requisito | Versão / observação |
|---|---|
| Sistema | Windows 10/11 para o fluxo validado: auto-detecção do Blender, SAPI e caminhos `Program Files`. O núcleo Electron/Node é portável, mas não foi validado em macOS/Linux |
| Node.js | `>=22.12.0` (exigência do Electron 45); validado com Node 24. O event log usa o `node:sqlite` do Node embutido no Electron 45 (24.24.0), não o Node do sistema |
| npm | vem com o Node |
| Blender | 5.2.2 LTS validado. O `bl_info` do addon declara `(5, 0, 0)`; 4.2/4.5 não fazem parte do alvo deste build |
| Modelo | Ollama local em `http://127.0.0.1:11434` (0.40.13) com `qwen3-vl:4b-instruct` no loop e `qwen3-vl:8b-instruct` na revisão; OpenAI é o outro provedor implementado. Sem a capability `vision` no `/api/show`, o app desliga a visão e avisa |
| Internet | opcional: Poly Haven (texturas/modelos), DuckDuckGo (busca), Edge Read Aloud (voz neural). Sem rede, o app continua com tools locais e SAPI |
| Dependências no Python do Blender | nenhuma. O addon usa a stdlib e o `bpy`/`gpu` que o Blender já traz |

## 3. Estrutura real do repositório

```
app/
  electron/
    main.cjs          janela, IPC, sessão, launch do Blender, captura de artifacts
    preload.cjs       superfície window.meshloom para o renderer
    config.cjs        config.json, defaults, safeStorage, auto-detecção do Blender
    provider.cjs      Ollama nativo e OpenAI (chat + tool calling)
    agent.cjs         loop do turno, gates, nudges, despacho de tools, revisão visual
    prompt.cjs        system prompt, brief de referência, elenco de vozes
    toolschemas.cjs   schemas das 46 tools enviadas ao LLM
    bridge.cjs        cliente TCP de controle (JSON lines)
    mirror.cjs        cliente TCP visual (frames RGBA)
    eventlog.cjs      SQLite (node:sqlite), tabelas sessions/events
    references.cjs    anexos de referência (PNG/JPEG/WebP, 4 × 6 MB)
    textures.cjs      catálogo/download de texturas Poly Haven
    models.cjs        catálogo/download de modelos glTF Poly Haven
    web.cjs           web_search/web_fetch com guarda SSRF
    voice.cjs         SAPI, orquestração e elenco de vozes
    edge.cjs          Edge Read Aloud neural (token v2 + WebSocket)
    rhubarb.cjs       análise de fala (MP3→WAV, Rhubarb, cues)
    lip.cjs           tool lip_sync: cues → lip_sync_face no addon
    engine.cjs        sobe o Blender sem janela (ou com) e o encerra salvando a sessão
    opencode.cjs      OpenCode como condutor: servidor MCP local, execução e leitura dos eventos
    setup.cjs         confere a máquina e instala o que falta (versões e hashes em SOURCES)
    programs.cjs      pasta de programas do Meshloom, download conferido e extração
    skills.cjs        lê app/skills, escolhe a habilidade do pedido, tool use_skill
    toolpacks.cjs     pacotes de tools que só entram no prompt quando o pedido precisa
    meshgen.cjs       motor foto→malha: ComfyUI local, workflow Hunyuan3D, peso, progresso
  src/                renderer React 19 (App, Thread, Mirror, Inspector, Settings…)
  skills/             habilidades de modelar e animar (SKILL.md), com receita testada
  scripts/start.js    build do Vite + spawn do Electron (npm start / npm run dev)
  tests/              testes Node (agent, texturas, modelos, web, voz, referências, rig, lip, motor 3D)
  vite.config.cjs     renderer em 5180 no modo dev
  electron-builder.yml  instalador do Windows (npm run dist)
blender/
  bootstrap.py        carrega o addon via sys.path e chama register()
  meshloom_addon/
    __init__.py       bl_info, register/unregister
    server.py         sockets, handshake, fila main-thread, espelho, discovery
    scene.py          coleção Meshloom, rev, snapshot/diff, viewport inicial
    tools.py          handlers, schemas, guards e implementação das tools
    capture.py        GPUOffScreen 640×360, PNG, estatísticas, câmera calculada sem janela
    history.py        desfazer e refazer dos botões do espelho, um passo por ação
    modeling.py       add_shape, boolean_op, edit_faces, duplicate_object, export_model
    modeling_schemas.json  schemas dessas tools, lidos pelo addon e pelo app
    assets/face/      busto CC0 (Human Base Meshes) usado por add_face
  examples/           cenas montadas só com chamadas de tool
  tests/              testes headless (--background --factory-startup)
docs/                 01–08
prompts/meshloom-agent.md
prototype/            demonstração Three.js da experiência; não é o runtime
vibe_images/          imagem de referência do protótipo (fora do runtime)
```

O repositório **não** tem `packages/protocol`, `compat.py`, servidor MCP para clientes externos, snapshots por beat, restore de cena nem CI. O protótipo em `prototype/` é replay de UI, não executa Blender nem LLM. Tudo isso é design em [01](01-architecture.md)–[07](07-latency.md), não código atual.

## 4. Setup e execução

```bash
cd app
npm start
```

`npm start` instala as dependências que faltarem ou que estiverem em versão diferente da do `package-lock.json`, roda o build do Vite e abre o Electron. `npm run dev` sobe o Vite em `http://127.0.0.1:5180` e abre o Electron apontando para ele; não há hot reload do processo main nem do addon.

O app localiza o Blender em `C:\Program Files\Blender Foundation\Blender 5.2\blender.exe` (depois a versão mais nova entre 5.0 e 9.x) ou no caminho salvo em Configurações, e por último o que ele mesmo baixou (6.2); `MESHLOOM_BLENDER` tem precedência. Ao abrir, se nenhum Blender já estiver atendendo, o app executa ([`engine.cjs`](../app/electron/engine.cjs)):

```
"<blender.exe>" --background --factory-startup --python "<repo>\blender\bootstrap.py"
```

com `MESHLOOM_SESSION=1` e `MESHLOOM_LIFELINE=1`. O que muda sem janela:

- **Laço próprio.** `bpy.app.timers` não dispara em `--background`; `MeshloomServer.run_headless` chama os mesmos ticks e avança a linha do tempo pelo relógio.
- **Câmera calculada.** Ninguém atualiza `region_3d.view_matrix`, e `region_3d.update()` derruba o 5.2.2 com violação de acesso. `capture.view_matrices` refaz a conta do editor, e `view_ray` atende clique e arrasto.
- **Reavaliação antes do quadro.** `_draw_into` chama `view_layer.update()`; sem isso o espelho mostra o que já foi apagado.
- **Linha de vida.** O app segura o stdin do Blender. Se fechar ou cair, o motor recebe EOF, salva e sai.
- **Sessão.** Com `MESHLOOM_SESSION=1` a cena é gravada em `MESHLOOM_SCENE` (o `cena.blend` do projeto aberto; sem a variável, `session.blend`) 5 s depois da última mudança e ao sair, e reaberta no início. Se o arquivo não abrir, ganha o sufixo `.corrompido` e a cena começa vazia.

**Modo simples e avançado.** O padrão é o simples. `config.advanced` liga o resto, e os componentes leem por `useAdvanced()` ([`advanced.js`](../app/src/lib/advanced.js)). Os nomes comuns das ações ficam em [`plain.js`](../app/src/lib/plain.js); tool nova sem nome ali derruba o `plain.test.cjs`.

**Foto na conversa direta.** O terminal só leva texto, então o app guarda a foto em `references/` e cola o caminho dela entre `ESC[200~` e `ESC[201~`: o OpenCode lê o arquivo e mostra `[Image 1]` (medido no 1.19.6; digitado, o caminho vira só texto). O `generate_mesh` acha a última por `agent.attachDirect`. O botão, o arrastar e o Ctrl+V caem em `terminal:attach`; se o modelo não enxerga imagem, a tela avisa.

**Projetos** ([`projects.cjs`](../app/electron/projects.cjs)). Trocar não religa o Blender: `open_project`, no `server.py`, salva a cena aberta, abre a outra e zera o que apontava para a anterior (desfazer, malhas guardadas, arrasto). Se não conseguir salvar ou abrir, fica onde estava. Não está em `HANDLERS`: só o app chama. Com o Blender em janela a troca é recusada, porque a edição à mão pode não estar salva. A conversa do terminal recomeça, já que falava da outra cena.

O botão **Blender 5.x** no topo troca para a janela: o motor salva e sai, e o mesmo comando sobe sem `--background`. Fechou a janela, o motor sem janela volta. Edição manual entra no salvamento automático, então fechar a janela logo depois de mexer pode perder os últimos ~6 s.

`MESHLOOM_FRESH=1` remove todos os objetos e as coleções fora de `Meshloom`, zera a rev, ajusta fps para 30 e frames 1–96 ([`scene.py`](../blender/meshloom_addon/scene.py), `start_fresh_session`).

Para carregar manualmente:

```bash
MESHLOOM_FRESH=1 "/c/Program Files/Blender Foundation/Blender 5.2/blender.exe" \
  --factory-startup --python blender/bootstrap.py
```

O bootstrap insere `blender/` no `sys.path`, importa `meshloom_addon`, chama `register()` e o addon publica `discovery.json`. Se o import falhar, o traceback vai para `%USERPROFILE%\.meshloom\bootstrap_error.log` (caminho fixo, mesmo com `MESHLOOM_STATE_DIR`).

O addon não tem hot reload. Alterou `tools.py`, `server.py` ou `scene.py`: salve a cena e reinicie o Blender. Reiniciar só o app preserva a cena e o plano; o bridge reconecta sozinho (retry de 750 ms, ping de 5 s).

## 5. Configuração e estado

`config.json` fica sempre em `~/.meshloom/config.json`; `MESHLOOM_STATE_DIR` **não** move esse arquivo ([`config.cjs`](../app/electron/config.cjs)).

| Campo | Padrão | Efeito |
|---|---|---|
| `provider` | `opencode` | `opencode`, `openai`, `anthropic` ou `ollama`. `ollama` só vale com `localOk`, que a tela de aviso grava; sem ele, o app volta ao OpenCode |
| `baseUrl` | `http://127.0.0.1:11434` | endpoint do provedor |
| `model` | `qwen3-vl:4b-instruct` | modelo do loop (turno, tools, narração) |
| `visionModel` | `qwen3-vl:8b-instruct` | modelo da revisão visual e do brief de referência; vazio herda o `model`. Sempre chamado com `VISION_NUM_CTX` (8192) e `VISION_KEEP_ALIVE` (`10s`) |
| `advanced` | `false` | mostra medições, nomes internos, JSON e mais opções nos Ajustes |
| `numCtx` | `32768` | contexto das chamadas do loop; fixo entre chamadas porque mudar `num_ctx` invalida o cache de KV e força re-prefill |
| `vision` | `true` | envia capturas/imagens ao modelo |
| `visionReview` | `true` | revisão visual automática ao fim do turno |
| `think` | `false` | raciocínio explícito quando o provedor suporta |
| `temperature` | `0.1` | amostragem |
| `blenderPath` | auto-detectado | executável do motor; se o caminho salvo não existir mais, volta à auto-detecção |
| `comfyUrl` | `http://127.0.0.1:8000` | endereço preferido do ComfyUI para `generate_mesh`; validado como URL `http`/`https` ao salvar, vazio volta ao default. `MESHLOOM_COMFY_URL` tem precedência e a descoberta ainda tenta `8001`/`8188` depois dele |
| `apiKey` | vazio | chave OpenAI; gravada cifrada com `safeStorage` (`apiKeyEnc`) |

Estado em `~/.meshloom/` (ou `MESHLOOM_STATE_DIR`):

```
config.json          configuração (sempre no home)
projetos/            uma pasta por projeto: `cena.blend`, `capa.jpg` e `projeto.json` (nome e conversa); `ativo.json` diz qual reabrir
session.blend        cena única de antes dos projetos; copiada para o primeiro deles e mantida de reserva
opencode/            onde o OpenCode roda; `sem-conta/` guarda as sessões dos modelos grátis
discovery.json       porta, token, pid, cena e rev publicados pelo addon
addon.log            log do addon; rotaciona em addon.log.old ao passar de 2 MB
bootstrap_error.log  falha ao carregar o addon (sempre no home)
captures/            captures do viewport e renders
references/          imagens anexadas pelo usuário
textures/            texturas baixadas do Poly Haven
models/              pacotes glTF baixados
audio/               falas geradas (MP3/WAV)
generated/           GLBs do generate_mesh baixados do ComfyUI
voice-cast.json      voz fixada por personagem
```

O event log fica em `<userData>/meshloom.db` (`%APPDATA%\Meshloom\meshloom.db` por padrão), em WAL, com as tabelas `sessions` e `events`. De cada conversa ficam só as 3 últimas cópias do contexto (`context.snapshot`), que eram 92% do arquivo; banco de versão anterior encolhe ao abrir ([`eventlog.cjs`](../app/electron/eventlog.cjs)). Ele roda no processo main do Electron, cujo Node 22.22.1 embutido já tem `node:sqlite`. `MESHLOOM_USERDATA` troca o `userData` antes do Electron subir. Se `node:sqlite` não estiver disponível, `EventLog.available` fica `false` e o app roda sem persistência, sem derrubar a sessão.

## 6. Variáveis de ambiente

| Variável | Consumida por | Efeito |
|---|---|---|
| `MESHLOOM_BLENDER` | app | caminho do `blender.exe`; vence a auto-detecção e o valor salvo |
| `MESHLOOM_PROVIDER` | app | sobrescreve `provider` |
| `MESHLOOM_BASE_URL` | app | sobrescreve `baseUrl` |
| `MESHLOOM_MODEL` | app | sobrescreve `model` |
| `MESHLOOM_API_KEY` | app | sobrescreve a chave salva |
| `MESHLOOM_COMFY_URL` | app | endereço do ComfyUI para `generate_mesh`, na frente do `comfyUrl` salvo e das portas 8000/8001/8188 |
| `MESHLOOM_VISION_REVIEW` | app | `0`/`false`/`off`/`no` desliga a revisão visual |
| `MESHLOOM_NUM_CTX` | app | `num_ctx` do Ollama; padrão 32768, faixa 2048–131072 |
| `MESHLOOM_STATE_DIR` | app e addon | diretório de capturas, referências, texturas, modelos, áudio, GLBs do `generate_mesh`, elenco, discovery e logs do addon |
| `MESHLOOM_DISCOVERY` | app (bridge e espelho) | caminho do `discovery.json`; use quando o addon publica fora do home |
| `MESHLOOM_USERDATA` | app | `app.setPath('userData', …)` antes do `whenReady`; move o `meshloom.db` |
| `MESHLOOM_UPDATE_CHECK` | app | `0`/`false`/`off`/`no` desliga a consulta de versão nova ([`updates.cjs`](../app/electron/updates.cjs)) |
| `MESHLOOM_FRESH` | addon | `1` limpa objetos/coleções e reinicia a rev ao registrar |
| `MESHLOOM_SESSION` | addon | `1` reabre e salva a cena; o app define ao subir o Blender |
| `MESHLOOM_SCENE` | addon | arquivo da cena aberta; o app aponta para o projeto ativo |
| `MESHLOOM_LIFELINE` | addon | `1` encerra o motor sem janela quando o stdin fecha; o app define |
| `MESHLOOM_OPENCODE` | app | caminho do executável do OpenCode, na frente da busca no PATH |
| `MESHLOOM_MIRROR_FPS` | addon | teto de fps do espelho; padrão 24, faixa 1–60 |
| `MESHLOOM_DISABLE_PYTHON` | addon | `1` desabilita `python_exec` e devolve `POLICY_DENIED` |
| `MESHLOOM_DEBUG_PORT` | app | habilita o DevTools remoto do Electron na porta |
| `MESHLOOM_DEV_URL` | app | interno do `scripts/start.js`; aponta o Electron para o Vite. Não defina à mão |
| `MESHLOOM_EDGE_LIVE` | testes | `1` habilita o teste de síntese Edge real em `app/tests/voice.test.cjs` |
| `MESHLOOM_RHUBARB_DIR` | app | diretório do `rhubarb.exe`; padrão `~/.meshloom/programas/rhubarb`, ou `electron/bin/rhubarb` se já existir |
| `MESHLOOM_PROGRAMS_DIR` | app | onde ficam os programas que o app baixa; padrão `~/.meshloom/programas` |
| `MESHLOOM_LIP_LIVE` | testes | `1` habilita a análise Rhubarb real em `app/tests/lip.test.cjs` |
| `MESHLOOM_LIP_AUDIO` | testes | WAV/MP3 usado pelo teste real de `lip.test.cjs` |

### 6.1 OpenCode

Os modelos gratuitos do OpenCode só valem dentro do cliente deles ([regra](https://opencode.ai/docs/zen/)), então o Meshloom não chama aquela API: ele executa `opencode run` e se oferece como servidor MCP. Por turno ([`opencode.cjs`](../app/electron/opencode.cjs), `Agent.runOpencodeTurn`):

1. O app abre um servidor MCP em `127.0.0.1`, porta efêmera, com token aleatório, só com as tools ativas do turno.
2. Roda `opencode run --format json` com a configuração em `OPENCODE_CONFIG_CONTENT` (nada é gravado na configuração do usuário). O agente tem `"*": "deny"` e `"meshloom_*": "allow"`: shell, arquivos e web do OpenCode ficam fechados.
3. Cada chamada passa por `dispatchTool`, o mesmo caminho do laço local, e a captura volta como imagem no resultado.
4. No fim, até duas cobranças se faltar material, captura ou render.

**Modelos gratuitos são recusados aqui.** Medido em 2026-12-26 com `deepseek-v4.1-flash-free`, sem conta: `opencode run` puro respondeu, e o turno do Meshloom, um minuto antes e outro depois, levou `Free usage limit reached. Free models work in OpenCode`. A regra deles reserva os gratuitos ao OpenCode; não disfarce o pedido para passar. O OpenCode re-tenta a recusa em silêncio, então o app a lê no log e encerra com aviso. Modelo gratuito roda sem conta, num perfil próprio em `~/.meshloom/opencode/sem-conta`, porque uma chave vencida no perfil do usuário derruba até o gratuito com 401; modelo pago usa a conta do usuário.

Para testar sem conta paga, aponte `OPENCODE_CONFIG` para um arquivo com um provedor local (`@ai-sdk/openai-compatible` em `http://127.0.0.1:11434/v1`) e um modelo Ollama com `num_ctx` de 32768; o padrão de 4096 corta o prompt.

**Serviços com chave** ([`services.cjs`](../app/electron/services.cjs)). `service` diz qual (`openrouter`, `anthropic`, `openai`, `google`, `groq`, `deepseek`, `mistral`, `xai`, `custom`) e dele saem o endereço e o protocolo: a chave de um serviço nunca vai para outro endereço. Ficam em `keysEnc`, uma por serviço, cifradas pelo `safeStorage`; sem cofre no sistema, só na memória. Claude usa o SDK oficial ([`anthropic.cjs`](../app/electron/anthropic.cjs)): o cache fica antes do bloco de estado da cena, e os blocos de raciocínio não são devolvidos, porque a conversa é reescrita a cada rodada e a API recusaria. Serviço compatível novo é uma linha em `SERVICES`. Testado com servidor falso ([`services.test.cjs`](../app/tests/services.test.cjs)); com chave real, ainda não.

**Conversa direta (padrão).** As animações e a janela de assinatura do OpenCode ficam desligadas (`QUIET`): a janela mandava 300 KB por segundo para a tela. O app abre nela, e `prepareMachine` baixa sozinho o que faltar antes. Se o modelo grátis escolhido sair do ar, `pickFreeModel` usa outro grátis da lista. É o caminho dos modelos gratuitos: o usuário conversa no OpenCode de verdade e o Meshloom é só uma ferramenta dele. `opencode:open` em [`main.cjs`](../app/electron/main.cjs) chama `Agent.serveOpencode()`, que serve todas as tools por MCP enquanto a conversa existir, e abre o cliente num terminal embutido (`node-pty` + xterm, [`OpencodeTerminal.jsx`](../app/src/components/OpencodeTerminal.jsx)). `directSpec` passa o servidor por `OPENCODE_CONFIG_CONTENT` e grava as instruções num `AGENTS.md` em `~/.meshloom/opencode/conversa`; shell e edição de arquivo pedem licença. Medido em 2026-12-26 sem conta: `deepseek-v4.1-flash-free` fez vaso, caneca e um abajur com câmera em órbita.

`node-pty` é dependência opcional: traz binário pronto para Windows e macOS; no Linux precisa compilar, e sem ele só o terminal embutido fica fora.

### 6.2 Conferência da máquina

[`setup.cjs`](../app/electron/setup.cjs) roda ao abrir o app e ao trocar de provedor ou modelo. Instala só depois do clique:

| Item | Como instala |
|---|---|
| Blender | zip 5.2.2 de `download.blender.org` |
| OpenCode | executável 1.19.6 do registro do npm; sem AVX2, a versão *baseline* |
| Rhubarb | zip 1.14.0 do GitHub do projeto |
| Pessoas e animais | zip `acervo-1` das releases deste repositório (§6.4) |
| Kits de peças prontas | zip `pecas-1` das releases deste repositório (§6.5) |
| Biblioteca de sons | zip `sons-1` das releases deste repositório (§6.6) |
| Ollama | instalador 0.40.26 do GitHub do projeto, em modo silencioso; instalado e desligado, só liga |
| Modelos | `POST /api/pull` do Ollama |

Versões e hashes ficam em `SOURCES`; arquivo com hash diferente não é instalado. Os quatro primeiros vão para `~/.meshloom/programas` (`MESHLOOM_PROGRAMS_DIR` muda o lugar): não pedem administrador, winget nem Node, e não mexem no que o usuário já tem. Um Blender em Arquivos de Programas vem antes do baixado; o OpenCode baixado vem antes do da máquina, por ser a versão testada.

**Instalar o básico** traz os quatro primeiros, e com eles o app já é dado como pronto (`isReady`): dá para modelar no OpenCode sem a IA local.

### 6.2.1 Instalador do Windows

`npm run dist` compila o renderer e gera `app/release/Meshloom-Instalador-<versão>.exe` com o electron-builder ([`electron-builder.yml`](../app/electron-builder.yml)). Instala só para o usuário, sem administrador, e abre o app no fim. O addon vai em `resources/blender`, fora do asar, porque quem o lê é o Blender. Cena, exportações e programas baixados ficam em `~/.meshloom`: sobrevivem à atualização, e desinstalar o app não os apaga.

O executável não tem assinatura digital, então o SmartScreen avisa. Para uma versão nova, suba `version` em `app/package.json` antes de gerar.

### 6.3 Habilidades

[`app/skills/<nome>/SKILL.md`](../app/skills) no formato aberto de Agent Skills: `name`, `description` e, em `metadata.gatilhos`, as palavras do pedido que a chamam. O corpo é método, medidas e uma receita: bloco `tools` (uma chamada por linha) ou `python` (vai inteiro para `python_exec`).

- [`skills.cjs`](../app/electron/skills.cjs) escolhe até duas pelo texto do pedido e o agente as abre antes da primeira palavra do modelo, como se ele tivesse chamado `use_skill`. O índice fica no system prompt e o modelo abre as outras quando quer.
- Abrir uma habilidade acorda os pacotes de tools que a receita usa (`toolpacks.cjs`).
- No terminal do OpenCode não há turno nosso: vale o índice nas instruções e a tool `meshloom_use_skill`.

Para criar uma, basta a pasta com o `SKILL.md`. Dois testes seguram a qualidade: `app/tests/skills.test.cjs` confere cada chamada contra o schema, e `blender/tests/test_skills.py` executa todas as receitas no Blender e mede o resultado (pé que não patina, dobradiça que não sai do lugar, loop que emenda). Para olhar:

```bash
blender --background --factory-startup --python blender/tests/test_skills.py -- robo animar-caminhada --render pasta
```

### 6.4 Acervo de pessoas e animais

Um zip de 211 MB, fora do git, com `gente/` (dados do MakeHuman, CC0), `bichos/` (61 `.blend`, CC0 e CC BY 4.0) e as licenças. O código que o monta está em [`blender/acervo`](../blender/acervo):

- `gente.py` extrai corpo, alvos de rosto, roupas e texturas do MPFB e dos pacotes CC0 do MakeHuman.
- `bichos.py` limpa cada animal, corta os clipes, mede sola e passo e grava o crédito; `andar.py` cria o andar e o trote dos quadrúpedes que não tinham.
- `empacotar.py <pasta> <saida.zip> <número>` gera o zip e imprime o sha256.

Para publicar outro, suba o número, crie a release `acervo-<n>` **sem** marcá-la como a mais recente (o README aponta para `releases/latest`) e troque `url`, `hash` e `ACERVO_MARK` em [`setup.cjs`](../app/electron/setup.cjs). O arquivo-marca muda de nome, então quem já tem o app recebe o aviso para baixar de novo.

### 6.5 Kits de peças prontas

Um zip de 12 MB, fora do git, com 854 peças de 8 kits [KayKit](https://github.com/KayKit-Game-Assets) (CC0), a licença de cada um e `pecas.json`, com arquivo, escala e medida. [`pecas.py`](../blender/acervo/pecas.py) monta a pasta a partir dos `.zip` do GitHub e mede cada peça no Blender; compacte-a como `pecas/`. Publicar segue a regra do acervo: release `pecas-<n>`, `url`, `hash` e `PECAS_MARK`. Em desenvolvimento, `MESHLOOM_PECAS_DIR` aponta para outra pasta.

### 6.6 Biblioteca de sons

Um zip de 21 MB, fora do git, com 409 gravações CC0, `sons.json` e os créditos. [`sons_lista.txt`](../blender/acervo/sons_lista.txt) é a curadoria (classe/evento, contínuo ou não, duração, palavras de busca e ids do FSD50K) e [`sons.py`](../blender/acervo/sons.py) baixa, recusa o que não for CC0, corta o silêncio, nivela, emenda os contínuos e cataloga. Publicar segue a regra do acervo: release `sons-<n>`, `url`, `hash` e `SONS_MARK`. Em desenvolvimento, `MESHLOOM_SONS_DIR` aponta para outra pasta.

## 7. Topologia e protocolo

```
Electron main
  ├─ TCP controle (JSON lines) ── addon: fila + bpy.app.timers na main thread
  └─ TCP visual (RGBA cru)     ── addon: GPUOffScreen 640×360
```

O addon sobe dois `ThreadingTCPServer` em `127.0.0.1:0` (portas efêmeras) e grava o `discovery.json` de forma atômica:

```json
{
  "schema": 1,
  "addon": "meshloom",
  "pid": 12345,
  "started_at": 1760000000.0,
  "blender": "5.2.2 LTS",
  "protocol": 1,
  "control_port": 51234,
  "visual_port": 51235,
  "token": "<40 hex>",
  "scene": "Scene",
  "rev": 1
}
```

O token é gerado por processo; não há porta fixa. O app valida `pid` antes de conectar.

**Controle** — cada mensagem é uma linha JSON:

| Direção | Mensagem |
|---|---|
| app → addon | `{"type":"hello","token":"…","client":"controller","protocol":1}` |
| addon → app | `{"type":"welcome","protocol":1,"scene":"Scene","rev":1,"blender":"5.2.2 LTS","units":"METERS","pid":12345,"tools":[…33 nomes…]}` |
| app → addon | `{"type":"call","id":"tc_1","tool":"add_primitive","args":{…},"timeoutMs":15000}` |
| addon → app | `{"type":"result","id":"tc_1","tool":"add_primitive","ok":true,"sceneRev":2,"ms":3.1,"summary":"…","changed":{…},"warnings":[],"data":{…}}` |
| app → addon | `{"type":"cancel","id":"tc_1"}` → `{"type":"cancelled","id":"tc_1"}` |
| app → addon | `{"type":"ping"}` → `{"type":"pong","t":1760000000.0}` |

O addon também emite eventos assíncronos para os controllers: `plan.updated`, `artifact.created`, `scene.diff`, `stats` (a cada 2 s, com `mirror_fps`, `capture_ms`, `mirror`, `rev`, `objects` e `history`, o que os botões desfazer e refazer fariam) e `playback` (`scene.playback_state()`: `playing`, `frame`, `frame_start`, `frame_end`, `fps`, `rev`; enviado só quando algum desses valores muda — 15 Hz durante o play, poll de 0,25 s parado, e nada na linha enquanto o estado está quieto. O poll é o que faz a UI acompanhar um play iniciado dentro do próprio Blender). O `welcome` anuncia `tools.tool_names()` (os 35 schemas, `orbit_view` e `pick_object` incluídos — esses dois não estão na lista `TOOLS` de [`toolschemas.cjs`](../app/electron/toolschemas.cjs), que é a fonte do catálogo do modelo, e sim no IPC de UI); `drag_begin/move/end` existem no handler do addon mas não no schema, porque são chamados pela UI via IPC, não pelo modelo.

**Visual** — handshake próprio:

| Direção | Mensagem |
|---|---|
| app → addon | `{"type":"hello","token":"…","client":"mirror"}` |
| addon → app | `{"type":"mirror.ready","width":640,"height":360,"fps":24.0,"format":"rgba"}` |
| addon → app | header `MSHR` + `<HHII` (`width`, `height`, `seq`, `length`) + `length` bytes RGBA |

O canal visual descarta frames antigos em vez de enfileirar (latest-wins); um write lento nunca trava a main thread. O frame RGBA cru segue por `MessagePort` até o renderer e é pintado com `ImageData`/`putImageData` ([`Mirror.jsx`](../app/src/components/Mirror.jsx)); não há encode no Blender nem worker WebP no build atual.

**Main thread** — o socket só enfileira. `bpy.app.timers.register(self._drain, first_interval=0.01, persistent=True)` drena a fila; `_mirror_tick` captura só quando a cena (`depsgraph_update_post`) ou a vista (`capture.view_state`) muda, até o teto do `MESHLOOM_MIRROR_FPS`, e ocupa a placa no máximo 45% do tempo; depois da última mudança redesenha cinco vezes, cada vez mais espaçado, porque textura e shader carregam sem avisar, e para. Com a janela minimizada o app manda `P` pelo canal e nada é desenhado; `_stats_tick` publica estatísticas. O guard em `server.py` aborta o drain se o timer cair fora da main thread, e nenhuma chamada `bpy` é feita na thread do socket.

## 8. Tools implementadas

Schemas enviados ao LLM (46), agrupados por uso:

| Grupo | Tools |
|---|---|
| Cena e geometria | `scene_digest`, `add_primitive`, `set_transform`, `delete_object`, `group_objects`, `import_model`, `add_modifier`, `uv_unwrap`, `set_shading` |
| Material | `create_material`, `assign_material` |
| Foto → malha | `generate_mesh` |
| Higiene da malha | `analyze_mesh`, `refine_mesh` |
| Corpo e cabelo de gente | `add_body`, `add_hair` |
| Câmera, luz e render | `add_camera`, `add_light`, `set_light`, `configure_scene`, `render_camera` |
| Áudio e voz | `add_audio`, `generate_voice`, `list_voices` |
| Rosto e fala | `add_face`, `set_face_pose`, `lip_sync_face`, `inspect_face`, `lip_sync` |
| Animação, rig e física | `set_frame`, `keyframe_object`, `add_armature`, `bind_armature`, `pose_bone`, `add_rigid_body`, `bake_physics`, `control_playback` |
| Plano e execução | `update_plan`, `python_exec`, `capture_viewport` |
| Internet e assets | `find_texture`, `download_texture`, `find_model`, `download_model`, `web_search`, `web_fetch` |

As 10 de app (`find_texture`, `download_texture`, `find_model`, `download_model`, `web_search`, `web_fetch`, `generate_voice`, `list_voices`, `lip_sync`, `generate_mesh`) rodam em Node, fora da fila do Blender. `generate_mesh` é a única que fala com um segundo serviço local: ela submete o grafo ao ComfyUI, baixa o GLB em `<state>/generated/` e chama `import_model` no addon — por isso só é anunciada quando o addon anuncia `import_model`, e o resultado herda `changed` e `sceneRev` como qualquer tool de Blender ([04-tools.md §16](04-tools.md)). As 5 de UI (`orbit_view`, `pick_object`, `drag_begin`, `drag_move`, `drag_end`) ficam no addon e são chamadas pelo `main.cjs` nos handlers `scene:orbit`, `scene:pick` e `scene:drag-*`. A linha do tempo do espelho (`Timeline.jsx`) usa o mesmo caminho sem passar pelo modelo: `playback:control` chama `control_playback` e `playback:seek` chama `set_frame` por `bridge.call`, ambos no `main.cjs`; `set_frame` passa por uma fila que mantém só o quadro mais recente ([`playback.cjs`](../app/electron/playback.cjs)). `loop` é argumento dessas chamadas de UI e não está no schema do modelo. `lip_sync` não entra em `APP_TOOLS`/`runWebTool`: o app analisa a fala, aplica os cues com `lip_sync_face` e devolve o envelope do addon.

As demais tools citadas em [04-tools.md](04-tools.md) — por exemplo `build_blockout`, `keyframe_channel`, `play_animation`, `export_asset`, `boolean_op`, `restore_checkpoint`, `ask_user`, `set_origin`, `frame_view` — são contrato-alvo, não existem no código. Se a tool não está em `TOOLS` nem em `HANDLERS`, ela não é executável.

## 9. Adicionar uma tool

### 9.1 No addon (quando a operação toca `bpy`)

1. Implemente `tool_<nome>(args)` em [`tools.py`](../blender/meshloom_addon/tools.py), validando tipos/faixas com os helpers existentes e devolvendo `{"summary": str, "data": dict}`; use `changed`/`warnings` quando fizer sentido.
2. Registre em `HANDLERS` e, se a tool mutar a cena, em `MUTATING`. O servidor já grava o passo de desfazer **depois** da ação ([`history.py`](../blender/meshloom_addon/history.py); gravado antes, um Ctrl+Z voltava duas ações) e monta `sceneRev`, `ms` e `changed` no envelope ([`server.py`](../blender/meshloom_addon/server.py), `_execute`).
3. Siga o padrão de diff: `before = scene.snapshot_state()`, mutação, `changed = scene.diff_state(before, after)`, `scene.bump()`. O `diff` é o que o app usa para decidir que a cena mudou — `sceneMutation` em [`agent.cjs`](../app/electron/agent.cjs) arma o gate de captura, o registro de `latency.first_pixel` e, em [`main.cjs`](../app/electron/main.cjs), o `scheduleSceneSync`. `snapshot_state` só guarda transform, malha, material, modifier, UV e parent, então mudança de shape key, de canal de animação, de UV dentro do mesmo mapa e de corpo que só se move por física fica invisível: declare o objeto tocado com `_mark_modified(changed, nome)` (em `pose_bone`, `_pose_moved` compara as `matrix_basis` para não marcar um clear que não moveu nada). `set_shading` é a única exceção nomeada no app: troca apenas o modo do viewport, sem tocar objeto.
4. Adicione o schema em `SCHEMAS` com `additionalProperties: false`, `required` explícito, descrição com unidades (`_m`, `_deg`, `_px`) e nomes de parâmetros estáveis. Se a tool aceitar um conjunto fechado de chaves, use `_reject_unknown` para citar a chave errada em vez de ignorar.
5. Cubra o caminho feliz e os erros em `blender/tests/test_<assunto>.py`, rodando com `--background --factory-startup`; confira também que o nome aparece em `tools.HANDLERS`/`tools.tool_names()`.
6. Reinicie o Blender. Não existe reload de addon.

### 9.2 No app (schema, agente e UI)

1. Adicione o schema correspondente à lista `TOOLS` em [`toolschemas.cjs`](../app/electron/toolschemas.cjs).
2. Se a tool roda no Blender, `getTools` a anuncia sozinha quando o `welcome` a lista. Se roda no app, crie o módulo/executor, acrescente o nome ao conjunto correto (`TEXTURE_TOOLS`, `MODEL_TOOLS`, `WEB_TOOLS`, `VOICE_TOOLS`), ajuste `appToolKind` e o despacho `run*Tool` em [`agent.cjs`](../app/electron/agent.cjs), e decida a condição de anúncio em `getTools`.
3. Defina o timeout em `TIMEOUTS` ([`agent.cjs`](../app/electron/agent.cjs)); o addon limita qualquer chamada a 120 s.
4. Se o modelo precisa de instrução de comportamento, acrescente a regra em [`prompt.cjs`](../app/electron/prompt.cjs); o schema sozinho não ensina quando usar a tool. Escolha o bloco com cuidado: `buildSystemPrompt` é o prefixo do cache de prompt e **não pode** ler estado da cena nem o texto do pedido — uma cláusula por pedido, ou um `if` sobre `request`, custa o pré-preenchimento dos ~25 mil tokens inteiros em cada rodada (14,1 s contra 0,34 s medidos em [07-latency.md §3.2](07-latency.md)). O que depende da cena viva vai em `buildStatePrompt`, a última mensagem; o que depende de uma capability vai na mesma condição de anúncio da tool (`hasAdvanced`, `hasMesh`, `hasVoice`), porque trocar de seção entre turnos também quebra o prefixo.
5. Dê suporte visual ao card: ícone/grupo em [`app/src/state.js`](../app/src/state.js) e descrição em [`app/src/lib/format.js`](../app/src/lib/format.js).
6. Teste no app sem Blender quando possível (`app/tests/*.test.cjs`); para o addon, teste headless. Ao final, valide em um par isolado, não no par aberto do usuário.
7. Atualize o catálogo em [04-tools.md](04-tools.md) e nesta seção; se a tool muda o uso do produto, atualize o README.

## 10. Testes

App (sem Blender):

```bash
cd app
npm test                  # tests/*.test.cjs
node --test tests/voice.test.cjs
node --test tests/lip.test.cjs
node --test tests/meshgen.test.cjs
node --test tests/mesh-ui.test.cjs
```

Medido em 2026-12-09 com este build: **322 testes, 320 passando, 0 falhas, 2 pulados** (os 2 pulados são as flags de provedor real de voz/lip). Os 21 a mais sobre a medição de 2026-11-06 (301/299) são todos de [`app/tests/mesh-quality.test.cjs`](../app/tests/mesh-quality.test.cjs), o arquivo novo da régua de higiene — schemas e limites espelhados, o `TIMEOUTS` das duas tools, o gate cobrando a leitura e devolvendo o JSON do redo, e o `meshAuditTurn` que derruba a leitura refinada para o gate cobrar a conferência em vez do refine repetido. Na medição de 2026-11-06 eram **301 testes, 299 passando, 0 falhas, 2 pulados**. Os dois a mais desde 2026-11-05 (299/297) eram os do #77 em [`app/tests/context.test.cjs`](../app/tests/context.test.cjs): um percorre os requests de um turno real e exige que, tirado o bloco de estado, cada mensagem anterior seja `JSON.stringify`-idêntica à da rodada passada — é a régua de byte-estabilidade do prefixo; o outro compacta duas vezes e confere que o resumo novo soma o `tally` do resumo anterior em vez de esquecer os passos já feitos. `tests/render-meter.test.cjs` (6) fixa o selo do card de render: realce do assunto abaixo de 0,45 com `dark_cause: "camera"` escreve `câmera dentro` no lugar de `sem luz`/`escuro`, porque o que aparece no card é o mesmo veredito que o agente lê no resumo. `tests/meshgen.test.cjs` (31) e `tests/mesh-ui.test.cjs` (15) **não** precisam de ComfyUI nem de Blender: todo o contrato HTTP e o `/ws` rodam contra `fetchImpl`/`wsImpl` falsos, e o download do peso é exercitado trocando `CHECKPOINT.bytes` por 10 MiB dentro de `try/finally` — o arquivo real de 4,59 GB nunca é baixado por teste. O `MESHLOOM_STATE_DIR` do teste aponta para um `mkdtemp`, então `generated/` do usuário não é tocado.

O teste de síntese Edge real é opt-in:

```bash
# Git Bash
MESHLOOM_EDGE_LIVE=1 node --test tests/voice.test.cjs
# PowerShell
$env:MESHLOOM_EDGE_LIVE="1"; node --test tests/voice.test.cjs
```

A análise Rhubarb real também é opt-in (o modo padrão só cobre a conversão de cues e os erros):

```bash
# Git Bash
MESHLOOM_LIP_LIVE=1 MESHLOOM_LIP_AUDIO="$PWD/../.probe/face/speech.mp3" node --test tests/lip.test.cjs
```

Blender (headless, sem abrir a interface):

```bash
cd app
npm run test:blender              # todos, alguns por vez
npm run test:blender -- scene rig # só estes
```

O `|| break` de antes não servia: o Blender sai com 0 mesmo quando o script morre no meio. O comando ([`blender-tests.js`](../app/scripts/blender-tests.js)) exige a linha do veredito.

**No GitHub** ([`testes.yml`](../.github/workflows/testes.yml)). A cada push e pull request, uma máquina Windows roda os testes do app e monta a interface, e outra baixa Blender, acervo, peças e sons das mesmas fontes e hashes do `setup.cjs` e roda os do Blender com `--strict`: lá, teste pulado é falha. Os downloads ficam guardados até o `setup.cjs` mudar. As ações vão fixadas por commit.

As medições de campo citadas como `.probe/mesh-quality/…` (o `defect_where.log` do §17, o `nogate_proof.log` do gate por op, o `crash_gate_proof.py` abaixo) vivem em `.probe/`, que está no [.gitignore](../.gitignore) — são a procedência local dos números, não artefatos do clone. O que se reproduz a partir do repo é a suíte: os 14 arquivos de `blender/tests/` acima.

**Estado re-medido em 2026-12-09**, rodando os 14 arquivos de `blender/tests/` numa série com o `blender.exe` 5.2.2 do `C:\Program Files`: **861 checks, 0 falhas** — `test_scene` 182, `test_face` 145, `test_refine` 111, `test_hair` 70, `test_rig` 68, `test_body` 64, `test_advanced` 63, `test_materials` 51, `test_import_model` 32, `test_group` 27, `test_rest_on` 19, `test_drag` 12, `test_plan` 9, `test_mirror_link` 8. O salto de 681 para 707 são os 22 checks de `set_light` e da lâmpada no digest (`test_scene`) e os 4 do `add_body` pronto que o `HEAD_EXISTS` devolve no hint (`test_face`); os 22 seguintes, de 707 a 729, são os 12 do `scene_digest` com `include` estreito e do `set_transform` que não move nada (`test_scene`) e os 10 da corrente do cabelo no `HEAD_EXISTS` e no `delete_object` do corpo (`test_face`); os 3 de 729 a 732 são a régua tipográfica que lê os dois hints e o resumo do `delete_object` como texto que o agente copia — nenhum espaço duplo e nenhuma sentença colada (`…à mão.Se o crânio…` foi o que o hint impresso de verdade devolveu, e o espaço duplo apareceu na emenda, no ramo com cabelo) (`test_face`); os 15 finais, de 732 a 747, são a câmera pousada dentro do assunto (`test_scene`): o `add_camera` que não recusa um POV mas nomeia `inside_subject` e emenda o `location_m` do enquadramento externo, o `look_at` num ponto que não dispara o aviso, o `render_camera` que com a câmera na caixa do assunto devolve `dark_cause: "camera"` e não menciona `add_light` nem `set_light`, e os dois ramos de luz que voltam no lugar quando a câmera recua — `add_light` com a cena sem luz nenhuma, `set_light` com uma luz fraca demais na cena; três desses checks parseiam o JSON pronto do hint e o reemitem como chamada real, e dois exigem que o próprio texto seja colável (ponto decimal dentro do `[x, y, z]`, nenhuma sentença emendada). Os 3 de 747 a 750 são o `_measure_skull` cobrado no corpo de produção (`test_body`): o vale do pescoço em 1,5586, a altura da calota em 0,0957 e a calota mais alta que largo (0,0695; 0,0808; 0,0957) — presos porque a descida do passeio passou a ser monotônica; com o passo proporcional o mesmo corpo media a base na bochecha (0,125 m em vez de 0,108 m), a razão caía para 1,1992 e o gate recusava "tubo, não calota". Os 111 finais não são um salto: de 750 para 861 vai exatamente o arquivo novo, `test_refine.py`, que chega com a régua de higiene (o [§17](04-tools.md) de `analyze_mesh`/`refine_mesh`) e divide-se em 8 do registro das tools, 16 da régua lendo o defeito (os 22 campos que o doc lista e o `vertex_groups` lido vivo do objeto), 4 de `analyze_mesh` ser read-only (rev e malha intactas), 4 de o corpo medido não ser o culpado, 2 da escolha do fator de merge, 21 das 15 recusas, 24 do default que limpa, 4 da assinatura de shape keys e 28 dos ops avulsos — nesse último bloco entram os três checks que provam que o resumo nomeia o que a op fez (`auto_smooth` → "arestas vivas por ângulo", `fill_holes` → "bordas abertas 4→0", `smooth` → "posições suavizadas") e os dois que cobram a recusa de `smooth` no rosto com shape keys (a gola na mensagem, `auto_smooth` no hint). Leu-se o log de cada processo, não só o código de saída: o Blender volta 0 mesmo quando o script aborta no meio, então o veredito é a linha `RESULT PASS []` — e `test_import_model.py`, que antes terminava com `OK import_model` e não imprimia marcador nenhum, foi trazido para a convenção da casa (`failures` + `finished` + um gate de `atexit` que imprime `RESULT FAIL` e sai 1 se o script morrer antes de fechar as verificações). Que o gate dispara é medido, não presumido: `.probe/mesh-quality/crash_gate_proof.py` copia o teste, injeta um `RuntimeError` antes da verificação de órfãos e confere no log do Blender `exit 1`, `RESULT FAIL ['abortou antes de fechar as verificações']` e as 31 checks que chegaram a rodar — `PROOF OK`. `test_import_model.py` é a porta por onde o GLB do `generate_mesh` entra na cena, tetos de 64 MB / 300 000 tris e rollback incluídos.

Ou um arquivo por vez, como no [README](../README.md). `test_scene.py` aponta `MESHLOOM_STATE_DIR` para um diretório temporário e cobre também as recusas de `add_camera`/`add_light` que não podem deixar objeto órfão, as travas de faixa do `set_frame` e a régua de exposição do `render_camera`: render sem luz (mundo a força 0, luzes com `hide_render`) tem de devolver `lights: 0`, `dark: true` e um `add_light` pronto no resumo — o teste decodifica esse JSON, reemite como chamada real, confere que a key cai a ~45° na frente da câmera e que recuar a câmera 4 m pede mais energia — enquanto o mesmo quadro iluminado tem de sair mais claro, `dark: false` e sem aviso. Antes de culpar a luz, porém, a mesma suíte esconde as luzes, liga o mundo a 0 e pousa uma câmera **dentro da caixa** de um cubo: o `add_camera` continua criando (um POV é legítimo, recusar seria tirar o recurso do ar), mas nomeia `inside_subject` no `data` e emenda no resumo o `location_m` que fecha o cubo inteiro pela frente; o `render_camera` devolve `dark_cause: "camera"` e não menciona `add_light` nem `set_light`; o `set_transform` pronto — o teste decodifica o JSON do hint e o reemite como chamada real — tira a câmera de dentro, e aí o escuro volta a ser luz: `add_light` com a cena sem nenhuma luz, `set_light` quando existe uma luz na cena e ela é fraca demais (0,001 W a 10 m). Os dois hints ainda passam por uma régua tipográfica e por `_json_point`: ponto decimal dentro do `[x, y, z]`, porque a vírgula da prosa brasileira (`2,559`) não é colável num JSON, e nenhuma sentença emendada, porque é o texto do hint que o agente copia para montar o redo. O veredito é o `highlight` do **assunto**, não a média nem o quadro inteiro: medido no par isolado, um retrato aceso sobre fundo cinza escuro dá média 0,243 e realce 0,804, e um mundo forte sem luz dá média 0,342 e realce 0,369 — a média inverte os dois. E um fundo lavado pelo mundo aprova um rosto no escuro — caso que só o PNG sintético consegue medir, porque num retrato apertado os dois escopos concordam: na 4ª execução ao vivo o primeiro render do retrato sem luz deu média 0,211 e realce 0,231 nos dois escopos (re-medido o PNG em disco sem região, dá 0,231), e a key de 270 W que o resumo sugeriu levou o assunto a 0,858 contra um realce de quadro 0,783, enquanto a média do quadro só foi de 0,211 a 0,245 — a média continua sendo o pior número para decidir. Por isso `render_camera` projeta a `bound_box` do mesh da coleção `SN_*` mais alinhado ao eixo da câmera (`_frame_subject` + `_subject_region`, com `world_to_camera_view`) e mide o realce dos 10% pixels mais claros **dentro dessa caixa**, guardando o realce do quadro inteiro em `frame_highlight` só como diagnóstico. Como o `--background` do Blender 5.2 não ilumina (no headless, `add_light` de 300 W a 3000 W deixou o PNG em 0,145 e só o mundo mexeu no quadro), a suíte testa a estatística com PNG sintético: 2 pixels brancos entre 8 separam média derrubada de realce aceso, e um quadro todo cinza tem realce igual à média, que é o que define quadro lavado; uma metade branca e outra preta, com a região pedida caindo no lado escuro, dá realce do quadro acima de 0,45 e realce do assunto `≤ 0.05` — o falso positivo que a caixa fecha — e uma região sem pixel amostrado devolve `None` em vez de um veredito. O brilho continua medido com o alfa pesado, porque com filme transparente o fundo é RGB preto com alfa 0 e contá-lo como tinta dilui a média (metade clara, metade transparente: 0,916 ponderado contra 0,5 sem ponderar; quadro todo transparente mede 0,0); a mesma suíte confere a régua de nomes com acento (`SN_Voz_Narração` aceito no `add_audio` e no material, sem prefixo/com espaço/com `/`/longo demais recusados), porque um `add_audio` recusado por nome num turno ao vivo de 2026-10-31 ficou `gaps: []` com a fala fora da timeline. `test_mirror_link.py` usa `socketpair` e `test_drag.py` exercita os handlers de arrasto sem abrir a interface. `test_face.py` carrega o busto CC0 embutido, confere o corte da boca, os materiais de pele (subsurface) e de olho (coat), as poses, a semântica de hold/pausa, o `suggested_frame` e as piscadas automáticas do `lip_sync_face`, o retrato `portrait_of`, o enquadramento que o `inspect_face` mede e o encaixe do busto no pescoço MEDIDO do corpo (base/escala batendo com `face_base_m`/`face_scale`, `HEAD_EXISTS` com o `add_body` pronto no hint, `NECK_NOT_FOUND`, `FACE_NOT_FITTED` e nada órfão nas recusas) (145 checks). Nesses 145 entram os 10 da corrente do cabelo: o `add_hair` grava a receita nos custom properties do próprio objeto, o `HEAD_EXISTS` num corpo cabeludo devolve o `add_hair` pronto com os números medidos (comprimento, cobertura, volume, curl, mechas, risca e cor), apontando para o busto novo que a própria recusa sugere — e com o `delete_object` do cabelo antes, para o nome estar livre — e o `delete_object` no corpo, ao soltar os filhos, diz que `SN_Cabelo…` é cabelo do `add_hair`, está sem cabeça, e repete a receita; nada disso apaga o cabelo por conta própria. `test_body.py` (64 checks) roda o `add_body` de verdade: altura anatômica preservada, sola no ponto informado, pescoço aberto em 0,860·altura com `face_base_m`/`face_scale` que fecham o busto de `add_face` na altura pedida, os três números do `_measure_skull` no corpo de produção (vale 1,5586, calota 0,0957, calota mais alta que largo), sola apoiada em calcanhar e ponta, braço girado por `rotation_deg`, material `SN_Mat_Pele` no digest e as sete recusas — cada uma verificando que não sobrou objeto órfão. Em `test_scene.py` (182 checks) o `add_light` também é medido sem `location_m`: as três luzes ocupam os slots `SN_Key`/`SN_Fill`/`SN_Rim` em torno do assunto, ficam a mais de 0,5 m uma das outras (4,383 / 5,275 / 6,437 m na cena do teste), a key é a mais alta e a mais fechada, a fill a mais baixa e a mais aberta, a rim fica atrás, `data.auto_rig` diz o slot e uma `location_m` explícita desliga o rig — e os três rótulos do rig são nomes aceitos pela régua, porque o agente copiava o papel nu (`key`) para `name` e levava `INVALID_PARAM`. A mesma suíte roda o `set_light` na lâmpada de uma luz que já existe (energy com `changes` de antes e depois, cor lida de volta em sRGB, sol em W/m², holofote com `angle_deg` + `spot_blend`, e as sete recusas — `NOT_A_LIGHT`, `OBJECT_NOT_FOUND` e cinco `INVALID_PARAM` — sem deixar a lâmpada diferente), e confere que o ajuste aparece em `changed.modified` e que o `scene_digest` devolve o bloco `light` da luz: é esse `diff` que o app lê como mutação de cena, e era esse número que faltava no estado vivo. A mesma suíte fecha os dois outros enganos daquele turno: o `scene_digest` com `include` estreito — `["camera"]` numa cena de 5 objetos e 16 476 tris devolvia "5 objeto(s), 0 tris" e o modelo lia cena vazia — tem de somar os tris da coleção inteira (o mesmo `total_tris` do digest cheio, com `max_objects: 1` cortando a lista e não a geometria), não escrever "0 tris" na frase e dizer que foram 0 objetos listados **por causa do include**, apontando `include ["objects"]`; e o `set_transform` que reemite a posição onde o objeto já está tem de dizer `Nada mudou: <nome> já estava exatamente aí`, deixar `changed` vazio, não subir a `rev` da cena — e, sendo uma luz, emendar que brilho e cor são do `set_light`, que é a chamada que faltava quando o modelo jogava `energy` no `set_transform`, levava `INVALID_PARAM` e reemitia a posição igual 14 vezes em 17. `test_hair.py` (70 checks) roda o `add_hair` sobre corpo de `add_body` e sobre busto de `add_face`: o crânio sai medido na malha (topo 1,750 e nuca 1,559 no corpo de 1,75 m), o comprimento é arco do topo até a ponta (0,30 pede 0,291 de queda, 0,9 pede 0,9975, e `length_m: 0` fica em 0,154 de calota), a mecha da frente termina acima do meio da testa e nenhum vértice invade a zona da cara, o topo passa do crânio em 0,0183 m (sem champignon), `coverage`, `volume`, `strands` e `part` mudam a malha cada um do seu lado, `SN_Mat_Cabelo` é único e retintido em vez de duplicado, o cabelo com rig acompanha o osso `head` (0,0571 m por vértice a 45°, 0,0 depois do `clear`) e as 16 recusas — inclusive os dois `HEAD_NOT_FOUND` de caixa e de pescoço sem cabeça — não deixam objeto nem material órfãos. Do lado do app, [`app/tests/character.test.cjs`](../app/tests/character.test.cjs) (21 testes) fixa o schema de `add_body`, o de `add_hair`, o texto de `add_face`, os gates de gente e de cabelo, o roteamento das tools inventadas de rosto/gente/cabelo e as seções `PERSONAGEM HUMANO` e `CABELO` do prompt; [`app/tests/context.test.cjs`](../app/tests/context.test.cjs) (13 testes) mede o orçamento de contexto do loop, a compactação em quatro passos e o corte do laço criar-apagar-criar; [`app/tests/textures.test.cjs`](../app/tests/textures.test.cjs) e [`app/tests/models.test.cjs`](../app/tests/models.test.cjs) provam que um termo humano barra `find_texture`/`find_model` com `CATALOG_HAS_NO_HUMAN_ASSET` sem nenhuma URL ser chamada.

Par isolado (recomendado para qualquer validação ao vivo):

```bash
cd <repo>
export PAIR="$PWD/.probe/pair"
cd app
MESHLOOM_STATE_DIR="$PAIR/state" \
MESHLOOM_DISCOVERY="$PAIR/state/discovery.json" \
MESHLOOM_USERDATA="$PAIR/userdata" \
npm start
```

Com essas variáveis, o Blender aberto pelo botão herda o mesmo estado e publica o discovery no diretório isolado; o app lê esse discovery pelo `MESHLOOM_DISCOVERY`. O `config.json` continua sendo `~/.meshloom/config.json`, compartilhado com o par real — não salve configurações no app isolado se quiser preservar o par do usuário. `MESHLOOM_FRESH=1` é injetado pelo próprio botão.

Validação ao vivo do `generate_mesh` (ainda **não** executada — precisa do ComfyUI aberto e do peso de 4,59 GB instalado, e nenhum dos dois foi iniciado sem pedido): abrir o ComfyUI Desktop, conferir o chip `foto→3D` e as linhas de Ajustes → *motor 3D* (placa, VRAM, octree máximo), baixar o peso pelo botão (o Meshloom lê a pasta `models` do `argv` do servidor, não de configuração), e então pedir, com uma foto anexada, `a partir dessa foto, faça o modelo 3D`. O que a medição tem de responder, na ordem: quantos segundos o job leva em RDNA4 por `quality`, se `octree` 384/512 cabem nos 16 304 MB, se o GLB em `high` passa do teto de 300 000 tris do addon, e se a forma confere com a referência no `capture_viewport`. Um `draft` primeiro é a régua barata; o `MODEL_TOO_HEAVY` já tem hint apontando para ele. Para isolar o motor sem mexer no par real, `MESHLOOM_COMFY_URL` aponta o Meshloom para outro servidor.

Regras de validação: nada de teclado/mouse sintéticos contra a sessão aberta, nada de captura de tela do desktop; use testes headless, logs, render offscreen ou o DevTools remoto. Se houver outra aplicação em tela cheia usando a máquina, não rode probes no par real; espere ou use o par isolado.

## 11. Depuração

| Sintoma | Onde olhar |
|---|---|
| Addon não carregou | `%USERPROFILE%\.meshloom\bootstrap_error.log`; stdout do Blender |
| App diz “Blender não publicado” | existe `discovery.json` no caminho esperado? O `pid` ainda está vivo? `MESHLOOM_DISCOVERY` aponta para o arquivo certo? |
| `UNAUTHORIZED` / `WRONG_CLIENT` | discovery velho ou token de outro processo; reinicie o Blender e confirme `client: "controller"` ou `"mirror"` |
| Tool desconhecida (`UNSUPPORTED`) | addon antigo; confira `HANDLERS` e reinicie o Blender |
| `POLICY_DENIED` em `python_exec` | `MESHLOOM_DISABLE_PYTHON=1` no ambiente do Blender |
| Espelho preto/parado | `stats` em `addon.log`, câmera do viewport e `capture_ms`; reinicie o app para reconectar |
| Tools somem | `getTools` depende do `welcome`; addon sem `create_material`/`add_audio` esconde textura/voz |
| Sem histórico | `node:sqlite` indisponível ou `MESHLOOM_USERDATA` sem permissão; veja `eventLog.error` |

O banco pode ser aberto com `node:sqlite` (`DatabaseSync`) ou qualquer cliente SQLite; as tabelas são `sessions` e `events` (payload JSON por linha). Para inspecionar o renderer, suba com `MESHLOOM_DEBUG_PORT=9222` e conecte o DevTools remoto do Electron.

## 12. Limites e segurança

- **Escopo de cena:** tools só operam na coleção `Meshloom` e em datablocks `SN_*`; o startup padrão do Blender fica fora, exceto render/câmera.
- **`python_exec`:** AST bloqueia `eval`, `exec`, `compile`, `open`, `__import__`, dunder e imports fora de `math`, `mathutils`, `bpy`, `bmesh`; timeout e stdout truncado; desligável por `MESHLOOM_DISABLE_PYTHON=1`.
- **Web:** `web_fetch` só http/https, portas 80/443, sem credenciais na URL, DNS revalidado contra faixas privadas/loopback/link-local/metadata, redirects manuais hop a hop, limite de 2 MB e recusa de binário.
- **Assets:** Poly Haven com allowlist de host, md5 por arquivo, teto de 80 MB para modelos e 20 MB para texturas, rejeição de `../` e verificação de que todas as referências do glTF vieram no pacote.
- **Segredos:** a chave OpenAI é cifrada com `safeStorage`; não grave chave em teste, fixture ou log.
- **Voz:** o protocolo Edge Read Aloud foi reimplementado sem código GPL do `edge-tts`; o `ws` é MIT; o SAPI usa arquivo UTF-8 e argv, nunca interpolação de shell.
- **Sem automação de input:** testes não enviam teclas/cliques para a sessão do usuário nem capturam o desktop. Use CDP/DevTools, logs e render offscreen.

## 13. Referências oficiais do Blender

Todas as URLs foram verificadas em 2026-10-30.

| Tema | URL |
|---|---|
| Índice da documentação para desenvolvedores | https://developer.blender.org/docs/ |
| Setup de desenvolvimento de add-on | https://developer.blender.org/docs/handbook/extensions/addon_dev_setup/ |
| Diretrizes de add-on | https://developer.blender.org/docs/handbook/extensions/addon_guidelines/ |
| VS Code para add-on | https://developer.blender.org/docs/handbook/extensions/addon_dev_vscode/ |
| Python API (referência) | https://docs.blender.org/api/current/ |
| Quickstart da Python API | https://docs.blender.org/api/current/info_quickstart.html |
| Boas práticas | https://docs.blender.org/api/current/info_best_practice.html |
| `bpy.app.timers` (fila main-thread) | https://docs.blender.org/api/current/bpy.app.timers.html |
| `gpu.types.GPUOffScreen` (captura) | https://docs.blender.org/api/current/gpu.types.html |
| `bpy.types.Armature` (rig) | https://docs.blender.org/api/current/bpy.types.Armature.html |
| `bpy.types.SequenceEditor` (áudio) | https://docs.blender.org/api/current/bpy.types.SequenceEditor.html |
| `bpy.types.Action` (chaves) | https://docs.blender.org/api/current/bpy.types.Action.html |
| Release notes 5.2 — Python API | https://developer.blender.org/docs/release_notes/5.2/python_api/ |
| Tutorial de add-on (manual) | https://docs.blender.org/manual/en/latest/advanced/scripting/addon_tutorial.html |

O addon do Meshloom não é instalado como extensão: o `bootstrap.py` adiciona `blender/` ao `sys.path` e chama `register()`. Por isso o fluxo de symlink/extension repository do handbook não se aplica; o restante (Python do Blender, `fake-bpy-module`, reload de scripts) vale como referência.

## 14. Serviços externos e licenças

| Serviço | Uso | Licença/observação |
|---|---|---|
| Ollama | LLM local padrão (`qwen3-vl:4b-instruct` no loop, `qwen3-vl:8b-instruct` na revisão) | serviço local; o modelo tem a licença do autor |
| OpenAI | provedor opcional | chave do usuário, cifrada localmente |
| Poly Haven | catálogo e download de texturas/modelos CC0 | assets mantêm a licença da fonte |
| DuckDuckGo | `web_search` via endpoints lite/html | sem chave; HTML pode mudar |
| Edge Read Aloud | voz neural `generate_voice` | endpoint não oficial; fallback SAPI |
| Rhubarb Lip Sync 1.14.0 | análise de fala do `lip_sync` | MIT; baixado pelo app, com a licença completa |
| ComfyUI (Desktop) | backend de GPU do `generate_mesh`; servidor local do usuário, portas 8000/8001/8188 | software do usuário; o Meshloom só fala HTTP com ele, nada é embutido nem instalado pelo app |
| `Comfy-Org/Hunyuan-3D-2.0` (antes `hunyuan3D_2.0_repackaged`) | `hunyuan3d-dit-v2_fp16.safetensors`, 4 928 151 562 bytes, baixado pelo usuário nos Ajustes para `models/checkpoints` do ComfyUI | `license_name: tencent-hunyuan-community` (**lido na API do Hugging Face em 2026-11-04**); Meshloom **não** redistribui o peso — quem baixa é o usuário, no servidor dele. O id antigo responde 302 para o novo e o download continua pelo mesmo caminho |
| CMU Sphinx en-US | modelo acústico e dicionário do Rhubarb | variação da BSD 2-cláusula; incluído em `res/sphinx` |
| `mpg123-decoder` | decodificação MP3 → WAV da fala | MIT |
| MakeHuman / MPFB | corpo, rosto, roupa e pele do `add_human` | dados CC0; só os dados vão no acervo, nenhum código do MPFB |
| Kits KayKit | `find_part` e `add_part` | CC0, de Kay Lousberg; `LICENSE.txt` em cada kit |
| Animais do Objaverse/Sketchfab | `add_animal` | 58 CC BY 4.0 e 3 CC0; autor e link em `CREDITOS.md` e no resultado da tool |
| Human Base Meshes (Blender Studio) | busto do `add_face` | CC0; asset embutido em `assets/face/head_realistic.blend` |
| `ws` | WebSocket do Edge | MIT |
| Meshloom | código do app/addon | MIT ([LICENSE](../LICENSE)) |

## 15. Lacunas atuais de desenvolvimento

- MCP externo, checkpoints por beat, restore de cena e branching não existem no código.
- `export_asset`, `boolean_op`, edição de malha dedicada, animação de câmera em tool própria e `build_blockout` são alvo.
- Não há CI nem matriz de versões do Blender; os testes são manuais.
- O addon é carregado por `bootstrap.py`, não empacotado como extensão.
- O fluxo validado é Windows; SAPI e auto-detecção do Blender são específicos da plataforma.
- O primeiro pixel com `gemma4` local continua acima da meta em turnos de modelagem; o gargalo é o modelo, não o protocolo ([07-latency.md](07-latency.md)). Com o par atual (qwen3-vl 4b no loop) o arranque aquece o modelo do loop com o prompt real e o re-medido ao vivo em 2026-10-31 dá as iterações 1–14 a 25,5–40,7 tok/s com `loadMs` de 9–22 ms; o `first_pixel` de 80 920 ms daquele turno **não** é régua limpa do loop, porque o pedido trazia uma imagem de referência e o revisor foi carregado antes da primeira iteração (log do Ollama: carga do blob do revisor às 19:47:07). Falta um turno de referência: mesmo prompt, sem anexo.
- Numa placa de 8 GB os dois GGUFs não cabem residentes, e o `/api/ps` ajuda a ler isso errado: o `size` dele é peso **+ KV**, então os 8,00 GB atribuídos ao `qwen3-vl:4b-instruct` são sobretudo o cache de 32 768 tokens (em disco, pelo `ollama list`, ele é 3,3 GB e o 8b é 6,2 GB). O revisor é carregado por captura e devolve a VRAM com `keep_alive` de 10 s. O preço, re-medido ao vivo, é maior do que o registrado antes: **toda** revisão paga load frio — `loadMs` de 33 474 ms e 31 678 ms nas duas revisões do mesmo turno, não ~22 s uma vez por sessão.
- O custo de cada revisão agora aparece onde o veredito aparece: `reviewCapture` devolve `{ text, ms, loadMs }` ([`app/electron/agent.cjs`](../app/electron/agent.cjs)) e a row do timeline e do thread trazem `47,17 s · carga 33,47 s` — os números medidos de uma revisão real, que até hoje só existiam no event log. O brief de referência ganhou a mesma etiqueta a partir do `ms` e do `metrics.loadMs` que o evento `reference.brief` já carregava.
- A conferência que falta é de **colocação, não de rótulo**: a decodificação do loop cai de 25,5–40,7 tok/s (iterações 1–14) para 2,7–6,1 (15–50) tanto com o revisor residente em 30 m quanto com ele fora da placa em 10 s, e os instrumentos discordam sobre onde o modelo está — o log do Ollama registra `offloaded 37/37 layers to GPU`, o `/api/ps` devolve `size_cpu = 0`, o `nvidia-smi` mostra 496 MiB usados na placa inteira. O principal suspeito é o `numCtx` de 32 768 do loop, que sozinho preenche a placa — e o contra-exemplo que tirou a revisão do primeiro plano veio do turno seguinte do medidor, aberto com 32 263 tokens e **nenhuma revisão ainda**: 2,7–4,8 tok/s já na primeira iteração. Depois vem o cache de prompt (`making room for prompt cache entry, removing oldest entry`, com iterações alternando entre ~150 e ~21 000 tokens recalculados). Dois passos para decidir: o primeiro está feito — `promptEvalMs` entrou no mapeamento ao lado de `eval_duration` ([`app/electron/provider.cjs`](../app/electron/provider.cjs):107-109), o Inspector separa `prompt` de `geração` em ms e o timeline traz a taxa de decodificação ([`app/src/components/Inspector.jsx`](../app/src/components/Inspector.jsx), [`app/src/state.js`](../app/src/state.js)); antes o app só pegava `eval_duration`, e foi essa lacuna que me fez trocar as etiquetas das duas metades do custo. Nenhum número novo saiu dessa ficha ainda: ela só aparece num turno rodado com este build. O passo que decide é o segundo: medir o mesmo prompt com `num_ctx` menor no loop, e depois com `MESHLOOM_VISION_REVIEW=0` e `=1` na mesma cena (`config.cjs`:75 → `config.visionReview` → gate em `agent.cjs`:2189).
- **`generate_mesh` nunca rodou contra um ComfyUI real.** O contrato está coberto por 31 testes com `fetchImpl`/`wsImpl` falsos, mas tempo de GPU em RDNA4, caimento do `octree` nos 16 304 MB, o teto de 300 000 tris num GLB em `high` e a qualidade da malha contra a foto são **alegação**, não medição. Medido hoje (2026-11-04): 8000/8001/8188 recusando, `models/checkpoints` sem o arquivo, `models/background_removal` vazia (⇒ `remove_background` devolve `MESH_CUTOUT_UNAVAILABLE` até existir BiRefNet) e `content-length` do peso batendo com `CHECKPOINT.bytes`. Faltam também os termos da `tencent-hunyuan-community` lidos com calma antes de qualquer redistribuição — o app não redistribui, mas a decisão de embutir um botão de download no produto publicado merece a conferência.
