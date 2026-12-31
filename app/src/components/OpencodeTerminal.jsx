import { useCallback, useEffect, useRef, useState } from 'react'
import { Terminal } from '@xterm/xterm'
import { FitAddon } from '@xterm/addon-fit'
import { WebglAddon } from '@xterm/addon-webgl'
import '@xterm/xterm/css/xterm.css'
import Icon from './Icons.jsx'
import { modelLabel } from '../lib/plain.js'
import { MAX_IMAGES, photoFiles, prepareReference } from '../lib/photos.js'

// O aviso é lido da tela pronta: no fluxo bruto as letras chegam soltas e fora de ordem.
function screenText(term) {
  const buffer = term.buffer.active
  const lines = []
  for (let row = 0; row < term.rows; row += 1) lines.push(buffer.getLine(buffer.viewportY + row)?.translateToString(true) || '')
  return lines.join(' ').replace(/\s+/g, ' ')
}

const LIMIT = /usage exceeded|limit reached|limit exceeded|usage limit|FreeUsageLimit/i

// "[retrying in 1h 9m attempt #1]" diz quando ele volta.
function limitOn(text) {
  if (!LIMIT.test(text)) return ''
  const wait = /retrying in ((?:\d+\s*[dhms]\s*)+)/i.exec(text)
  return wait ? 'em ' + wait[1].trim() : 'mais tarde'
}

