import { useEffect, useRef } from 'react'

// A IA local usa a máquina de quem está usando: ninguém entra nela sem ler isto.
export default function LocalWarning({ onCancel, onConfirm }) {
  const stay = useRef(null)
  useEffect(() => {
    stay.current?.focus()
    const onKey = (event) => {
      if (event.key !== 'Escape') return
      event.stopPropagation()
      onCancel()
    }
    window.addEventListener('keydown', onKey, true)
    return () => window.removeEventListener('keydown', onKey, true)
  }, [onCancel])

  return (
    <div className="modal-backdrop confirm-backdrop" role="presentation">
      <div className="modal confirm" role="alertdialog" aria-modal="true" aria-labelledby="local-title" aria-describedby="local-text">
        <div className="confirm-body">
          <h2 id="local-title">Rodar a IA neste computador?</h2>
          <div id="local-text">
            <p>
              O modelo local usa a sua placa de vídeo, a memória e o processador. O computador pode ficar lento, instável
              ou travar enquanto a IA trabalha.
            </p>
            <ul>
              <li>Recomendado: placa com 8 GB de vídeo ou mais, sem jogo nem editor de vídeo aberto.</li>
              <li>Baixa uns 12 GB, se ainda não tiver.</li>
              <li>É mais lento e erra mais que o modelo do OpenCode.</li>
              <li>Em troca, a conversa e a cena não saem do computador.</li>
            </ul>
          </div>
        </div>
        <footer className="modal-foot">
          <button type="button" className="btn-ghost" onClick={onConfirm}>
            Usar o local mesmo assim
          </button>
          <button type="button" className="btn-solid" ref={stay} onClick={onCancel}>
            Ficar no OpenCode
          </button>
        </footer>
      </div>
    </div>
  )
}
