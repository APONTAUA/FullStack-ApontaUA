import { useEffect, useState } from 'react'

import { ApiError } from '../../services/api/client'
import { PAPEL_LABEL, type Papel } from '../utilizadores/api'
import { OPERACAO_LABEL, OPERACOES, TAMANHO_PAGINA, listRegistos, type Operacao, type RegistoAuditoria } from './api'

function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'Tens de iniciar sessão para consultar a auditoria.'
    if (error.status === 403) return 'Só os administradores podem consultar os registos de auditoria.'
  }
  return 'Não foi possível contactar o servidor. Tenta novamente.'
}

function formatarDataHora(iso: string): string {
  return new Date(iso).toLocaleString('pt-PT', { dateStyle: 'short', timeStyle: 'medium' })
}

function descreverOperacao(registo: RegistoAuditoria): string {
  return OPERACAO_LABEL[registo.operacao as Operacao] ?? registo.operacao
}

function descreverAlvo(registo: RegistoAuditoria): string {
  const { utilizador, papel, motivo, curso, unidade_curricular: uc } = registo.detalhes
  const partes: string[] = []
  if (typeof utilizador === 'string') partes.push(utilizador)
  if (typeof papel === 'string') partes.push(PAPEL_LABEL[papel as Papel] ?? papel)
  if (typeof curso === 'string') partes.push(`Curso ${curso}`)
  if (typeof uc === 'string') partes.push(`UC ${uc}`)
  if (typeof motivo === 'string') partes.push(`Motivo: ${motivo}`)
  return partes.length > 0 ? partes.join(' · ') : `${registo.entidade} ${registo.entidade_id ?? ''}`.trim()
}

/** US-014 — consulta das operações administrativas (RF-089, RN-129 a RN-132). */
export function AuditoriaPage() {
  const [operacao, setOperacao] = useState<Operacao | ''>('')
  const [registos, setRegistos] = useState<RegistoAuditoria[]>([])
  const [haMais, setHaMais] = useState(false)
  const [loading, setLoading] = useState(true)
  const [erro, setErro] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    listRegistos(operacao)
      .then((pagina) => {
        if (!active) return
        setRegistos(pagina)
        setHaMais(pagina.length === TAMANHO_PAGINA)
      })
      .catch((error: unknown) => {
        if (active) setErro(describeError(error))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [operacao])

  function mudarOperacao(valor: Operacao | '') {
    setOperacao(valor)
    setLoading(true)
    setErro(null)
  }

  async function carregarMais() {
    setLoading(true)
    setErro(null)
    try {
      const pagina = await listRegistos(operacao, registos.length)
      setRegistos((atuais) => [...atuais, ...pagina])
      setHaMais(pagina.length === TAMANHO_PAGINA)
    } catch (error) {
      setErro(describeError(error))
    } finally {
      setLoading(false)
    }
  }

  return (
    <section aria-labelledby="auditoria-titulo" className="card">
      <h2 id="auditoria-titulo">Auditoria</h2>
      <p className="section-intro">
        As operações administrativas ficam registadas com quem as fez e quando. Os registos não podem ser alterados
        nem apagados.
      </p>

      <div className="field">
        <label htmlFor="auditoria-operacao">Operação</label>
        <select
          id="auditoria-operacao"
          className="role-select"
          value={operacao}
          onChange={(event) => mudarOperacao(event.target.value as Operacao | '')}
        >
          <option value="">Todas</option>
          {OPERACOES.map((valor) => (
            <option key={valor} value={valor}>
              {OPERACAO_LABEL[valor]}
            </option>
          ))}
        </select>
      </div>

      {erro && (
        <div className="status status-error" role="alert">
          {erro}
        </div>
      )}

      <p className="visually-hidden" role="status" aria-live="polite">
        {loading ? 'A carregar os registos…' : `${registos.length} registos mostrados.`}
      </p>

      {!loading && !erro && registos.length === 0 && <p>Não há operações registadas.</p>}

      {registos.length > 0 && (
        <table className="data-table subsection">
          <caption className="visually-hidden">Operações administrativas registadas</caption>
          <thead>
            <tr>
              <th scope="col">Data</th>
              <th scope="col">Responsável</th>
              <th scope="col">Operação</th>
              <th scope="col">Afetado</th>
            </tr>
          </thead>
          <tbody>
            {registos.map((registo) => (
              <tr key={registo.id}>
                <td>
                  <time dateTime={registo.registado_em}>{formatarDataHora(registo.registado_em)}</time>
                </td>
                <td>{registo.responsavel.nome_visivel}</td>
                <th scope="row">{descreverOperacao(registo)}</th>
                <td>{descreverAlvo(registo)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {haMais && (
        <div className="form-actions subsection">
          <button type="button" className="button" disabled={loading} onClick={() => void carregarMais()}>
            {loading ? 'A carregar…' : 'Mostrar mais registos'}
          </button>
        </div>
      )}
    </section>
  )
}
