import { useEffect, useState, type FormEvent } from 'react'

import { ApiError } from '../../services/api/client'
import { listCursos, listUnidadesCurriculares, type Curso, type UnidadeCurricular } from '../academic-structure/api'
import { listUtilizadores, type Utilizador } from '../utilizadores/api'
import {
  descreverAmbito,
  listRepresentantes,
  nomearRepresentante,
  removerAmbito,
  type Ambito,
  type Representante,
  type TipoAlvo,
} from './api'

type Status = { tone: 'success' | 'error'; text: string } | null

function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'Tens de iniciar sessão para gerir representantes.'
    if (error.status === 403) return 'Só os administradores podem nomear ou remover representantes.'
    if (error.status === 404) return 'O utilizador, curso ou unidade curricular já não existe. A lista foi atualizada.'
    if (error.status === 409) return 'Este utilizador já representa esse curso ou unidade curricular.'
  }
  return 'Não foi possível contactar o servidor. Tenta novamente.'
}

/** US-011 — nomeação e remoção de representantes de curso (RF-086, RN-024, RN-027). */
export function RepresentantesAdminPage() {
  const [representantes, setRepresentantes] = useState<Representante[]>([])
  const [utilizadores, setUtilizadores] = useState<Utilizador[]>([])
  const [cursos, setCursos] = useState<Curso[]>([])
  const [unidades, setUnidades] = useState<UnidadeCurricular[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [status, setStatus] = useState<Status>(null)
  const [busy, setBusy] = useState(false)
  const [utilizadorId, setUtilizadorId] = useState('')
  const [tipo, setTipo] = useState<TipoAlvo>('curso')
  const [alvoId, setAlvoId] = useState('')
  const [formError, setFormError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    Promise.all([listRepresentantes(), listUtilizadores({ estado_conta: 'ativa' }), listCursos(), listUnidadesCurriculares()])
      .then(([reps, users, cs, ucs]) => {
        if (!active) return
        setRepresentantes(reps)
        setUtilizadores(users)
        setCursos(cs)
        setUnidades(ucs)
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
      setRepresentantes(await listRepresentantes())
    } catch (error) {
      setLoadError(describeError(error))
    }
  }

  async function handleNomear(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!utilizadorId || !alvoId) {
      setFormError(
        !utilizadorId ? 'Escolhe o utilizador a nomear.' : `Escolhe ${tipo === 'curso' ? 'o curso' : 'a unidade curricular'}.`,
      )
      return
    }
    setFormError(null)
    setBusy(true)
    setStatus(null)
    const nome = utilizadores.find((u) => u.id === utilizadorId)?.nome_visivel ?? 'O utilizador'
    try {
      const ambito = await nomearRepresentante(utilizadorId, tipo, alvoId)
      setStatus({ tone: 'success', text: `${nome} é agora representante: ${descreverAmbito(ambito)}.` })
      setAlvoId('')
      await reload()
    } catch (error) {
      setStatus({ tone: 'error', text: describeError(error) })
      await reload()
    } finally {
      setBusy(false)
    }
  }

  async function handleRemover(representante: Representante, ambito: Ambito) {
    setBusy(true)
    setStatus(null)
    try {
      await removerAmbito(ambito.id)
      const ultimo = representante.ambitos.length === 1
      setStatus({
        tone: 'success',
        text: ultimo
          ? `${representante.nome_visivel} deixou de ser representante (${descreverAmbito(ambito)}).`
          : `${descreverAmbito(ambito)} retirado a ${representante.nome_visivel}.`,
      })
      await reload()
      requestAnimationFrame(() => document.getElementById('representante-utilizador')?.focus())
    } catch (error) {
      setStatus({ tone: 'error', text: describeError(error) })
      await reload()
    } finally {
      setBusy(false)
    }
  }

  const alvos = tipo === 'curso' ? cursos : unidades

  return (
    <section aria-labelledby="representantes-titulo" className="card">
      <h2 id="representantes-titulo">Representantes de curso</h2>
      <p className="section-intro">
        Um representante gere a estrutura académica e os materiais do eLearning apenas nos cursos e unidades curriculares
        que lhe forem atribuídos. Ao retirar o último, deixa de ser representante.
      </p>

      {loadError && (
        <div className="status status-error" role="alert">
          {loadError}
        </div>
      )}

      <form className="filters" noValidate aria-labelledby="nomear-titulo" onSubmit={(event) => void handleNomear(event)}>
        <h3 id="nomear-titulo" className="visually-hidden">
          Nomear representante
        </h3>
        <div className="field">
          <label htmlFor="representante-utilizador">Utilizador</label>
          <select
            id="representante-utilizador"
            className="role-select"
            value={utilizadorId}
            disabled={busy}
            onChange={(event) => setUtilizadorId(event.target.value)}
          >
            <option value="">Escolhe um utilizador</option>
            {utilizadores.map((utilizador) => (
              <option key={utilizador.id} value={utilizador.id}>
                {utilizador.nome_visivel}
                {utilizador.email ? ` (${utilizador.email})` : ''}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="representante-tipo">Responsável por</label>
          <select
            id="representante-tipo"
            className="role-select"
            value={tipo}
            disabled={busy}
            onChange={(event) => {
              setTipo(event.target.value as TipoAlvo)
              setAlvoId('')
            }}
          >
            <option value="curso">Um curso</option>
            <option value="unidade_curricular">Uma unidade curricular</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor="representante-alvo">{tipo === 'curso' ? 'Curso' : 'Unidade curricular'}</label>
          <select
            id="representante-alvo"
            className="role-select"
            value={alvoId}
            disabled={busy}
            aria-invalid={formError ? 'true' : undefined}
            aria-describedby={formError ? 'representante-erro' : undefined}
            onChange={(event) => setAlvoId(event.target.value)}
          >
            <option value="">Escolhe…</option>
            {alvos.map((alvo) => (
              <option key={alvo.id} value={alvo.id}>
                {alvo.codigo} — {alvo.nome}
              </option>
            ))}
          </select>
        </div>
        <div className="form-actions">
          <button type="submit" className="button button-primary" disabled={busy || loading}>
            Nomear
          </button>
        </div>
      </form>
      {formError && (
        <p id="representante-erro" className="field-error">
          {formError}
        </p>
      )}

      <div className={`status ${status ? `status-${status.tone}` : ''}`} role="status" aria-live="polite">
        {status?.text}
      </div>

      {loading && <p>A carregar os representantes…</p>}
      {!loading && !loadError && representantes.length === 0 && <p>Ainda não há representantes nomeados.</p>}

      {representantes.length > 0 && (
        <table className="data-table subsection">
          <caption className="visually-hidden">Representantes e respetivos cursos e unidades curriculares</caption>
          <thead>
            <tr>
              <th scope="col">Representante</th>
              <th scope="col">Cursos e unidades curriculares</th>
            </tr>
          </thead>
          <tbody>
            {representantes.map((representante) => (
              <tr key={representante.utilizador_id}>
                <th scope="row">
                  {representante.nome_visivel}
                  {representante.email && <div className="field-help">{representante.email}</div>}
                </th>
                <td>
                  {representante.ambitos.length === 0 ? (
                    <span className="field-help">Sem cursos ou unidades curriculares atribuídos</span>
                  ) : (
                    <ul className="role-list" aria-label={`Âmbito de ${representante.nome_visivel}`}>
                      {representante.ambitos.map((ambito) => (
                        <li key={ambito.id} className="role-chip">
                          {descreverAmbito(ambito)}
                          <button
                            type="button"
                            className="button-link"
                            disabled={busy}
                            aria-label={`Retirar ${descreverAmbito(ambito)} a ${representante.nome_visivel}`}
                            onClick={() => void handleRemover(representante, ambito)}
                          >
                            Retirar
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}
