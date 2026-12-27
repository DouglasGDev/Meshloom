// Serviços de IA com chave própria. A chave de um serviço só vai para o endereço dele.
const SERVICES = {
  openrouter: {
    label: 'OpenRouter (centenas de modelos, alguns grátis)',
    protocol: 'openai',
    baseUrl: 'https://openrouter.ai/api/v1',
    keyUrl: 'https://openrouter.ai/settings/keys',
  },
  anthropic: {
    label: 'Anthropic (Claude)',
    protocol: 'anthropic',
    baseUrl: 'https://api.anthropic.com',
    keyUrl: 'https://platform.claude.com/settings/keys',
    model: 'claude-opus-5-6',
  },
  openai: {
    label: 'OpenAI (GPT)',
    protocol: 'openai',
    baseUrl: 'https://api.openai.com/v1',
    keyUrl: 'https://platform.openai.com/api-keys',
  },
  google: {
    label: 'Google (Gemini)',
    protocol: 'openai',
    baseUrl: 'https://generativelanguage.googleapis.com/v1beta/openai',
    keyUrl: 'https://aistudio.google.com/apikey',
  },
  groq: { label: 'Groq', protocol: 'openai', baseUrl: 'https://api.groq.com/openai/v1', keyUrl: 'https://console.groq.com/keys' },
  deepseek: { label: 'DeepSeek', protocol: 'openai', baseUrl: 'https://api.deepseek.com/v1', keyUrl: 'https://platform.deepseek.com/api_keys' },
  mistral: { label: 'Mistral', protocol: 'openai', baseUrl: 'https://api.mistral.ai/v1', keyUrl: 'https://console.mistral.ai/api-keys' },
  xai: { label: 'xAI (Grok)', protocol: 'openai', baseUrl: 'https://api.x.ai/v1', keyUrl: 'https://console.x.ai' },
  custom: { label: 'Outro, compatível com a OpenAI', protocol: 'openai', baseUrl: '', keyUrl: '' },
}

// Config gravada antes de existirem serviços: o endereço diz qual era.
function serviceOf({ provider, service, baseUrl }) {
  if (provider !== 'openai' && provider !== 'anthropic') return ''
  if (SERVICES[service]) return service
  if (provider === 'anthropic') return 'anthropic'
  const base = String(baseUrl || '').replace(/\/+$/, '')
  const found = Object.keys(SERVICES).find((id) => SERVICES[id].protocol === 'openai' && SERVICES[id].baseUrl === base)
  return found || 'custom'
}

function publicServices() {
  return Object.entries(SERVICES).map(([id, { label, baseUrl, keyUrl, model }]) => ({ id, label, baseUrl, keyUrl, model: model || '' }))
}

// O catálogo mistura modelos que não conversam: voz, imagem, busca por vetor.
const NOT_CHAT =
  /(embed|tts|whisper|speech|audio|dall-?e|image|imagen|veo|lyria|moderation|realtime|transcri|sora|rerank|guard|babbage|davinci|aqa|ocr|live|robotics|computer-use|deep-research)/i

function parseModelList(service, data) {
  const rows = (data && data.data) || []
  if (service === 'openrouter') {
    const info = rows
      .filter((row) => (row.supported_parameters || []).includes('tools'))
      .map((row) => {
        const { prompt, completion } = row.pricing || {}
        const input = (row.architecture && row.architecture.input_modalities) || []
        return { name: row.id, free: Number(prompt) === 0 && Number(completion) === 0, vision: input.includes('image'), tools: true, thinking: null, parameterSize: '' }
      })
      .sort((a, b) => b.free - a.free || b.vision - a.vision || a.name.localeCompare(b.name))
    return { models: info.map((row) => row.name), info }
  }
  const models = rows.map((row) => String(row.id || '').replace(/^models\//, '')).filter((id) => id && (service === 'custom' || !NOT_CHAT.test(id)))
  return { models: models.sort((a, b) => b.localeCompare(a, 'en', { numeric: true })) }
}

// Recusa do serviço em português, com o que fazer.
function explainStatus(status, detail, service) {
  const name = (SERVICES[service] || {}).label ? SERVICES[service].label.replace(/ \(.*$/, '') : 'serviço'
  const text = String(detail || '')
  const known = {
    401: [`A chave não foi aceita (${name}).`, 'Confira se copiou a chave inteira e se ela ainda vale, em Ajustes.'],
    402: [`A conta está sem crédito (${name}).`, 'Ponha crédito no site do serviço, ou escolha outro modelo em Ajustes.'],
    403: [`A sua chave não tem acesso a este modelo (${name}).`, 'Escolha outro modelo em Ajustes, ou libere o acesso no site do serviço.'],
    404: [`Este modelo não existe no serviço (${name}).`, 'Clique em "listar" nos Ajustes e escolha um da lista.'],
    429: [`A sua conta atingiu o limite de uso (${name}).`, 'Espere um pouco, troque de modelo ou veja o limite no site do serviço.'],
    529: [`O serviço está sobrecarregado agora (${name}).`, 'Tente de novo em alguns instantes.'],
  }[status]
  const billing = /credit balance|insufficient_quota|billing|sem cr[ée]dito/i.test(text) ? [`A conta está sem crédito (${name}).`, 'Ponha crédito no site do serviço, ou escolha outro modelo em Ajustes.'] : null
  const badKey = status === 400 && /api.?key/i.test(text) ? [`A chave não foi aceita (${name}).`, 'Confira se copiou a chave inteira e se ela ainda vale, em Ajustes.'] : null
  const [message, hint] = billing || badKey || known || [`O serviço respondeu com erro ${status} (${name}).`, 'Confira a chave e o modelo em Ajustes.']
  const error = new Error(known || billing || badKey ? message : `${message} ${text.slice(0, 300)}`)
  error.status = status
  error.hint = hint
  error.detail = text.slice(0, 500)
  return error
}

// OpenAI e Anthropic recusam alternativas no topo do esquema; o Blender confere os campos de novo.
function openSchema(parameters) {
  const { anyOf: _any, oneOf: _one, allOf: _all, ...rest } = parameters || {}
  return { type: 'object', properties: {}, ...rest }
}

module.exports = { SERVICES, explainStatus, openSchema, parseModelList, publicServices, serviceOf }
