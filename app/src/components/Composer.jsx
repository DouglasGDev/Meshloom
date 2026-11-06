import { useRef, useState } from 'react'
import Icon from './Icons.jsx'
import { shortId } from '../lib/format.js'

const MAX_IMAGES = 4
const MAX_SIDE = 1536
const MAX_SOURCE_BYTES = 20 * 1024 * 1024
const IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/webp']

function prepareReference(file) {
  return new Promise((resolve, reject) => {
    if (!file || !IMAGE_TYPES.includes(file.type)) {
      reject(new Error('Use PNG, JPEG ou WebP como referência.'))
      return
    }
    if (file.size > MAX_SOURCE_BYTES) {
      reject(new Error('Imagem acima de 20 MB.'))
      return
    }
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('Não foi possível ler a imagem.'))
    reader.onload = async () => {
      const source = String(reader.result || '')
      try {
        const bitmap = await createImageBitmap(file)
        const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height))
        const canvas = document.createElement('canvas')
        canvas.width = Math.max(1, Math.round(bitmap.width * scale))
        canvas.height = Math.max(1, Math.round(bitmap.height * scale))
        const ctx = canvas.getContext('2d')
        ctx.fillStyle = '#ffffff'
        ctx.fillRect(0, 0, canvas.width, canvas.height)
        ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
        if (bitmap.close) bitmap.close()
        resolve({
          id: `att_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
          name: file.name || 'referencia.jpg',
          dataUrl: canvas.toDataURL('image/jpeg', 0.9),
          width: canvas.width,
          height: canvas.height,
        })
      } catch {
        if (!source.startsWith('data:image/')) {
          reject(new Error('Formato de imagem não suportado.'))
          return
        }
        resolve({
          id: `att_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
          name: file.name || 'referencia',
          dataUrl: source,
          width: 0,
          height: 0,
        })
      }
    }
    reader.readAsDataURL(file)
  })
}

export default function Composer({ value, busy, status, model, session, onChange, onSend, onStop }) {
  const ref = useRef(null)
  const fileRef = useRef(null)
  const [images, setImages] = useState([])
  const [notice, setNotice] = useState('')
  const [dragging, setDragging] = useState(false)

  const addFiles = async (fileList) => {
    const files = Array.from(fileList || []).filter(
      (file) => file && file.type && file.type.startsWith('image/')
    )
    if (!files.length) return
    const room = MAX_IMAGES - images.length
    if (room <= 0) {
      setNotice(`Máximo de ${MAX_IMAGES} imagens de referência.`)
      return
    }
    if (files.length > room) setNotice(`Máximo de ${MAX_IMAGES} imagens de referência.`)
    else setNotice('')
    const accepted = []
    for (const file of files.slice(0, room)) {
      try {
        accepted.push(await prepareReference(file))
      } catch (error) {
        setNotice(String(error?.message || error))
      }
    }
    if (accepted.length) {
      setImages((current) => [...current, ...accepted].slice(0, MAX_IMAGES))
    }
  }

  const removeImage = (id) => {
    setImages((current) => current.filter((image) => image.id !== id))
    setNotice('')
  }

  const submit = () => {
    const text = value.trim()
    if (!text && !images.length) return
    onSend(
      text || 'Modele a partir da imagem de referência.',
      images.map((image) => ({ name: image.name, dataUrl: image.dataUrl }))
    )
    setImages([])
    setNotice('')
    setDragging(false)
    if (ref.current) ref.current.focus()
  }

  const onKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      submit()
    }
  }

  const onPaste = (event) => {
    const files = Array.from(event.clipboardData?.files || []).filter((file) =>
      file.type.startsWith('image/')
    )
    if (!files.length) return
    event.preventDefault()
    addFiles(files)
  }

  const onDrop = (event) => {
    event.preventDefault()
    setDragging(false)
    if (!busy) addFiles(event.dataTransfer?.files)
  }

  const canSend = Boolean(value.trim()) || images.length > 0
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
    <div
      className={`composer ${dragging ? 'is-dragging' : ''}`}
      onDragOver={(event) => {
        event.preventDefault()
        if (!busy) setDragging(true)
      }}
      onDragLeave={(event) => {
        if (event.currentTarget.contains(event.relatedTarget)) return
        setDragging(false)
      }}
      onDrop={onDrop}
    >
      {images.length > 0 && (
        <div className="composer-attach">
          {images.map((image) => (
            <figure key={image.id} className="attach-thumb">
              <img src={image.dataUrl} alt={image.name} />
              <button
                type="button"
                onClick={() => removeImage(image.id)}
                title="Remover referência"
                aria-label="Remover referência"
                disabled={busy}
              >
                <Icon name="close" size={9} />
              </button>
              <figcaption>
                {image.width ? `${image.width}×${image.height}` : 'referência'}
              </figcaption>
            </figure>
          ))}
          <span className="attach-count">referência · {images.length}/{MAX_IMAGES}</span>
        </div>
      )}
      <div className="composer-box">
        <button
          type="button"
          className="attach-btn"
          title="Anexar imagem de referência"
          aria-label="Anexar imagem de referência"
          onClick={() => fileRef.current?.click()}
          disabled={busy}
        >
          <Icon name="image" size={14} />
        </button>
        <input
          ref={fileRef}
          type="file"
          accept="image/png,image/jpeg,image/webp"
          multiple
          hidden
          onChange={(event) => {
            addFiles(event.target.files)
            event.target.value = ''
          }}
        />
        <textarea
          ref={ref}
          rows={1}
          value={value}
          spellCheck={false}
          placeholder="Descreva a peça, o ajuste ou a próxima etapa…"
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={onKeyDown}
          onPaste={onPaste}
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
            disabled={!canSend}
          >
            <Icon name="send" size={14} />
          </button>
        )}
      </div>
      <div className={`composer-foot ${notice ? 'has-notice' : ''}`}>
        <span className="composer-model">
          <Icon name="mark" size={9} />
          {model || 'modelo não configurado'}
          {session?.id ? ` · ${shortId(session.id)}` : ''}
        </span>
        <span>{notice || statusText || 'Enter envia · Shift+Enter quebra linha · cole ou arraste imagens'}</span>
      </div>
    </div>
  )
}
