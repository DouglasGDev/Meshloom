import { useCallback, useEffect, useRef, useState } from 'react'
import { Terminal } from '@xterm/xterm'
import { FitAddon } from '@xterm/addon-fit'
import '@xterm/xterm/css/xterm.css'
import Icon from './Icons.jsx'

// O painel fica montado mesmo fechado: esconder não pode derrubar a conversa.
export default function OpencodeTerminal({ open, connected, onClose, onMissing }) {
  const hostRef = useRef(null)
  const termRef = useRef(null)
  const fitRef = useRef(null)
  const startedRef = useRef(false)
  const [note, setNote] = useState('')
  const [model, setModel] = useState('')

  const start = useCallback(async () => {
    const term = termRef.current
    startedRef.current = true
    setNote('')
    term.reset()
    fitRef.current.fit()
    try {
      const result = await window.meshloom.openOpencode({ cols: term.cols, rows: term.rows })
      if (result?.ok) {
        setModel(result.model)
        term.focus()
        return
      }
      if (result?.code === 'OPENCODE_MISSING') onMissing()
      setNote(result?.error || 'O OpenCode não abriu.')
    } catch (error) {
      setNote(String(error?.message || error))
    }
    startedRef.current = false
  }, [onMissing])

  useEffect(() => {
    if (!open || termRef.current) return
    const term = new Terminal({
      fontFamily: '"Cascadia Mono", Consolas, monospace',
      fontSize: 13,
      cursorBlink: true,
      scrollback: 2000,
      theme: { background: '#0c0f11', foreground: '#d9e0e3', cursor: '#c9f27a' },
    })
    const fit = new FitAddon()
    term.loadAddon(fit)
    term.open(hostRef.current)
    // Ctrl+V e Ctrl+C com seleção ficam com o navegador, que cola e copia; o resto é do OpenCode.
    term.attachCustomKeyEventHandler((event) => {
      const key = event.key.toLowerCase()
      return !(event.ctrlKey && !event.altKey && (key === 'v' || (key === 'c' && term.hasSelection())))
    })
    term.onData((data) => window.meshloom.terminalInput(data))
    term.onResize(({ cols, rows }) => window.meshloom.terminalResize({ cols, rows }))
    window.meshloom.onTerminal({
      data: (data) => term.write(data),
      exit: () => {
        startedRef.current = false
        setNote('O OpenCode foi encerrado.')
      },
    })
    new ResizeObserver(() => {
      if (hostRef.current?.clientWidth) fit.fit()
    }).observe(hostRef.current)
    termRef.current = term
    fitRef.current = fit
  }, [open])

  useEffect(() => {
    if (!open || !connected) return
    if (startedRef.current) termRef.current.focus()
    else if (!note) start()
  }, [open, connected, note, start])

  return (
    <section className="panel terminal-panel" aria-label="Terminal do OpenCode">
      <header className="thread-head">
        <div className="thread-title">
          <span className="eyebrow">opencode</span>
          <h2>{model || 'Terminal'}</h2>
        </div>
        <div className="thread-meta">
          <button
            type="button"
            className="icon-btn"
            onClick={start}
            disabled={!connected}
            title="Começar outra conversa"
            aria-label="Começar outra conversa"
          >
            <Icon name="refresh" size={12} />
          </button>
          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            title="Voltar ao chat do Meshloom"
            aria-label="Voltar ao chat do Meshloom"
          >
            <Icon name="close" size={12} />
          </button>
        </div>
      </header>
      {!connected && <div className="terminal-note">Esperando o motor do Blender ligar.</div>}
      {connected && note && (
        <div className="terminal-note">
          <span>{note}</span>
          <button type="button" className="btn-ghost" onClick={start}>
            Abrir de novo
          </button>
        </div>
      )}
      <div className="terminal-host" ref={hostRef} />
    </section>
  )
}
