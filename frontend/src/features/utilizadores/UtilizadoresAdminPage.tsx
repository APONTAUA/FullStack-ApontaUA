import { useEffect, useState, type FormEvent } from 'react'

import { ApiError } from '../../services/api/client'
import {
  PAPEIS,
  PAPEL_LABEL,
  alterarEstadoConta,
  atribuirPapel,
  listUtilizadores,
  revogarPapel,
  type EstadoConta,
  type FiltrosUtilizadores,
  type Papel,
  type Utilizador,
} from './api'

type Props = {
  utilizadorAtualId: string | null
}

type Status = { tone: 'success' | 'error'; text: string } | null

function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'Tens de iniciar sessão para gerir utilizadores.'
    if (error.status === 403) return 'Só os administradores podem gerir utilizadores e papéis.'
    if (error.status === 404) return 'Este utilizador ou papel já não existe. A lista foi atualizada.'
    if (error.status === 409) return error.message
  }
  return 'Não foi possível contactar o servidor. Tenta novamente.'
}

function focusLater(elementId: string) {
  requestAnimationFrame(() => document.getElementById(elementId)?.focus())
}

/** US-008 e US-013 — papéis e gestão das contas (RN-020, RN-028, RN-126, RN-128). */
export function UtilizadoresAdminPage({ utilizadorAtualId }: Props) {
  const [utilizadores, setUtilizadores] = useState<Utilizador[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [status, setStatus] = useState<Status>(null)
  const [busy, setBusy] = useState(false)
  const [novoPapel, setNovoPapel] = useState<Record<string, Papel | ''>>({})
  const [rascunho, setRascunho] = useState<FiltrosUtilizadores>({ q: '', papel: '', estado_conta: '' })
  const [filtros, setFiltros] = useState<FiltrosUtilizadores>({})
  const [aSuspender, setASuspender] = useState<string | null>(null)
  const [motivo, setMotivo] = useState('')

  useEffect(() => {
    let active = true
    listUtilizadores(filtros)
      .then((data) => {
        if (active) setUtilizadores(data)
      })
      .catch((error: unknown) => {
        if (active) setLoadError(describeError(error))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [filtros])

  function pesquisar(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoading(true)
    setLoadError(null)
    setFiltros({ ...rascunho })
  }

  async function reload() {
    try {
      setUtilizadores(await listUtilizadores(filtros))
    } catch (error) {
      setLoadError(describeError(error))
    }
  }

  async function handleAtribuir(utilizador: Utilizador) {
    const papel = novoPapel[utilizador.id]
    if (!papel) return
    setBusy(true)
    setStatus(null)
    try {
      await atribuirPapel(utilizador.id, papel)
      setNovoPapel((atual) => ({ ...atual, [utilizador.id]: '' }))
      setStatus({ tone: 'success', text: `Papel «${PAPEL_LABEL[papel]}» atribuído a ${utilizador.nome_visivel}.` })
      await reload()
      focusLater(`papel-${utilizador.id}`)
    } catch (error) {
      setStatus({ tone: 'error', text: describeError(error) })
      await reload()
    } finally {
      setBusy(false)
    }
  }

  async function handleRevogar(utilizador: Utilizador, papel: Papel) {
    setBusy(true)
    setStatus(null)
    try {
      await revogarPapel(utilizador.id, papel)
      setStatus({ tone: 'success', text: `Papel «${PAPEL_LABEL[papel]}» revogado a ${utilizador.nome_visivel}.` })
      await reload()
      focusLater(`papel-${utilizador.id}`)
    } catch (error) {
      setStatus({ tone: 'error', text: describeError(error) })
      await reload()
    } finally {
      setBusy(false)
    }
  }

  async function handleEstado(utilizador: Utilizador, estado: EstadoConta) {
    setBusy(true)
    setStatus(null)
    try {
      await alterarEstadoConta(utilizador.id, estado, estado === 'suspensa' ? motivo : undefined)
      setASuspender(null)
      setMotivo('')
      setStatus({
        tone: 'success',
        text: estado === 'suspensa' ? `Conta de ${utilizador.nome_visivel} suspensa.` : `Conta de ${utilizador.nome_visivel} reativada.`,
      })
      await reload()
      focusLater(`conta-${utilizador.id}`)
    } catch (error) {
      setStatus({ tone: 'error', text: describeError(error) })
      await reload()
    } finally {
      setBusy(false)
    }
  }

  function renderConta(utilizador: Utilizador) {
    const nome = utilizador.nome_visivel
    if (utilizador.estado_conta === 'suspensa') {
      return (
        <div className="row-actions">
          <span>Suspensa</span>
          <button
            id={`conta-${utilizador.id}`}
            type="button"
            className="button"
            disabled={busy}
            aria-label={`Reativar a conta de ${nome}`}
            onClick={() => void handleEstado(utilizador, 'ativa')}
          >
            Reativar
          </button>
        </div>
      )
    }
    if (utilizador.id === utilizadorAtualId) return <span>Ativa</span>
    if (aSuspender === utilizador.id) {
      return (
        <div className="field">
          <label htmlFor={`motivo-${utilizador.id}`}>Motivo da suspensão de {nome} (opcional)</label>
          <input
            id={`motivo-${utilizador.id}`}
            value={motivo}
            maxLength={500}
            onChange={(event) => setMotivo(event.target.value)}
          />
          <div className="row-actions">
            <button
              type="button"
              className="button button-primary"
              disabled={busy}
              onClick={() => void handleEstado(utilizador, 'suspensa')}
            >
              Confirmar suspensão
            </button>
            <button
              type="button"
              className="button"
              disabled={busy}
              onClick={() => {
                setASuspender(null)
                setMotivo('')
                focusLater(`conta-${utilizador.id}`)
              }}
            >
              Cancelar
            </button>
          </div>
        </div>
      )
    }
    return (
      <div className="row-actions">
        <span>Ativa</span>
        <button
          id={`conta-${utilizador.id}`}
          type="button"
          className="button"
          disabled={busy}
          aria-label={`Suspender a conta de ${nome}`}
          onClick={() => {
            setASuspender(utilizador.id)
            setMotivo('')
            focusLater(`motivo-${utilizador.id}`)
          }}
        >
          Suspender
        </button>
      </div>
    )
  }

  return (
    <section aria-labelledby="utilizadores-titulo" className="card">
      <h2 id="utilizadores-titulo">Utilizadores e papéis</h2>
      <p className="section-intro">
        Os papéis são geridos pelo ApontaUA. Iniciar sessão não dá permissões de administração ou moderação, e um
        utilizador pode ter vários papéis.
      </p>

      <form className="filters" role="search" aria-label="Pesquisar utilizadores" onSubmit={pesquisar}>
        <div className="field">
          <label htmlFor="utilizadores-q">Nome ou email</label>
          <input
            id="utilizadores-q"
            type="search"
            value={rascunho.q}
            maxLength={120}
            onChange={(event) => setRascunho((atual) => ({ ...atual, q: event.target.value }))}
          />
        </div>
        <div className="field">
          <label htmlFor="utilizadores-papel">Papel</label>
          <select
            id="utilizadores-papel"
            className="role-select"
            value={rascunho.papel}
            onChange={(event) => setRascunho((atual) => ({ ...atual, papel: event.target.value as Papel | '' }))}
          >
            <option value="">Todos</option>
            {PAPEIS.map((papel) => (
              <option key={papel} value={papel}>
                {PAPEL_LABEL[papel]}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="utilizadores-estado">Estado da conta</label>
          <select
            id="utilizadores-estado"
            className="role-select"
            value={rascunho.estado_conta}
            onChange={(event) =>
              setRascunho((atual) => ({ ...atual, estado_conta: event.target.value as EstadoConta | '' }))
            }
          >
            <option value="">Todos</option>
            <option value="ativa">Ativa</option>
            <option value="suspensa">Suspensa</option>
          </select>
        </div>
        <div className="form-actions">
          <button type="submit" className="button button-primary">
            Pesquisar
          </button>
        </div>
      </form>

      <div className={`status ${status ? `status-${status.tone}` : ''}`} role="status" aria-live="polite">
        {status?.text}
      </div>

      {loadError && (
        <div className="status status-error" role="alert">
          {loadError}
        </div>
      )}

      {loading && <p>A carregar os utilizadores…</p>}
      {!loading && !loadError && utilizadores.length === 0 && <p>Nenhum utilizador corresponde à pesquisa.</p>}

      {utilizadores.length > 0 && (
        <table className="data-table subsection">
          <caption className="visually-hidden">Utilizadores e respetivos papéis</caption>
          <thead>
            <tr>
              <th scope="col">Utilizador</th>
              <th scope="col">Papéis</th>
              <th scope="col">Atribuir papel</th>
              <th scope="col">Conta</th>
            </tr>
          </thead>
          <tbody>
            {utilizadores.map((utilizador) => {
              const disponiveis = PAPEIS.filter((papel) => !utilizador.papeis.includes(papel))
              const selecionado = novoPapel[utilizador.id] ?? ''
              return (
                <tr key={utilizador.id}>
                  <th scope="row">
                    {utilizador.nome_visivel}
                    {utilizador.id === utilizadorAtualId && <span className="badge">tu</span>}
                    {utilizador.email && <div className="field-help">{utilizador.email}</div>}
                  </th>
                  <td>
                    {utilizador.papeis.length === 0 ? (
                      <span className="field-help">Sem papéis</span>
                    ) : (
                      <ul className="role-list" aria-label={`Papéis de ${utilizador.nome_visivel}`}>
                        {utilizador.papeis.map((papel) => {
                          const proprioAdmin = papel === 'administrador' && utilizador.id === utilizadorAtualId
                          return (
                            <li key={papel} className="role-chip">
                              {PAPEL_LABEL[papel]}
                              <button
                                type="button"
                                className="button-link"
                                disabled={busy || proprioAdmin}
                                title={proprioAdmin ? 'Não podes retirar a ti próprio o papel de administrador.' : undefined}
                                aria-label={`Revogar ${PAPEL_LABEL[papel]} a ${utilizador.nome_visivel}`}
                                onClick={() => void handleRevogar(utilizador, papel)}
                              >
                                Revogar
                              </button>
                            </li>
                          )
                        })}
                      </ul>
                    )}
                  </td>
                  <td>
                    {disponiveis.length > 0 ? (
                      <div className="row-actions">
                        <label className="visually-hidden" htmlFor={`papel-${utilizador.id}`}>
                          Papel a atribuir a {utilizador.nome_visivel}
                        </label>
                        <select
                          id={`papel-${utilizador.id}`}
                          className="role-select"
                          value={selecionado}
                          disabled={busy}
                          onChange={(event) =>
                            setNovoPapel((atual) => ({ ...atual, [utilizador.id]: event.target.value as Papel | '' }))
                          }
                        >
                          <option value="">Escolhe um papel</option>
                          {disponiveis.map((papel) => (
                            <option key={papel} value={papel}>
                              {PAPEL_LABEL[papel]}
                            </option>
                          ))}
                        </select>
                        <button
                          type="button"
                          className="button"
                          disabled={busy || !selecionado}
                          aria-label={`Atribuir papel a ${utilizador.nome_visivel}`}
                          onClick={() => void handleAtribuir(utilizador)}
                        >
                          Atribuir
                        </button>
                      </div>
                    ) : (
                      <span className="field-help">Já tem todos os papéis</span>
                    )}
                  </td>
                  <td>{renderConta(utilizador)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      )}
    </section>
  )
}
