// O vídeo grava noutro Blender. A IA que pergunta "já acabou?" sem parar gasta o limite dela, e o
// OpenCode a interrompe na terceira pergunta igual. Aqui quem espera é o app: uma chamada, um arquivo.
const STEP_MS = 2000
const LIMIT_MS = 10 * 60 * 1000

async function exportVideo({ ask, args = {}, hurry = () => false, pause = (ms) => new Promise((done) => setTimeout(done, ms)), limitMs = LIMIT_MS }) {
  let state = await ask(args)
  if (!state.ok || args.cancel) return state
  const started = Date.now()
  const finished = () => state.data && state.data.running === false
  while (!finished() && !hurry() && Date.now() - started < limitMs) {
    await pause(STEP_MS)
    const next = await ask({})
    // Terminou entre uma pergunta e outra, ou alguém cancelou: o erro é a resposta.
    if (!next.ok) return next
    state = next
  }
  if (finished()) return state
  return { ...state, summary: `${state.summary} Ele continua gravando sozinho: diga isso ao usuário, ou chame export_video sem argumentos para esperar o fim.` }
}

module.exports = { exportVideo }
