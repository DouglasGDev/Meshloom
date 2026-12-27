const { normalizeOpenAIBase } = require('./config.cjs')
const { explainStatus, openSchema } = require('./services.cjs')

// Modelo que só aceita a temperatura padrão: descoberto na primeira recusa, lembrado depois.
const fixedTemperature = new Set()

function normalizeToolCalls(calls, prefix) {
  const now = Date.now()
  return (calls || []).map((call, index) => {
    const fn = call.function || call
    let args = fn.arguments
    if (typeof args === 'string') {
      try {
        args = JSON.parse(args)
      } catch {
        args = {}
      }
    }
    return {
      id: call.id || `${prefix}_${now}_${index}`,
      name: fn.name || '',
      arguments: args && typeof args === 'object' ? args : {},
    }
  })
}

function toOllamaMessages(messages) {
  return messages.map((message) => {
    if (message.role === 'assistant' && message.toolCalls && message.toolCalls.length) {
      return {
        role: 'assistant',
        content: message.content || '',
        tool_calls: message.toolCalls.map((call) => ({
          function: { name: call.name, arguments: call.arguments },
        })),
      }
    }
    if (message.role === 'tool') {
      return { role: 'tool', tool_name: message.name, content: message.content }
    }
    if (message.images && message.images.length) {
      return { role: 'user', content: message.content, images: message.images }
    }
    return { role: message.role, content: message.content }
  })
}

async function streamOllama({ config, messages, tools, signal, onDelta, onActivity, maxTokens, keepAlive }) {
  const started = Date.now()
  let firstDeltaMs = null
  const body = {
    model: config.model,
    messages: toOllamaMessages(messages),
    tools,
    stream: true,
    keep_alive: keepAlive || '30m',
    options: {
      temperature: config.temperature,
      num_ctx: config.numCtx || 32768,
      num_predict: maxTokens || 3072,
    },
  }
  if (config.think === false) body.think = false
  const url = config.baseUrl.replace(/\/+$/, '') + '/api/chat'
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
  if (!res.ok) {
    const detail = (await res.text()).slice(0, 500)
    throw new Error(`Ollama HTTP ${res.status}: ${detail}`)
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let content = ''
  let calls = []
  let metrics = {}
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let index
    while ((index = buffer.indexOf('\n')) >= 0) {
      const line = buffer.slice(0, index).trim()
      buffer = buffer.slice(index + 1)
      if (!line) continue
      let chunk
      try {
        chunk = JSON.parse(line)
      } catch {
        continue
      }
      if (onActivity) onActivity()
      const message = chunk.message || {}
      if (message.content) {
        if (firstDeltaMs === null) firstDeltaMs = Date.now() - started
        content += message.content
        onDelta(message.content, chunk)
      }
      if (message.tool_calls && message.tool_calls.length) {
        if (firstDeltaMs === null) firstDeltaMs = Date.now() - started
        calls = calls.concat(message.tool_calls)
      }
      if (chunk.error) throw new Error(String(chunk.error))
      if (chunk.done) {
        metrics = {
          promptEvalCount: chunk.prompt_eval_count,
          promptEvalMs: Math.round((chunk.prompt_eval_duration || 0) / 1e6),
          evalCount: chunk.eval_count,
          evalMs: Math.round((chunk.eval_duration || 0) / 1e6),
          loadMs: Math.round((chunk.load_duration || 0) / 1e6),
          totalMs: Math.round((chunk.total_duration || 0) / 1e6),
        }
      }
    }
  }
  return {
    content,
    toolCalls: normalizeToolCalls(calls, 'ollama'),
    metrics,
    firstDeltaMs,
    totalMs: Date.now() - started,
  }
}

function toOpenAIMessages(messages) {
  return messages.map((message) => {
    if (message.role === 'assistant' && message.toolCalls && message.toolCalls.length) {
      return {
        role: 'assistant',
        content: message.content || '',
        tool_calls: message.toolCalls.map((call) => ({
          id: call.id,
          type: 'function',
          function: { name: call.name, arguments: JSON.stringify(call.arguments || {}) },
        })),
      }
    }
    if (message.role === 'tool') {
      return {
        role: 'tool',
        tool_call_id: message.toolCallId,
        content: message.content,
      }
    }
    if (message.images && message.images.length) {
      const parts = [{ type: 'text', text: message.content }]
      for (const image of message.images) {
        parts.push({
          type: 'image_url',
          image_url: { url: 'data:image/png;base64,' + image },
        })
      }
      return { role: 'user', content: parts }
    }
    return { role: message.role, content: message.content }
  })
}

