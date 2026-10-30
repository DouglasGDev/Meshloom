import { useRef } from 'react'
import Icon from './Icons.jsx'
import { shortId } from '../lib/format.js'

export default function Composer({ value, busy, status, model, session, onChange, onSend, onStop }) {
  const ref = useRef(null)

  const submit = () => {
    const text = value.trim()
    if (!text) return
    onSend(text)
    if (ref.current) ref.current.focus()
  }

  const onKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      submit()
    }
  }

  const statusText =
    status.phase === 'acting'
      ? `executando ${status.detail || 'tool'}`
      : status.phase === 'thinking'
        ? 'modelo pensando'
        : status.phase === 'streaming'
          ? 'modelo escrevendo'
          : status.phase === 'stopping'
            ? 'interrompendo ao fim da tool'
            : ''

  return (
    <div className="composer">
      <div className="composer-box">
        <textarea
          ref={ref}
          rows={1}
          value={value}
          spellCheck={false}
          placeholder="Descreva a peça, o ajuste ou a próxima etapa…"
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={onKeyDown}
        />
        {busy ? (
          <button
            type="button"
            className="send-btn is-stop"
            title="Interromper ao fim da tool atual"
            aria-label="Interromper"
            onClick={onStop}
            disabled={status.phase === 'stopping'}
          >
            {status.phase === 'stopping' ? (
              <i className="mini-spinner" />
            ) : (
              <Icon name="stop" size={13} />
            )}
          </button>
        ) : (
          <button
            type="button"
            className="send-btn"
            title="Enviar (Enter)"
            aria-label="Enviar"
            onClick={submit}
            disabled={!value.trim()}
          >
            <Icon name="send" size={14} />
          </button>
        )}
      </div>
      <div className="composer-foot">
        <span className="composer-model">
          <Icon name="mark" size={9} />
          {model || 'modelo não configurado'}
          {session?.id ? ` · ${shortId(session.id)}` : ''}
        </span>
        <span>{statusText || 'Enter envia · Shift+Enter quebra linha'}</span>
      </div>
    </div>
  )
}
