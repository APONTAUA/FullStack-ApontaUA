import { useState, type FormEvent } from 'react'

import { ApiError } from '../../services/api/client'
import { getContribuicoes, type Categoria, type Contribuicoes } from './api'

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

const CATEGORIAS: Record<Categoria, string> = {
  apontamentos: 'Apontamentos',
  apresentacao: 'Apresentação',
  exercicios: 'Exercícios',
  exame: 'Exame',
  solucoes: 'Soluções',
  outro: 'Outro',
}

function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'Tens de iniciar sessão para ver as contribuições.'
    if (error.status === 422) return 'O identificador do utilizador não é válido.'
  }
  return 'Não foi possível contactar o servidor. Tenta novamente.'
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString('pt-PT', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone: 'Europe/Lisbon',
  })
}

function anunciar(total: number): string {
  return total === 1 ? '1 material publicado encontrado.' : `${total} materiais publicados encontrados.`
}

/** US-050 — contribuições públicas de um utilizador (RF-090), segundo o perfil público dos mockups. */
export function ContribuicoesPage() {
  const [autorId, setAutorId] = useState('')
  const [fieldError, setFieldError] = useState<string | null>(null)
  const [dados, setDados] = useState<Contribuicoes | null>(null)
  const [loading, setLoading] = useState(false)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [anuncio, setAnuncio] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const id = autorId.trim()
    if (!UUID.test(id)) {
      setFieldError('Indica um identificador válido, por exemplo 1b4e28ba-2fa1-41d2-883f-0016d3cca427.')
      document.getElementById('contribuicoes-autor')?.focus()
      return
    }
    setFieldError(null)
    setLoadError(null)
    setDados(null)
    setAnuncio('')
    setLoading(true)
    try {
      const resultado = await getContribuicoes(id)
      setDados(resultado)
      setAnuncio(anunciar(resultado.materiais_publicados))
    } catch (error) {
      setLoadError(describeError(error))
    } finally {
      setLoading(false)
    }
  }

  return (
    <section aria-labelledby="contribuicoes-titulo" className="card">
      <h2 id="contribuicoes-titulo">Contribuições</h2>
      <p className="section-intro">
        As contribuições públicas de um utilizador: os materiais que publicou na comunidade e outros indicadores
        de participação.
      </p>

      <form className="curso-form" noValidate onSubmit={(event) => void handleSubmit(event)}>
        <div className="field">
          <label htmlFor="contribuicoes-autor">Identificador do utilizador</label>
          <p id="contribuicoes-autor-ajuda" className="field-help">
            Enquanto não há perfis de utilizador, indica o identificador interno.
          </p>
          <input
            id="contribuicoes-autor"
            value={autorId}
            onChange={(event) => setAutorId(event.target.value)}
            aria-invalid={fieldError ? 'true' : undefined}
            aria-describedby={
              fieldError ? 'contribuicoes-autor-ajuda contribuicoes-autor-erro' : 'contribuicoes-autor-ajuda'
            }
            autoComplete="off"
            spellCheck={false}
          />
          {fieldError && (
            <p id="contribuicoes-autor-erro" className="field-error">
              {fieldError}
            </p>
          )}
        </div>
        <div className="form-actions">
          <button type="submit" className="button button-primary" disabled={loading}>
            Ver contribuições
          </button>
        </div>
      </form>

      <p className="visually-hidden" role="status" aria-live="polite">
        {anuncio}
      </p>

      {loadError && (
        <div className="status status-error" role="alert">
          {loadError}
        </div>
      )}

      {loading && <p>A carregar as contribuições…</p>}

      {dados && (
        <>
          <section aria-labelledby="indicadores-titulo" className="subsection">
            <h3 id="indicadores-titulo">Participação</h3>
            <dl className="indicators">
              <div>
                <dt>Materiais publicados</dt>
                <dd>{dados.materiais_publicados}</dd>
              </div>
              <div>
                <dt>Materiais do eLearning organizados</dt>
                <dd>{dados.materiais_elearning}</dd>
              </div>
            </dl>
          </section>

          <section aria-labelledby="materiais-titulo" className="subsection">
            <h3 id="materiais-titulo">Materiais publicados</h3>
            {dados.materiais.length === 0 ? (
              <p>Ainda não publicou materiais.</p>
            ) : (
              <ul className="material-list">
                {dados.materiais.map((material) => (
                  <li key={material.id} className="material-item">
                    <strong>{material.titulo}</strong>
                    <p className="material-meta">
                      <span>{CATEGORIAS[material.categoria] ?? material.categoria}</span>
                      <span>
                        {material.uc_codigo} — {material.uc_nome}
                      </span>
                      <span>{material.topico_nome}</span>
                      <span>Versão {material.versao_atual}</span>
                      <span>
                        Publicado a <time dateTime={material.publicado_em}>{formatDate(material.publicado_em)}</time>
                      </span>
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </section>
  )
}
