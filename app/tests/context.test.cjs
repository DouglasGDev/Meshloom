const test = require('node:test')
const assert = require('node:assert/strict')

const {
  Agent,
  estimateTokens,
  contextBudget,
  compactMessages,
  shrinkToolContent,
  isContextOverflow,
  repeatedNarration,
  objectNameOf,
  countsAsCreate,
  CREATE_STEPS,
  CREATE_STOP,
  NARRATION_STOP,
} = require('../electron/agent.cjs')

const toolResult = (name, ok, extra = {}, callId = '') => ({
  role: 'tool',
  toolCallId: callId || `call_${name}`,
  name,
  content: JSON.stringify({
    ok,
    ...(ok
      ? { summary: extra.summary || 'Rosto criado com 51965 vértices.', sceneRev: 4 }
      : {
          error: { code: 'OBJECT_EXISTS', message: 'Já existe um objeto chamado SN_Face.', hint: 'x'.repeat(400) },
          sceneRev: 4,
        }),
    data: extra.data || { objects: Array.from({ length: 40 }, (_, i) => ({ name: `SN_${i}`, tris: i })) },
    changed: extra.changed || { added: ['SN_Face'], modified: [], removed: [] },
  }),
})

test('estima tokens por caracteres e cobra as schemas das tools também', () => {
  const system = { role: 'system', content: 'a'.repeat(3200) }
  const tools = [{ function: { name: 'add_face', description: 'b'.repeat(3200) } }]
  const semFerramentas = estimateTokens({ messages: [system], tools: [] })
  const comFerramentas = estimateTokens({ messages: [system], tools })
  assert.equal(semFerramentas, 1000)
  assert.ok(
    comFerramentas >= 2000 && comFerramentas <= 2020,
    `as schemas pagam o que pesam em caracteres, veio ${comFerramentas}`
  )
  const comImagem = estimateTokens({ messages: [{ role: 'user', content: 'olha', images: ['x'] }], tools: [] })
  assert.ok(comImagem > 1200, `imagem precisa pesar no cálculo, veio ${comImagem}`)
})

test('orçamento é o num_ctx menos a reserva de saída', () => {
  assert.equal(contextBudget({ numCtx: 32768 }), 32768 - 2048)
  assert.equal(contextBudget({}), 32768 - 2048)
  assert.equal(contextBudget({ numCtx: 4096 }), 4096 - 2048)
})

test('compacta cabeças de turno e o modo duro tem piso menor que o suave', () => {
  const messages = [{ role: 'system', content: 'sistema' }]
  for (let i = 0; i < 40; i += 1) {
    messages.push({
      role: 'assistant',
      content: `Vou criar a peça ${i}. `.repeat(20),
      toolCalls: [{ id: `c${i}`, name: 'add_primitive' }],
    })
    messages.push(
      i === 5
        ? toolResult('add_face', false, {}, `c${i}`)
        : { ...toolResult('add_primitive', true, { summary: `Peça ${i} criada` }), toolCallId: `c${i}` }
    )
  }
  messages.push({ ...toolResult('scene_digest', true), toolCallId: 'c99' })
  const bruto = estimateTokens({ messages, tools: [] })
  const suave = compactMessages({ messages, tools: [], budget: 1500 })
  const duro = compactMessages({ messages, tools: [], budget: 1500, hard: true })
  assert.ok(bruto > 20000, `o caso precisa começar estourando, veio ${bruto}`)
  assert.ok(suave.estimate < bruto / 5, `suave ${suave.estimate} de ${bruto}`)
  assert.ok(suave.shrunkResults > 0, 'resultados velhos precisam encolher')
  assert.ok(suave.summarized > 0, 'o resumo precisa entrar quando apagar não basta')
  assert.ok(duro.estimate < suave.estimate, `duro ${duro.estimate} não ficou abaixo do suave ${suave.estimate}`)
  // O contrato do modo suave é a cauda: os 6 resultados mais recentes ficam
  // íntegros e o resto vira resumo. Abaixo desse piso só o modo duro desce,
  // e é ele que o retry de contexto usa.
  const intactos = (out) => out.messages.filter((m) => m.role === 'tool' && JSON.parse(m.content).data).length
  assert.equal(intactos(suave), 6)
  assert.equal(intactos(duro), 2)
  assert.equal(suave.messages[1].role, 'user')
  assert.equal(suave.messages[1].contextSummary, true)
  assert.match(suave.messages[1].content, /Resumo das \d+ mensagens anteriores/)
  assert.match(suave.messages[1].content, /add_primitive×\d+/)
  assert.match(suave.messages[1].content, /add_face \(erro\)($|[^×])/)
  assert.match(
    suave.messages[1].content,
    /bloco ESTADO ATUAL DO BLENDER da última mensagem desta conversa e ele é a verdade/
  )
  assert.ok(suave.messages.length < messages.length)
  assert.ok(duro.messages.length < suave.messages.length)
})

