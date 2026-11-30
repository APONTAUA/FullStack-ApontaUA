import { useEffect, useState } from 'react'

import { ApiError } from '../../services/api/client'
import {
  PAPEIS,
  PAPEL_LABEL,
  atribuirPapel,
  listUtilizadores,
  revogarPapel,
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

/** US-008 — atribuição, modificação e revogação de papéis (RN-020, RN-028, RN-128). */
export function UtilizadoresAdminPage({ utilizadorAtualId }: Props) {
  const [utilizadores, setUtilizadores] = useState<Utilizador[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [status, setStatus] = useState<Status>(null)
  const [busy, setBusy] = useState(false)
  const [novoPapel, setNovoPapel] = useState<Record<string, Papel | ''>>({})

  useEffect(() => {
    let active = true
    listUtilizadores()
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
  }, [])

  async function reload() {
    try {
      setUtilizadores(await listUtilizadores())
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

  return (
    <section aria-labelledby="utilizadores-titulo" className="card">
      <h2 id="utilizadores-titulo">Utilizadores e papéis</h2>
      <p className="section-intro">
        Os papéis são geridos pelo ApontaUA. Iniciar sessão não dá permissões de administração ou moderação, e um
        utilizador pode ter vários papéis.
      </p>

      <div className={`status ${status ? `status-${status.tone}` : ''}`} role="status" aria-live="polite">
        {status?.text}
      </div>

      {loadError && (
        <div className="status status-error" role="alert">
          {loadError}
        </div>
      )}

      {loading && <p>A carregar os utilizadores…</p>}
      {!loading && !loadError && utilizadores.length === 0 && <p>Ainda não há utilizadores registados.</p>}

      {utilizadores.length > 0 && (
        <table className="data-table subsection">
          <caption className="visually-hidden">Utilizadores e respetivos papéis</caption>
          <thead>
            <tr>
              <th scope="col">Utilizador</th>
              <th scope="col">Papéis</th>
              <th scope="col">Atribuir papel</th>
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
                    {utilizador.estado_conta === 'suspensa' && <div className="field-help">Conta suspensa</div>}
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
                </tr>
              )
            })}
          </tbody>
        </table>
      )}
    </section>
  )
}
