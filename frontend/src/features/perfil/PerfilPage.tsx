import { useEffect, useId, useState, type FormEvent } from 'react'

import { ApiError } from '../../services/api/client'
import { listCursos, type Curso } from '../academic-structure/api'
import { PAPEL_LABEL } from '../utilizadores/api'
import {
  ANOS_EXPERIENCIA_MAX,
  CATEGORIA_LABEL,
  getPerfil,
  NOME_MAX_LENGTH,
  NOME_MIN_LENGTH,
  updatePerfil,
  type Perfil,
  type PerfilInput,
} from './api'

type Erros = { nome?: string; anos?: string }
type Status = { tone: 'success' | 'error'; text: string } | null

// Erros 422 conhecidos do PATCH /utilizadores/me/perfil, pelo detalhe que o backend devolve.
const ERROS_422: Record<string, string> = {
  'Degree programme not found.': 'O curso escolhido já não existe. Escolhe outro ou atualiza a página.',
  'Only users with the lecturer role can declare teaching experience.':
    'Já não tens o papel docente, por isso não podes indicar experiência docente. Atualiza a página.',
}

function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'Tens de iniciar sessão para ver o teu perfil.'
    if (error.status === 422)
      return ERROS_422[error.message] ?? 'Os dados não foram aceites. Verifica os campos e tenta novamente.'
  }
  return 'Não foi possível contactar o servidor. Tenta novamente.'
}

function validar(nome: string, anos: string, comExperiencia: boolean): Erros {
  const erros: Erros = {}
  if (nome.length < NOME_MIN_LENGTH) erros.nome = `O nome tem de ter pelo menos ${NOME_MIN_LENGTH} caracteres.`
  if (comExperiencia && anos !== '') {
    const valor = Number(anos)
    if (!Number.isInteger(valor) || valor < 0 || valor > ANOS_EXPERIENCIA_MAX)
      erros.anos = `Indica um número inteiro entre 0 e ${ANOS_EXPERIENCIA_MAX}.`
  }
  return erros
}

