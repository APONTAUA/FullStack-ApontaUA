import { useEffect, useId, useState } from 'react'

import { ApiError } from '../../services/api/client'
import { decidirSugestao, listarRecebidas, type EstadoSugestao, type SugestaoRecebida } from './api'

type Decisao = 'aceite' | 'rejeitada'

const ESTADOS: Record<EstadoSugestao, string> = {
  pendente: 'Pendente',
  aceite: 'Aceite',
  rejeitada: 'Rejeitada',
}

function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'Tens de iniciar sessão.'
    if (error.status === 403) return 'Só o autor do material pode decidir esta sugestão.'
    if (error.status === 404) return 'Esta sugestão já não existe.'
    if (error.status === 409) {
      return error.message === 'This material no longer accepts decisions on suggestions.'
        ? 'Este material já não aceita decisões sobre sugestões.'
        : 'Esta sugestão já foi decidida.'
    }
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

/** US-046 — o autor vê as sugestões que recebeu e decide cada uma (RN-083, RN-086). */
export function SugestoesRecebidasPage() {
  const id = useId()
  const [filtro, setFiltro] = useState<EstadoSugestao | ''>('')
  const [sugestoes, setSugestoes] = useState<SugestaoRecebida[]>([])
  const [aCarregar, setACarregar] = useState(true)
  const [erro, setErro] = useState<string | null>(null)
  const [confirmar, setConfirmar] = useState<{ id: string; decisao: Decisao } | null>(null)
  const [aDecidir, setADecidir] = useState(false)
  const [erroDecisao, setErroDecisao] = useState<string | null>(null)
  const [resultado, setResultado] = useState('')

  useEffect(() => {
    let active = true
    listarRecebidas(filtro || undefined)
      .then((lista) => {
        if (active) setSugestoes(lista)
      })
      .catch((error: unknown) => {
        if (active) setErro(describeError(error))
      })
      .finally(() => {
        if (active) setACarregar(false)
      })
    return () => {
      active = false
    }
  }, [filtro])

  function mudarFiltro(novo: EstadoSugestao | '') {
    setFiltro(novo)
    setACarregar(true)
    setErro(null)
    setConfirmar(null)
  }

  async function decidir(sugestao: SugestaoRecebida, decisao: Decisao) {
    setADecidir(true)
    setErroDecisao(null)
    setResultado('')
    try {
      const atualizada = await decidirSugestao(sugestao.id, decisao)
      setSugestoes((atuais) => atuais.map((item) => (item.id === atualizada.id ? atualizada : item)))
      setConfirmar(null)
      setResultado(`Sugestão "${sugestao.titulo}" ${decisao === 'aceite' ? 'aceite' : 'rejeitada'}.`)
    } catch (error) {
      setConfirmar(null)
      setErroDecisao(describeError(error))
    } finally {
      setADecidir(false)
    }
  }

  return (
    <section className="card" aria-labelledby={`${id}-titulo`}>
      <h2 id={`${id}-titulo`}>Sugestões recebidas</h2>
      <p className="section-intro">
        Aqui vês as sugestões feitas aos teus materiais. Aceitar ou rejeitar uma sugestão não altera o material, e a
        decisão não pode ser desfeita.
      </p>

      <div className="field">
        <label htmlFor={`${id}-estado`}>Estado</label>
        <select
          id={`${id}-estado`}
          value={filtro}
          onChange={(event) => mudarFiltro(event.target.value as EstadoSugestao | '')}
        >
          <option value="">Todas</option>
          <option value="pendente">Pendentes</option>
          <option value="aceite">Aceites</option>
          <option value="rejeitada">Rejeitadas</option>
        </select>
      </div>

      <p className={resultado ? 'status' : 'visually-hidden'} role="status" aria-live="polite">
        {resultado}
      </p>

      {erroDecisao && (
        <div className="status status-error" role="alert">
          {erroDecisao}
        </div>
      )}

      <div className="subsection">
        {aCarregar && <p>A carregar sugestões…</p>}
        {erro && (
          <div className="status status-error" role="alert">
            {erro}
          </div>
        )}
        {!aCarregar && !erro && sugestoes.length === 0 && (
          <p>{filtro ? 'Não há sugestões neste estado.' : 'Ainda não recebeste sugestões.'}</p>
        )}

        {!aCarregar && !erro && sugestoes.length > 0 && (
          <ul className="material-list">
            {sugestoes.map((sugestao) => (
              <li key={sugestao.id} className="material-item">
                <strong>{sugestao.titulo}</strong>
                <span className="badge">{ESTADOS[sugestao.estado]}</span>
                <p className="material-meta">
                  <span>Material: {sugestao.material_titulo}</span>
                  <span>Submetida a {formatDate(sugestao.submetida_em)}</span>
                  {sugestao.decidida_em && <span>Decidida a {formatDate(sugestao.decidida_em)}</span>}
                  {sugestao.anexo && <span>Anexo: {sugestao.anexo.nome_original}</span>}
                </p>
                <p>{sugestao.descricao}</p>

                {sugestao.estado === 'pendente' &&
                  (confirmar?.id === sugestao.id ? (
                    <div className="form-actions">
                      <button
                        type="button"
                        className={`button ${confirmar.decisao === 'aceite' ? 'button-primary' : 'button-danger'}`}
                        disabled={aDecidir}
                        onClick={() => void decidir(sugestao, confirmar.decisao)}
                      >
                        {confirmar.decisao === 'aceite' ? 'Confirmar aceitação' : 'Confirmar rejeição'}
                      </button>
                      <button type="button" className="button" disabled={aDecidir} onClick={() => setConfirmar(null)}>
                        Cancelar
                      </button>
                    </div>
                  ) : (
                    <div className="form-actions">
                      <button
                        type="button"
                        className="button button-primary"
                        aria-label={`Aceitar a sugestão ${sugestao.titulo}`}
                        onClick={() => setConfirmar({ id: sugestao.id, decisao: 'aceite' })}
                      >
                        Aceitar
                      </button>
                      <button
                        type="button"
                        className="button"
                        aria-label={`Rejeitar a sugestão ${sugestao.titulo}`}
                        onClick={() => setConfirmar({ id: sugestao.id, decisao: 'rejeitada' })}
                      >
                        Rejeitar
                      </button>
                    </div>
                  ))}
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  )
}