async function streamOpenAI({ config, messages, tools, signal, onDelta, onActivity }) {
  const started = Date.now()
  let firstDeltaMs = null
  const headers = { 'content-type': 'application/json' }
  if (config.apiKey) headers.authorization = 'Bearer ' + config.apiKey
  const url = normalizeOpenAIBase(config.baseUrl) + '/chat/completions'
  const key = `${config.baseUrl}|${config.model}`
  const ask = () =>
    fetch(url, {
      method: 'POST',
      headers,
      body: JSON.stringify({
        model: config.model,
        messages: toOpenAIMessages(messages),
        ...(tools && tools.length ? { tools: tools.map((tool) => ({ ...tool, function: { ...tool.function, parameters: openSchema(tool.function.parameters) } })) } : {}),
        stream: true,
        ...(fixedTemperature.has(key) ? {} : { temperature: config.temperature }),
      }),
      signal,
    })
  let res = await ask()
  if (!res.ok) {
    let detail = (await res.text()).slice(0, 500)
    if (res.status === 400 && /temperature/i.test(detail) && !fixedTemperature.has(key)) {
      fixedTemperature.add(key)
      res = await ask()
      if (!res.ok) detail = (await res.text()).slice(0, 500)
    }
    if (!res.ok) {
      if (config.service && config.service !== 'custom' && !/context/i.test(detail)) throw explainStatus(res.status, detail, config.service)
      throw new Error(`Provedor HTTP ${res.status}: ${detail}`)
    }
  }
  const contentType = res.headers.get('content-type') || ''
  if (!contentType.includes('text/event-stream')) {
    const data = await res.json()
    const choice = (data.choices || [])[0] || {}
    const message = choice.message || {}
    const content = message.content || ''
    if (content) {
      firstDeltaMs = Date.now() - started
      onDelta(content)
    }
    return {
      content,
      toolCalls: normalizeToolCalls(message.tool_calls, 'openai'),
      metrics: {
        promptTokens: data.usage && data.usage.prompt_tokens,
        completionTokens: data.usage && data.usage.completion_tokens,
      },
      firstDeltaMs,
      totalMs: Date.now() - started,
    }
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let content = ''
  const callMap = new Map()
  let usage = {}
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let index
    while ((index = buffer.indexOf('\n')) >= 0) {
      const line = buffer.slice(0, index).trim()
      buffer = buffer.slice(index + 1)
      if (!line.startsWith('data:')) continue
      const payload = line.slice(5).trim()
      if (!payload || payload === '[DONE]') continue
      let chunk
      try {
        chunk = JSON.parse(payload)
      } catch {
        continue
      }
      if (onActivity) onActivity()
      if (chunk.error) throw new Error(String(chunk.error.message || chunk.error))
      if (chunk.usage) usage = chunk.usage
      const choice = (chunk.choices || [])[0]
      if (!choice) continue
      const delta = choice.delta || {}
      if (delta.content) {
        if (firstDeltaMs === null) firstDeltaMs = Date.now() - started
        content += delta.content
        onDelta(delta.content, chunk)
      }
      if (delta.tool_calls) {
        if (firstDeltaMs === null) firstDeltaMs = Date.now() - started
        for (const part of delta.tool_calls) {
          const key = part.index !== undefined ? part.index : callMap.size
          const current =
            callMap.get(key) || { id: '', name: '', arguments: '' }
          if (part.id) current.id = part.id
          if (part.function && part.function.name) current.name = part.function.name
          if (part.function && part.function.arguments) {
            current.arguments += part.function.arguments
          }
          callMap.set(key, current)
        }
      }
    }
  }
  const calls = [...callMap.values()].map((call) => {
    let args = {}
    try {
      args = JSON.parse(call.arguments || '{}')
    } catch {
      args = {}
    }
    return { id: call.id, name: call.name, arguments: args }
  })
  return {
    content,
    toolCalls: normalizeToolCalls(calls, 'openai'),
    metrics: {
      promptTokens: usage.prompt_tokens,
      completionTokens: usage.completion_tokens,
    },
    firstDeltaMs,
    totalMs: Date.now() - started,
  }
}

async function streamChat(options) {
  if (options.config.provider === 'anthropic') {
    return require('./anthropic.cjs').streamAnthropic(options)
  }
  if (options.config.provider === 'openai') {
    return streamOpenAI(options)
  }
  return streamOllama(options)
}

// Carrega o modelo na placa antes do primeiro turno. O load frio do qwen3-vl:8b
// mede 22 s e o do 4b 12-32 s; sem isto o primeiro pedido do usuário paga tudo.
async function warmOllamaModel({ baseUrl, model, numCtx, signal }) {
  const res = await fetch(baseUrl.replace(/\/+$/, '') + '/api/generate', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({
      model,
      prompt: '',
      stream: false,
      think: false,
      keep_alive: '30m',
      options: { num_ctx: numCtx, num_predict: 1 },
    }),
    signal,
  })
  if (!res.ok) throw new Error(`Ollama HTTP ${res.status}`)
  return res.json()
}

module.exports = { streamChat, warmOllamaModel }