// O painel fica montado mesmo fechado: esconder não pode derrubar a conversa.
export default function OpencodeTerminal({ open, connected, setup, step, failures, model: wanted, project, onClose, onOpenSettings }) {
  const hostRef = useRef(null)
  const termRef = useRef(null)
  const fitRef = useRef(null)
  const startedRef = useRef(false)
  const [note, setNote] = useState('')
  const [model, setModel] = useState('')
  const [limited, setLimited] = useState('')
  const [running, setRunning] = useState(false)
  const [photo, setPhoto] = useState(null)
  const [dragging, setDragging] = useState(false)
  const fileRef = useRef(null)
  const items = setup?.items || []
  const label = (id) => items.find((item) => item.id === id)?.label || id
  const installed = items.some((item) => item.id === 'opencode' && item.state === 'ok')
  const failed = Object.entries(failures || {})
  const installing = step?.phase === 'instalando'

  const start = useCallback(async () => {
    const term = termRef.current
    startedRef.current = true
    setNote('')
    setLimited('')
    setPhoto(null)
    setRunning(false)
    term.reset()
    fitRef.current.fit()
    try {
      const result = await window.meshloom.openOpencode({ cols: term.cols, rows: term.rows })
      if (result?.ok) {
        setModel(result.model)
        setRunning(true)
        term.focus()
        return
      }
      setNote(result?.error || 'O OpenCode não abriu.')
    } catch (error) {
      setNote(String(error?.message || error))
    }
    startedRef.current = false
  }, [])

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
    // Desenha o texto na placa; sem ela (ou se o contexto cair) o xterm volta ao modo comum.
    try {
      const webgl = new WebglAddon()
      webgl.onContextLoss(() => webgl.dispose())
      term.loadAddon(webgl)
    } catch {
      // Máquina sem WebGL2: o terminal funciona igual, só mais devagar.
    }
    // Ctrl+V e Ctrl+C com seleção ficam com o navegador, que cola e copia; o resto é do OpenCode.
    term.attachCustomKeyEventHandler((event) => {
      const key = event.key.toLowerCase()
      return !(event.ctrlKey && !event.altKey && (key === 'v' || (key === 'c' && term.hasSelection())))
    })
    term.onData((data) => window.meshloom.terminalInput(data))
    term.onResize(({ cols, rows }) => window.meshloom.terminalResize({ cols, rows }))
    let watch = 0
    window.meshloom.onTerminal({
      data: (data) => {
        watch = watch || setTimeout(() => {
          watch = 0
          const back = limitOn(screenText(term))
          if (back) setLimited(back)
        }, 1000)
        term.write(data)
      },
      exit: () => {
        startedRef.current = false
        setRunning(false)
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
    if (!open || !connected || !installed) return
    if (startedRef.current) termRef.current.focus()
    else if (!note) start()
  }, [open, connected, installed, note, start])

  // Trocou o modelo nos Ajustes: a conversa recomeça com ele.
  const wantedRef = useRef(wanted)
  useEffect(() => {
    if (wantedRef.current === wanted) return
    wantedRef.current = wanted
    if (wanted && startedRef.current) start()
  }, [wanted, start])

  // Outro projeto: o app encerrou a conversa que falava da cena anterior.
  const projectRef = useRef(project)
  useEffect(() => {
    if (projectRef.current === project) return
    projectRef.current = project
    if (!startedRef.current) return
    if (open) {
      start()
      return
    }
    startedRef.current = false
    setRunning(false)
    termRef.current.reset()
  }, [project, open, start])

  const attach = async (files) => {
    if (!files.length || photo?.busy) return
    setPhoto({ busy: true, text: 'Anexando a foto…' })
    try {
      const images = []
      for (const file of files.slice(0, MAX_IMAGES)) images.push(await prepareReference(file))
      const result = await window.meshloom.terminalAttach(images.map(({ name, dataUrl }) => ({ name, dataUrl })))
      if (!result?.ok) throw new Error(result?.error || 'A foto não foi anexada.')
      const what = result.count > 1 ? `${result.count} fotos anexadas` : 'Foto anexada'
      if (result.blind) setPhoto({ error: true, text: `${what}, mas este modelo não enxerga imagem. Escolha outro em Ajustes.` })
      else if (files.length > MAX_IMAGES) setPhoto({ text: `${what}; o limite é ${MAX_IMAGES} por vez. Escreva o pedido e aperte Enter.` })
      else setPhoto({ text: `${what}. Escreva o que fazer com ${result.count > 1 ? 'elas' : 'ela'} e aperte Enter.` })
    } catch (error) {
      setPhoto({ error: true, text: String(error?.message || error) })
    }
    termRef.current?.focus()
  }

  // Antes do terminal, que só sabe colar texto.
  const onPaste = (event) => {
    const files = photoFiles(event.clipboardData)
    if (!files.length || !running) return
    event.preventDefault()
    event.stopPropagation()
    attach(files)
  }

  const onDrop = (event) => {
    event.preventDefault()
    setDragging(false)
    if (!running) return
    const files = photoFiles(event.dataTransfer)
    if (files.length) attach(files)
    else setPhoto({ error: true, text: 'Use uma foto em PNG, JPEG ou WebP.' })
  }

  useEffect(() => {
    if (!photo || photo.busy) return undefined
    const timer = setTimeout(() => setPhoto(null), 12000)
    return () => clearTimeout(timer)
  }, [photo])

  const retry = () => window.meshloom.setupInstall(true).catch(() => {})

  return (
    <section
      className="panel terminal-panel"
      aria-label="Terminal do OpenCode"
      onPasteCapture={onPaste}
      onDragOver={(event) => {
        event.preventDefault()
        if (running && event.dataTransfer?.types?.includes('Files')) setDragging(true)
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false)
      }}
      onDrop={onDrop}
    >
      <header className="thread-head">
        <div className="thread-title">
          <span className="eyebrow">opencode</span>
          <h2 title={model}>{modelLabel(model) || 'Terminal'}</h2>
        </div>
        <div className="thread-meta">
          <button
            type="button"
            className="icon-btn"
            onClick={start}
            disabled={!connected || !installed}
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
      {installing && (
        <div className="terminal-note" role="status">
          <span>
            Preparando o Meshloom, só na primeira vez. <b>{label(step.id)}</b>: {step.detail || 'baixando'}
          </span>
          <i className="mini-spinner" />
        </div>
      )}
      {!installing && failed.length > 0 && (
        <div className="terminal-note" role="alert">
          <span>
            Não deu para instalar {label(failed[0][0])}: {failed[0][1]}
          </span>
          <button type="button" className="btn-solid" onClick={retry}>
            Tentar de novo
          </button>
        </div>
      )}
      {!installing && !failed.length && !connected && (
        <div className="terminal-note">Ligando o Blender. Leva alguns segundos; com o computador ocupado, pode passar de meio minuto.</div>
      )}
      {limited && (
        <div className="terminal-note" role="alert">
          <span>
            O limite grátis do OpenCode acabou por enquanto e volta sozinho {limited}. Para seguir agora, use uma chave
            sua (Anthropic, OpenAI, OpenRouter, Gemini e outros) ou assine o plano do OpenCode.
          </span>
          <button type="button" className="btn-ghost" onClick={onOpenSettings}>
            Usar minha chave
          </button>
        </div>
      )}
      {connected && note && (
        <div className="terminal-note">
          <span>{note}</span>
          <button type="button" className="btn-ghost" onClick={start}>
            Abrir de novo
          </button>
        </div>
      )}
      <div className="terminal-host" ref={hostRef} />
      {dragging && <div className="terminal-drop">Solte a foto para usar como referência</div>}
      <footer className="terminal-foot">
        <button
          type="button"
          className="btn-ghost"
          onClick={() => fileRef.current?.click()}
          disabled={!running || Boolean(photo?.busy)}
          title="Também dá para arrastar a foto para cá ou colar com Ctrl+V"
        >
          {photo?.busy ? <i className="mini-spinner" /> : <Icon name="image" size={13} />}
          Anexar foto
        </button>
        <input
          ref={fileRef}
          type="file"
          accept="image/png,image/jpeg,image/webp"
          multiple
          hidden
          onChange={(event) => {
            attach(photoFiles(event.target))
            event.target.value = ''
          }}
        />
        <span className={photo ? (photo.error ? 'is-error' : 'is-photo') : ''} role={photo ? 'status' : undefined}>
          {photo
            ? photo.text
            : `${/-free$|big-pickle$/.test(model) ? 'Modelo grátis pela internet, sem login. ' : ''}Seu pedido, as fotos e as imagens da cena vão para o servidor do modelo.`}
        </span>
      </footer>
    </section>
  )
}