/** US-010 — ver e atualizar o próprio perfil (RF-011). */
export function PerfilPage() {
  const id = useId()
  const [perfil, setPerfil] = useState<Perfil | null>(null)
  const [cursos, setCursos] = useState<Curso[]>([])
  const [cursosIndisponiveis, setCursosIndisponiveis] = useState(false)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [nome, setNome] = useState('')
  const [cursoId, setCursoId] = useState('')
  const [anos, setAnos] = useState('')
  const [erros, setErros] = useState<Erros>({})
  const [status, setStatus] = useState<Status>(null)
  const [busy, setBusy] = useState(false)

  function preencher(dados: Perfil) {
    setPerfil(dados)
    setNome(dados.nome_visivel)
    setCursoId(dados.curso?.id ?? '')
    setAnos(dados.anos_experiencia_docente?.toString() ?? '')
  }

  useEffect(() => {
    let active = true
    // A lista de cursos só serve o seletor: se falhar, o perfil continua a ser apresentado.
    getPerfil()
      .then((dados) => {
        if (active) preencher(dados)
      })
      .catch((error: unknown) => {
        if (active) setLoadError(describeError(error))
      })
    listCursos()
      .then((lista) => {
        if (active) setCursos(lista)
      })
      .catch(() => {
        if (active) setCursosIndisponiveis(true)
      })
    return () => {
      active = false
    }
  }, [])

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!perfil) return
    const nomeLimpo = nome.trim()
    const encontrados = validar(nomeLimpo, anos.trim(), perfil.pode_indicar_experiencia_docente)
    setErros(encontrados)
    if (encontrados.nome || encontrados.anos) {
      document.getElementById(encontrados.nome ? `${id}-nome` : `${id}-anos`)?.focus()
      return
    }

    const input: PerfilInput = { nome_visivel: nomeLimpo, curso_id: cursoId || null }
    if (perfil.pode_indicar_experiencia_docente)
      input.anos_experiencia_docente = anos.trim() === '' ? null : Number(anos)

    setBusy(true)
    setStatus(null)
    try {
      preencher(await updatePerfil(input))
      setStatus({ tone: 'success', text: 'Perfil atualizado.' })
    } catch (error) {
      setStatus({ tone: 'error', text: describeError(error) })
    } finally {
      setBusy(false)
    }
  }

  return (
    <section aria-labelledby="perfil-titulo" className="card">
      <h2 id="perfil-titulo">O meu perfil</h2>
      <p className="section-intro">
        O nome visível aparece como autor dos teus materiais e podes usar um pseudónimo. Os dados
        institucionais vêm da Universidade e não se alteram aqui.
      </p>

      {loadError && (
        <div className="status status-error" role="alert">
          {loadError}
        </div>
      )}
      {!perfil && !loadError && <p>A carregar o perfil…</p>}

      {perfil && (
        <>
          <section aria-labelledby="perfil-institucional" className="subsection">
            <h3 id="perfil-institucional">Dados institucionais</h3>
            <dl className="profile-facts">
              <div>
                <dt>Email</dt>
                <dd>{perfil.email ?? 'Não indicado'}</dd>
              </div>
              <div>
                <dt>Categoria</dt>
                <dd>{CATEGORIA_LABEL[perfil.categoria]}</dd>
              </div>
              <div>
                <dt>Vínculo à UA</dt>
                <dd>
                  {perfil.estado_verificacao === 'verificado' ? 'Confirmado pela UA' : 'Ainda não confirmado'}
                </dd>
              </div>
              <div>
                <dt>Papéis</dt>
                <dd>{perfil.papeis.map((papel) => PAPEL_LABEL[papel]).join(', ') || 'Sem papéis'}</dd>
              </div>
            </dl>
          </section>

          <section aria-labelledby="perfil-editavel" className="subsection">
            <h3 id="perfil-editavel">Dados que podes editar</h3>
            <form className="curso-form" onSubmit={(event) => void handleSubmit(event)} noValidate>
              <div className="field">
                <label htmlFor={`${id}-nome`}>Nome visível</label>
                <input
                  id={`${id}-nome`}
                  value={nome}
                  maxLength={NOME_MAX_LENGTH}
                  autoComplete="nickname"
                  required
                  aria-invalid={erros.nome ? true : undefined}
                  aria-describedby={erros.nome ? `${id}-nome-erro` : undefined}
                  onChange={(event) => setNome(event.target.value)}
                />
                {erros.nome && (
                  <p id={`${id}-nome-erro`} className="field-error">
                    {erros.nome}
                  </p>
                )}
              </div>

              <div className="field">
                <label htmlFor={`${id}-curso`}>Curso (opcional)</label>
                <select
                  id={`${id}-curso`}
                  value={cursoId}
                  disabled={cursosIndisponiveis}
                  aria-describedby={`${id}-curso-ajuda`}
                  onChange={(event) => setCursoId(event.target.value)}
                >
                  <option value="">Prefiro não indicar</option>
                  {/* Sem a lista, mantém-se o curso atual para não o apagar ao guardar. */}
                  {cursosIndisponiveis && perfil.curso && (
                    <option value={perfil.curso.id}>
                      {perfil.curso.codigo} — {perfil.curso.nome}
                    </option>
                  )}
                  {cursos.map((curso) => (
                    <option key={curso.id} value={curso.id}>
                      {curso.codigo} — {curso.nome}
                    </option>
                  ))}
                </select>
                <p id={`${id}-curso-ajuda`} className="field-help">
                  {cursosIndisponiveis
                    ? 'Não foi possível carregar a lista de cursos, por isso o curso não pode ser alterado agora.'
                    : 'É uma informação declarada por ti: não confirma o teu vínculo à UA.'}
                </p>
              </div>

              {perfil.pode_indicar_experiencia_docente && (
                <div className="field">
                  <label htmlFor={`${id}-anos`}>Anos de experiência docente (opcional)</label>
                  <input
                    id={`${id}-anos`}
                    type="number"
                    inputMode="numeric"
                    min={0}
                    max={ANOS_EXPERIENCIA_MAX}
                    value={anos}
                    aria-invalid={erros.anos ? true : undefined}
                    aria-describedby={erros.anos ? `${id}-anos-erro` : undefined}
                    onChange={(event) => setAnos(event.target.value)}
                  />
                  {erros.anos && (
                    <p id={`${id}-anos-erro`} className="field-error">
                      {erros.anos}
                    </p>
                  )}
                </div>
              )}

              <div className="form-actions">
                <button type="submit" className="button button-primary" disabled={busy}>
                  {busy ? 'A guardar…' : 'Guardar perfil'}
                </button>
              </div>
            </form>
          </section>
        </>
      )}

      <div className={`status ${status ? `status-${status.tone}` : ''}`} role="status" aria-live="polite">
        {status?.text}
      </div>
    </section>
  )
}
