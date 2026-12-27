import { fmtInt, fmtMs, fmtSeconds } from '../lib/format.js'
import { sceneView } from '../state.js'

function lastFinishedTool(thread) {
  for (let index = thread.length - 1; index >= 0; index -= 1) {
    const item = thread[index]
    if (item.kind === 'tool' && item.status !== 'running') return item
  }
  return null
}

function Metric({ label, value, hint, tone = '' }) {
  return (
    <div className={`metric ${tone}`}>
      <span className="metric-label">{label}</span>
      <b className="metric-value">{value}</b>
      <span className="metric-hint">{hint}</span>
    </div>
  )
}

export default function Telemetry({ state }) {
  const scene = sceneView(state)
  const lastTool = lastFinishedTool(state.thread)
  const firstPixel = state.firstPixel
  const turn = state.turn
  const stats = state.stats

  return (
    <div className="telemetry">
      <Metric
        label="1º pixel"
        value={firstPixel ? fmtMs(firstPixel.ms) : '—'}
        hint={firstPixel ? `alvo ≤ 1,5 s · ${firstPixel.tool}` : 'sem mutação no turno'}
        tone={
          firstPixel ? (firstPixel.ms <= 1500 ? 'is-good' : firstPixel.ms <= 3000 ? 'is-warn' : 'is-bad') : ''
        }
      />
      <Metric
        label="último turno"
        value={turn ? `${fmtSeconds(turn.ms)} s` : '—'}
        hint={turn ? `${turn.tools} tools · ${turn.iteration} passos` : '—'}
        tone={turn?.reason === 'error' ? 'is-bad' : turn?.reason === 'stopped' ? 'is-warn' : ''}
      />
      <Metric
        label="última tool"
        value={lastTool ? fmtMs(lastTool.ms) : '—'}
        hint={lastTool ? lastTool.tool : '—'}
        tone={lastTool?.status === 'error' ? 'is-bad' : ''}
      />
      <Metric
        label="espelho"
        value={!stats ? '—' : stats.mirror_fps ? `${String(stats.mirror_fps).replace('.', ',')} fps` : 'parado'}
        hint={stats ? `captura ${fmtMs(stats.capture_ms)}` : 'sem telemetria'}
        tone={stats && stats.mirror_fps >= 8 ? 'is-good' : ''}
      />
      <Metric
        label="cena"
        value={scene ? `rev ${fmtInt(scene.rev)}` : '—'}
        hint={scene ? `${fmtInt(scene.objectCount)} obj · ${fmtInt(scene.tris)} tris` : '—'}
      />
    </div>
  )
}