test('compactar nunca separa um assistant com tool_calls das respostas', () => {
  const messages = [{ role: 'system', content: 'sistema' }]
  for (let i = 0; i < 30; i += 1) {
    messages.push({
      role: 'assistant',
      content: `etapa ${i} ` + 'detalhe '.repeat(400),
      toolCalls: [{ id: `c${i}`, function: { name: 'add_face', arguments: '{}' } }],
    })
    messages.push(toolResult('add_face', true, {}, `c${i}`))
  }
  messages.push({ role: 'user', content: 'e o cabelo?' })
  const out = compactMessages({ messages, tools: [], budget: 2200 })
  const seq = out.messages.map((m) => m.role)
  for (let i = 0; i < seq.length; i += 1) {
    if (out.messages[i].role !== 'assistant') continue
    const calls = out.messages[i].toolCalls || []
    for (let k = 0; k < calls.length; k += 1) {
      const resposta = out.messages[i + 1 + k]
      assert.equal(resposta?.role, 'tool', `chamada ${calls[k]?.id} ficou sem resposta`)
      assert.equal(resposta?.toolCallId, calls[k]?.id)
    }
  }
  const ultima = out.messages[out.messages.length - 1]
  assert.equal(ultima.role, 'user')
  assert.equal(ultima.content, 'e o cabelo?')
})

test('tool.result antigo vira ok + rev + resumo sem perder a chamada', () => {
  const cheio = toolResult('add_face', true)
  const enxuto = shrinkToolContent(cheio.content)
  assert.ok(enxuto.length < cheio.content.length / 4, `veio ${enxuto.length} de ${cheio.content.length}`)
  const payload = JSON.parse(enxuto)
  assert.equal(payload.ok, true)
  assert.equal(payload.sceneRev, 4)
  assert.equal(payload.summary, 'Rosto criado com 51965 vértices.')
  assert.equal(payload.data, undefined)
  assert.equal(payload.changed, undefined)

  const erro = JSON.parse(shrinkToolContent(toolResult('add_face', false).content))
  assert.equal(erro.ok, false)
  assert.equal(erro.error.code, 'OBJECT_EXISTS')
  assert.equal(erro.error.hint, undefined, 'hint repetido não paga o contexto de novo')
})

test('mantém os resultados recentes íntegros e só corta a cauda', () => {
  const messages = [{ role: 'system', content: 'sistema' }]
  for (let i = 0; i < 12; i += 1) {
    messages.push({ role: 'assistant', content: `passo ${i}`, toolCalls: [{ id: `c${i}` }] })
    messages.push(toolResult('add_primitive', true, { summary: `Peça ${i}` }))
  }
  const out = compactMessages({ messages, tools: [], budget: 900 })
  const tools = out.messages.filter((m) => m.role === 'tool')
  const intactos = tools.filter((m) => JSON.parse(m.content).data)
  assert.equal(intactos.length, 6, `esperava 6 recentes, vieram ${intactos.length}`)
})

