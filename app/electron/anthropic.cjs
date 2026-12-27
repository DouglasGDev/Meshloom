// Claude pelo SDK oficial da Anthropic. A conversa do Meshloom é reescrita a cada rodada (estado da
// cena no fim, resultado antigo resumido), então os blocos de raciocínio não são devolvidos: eles
// só valem na conversa exata em que nasceram, e a API recusa o pedido se algo antes deles mudar.
const Anthropic = require('@anthropic-ai/sdk')
const { explainStatus, openSchema } = require('./services.cjs')

const MAX_OUTPUT = 32000
// Raciocínio também gasta a saída: uma resposta curta precisa desta folga para não vir vazia.
const THINKING_ROOM = 6000
// Se o modelo recusar por engano do filtro, a API refaz o pedido em outro Claude.
const FALLBACK_BETA = 'server-side-fallback-2026-07-01'
const WITH_FALLBACK = /^claude-(fable-5-[12]|opus-5(-[56])?|sonnet-5-[56])$/

function client(config) {
  const options = { apiKey: config.apiKey || 'sem-chave', authToken: null, maxRetries: 2 }
  if (config.baseUrl) options.baseURL = config.baseUrl.replace(/\/+$/, '').replace(/\/v1$/, '')
  return new Anthropic(options)
}

const callId = (id) => String(id || 'chamada').replace(/[^a-zA-Z0-9_-]/g, '_')

function imageBlock(data) {
  const type = data.startsWith('/9j/') ? 'image/jpeg' : data.startsWith('UklGR') ? 'image/webp' : data.startsWith('R0lGOD') ? 'image/gif' : 'image/png'
  return { type: 'image', source: { type: 'base64', media_type: type, data } }
}

// system à parte; resultado de tool vem logo depois da chamada, todos na mesma mensagem.
function toAnthropic(messages) {
  const system = []
  const out = []
  let waiting = new Map()
  const push = (role, blocks) => {
    if (!blocks.length) return
    const last = out[out.length - 1]
    if (last && last.role === role) last.content.push(...blocks)
    else out.push({ role, content: blocks })
  }
  const settle = () => {
    // Chamada interrompida não tem resultado, e a API exige um para cada.
    push('user', [...waiting.keys()].map((id) => ({ type: 'tool_result', tool_use_id: id, is_error: true, content: 'Interrompida antes de terminar.' })))
    waiting = new Map()
  }
  for (const message of messages) {
    const text = String(message.content || '').trim()
    if (message.role === 'system' && !out.length) {
      if (text) system.push({ type: 'text', text })
      continue
    }
    if (message.role === 'tool') {
      const id = callId(message.toolCallId)
      if (waiting.delete(id)) push('user', [{ type: 'tool_result', tool_use_id: id, content: text || 'ok' }])
      else push('user', [{ type: 'text', text: `Resultado de ${message.name || 'uma ferramenta'}: ${text || 'ok'}` }])
      continue
    }
    if (waiting.size) settle()
    if (message.role === 'assistant') {
      const calls = (message.toolCalls || []).map((call) => ({ type: 'tool_use', id: callId(call.id), name: call.name, input: call.arguments || {} }))
      for (const call of calls) waiting.set(call.id, true)
      push('assistant', [...(text ? [{ type: 'text', text }] : []), ...calls])
      continue
    }
    if (message.state) markCache(out)
    push('user', [...(message.images || []).map(imageBlock), ...(text ? [{ type: 'text', text }] : [])])
  }
  if (waiting.size) settle()
  if (out.length && out[0].role !== 'user') out.unshift({ role: 'user', content: [{ type: 'text', text: 'Continue.' }] })
  if (system.length) system[system.length - 1].cache_control = { type: 'ephemeral' }
  return { system, messages: out }
}

// Tudo antes do estado da cena se repete na próxima rodada: guardado, custa uma fração.
function markCache(out) {
  const last = out[out.length - 1]
  if (last && last.content.length) last.content[last.content.length - 1].cache_control = { type: 'ephemeral' }
}

function toTools(tools) {
  return (tools || []).map(({ function: fn }) => ({
    name: fn.name,
    description: fn.description || '',
    input_schema: openSchema(fn.parameters),
  }))
}

function friendly(error, service = 'anthropic') {
  if (error instanceof Anthropic.APIUserAbortError) return error
  if (error instanceof Anthropic.APIConnectionError) {
    return Object.assign(new Error('Não consegui falar com a Anthropic.'), { hint: 'Confira a internet e tente de novo.' })
  }
  if (error instanceof Anthropic.APIError && error.status) return explainStatus(error.status, error.message, service)
  return error
}

async function streamAnthropic({ config, messages, tools, signal, onDelta, onActivity, maxTokens }) {
  const started = Date.now()
  let firstDeltaMs = null
  const body = {
    model: config.model,
    max_tokens: maxTokens ? maxTokens + THINKING_ROOM : MAX_OUTPUT,
    ...toAnthropic(messages),
  }
  if (!body.system.length) delete body.system
  if (tools && tools.length) body.tools = toTools(tools)
  if (WITH_FALLBACK.test(config.model)) Object.assign(body, { betas: [FALLBACK_BETA], fallbacks: 'default' })
  // O raciocínio chega sem texto: o modelo pode ficar minutos calado e estar trabalhando.
  const alive = setInterval(() => onActivity && onActivity(), 20000)
  let message
  try {
    const stream = client(config).beta.messages.stream(body, { signal })
    stream.on('streamEvent', () => onActivity && onActivity())
    stream.on('text', (delta) => {
      if (firstDeltaMs === null) firstDeltaMs = Date.now() - started
      onDelta(delta)
    })
    message = await stream.finalMessage()
  } catch (error) {
    throw friendly(error)
  } finally {
    clearInterval(alive)
  }
  if (message.stop_reason === 'refusal') {
    throw Object.assign(new Error('O Claude recusou este pedido.'), { hint: 'Escreva de outro jeito, ou escolha outro modelo em Ajustes.' })
  }
  const calls = message.content.filter((block) => block.type === 'tool_use')
  if (calls.length && message.stop_reason !== 'tool_use') {
    // Chamada cortada no meio parece inteira e não é.
    throw Object.assign(new Error('A resposta foi cortada antes de terminar.'), { hint: 'Peça uma etapa menor.' })
  }
  const usage = message.usage || {}
  return {
    content: message.content.filter((block) => block.type === 'text').map((block) => block.text).join(''),
    toolCalls: calls.map((block) => ({ id: block.id, name: block.name, arguments: block.input && typeof block.input === 'object' ? block.input : {} })),
    metrics: {
      promptTokens: (usage.input_tokens || 0) + (usage.cache_read_input_tokens || 0) + (usage.cache_creation_input_tokens || 0),
      cachedTokens: usage.cache_read_input_tokens || 0,
      completionTokens: usage.output_tokens,
    },
    firstDeltaMs,
    totalMs: Date.now() - started,
  }
}

async function listAnthropicModels(config) {
  try {
    const info = []
    for await (const model of client(config).models.list({}, { timeout: 12000 })) {
      const caps = model.capabilities || {}
      info.push({ name: model.id, vision: caps.image_input ? Boolean(caps.image_input.supported) : true, tools: true, thinking: null, parameterSize: '' })
      if (info.length >= 60) break
    }
    return { models: info.map((model) => model.name), info }
  } catch (error) {
    throw friendly(error)
  }
}

module.exports = { listAnthropicModels, streamAnthropic, toAnthropic, toTools }
