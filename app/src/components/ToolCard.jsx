import { useEffect, useState } from 'react'
import Icon from './Icons.jsx'
import { useAdvanced } from '../lib/advanced.js'
import { toolLabel, toolTarget } from '../lib/plain.js'
import { TOOL_META } from '../state.js'
import {
  changedChips,
  clip,
  describeCall,
  fmtDuration,
  fmtInt,
  fmtMs,
  meshFacts,
  meshProgress,
  prettyJson,
  renderMeter,
  voiceClip,
} from '../lib/format.js'

const artifactCache = new Map()
const soundCache = new Map()

const STATE_LABEL = {
  running: 'executando',
  ok: 'ok',
  error: 'erro',
  cancelled: 'cancelado',
}

const PLAIN_STATE = { running: 'fazendo', ok: 'pronto', error: 'não deu', cancelled: 'cancelado' }

export default function ToolCard({ item, onOpenArtifact }) {
  const [open, setOpen] = useState(false)
  const advanced = useAdvanced()
  const [image, setImage] = useState(
    item.artifact?.dataUrl || artifactCache.get(item.artifact?.path) || ''
  )
  const meta = TOOL_META[item.tool] || { icon: 'cube', group: 'tool' }
  const voice = voiceClip(item)
  const [sound, setSound] = useState(() => (voice ? soundCache.get(voice.path) || '' : ''))

  useEffect(() => {
    if (!item.artifact || image) return undefined
    let active = true
    window.meshloom
      .readArtifact(item.artifact.path)
      .then((url) => {
        if (!active) return
        if (url) artifactCache.set(item.artifact.path, url)
        setImage(url || '')
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [item.artifact, image])

  useEffect(() => {
    const path = voice?.path
    if (!path || sound) return undefined
    let active = true
    window.meshloom
      .readArtifact(path)
      .then((url) => {
        if (!active) return
        if (url) soundCache.set(path, url)
        setSound(url || '')
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [voice?.path, sound])

  const chips = advanced ? changedChips(item.changed) : []
  const visibleChips = chips.slice(0, 6)
  const hiddenChips = chips.length - visibleChips.length
  const description = advanced ? describeCall(item.tool, item.args) : toolTarget(item.args)
  const isCapture = item.tool === 'capture_viewport' || item.tool === 'render_camera'
  const meter = renderMeter(item)
  const captureLabel =
    item.tool === 'render_camera' ? 'render da câmera' : 'captura do viewport'
  const hasJson = Boolean(item.args && Object.keys(item.args).length) || Boolean(item.result)
  const progress = meshProgress(item)
  const facts = advanced ? meshFacts(item) : []

  return (
    <article className={`card tool-card is-${item.status} ${advanced ? '' : 'is-plain'}`}>
      <header className="tc-head">
        <span className="tc-ident">
          <span className="tc-icon">
            <Icon name={meta.icon} size={13} />
          </span>
          {advanced ? (
            <>
              <code>{item.tool}</code>
              <span className="tc-group">{meta.group}</span>
            </>
          ) : (
            <span className="tc-plain">
              <b>{toolLabel(item.tool)}</b>
              {description && <span title={description}>{description}</span>}
            </span>
          )}
        </span>
        <span className={`tc-state is-${item.status}`}>
          {item.status === 'running' && <i className="mini-spinner" />}
          {item.status === 'ok' && <Icon name="check" size={10} />}
          {item.status === 'error' && <Icon name="alert" size={10} />}
          {advanced ? STATE_LABEL[item.status] || item.status : PLAIN_STATE[item.status] || ''}
        </span>
      </header>

      {advanced && description && (
        <div className="tc-target">
          <span>{description}</span>
        </div>
      )}

      {progress && (
        <div className="tc-progress">
          <div className="tc-progress-row">
            <span>{progress.phase}</span>
            <b>{progress.detail || '…'}</b>
          </div>
          <div className={`tc-meter${progress.indeterminate ? ' is-busy' : ''}`}>
            <span
              style={
                progress.indeterminate ? undefined : { width: `${Math.round(progress.ratio * 100)}%` }
              }
            />
          </div>
        </div>
      )}

      {chips.length > 0 && (
        <div className="tc-chips">
          {visibleChips.map((chip) => (
            <span key={chip.kind + chip.name} className={`chip-${chip.kind}`}>
              {chip.kind === 'add' ? '+' : chip.kind === 'mod' ? '~' : '−'} {chip.name}
            </span>
          ))}
          {hiddenChips > 0 && <span className="chip-more">+{hiddenChips}</span>}
        </div>
      )}

      {facts.length > 0 && (
        <div className="tc-facts">
          {facts.map((fact) => (
            <span
              key={fact.label}
              className={`tc-fact${fact.warn ? ' is-warn' : ''}`}
            >
              <em>{fact.label}</em>
              <b>{fact.value}</b>
            </span>
          ))}
        </div>
      )}

      {isCapture && item.artifact && (
        <button
          type="button"
          className="tc-media"
          onClick={() =>
            image &&
            onOpenArtifact({
              src: image,
              label: item.artifact.label || captureLabel,
              caption: `${item.artifact.width}×${item.artifact.height}`,
            })
          }
          disabled={!image}
        >
          {image ? (
            <img src={image} alt={item.artifact.label || captureLabel} />
          ) : (
            <span className="tc-media-empty">
              <i className="mini-spinner" /> carregando imagem
            </span>
          )}
          {image && (
            <span className="tc-media-tag">
              {advanced ? `${item.artifact.width}×${item.artifact.height}${item.artifact.label ? ' · ' + item.artifact.label : ''}` : 'Clique para ampliar'}
            </span>
          )}
          {advanced && image && meter && (
            <span className={`tc-media-meter${meter.dark ? ' is-dark' : ''}`}>{meter.text}</span>
          )}
        </button>
      )}

      {voice && (
        <div className="tc-audio">
          {sound ? (
            <audio controls src={sound} />
          ) : (
            <span className="tc-media-empty">
              <i className="mini-spinner" /> carregando áudio
            </span>
          )}
          {voice.seconds !== null && (
            <span className="tc-audio-len">{fmtDuration(voice.seconds)}</span>
          )}
        </div>
      )}

      {!advanced && item.status === 'error' && (
        <div className="tc-summary muted">Esta tentativa não funcionou. A IA costuma corrigir e seguir sozinha.</div>
      )}

      {advanced && item.status === 'error' && item.error && (
        <div className="tc-error">
          <div className="tc-error-head">
            <Icon name="alert" size={11} />
            <code>{item.error.code || 'ERRO'}</code>
          </div>
          <p>{item.error.message}</p>
          {item.error.hint && <span>{item.error.hint}</span>}
        </div>
      )}

      {advanced && item.status === 'cancelled' && (
        <div className="tc-summary muted">{item.summary || 'Cancelado pelo usuário.'}</div>
      )}

      {advanced && item.status === 'ok' && item.summary && (
        <div className="tc-summary">{item.summary}</div>
      )}

      {advanced && <footer className="tc-foot">
        <span>{item.status === 'running' ? 'aguardando' : fmtMs(item.ms)}</span>
        {item.sceneRev !== null && item.sceneRev !== undefined && (
          <span className="tc-rev">rev {fmtInt(item.sceneRev)}</span>
        )}
        {item.result?.data?.polygons !== undefined && (
          <span>{fmtInt(item.result.data.polygons)} faces</span>
        )}
        {hasJson && (
          <button type="button" className="tc-json-toggle" onClick={() => setOpen(!open)}>
            {open ? 'ocultar json' : 'json'}
          </button>
        )}
      </footer>}

      {advanced && open && (
        <div className="tc-json">
          {item.args && Object.keys(item.args).length > 0 && (
            <>
              <span className="tc-json-label">args</span>
              <pre>{prettyJson(item.args)}</pre>
            </>
          )}
          {item.result && (
            <>
              <span className="tc-json-label">resultado</span>
              <pre>
                {prettyJson({
                  ok: item.result.ok,
                  sceneRev: item.result.sceneRev,
                  summary: clip(item.result.summary, 400),
                  error: item.result.error,
                  changed: item.result.changed,
                  data: item.result.data,
                })}
              </pre>
            </>
          )}
        </div>
      )}
    </article>
  )
}
