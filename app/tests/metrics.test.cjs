const test = require('node:test')
const assert = require('node:assert')
const http = require('node:http')
const { streamChat } = require('../electron/provider.cjs')

function ollamaServer(doneChunk) {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      res.writeHead(200, { 'content-type': 'application/x-ndjson' })
      res.end(
        JSON.stringify({ message: { role: 'assistant', content: 'oi' } }) +
          '\n' +
          JSON.stringify(doneChunk) +
          '\n'
      )
    })
    server.listen(0, '127.0.0.1', () => resolve(server))
  })
}

async function chatMetrics(doneChunk) {
  const server = await ollamaServer(doneChunk)
  try {
    const result = await streamChat({
      config: {
        provider: 'ollama',
        baseUrl: `http://127.0.0.1:${server.address().port}`,
        model: 'loop:4b',
        numCtx: 32768,
      },
      messages: [{ role: 'user', content: 'x' }],
      signal: new AbortController().signal,
      onDelta: () => {},
    })
    return result.metrics
  } finally {
    server.close()
  }
}

test('o provedor separa pré-preenchimento, geração e carga em ms', async () => {
  const metrics = await chatMetrics({
    done: true,
    prompt_eval_count: 20418,
    prompt_eval_duration: 47400000000,
    eval_count: 312,
    eval_duration: 66400000000,
    load_duration: 33474000000,
    total_duration: 147292000000,
  })
  assert.deepStrictEqual(metrics, {
    promptEvalCount: 20418,
    promptEvalMs: 47400,
    evalCount: 312,
    evalMs: 66400,
    loadMs: 33474,
    totalMs: 147292,
  })
})

test('um chunk done sem durações não inventa milissegundos', async () => {
  const metrics = await chatMetrics({ done: true, prompt_eval_count: 12, eval_count: 3 })
  assert.deepStrictEqual(metrics, {
    promptEvalCount: 12,
    promptEvalMs: 0,
    evalCount: 3,
    evalMs: 0,
    loadMs: 0,
    totalMs: 0,
  })
})

test('a taxa de decodificação divide só a geração pelo tempo de geração', async () => {
  const { decodeRate, fmtRate } = await import('../src/lib/format.js')
  assert.equal(decodeRate({ evalCount: 312, evalMs: 66400 }).toFixed(2), '4.70')
  assert.equal(
    decodeRate({ evalCount: 100, evalMs: 1000, promptEvalCount: 20000, promptEvalMs: 50000 }).toFixed(2),
    '100.00',
    'o pré-preenchimento não entra no denominador'
  )
  assert.equal(fmtRate(decodeRate({ evalCount: 312, evalMs: 66400 })), '4,7 tok/s')
  for (const incomplete of [
    undefined,
    null,
    {},
    { evalCount: 0, evalMs: 1000 },
    { evalCount: 10, evalMs: 0 },
    { evalCount: 10, evalMs: null },
  ]) {
    assert.equal(decodeRate(incomplete), null)
    assert.equal(fmtRate(decodeRate(incomplete)), '—')
  }
})

test('a linha de métricas do timeline leva taxa e prompt separados', async () => {
  const { applyEvent, createInitialState } = await import('../src/state.js')
  const state = applyEvent(createInitialState(), {
    type: 'llm.metrics',
    ts: 1700000000000,
    data: {
      turn: 1,
      iteration: 15,
      firstDeltaMs: 312,
      totalMs: 147292,
      provider: 'ollama',
      model: 'qwen3-vl:4b-instruct',
      metrics: {
        promptEvalCount: 20418,
        promptEvalMs: 47400,
        evalCount: 312,
        evalMs: 66400,
        loadMs: 33474,
        totalMs: 147292,
      },
    },
  })
  const row = state.feed[state.feed.length - 1]
  assert.equal(row.tag, 'llm')
  assert.match(row.text, /4,7 tok\/s/)
  assert.match(row.text, /prompt 20\.418 t em 47,40 s/)
  assert.ok(row.text.indexOf('tok/s') < row.text.indexOf('prompt'), 'a taxa vem antes do resto')
})

test('a linha de métricas não quebra sem as durações do provedor', async () => {
  const { applyEvent, createInitialState } = await import('../src/state.js')
  const state = applyEvent(createInitialState(), {
    type: 'llm.metrics',
    ts: 1700000000001,
    data: {
      turn: 1,
      iteration: 1,
      firstDeltaMs: null,
      totalMs: 8400,
      provider: 'openai',
      model: 'gpt-x',
      metrics: { promptTokens: 1890, completionTokens: 120 },
    },
  })
  const row = state.feed[state.feed.length - 1]
  assert.match(row.text, /1º token — ms · — ·/)
  assert.match(row.text, /prompt — t em —/)
})

test('o custo da revisão acompanha o veredito no timeline e no thread', async () => {
  const { applyEvent, createInitialState } = await import('../src/state.js')
  const { fmtCost } = await import('../src/lib/format.js')
  assert.equal(fmtCost({ ms: 47167, loadMs: 33474 }), '47,17 s · carga 33,47 s')
  assert.equal(fmtCost({ ms: 47167 }), '47,17 s')
  assert.equal(fmtCost({ ms: 900 }), '900 ms')
  assert.equal(fmtCost({}), '')
  assert.equal(fmtCost(undefined), '')

  let state = applyEvent(createInitialState(), {
    type: 'observation.message',
    ts: 1700000000002,
    data: {
      text: 'Revisão visual automática: DEFEITO: SN_Torso está flutuando',
      artifactId: 'art_1',
      ms: 47167,
      loadMs: 33474,
    },
  })
  const reviewRow = state.feed[state.feed.length - 1]
  assert.match(reviewRow.text, /· 47,17 s · carga 33,47 s$/)
  const reviewItem = state.thread.find((entry) => entry.kind === 'observation')
  assert.equal(reviewItem.ms, 47167)
  assert.equal(reviewItem.loadMs, 33474)

  state = applyEvent(state, {
    type: 'observation.message',
    ts: 1700000000003,
    data: { text: 'Captura do viewport (rev 4)', artifactId: 'art_2' },
  })
  const captureRow = state.feed[state.feed.length - 1]
  assert.equal(captureRow.text, 'Captura do viewport (rev 4)')
})