test('reconhece o 400 de contexto do Ollama', () => {
  const erro = new Error(
    'Ollama HTTP 400: {"error":"request (33015 tokens) exceeds the available context size (32768 tokens), try increasing it"}'
  )
  assert.equal(isContextOverflow(erro), true)
  assert.equal(isContextOverflow(new Error('Ollama HTTP 500: model not found')), false)
  assert.equal(isContextOverflow(new Error('context length too long')), true)
})

test('nudge e resumo são criados por cópia, o histórico original fica intacto', () => {
  const messages = [{ role: 'system', content: 'sistema' }]
  for (let i = 0; i < 30; i += 1) {
    messages.push({ role: 'assistant', content: `passo ${i} ` + 'x'.repeat(1600), toolCalls: [{ id: `c${i}` }] })
    messages.push(toolResult('add_primitive', true))
  }
  const original = JSON.stringify(messages)
  const out = compactMessages({ messages, tools: [], budget: 1200 })
  assert.notEqual(JSON.stringify(out.messages), original)
  assert.equal(JSON.stringify(messages), original, 'this.history não pode ser mutado')
  assert.equal(messages[messages.length - 1].content.length > 100, true)
})

test('detecta narração idêntica só quando ela se repete', () => {
  assert.equal(repeatedNarration('Vou criar o cabelo.', 'Vou criar o cabelo.'), true)
  assert.equal(repeatedNarration('Vou criar o cabelo.', 'Vou criar o cabelo.  '), true)
  assert.equal(repeatedNarration('Vou criar o cabelo.', 'Agora a luz.'), false)
  assert.equal(repeatedNarration('', 'Vou criar o cabelo.'), false)
  assert.equal(repeatedNarration('Vou criar o cabelo.', ''), false)
  assert.equal(NARRATION_STOP, 3)
})

test('conta como criação só tools que criam, com nome', () => {
  assert.equal(countsAsCreate('add_face'), true)
  assert.equal(countsAsCreate('add_body'), true)
  assert.equal(countsAsCreate('delete_object'), false, 'delete não é criação')
  assert.equal(countsAsCreate('set_transform'), false)
  assert.equal(objectNameOf({ name: 'add_face', arguments: { name: 'SN_Cabelo' } }), 'SN_Cabelo')
  assert.equal(objectNameOf({ name: 'add_face', arguments: { skin_color: '#FFF' } }), '')
  assert.equal(objectNameOf({ name: 'add_face', arguments: null }), '')
  assert.equal(CREATE_STEPS, 2)
  assert.equal(CREATE_STOP, 3)
})

const http = require('node:http')

const CABELO = 'Vou agora criar o cabelo, usando a textura realista conforme descrito.'
const REMOVE_CABELO = 'Vou remover o cabelo existente e criar o cabelo.'
const REMOVE_ROSTO = 'Vou remover o rosto existente e criar o cabelo.'

// O transcript ao vivo de 2026-11-01: corpo, rosto e depois quatro tentativas de
// "criar o cabelo" que chamavam add_face, alternando ok / OBJECT_EXISTS / delete.
const transcript = [
  { content: 'Vou começar a modelagem do corpo humano.', call: ['add_body', { name: 'SN_CorpoHumano', height_m: 1.75 }], ok: true },
  { content: CABELO, call: ['add_face', { name: 'SN_Face', scale: 1.076 }], ok: true },
  { content: CABELO, call: ['add_face', { name: 'SN_Face', scale: 1.076 }], ok: false, code: 'OBJECT_EXISTS' },
  { content: REMOVE_ROSTO, call: ['delete_object', { name: 'SN_Face' }], ok: true },
  { content: CABELO, call: ['add_face', { name: 'SN_Cabelo', scale: 1.076 }], ok: true },
  { content: CABELO, call: ['add_face', { name: 'SN_Cabelo', scale: 1.076 }], ok: false, code: 'OBJECT_EXISTS' },
  { content: REMOVE_CABELO, call: ['delete_object', { name: 'SN_Cabelo' }], ok: true },
  { content: CABELO, call: ['add_face', { name: 'SN_Cabelo', scale: 1.076 }], ok: true },
  { content: CABELO, call: ['add_face', { name: 'SN_Cabelo', scale: 1.076 }], ok: false, code: 'OBJECT_EXISTS' },
  { content: REMOVE_CABELO, call: ['delete_object', { name: 'SN_Cabelo' }], ok: true },
  { content: CABELO, call: ['add_face', { name: 'SN_Cabelo', scale: 1.076 }], ok: true },
  { content: 'Vou ajustar os olhos.', call: ['set_transform', { name: 'SN_Cabelo' }], ok: true },
]

