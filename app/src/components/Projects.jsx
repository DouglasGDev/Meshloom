import { useCallback, useEffect, useRef, useState } from 'react'
import Icon from './Icons.jsx'
import { fmtWhen } from '../lib/format.js'

export default function Projects({ onClose }) {
  const [data, setData] = useState(null)
  const [name, setName] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')
  const [editing, setEditing] = useState(null)
  const [removing, setRemoving] = useState('')
  const firstRef = useRef(null)

  const refresh = useCallback(
    () =>
      window.meshloom
        .listProjects()
        .then(setData)
        .catch((failure) => setError(String(failure?.message || failure))),
    []
  )

  useEffect(() => {
    refresh()
    firstRef.current?.focus()
  }, [refresh])

  useEffect(() => {
    const onKey = (event) => {
      if (event.key !== 'Escape' || busy) return
      if (editing || removing) {
        setEditing(null)
        setRemoving('')
      } else onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [busy, editing, removing, onClose])

  const run = async (label, call, done) => {
    if (busy) return
    setBusy(label)
    setError('')
    try {
      const result = await call()
      if (result?.ok) await done()
      else setError(result?.error || 'Não deu certo. Tente de novo.')
    } catch (failure) {
      setError(String(failure?.message || failure))
    } finally {
      setBusy('')
    }
  }

  const create = (event) => {
    event.preventDefault()
    run('Salvando o projeto aberto e criando o novo', () => window.meshloom.createProject(name), onClose)
  }
  const open = (id) => run('Salvando o projeto aberto e abrindo o outro', () => window.meshloom.openProject(id), onClose)
  const rename = (event) => {
    event.preventDefault()
    run('Renomeando', () => window.meshloom.renameProject(editing.id, editing.name), () => {
      setEditing(null)
      return refresh()
    })
  }
  const remove = (id) =>
    run('Apagando', () => window.meshloom.removeProject(id), () => {
      setRemoving('')
      return refresh()
    })

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !busy) onClose()
      }}
    >
      <div className="modal projects" role="dialog" aria-modal="true" aria-labelledby="projects-title">
        <header className="modal-head">
          <h2 id="projects-title">Projetos</h2>
          <button type="button" className="icon-btn" onClick={onClose} disabled={Boolean(busy)} title="Fechar" aria-label="Fechar">
            <Icon name="close" size={12} />
          </button>
        </header>
        <div className="modal-body">
          <form className="project-new" onSubmit={create}>
            <input
              ref={firstRef}
              value={name}
              maxLength={60}
              onChange={(event) => setName(event.target.value)}
              placeholder="Nome do projeto novo (opcional)"
              aria-label="Nome do projeto novo"
              disabled={Boolean(busy)}
            />
            <button type="submit" className="btn-solid" disabled={Boolean(busy)}>
              <Icon name="plus" size={12} />
              Criar projeto
            </button>
          </form>
          {error && (
            <p className="project-error" role="alert">
              {error}
            </p>
          )}
          <div className="project-grid">
            {(data?.projects || []).map((project) => {
              const active = project.id === data.active
              return (
                <article key={project.id} className={`project-card ${active ? 'is-active' : ''}`}>
                  <button
                    type="button"
                    className="project-cover"
                    onClick={() => open(project.id)}
                    disabled={active || Boolean(busy)}
                    aria-label={active ? `${project.name}, aberto agora` : `Abrir ${project.name}`}
                  >
                    {project.cover ? <img src={project.cover} alt="" /> : <Icon name="cube" size={30} />}
                  </button>
                  {removing === project.id ? (
                    <div className="project-ask">
                      Mandar “{project.name}” para a Lixeira do Windows?
                      <div>
                        <button type="button" className="btn-ghost" onClick={() => setRemoving('')} disabled={Boolean(busy)}>
                          Cancelar
                        </button>
                        <button type="button" className="btn-solid" onClick={() => remove(project.id)} disabled={Boolean(busy)}>
                          Apagar
                        </button>
                      </div>
                    </div>
                  ) : editing?.id === project.id ? (
                    <form className="project-info" onSubmit={rename}>
                      <input
                        autoFocus
                        value={editing.name}
                        maxLength={60}
                        onChange={(event) => setEditing({ ...editing, name: event.target.value })}
                        aria-label="Novo nome"
                      />
                      <button type="submit" className="icon-btn" title="Salvar nome" aria-label="Salvar nome">
                        <Icon name="check" size={12} />
                      </button>
                    </form>
                  ) : (
                    <div className="project-info">
                      <div>
                        <b title={project.name}>{project.name}</b>
                        <span>{active ? 'Aberto agora' : fmtWhen(project.updatedAt)}</span>
                      </div>
                      <button
                        type="button"
                        className="icon-btn"
                        onClick={() => setEditing({ id: project.id, name: project.name })}
                        disabled={Boolean(busy)}
                        title="Renomear"
                        aria-label={`Renomear ${project.name}`}
                      >
                        <Icon name="pencil" size={12} />
                      </button>
                      {!active && (
                        <button
                          type="button"
                          className="icon-btn"
                          onClick={() => setRemoving(project.id)}
                          disabled={Boolean(busy)}
                          title="Apagar"
                          aria-label={`Apagar ${project.name}`}
                        >
                          <Icon name="trash" size={12} />
                        </button>
                      )}
                    </div>
                  )}
                </article>
              )
            })}
          </div>
        </div>
        {busy && (
          <footer className="modal-foot" role="status">
            <span>{busy}…</span>
            <i className="mini-spinner" />
          </footer>
        )}
      </div>
    </div>
  )
}
