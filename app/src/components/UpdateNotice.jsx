import { useState } from 'react'
import Icon from './Icons.jsx'

const KEY = 'meshloom.versao-dispensada'

function dismissed() {
  try {
    return localStorage.getItem(KEY) || ''
  } catch {
    return ''
  }
}

// Dispensar vale para aquela versão: a próxima avisa de novo.
export default function UpdateNotice({ update }) {
  const [hidden, setHidden] = useState(dismissed)
  if (!update || hidden === update.version) return null

  const dismiss = () => {
    setHidden(update.version)
    try {
      localStorage.setItem(KEY, update.version)
    } catch {
      // Sem onde guardar, o aviso volta na próxima abertura.
    }
  }

  return (
    <div className="update-notice" role="status">
      <Icon name="download" size={14} />
      <span>
        <b>Saiu o Meshloom {update.version}</b>
        {update.about ? `: ${update.about}` : ''}. Você usa a {update.current}. Instale por cima; seus projetos ficam.
      </span>
      <button type="button" className="btn-solid" onClick={() => window.meshloom.openUpdate().catch(() => {})}>
        Ver e baixar
      </button>
      <button type="button" className="icon-btn" onClick={dismiss} title="Dispensar esta versão" aria-label="Dispensar esta versão">
        <Icon name="close" size={11} />
      </button>
    </div>
  )
}