async function waitFor(done, timeoutMs = 10000) {
  const started = Date.now()
  while (!done()) {
    if (Date.now() - started > timeoutMs) return false
    await new Promise((resolve) => setTimeout(resolve, 15))
  }
  return true
}

async function runTranscriptTurn(options = {}) {
  const events = []
  const requests = []
  let rev = 1
  let step = 0
  const server = http.createServer((req, res) => {
    let raw = ''
    req.on('data', (chunk) => {
      raw += chunk
    })
    req.on('end', () => {
      if (req.url === '/api/show') {
        res.writeHead(200, { 'content-type': 'application/json' })
        res.end(JSON.stringify({ capabilities: ['tools'], details: { parameter_size: '4.0B' } }))
        return
      }
      if (req.url !== '/api/chat') {
        res.writeHead(404)
        res.end('{}')
        return
      }
      requests.push(JSON.parse(raw || '{}'))
      if (options.overflowOn === requests.length) {
        res.writeHead(400, { 'content-type': 'application/json' })
        res.end(
          JSON.stringify({
            error:
              'request (33015 tokens) exceeds the available context size (32768 tokens), try increasing it',
          })
        )
        return
      }
      const entry = transcript[step]
      step += 1
      const lines = []
      if (!entry) {
        lines.push({ message: { role: 'assistant', content: 'Cena pronta.' } })
      } else {
        lines.push({ message: { role: 'assistant', content: entry.content } })
        lines.push({
          message: {
            role: 'assistant',
            tool_calls: [{ function: { name: entry.call[0], arguments: entry.call[1] } }],
          },
        })
      }
      lines.push({
        done: true,
        prompt_eval_count: 25589,
        prompt_eval_duration: 21000000000,
        eval_count: 40,
        eval_duration: 1200000000,
      })
      res.writeHead(200, { 'content-type': 'application/x-ndjson' })
      res.end(lines.map((line) => JSON.stringify(line)).join('\n') + '\n')
    })
  })
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
  const bridge = {
    connected: true,
    info: {
      tools: [
        'scene_digest',
        'add_body',
        'add_face',
        'add_light',
        'delete_object',
        'set_transform',
        'capture_viewport',
        'create_material',
      ],
    },
    waitForConnection: async () => true,
    call: async (name, args) => {
      if (name === 'scene_digest') {
        return {
          ok: true,
          sceneRev: rev,
          summary: `Cena rev ${rev}`,
          data: {
            rev,
            object_count: 1,
            objects: [{ name: 'SN_CorpoHumano', tris: 1500 }],
            materials: [],
            material_details: [],
            frame: 1,
            frame_range: [1, 24],
            fps: 24,
          },
        }
      }
      const entry = transcript[Math.max(0, step - 1)]
      rev += 1
      if (entry && entry.call[0] === name && !entry.ok) {
        return {
          ok: false,
          sceneRev: rev,
          ms: 2,
          error: {
            code: entry.code,
            message: `Já existe um objeto chamado ${args.name}.`,
            hint: 'Escolha outro name ou apague o objeto existente antes de criar outro.',
          },
        }
      }
      return {
        ok: true,
        sceneRev: rev,
        ms: 30,
        summary: `${name} ok`,
        data: { objects: [] },
        changed: { added: [String(args.name || '')], modified: [], removed: [] },
      }
    },
  }
  const config = {
    provider: 'ollama',
    baseUrl: `http://127.0.0.1:${server.address().port}`,
    model: 'loop:4b',
    vision: false,
    think: false,
    temperature: 1,
    numCtx: options.numCtx || 32768,
  }
  const agent = new Agent({
    bridge,
    emit: (event) => events.push(event),
    getConfig: () => config,
    session: { id: 'ses_context' },
  })
  await agent.send(options.request || 'Modele a partir da imagem de referência.')
  const terminou = await waitFor(() => !agent.running)
  server.close()
  assert.ok(terminou, 'o turno precisa terminar sozinho')
  return { events, requests, agent }
}

test('o laço de criar-apagar-criar é cortado antes de estourar o contexto', async () => {
  const { events } = await runTranscriptTurn()
  // A habilidade aberta pelo app não é passo do modelo.
  const starts = events.filter((event) => event.type === 'tool.start' && event.data.tool !== 'use_skill')
  const nudges = events.filter((event) => event.type === 'agent.nudge' && event.data.kind === 'churn')
  const erros = events.filter((event) => event.type === 'error' && event.data.scope === 'agent')
  const end = events.find((event) => event.type === 'turn.end')
  assert.equal(starts.length, 11, `esperava parar no 11º passo, vieram ${starts.length}`)
  assert.equal(nudges.length, 1, `o aviso precisa aparecer uma vez, veio ${nudges.length}`)
  assert.equal(erros.length, 1)
  assert.match(erros[0].data.message, /entrou em laço/)
  assert.match(erros[0].data.message, /SN_Cabelo foi criado 3 vezes/)
  assert.equal(end.data.reason, 'loop')
})

test('um 400 de contexto compacta e refaz a chamada em vez de matar o turno', async () => {
  const { events, requests } = await runTranscriptTurn({ overflowOn: 1 })
  assert.ok(requests.length >= 2, 'a chamada precisa ser refeita')
  const nudge = events.find((event) => event.type === 'agent.nudge' && event.data.kind === 'context')
  assert.ok(nudge, 'o turno precisa registrar a compactação')
  const llm = events.filter((event) => event.type === 'error' && event.data.scope === 'llm')
  assert.equal(llm.length, 0, `o 400 não pode virar erro de turno: ${JSON.stringify(llm[0])}`)
  // A habilidade aberta pelo app não é passo do modelo.
  const starts = events.filter((event) => event.type === 'tool.start' && event.data.tool !== 'use_skill')
  assert.equal(starts.length, 11, `o trabalho continua depois do 400, vieram ${starts.length} passos`)
  assert.match(
    requests[1].messages
      .filter((message) => !String(message.content || '').startsWith('ESTADO ATUAL DO BLENDER'))
      .at(-1).content,
    /foi compactado/,
  )
})

test('com num_ctx pequeno o prompt já sai compactado, com resumo no lugar da cauda', async () => {
  const { requests } = await runTranscriptTurn({ numCtx: 3000 })
  const ultima = requests[requests.length - 1]
  const toolMsgs = ultima.messages.filter((m) => m.role === 'tool')
  assert.ok(toolMsgs.length > 4, `precisa haver histórico, vieram ${toolMsgs.length}`)
  const comDados = toolMsgs.filter((m) => String(m.content).includes('"data"'))
  assert.ok(
    comDados.length <= 6,
    `só a cauda recente mantém payload inteiro, ficaram ${comDados.length}`
  )
  const resumo = ultima.messages.filter((m) =>
    /Resumo das \d+ mensagens anteriores/.test(String(m.content))
  )
  assert.equal(resumo.length, 1, `o resumo precisa entrar, veio ${resumo.length}`)
  assert.match(resumo[0].content, /add_face/)
})

test('o prefixo enviado não muda de byte entre rodadas: só a cauda cresce', async () => {
  // O pacote de personagem já entra pelo pedido; quem acorda no meio está em toolpacks.test.cjs.
  const { requests } = await runTranscriptTurn({ request: 'Modele o personagem da imagem de referência.' })
  assert.ok(requests.length >= 4, `precisa de rodadas suficientes, vieram ${requests.length}`)
  const semEstado = (request) =>
    request.messages.filter((message) => !String(message.content || '').startsWith('ESTADO ATUAL DO BLENDER'))
  for (let i = 1; i < requests.length; i += 1) {
    const antes = semEstado(requests[i - 1])
    const depois = semEstado(requests[i])
    assert.ok(
      depois.length >= antes.length,
      `rodada ${i + 1}: o histórico encolheu sem compactação (${antes.length} → ${depois.length})`,
    )
    for (let k = 0; k < antes.length; k += 1) {
      assert.equal(
        JSON.stringify(depois[k]),
        JSON.stringify(antes[k]),
        `rodada ${i + 1}: a mensagem ${k} foi reescrita no meio do prompt, o que joga fora o cache de prefixo`,
      )
    }
  }
})

test('chamar tool de pacote dormindo acorda o pacote uma vez e executa a chamada', async () => {
  const { requests, events } = await runTranscriptTurn({ request: 'Capriche nisso.' })
  const systems = new Set(requests.map((request) => request.messages[0].content))
  assert.equal(systems.size, 2, `um re-prefill só: antes e depois de acordar, vieram ${systems.size}`)
  assert.match(requests[0].messages[0].content, /CAPACIDADES SOB DEMANDA/)
  assert.ok(!requests[0].tools.some((tool) => tool.function.name === 'add_face'))
  assert.ok(requests.at(-1).tools.some((tool) => tool.function.name === 'add_face'))
  const unknown = events.filter(
    (event) => event.type === 'tool.result' && /Tool desconhecida/.test(JSON.stringify(event.data))
  )
  assert.equal(unknown.length, 0, 'tool que existe não pode voltar como desconhecida')
})

test('recompactar soma o resumo anterior em vez de esquecer os passos já feitos', () => {
  const note = (covered, tally) => ({
    role: 'user',
    contextSummary: true,
    covered,
    tally,
    content: `Resumo das ${covered} mensagens anteriores deste turno: já foram chamadas ${Object.keys(tally).join(', ')}.`,
  })
  const tool = (name) => ({
    role: 'tool',
    name,
    content: JSON.stringify({ ok: true, data: { objects: [], preview: 'x'.repeat(400) } }),
  })
  const messages = [
    { role: 'system', content: 'sistema' },
    note(9, { mcp__meshloom__add_primitive: 3, mcp__meshloom__add_face: 2 }),
    tool('mcp__meshloom__add_body'),
    tool('mcp__meshloom__add_face'),
    ...Array.from({ length: 12 }, (_, i) => ({
      role: 'assistant',
      content: `passo ${i}`,
      toolCalls: [{ id: `c${i}`, name: 'mcp__meshloom__set_transform', arguments: {} }],
    })),
    ...Array.from({ length: 12 }, (_, i) => tool(i % 2 ? 'mcp__meshloom__set_transform' : 'mcp__meshloom__capture_viewport')),
  ]
  const out = compactMessages({ messages, tools: [], budget: 400, hard: true }).messages
  const resumos = out.filter((message) => message.contextSummary)
  assert.equal(resumos.length, 1, `o resumo precisa continuar sendo um, vieram ${resumos.length}`)
  assert.ok(resumos[0].covered > 9, `a contagem precisa somar o resumo antigo, ficou ${resumos[0].covered}`)
  assert.equal(resumos[0].tally.mcp__meshloom__add_primitive, 3)
  assert.ok(resumos[0].tally.mcp__meshloom__add_face >= 3)
  assert.match(resumos[0].content, /add_primitive×3/)
})
