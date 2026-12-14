import { useEffect, useState } from 'react'

import {
  listAnosLetivos,
  listUnidadesCurriculares,
  type AnoLetivo,
  type UnidadeCurricular,
} from '../academic-structure/api'
import { ApiError } from '../../services/api/client'
import { pesquisarMateriais, type MaterialPesquisa } from './api'

type Pesquisa = {
  q: string
  ucId: string
  categoria: string
  anoLetivo: string
  origem: string
  ordenacao: 'data' | 'relevancia'
}

type Resultado = {
  chave: string
  materiais?: MaterialPesquisa[]
  erro?: string
}

const CATEGORIAS: Record<string, string> = {
  apontamentos: 'Apontamentos',
  apresentacao: 'Apresentação',
  exercicios: 'Exercícios',
  exame: 'Exame',
  solucoes: 'Soluções',
  outro: 'Outro',
}

function mensagemErro(erro: unknown): string {
  if (erro instanceof ApiError && erro.status === 401) {
    return 'Tens de iniciar sessão para pesquisar materiais.'
  }
  return 'Não foi possível contactar o servidor. Tenta novamente.'
}

function formatarData(data: string): string {
  return new Date(data).toLocaleDateString('pt-PT')
}

export function PesquisaPage() {
  const [termo, setTermo] = useState('')
  const [ucId, setUcId] = useState('')
  const [categoria, setCategoria] = useState('')
  const [anoLetivo, setAnoLetivo] = useState('')
  const [origem, setOrigem] = useState('')
  const [ordenacao, setOrdenacao] = useState<'data' | 'relevancia'>('data')
  const [anosLetivos, setAnosLetivos] = useState<AnoLetivo[]>([])
  const [anosLoading, setAnosLoading] = useState(true)
  const [anosErro, setAnosErro] = useState<string | null>(null)
  const [unidades, setUnidades] = useState<UnidadeCurricular[]>([])
  const [unidadesLoading, setUnidadesLoading] = useState(true)
  const [unidadesErro, setUnidadesErro] = useState<string | null>(null)
  const [pesquisa, setPesquisa] = useState<Pesquisa | null>(null)
  const [resultado, setResultado] = useState<Resultado | null>(null)

  useEffect(() => {
    let ativo = true

    listUnidadesCurriculares()
      .then((dados) => {
        if (ativo) setUnidades(dados)
      })
      .catch((erro: unknown) => {
        if (ativo) setUnidadesErro(mensagemErro(erro))
      })
      .finally(() => {
        if (ativo) setUnidadesLoading(false)
      })

    return () => {
      ativo = false
    }
  }, [])

  useEffect(() => {
    let ativo = true

    listAnosLetivos()
      .then((dados) => {
        if (ativo) {
          setAnosLetivos(
            [...dados].sort((a, b) => b.ano_inicio - a.ano_inicio),
          )
        }
      })
      .catch((erro: unknown) => {
        if (ativo) setAnosErro(mensagemErro(erro))
      })
      .finally(() => {
        if (ativo) setAnosLoading(false)
      })

    return () => {
      ativo = false
    }
  }, [])

  useEffect(() => {
    if (!pesquisa) return

    let ativo = true
    const chave = JSON.stringify(pesquisa)

    pesquisarMateriais(
      pesquisa.q,
      pesquisa.ucId || undefined,
      pesquisa.categoria || undefined,
      pesquisa.anoLetivo || undefined,
      pesquisa.origem || undefined,
      pesquisa.ordenacao,
    )
      .then((materiais) => {
        if (ativo) setResultado({ chave, materiais })
      })
      .catch((erro: unknown) => {
        if (ativo) setResultado({ chave, erro: mensagemErro(erro) })
      })

    return () => {
      ativo = false
    }
  }, [pesquisa])

  function alterarFiltro(novoUcId: string) {
    setUcId(novoUcId)

    setPesquisa((anterior) =>
      anterior ? { ...anterior, ucId: novoUcId } : null,
    )
  }

  function alterarCategoria(novaCategoria: string) {
    setCategoria(novaCategoria)
    setPesquisa((anterior) =>
      anterior ? { ...anterior, categoria: novaCategoria } : null,
    )
  }

  function alterarFiltroAnoLetivo(novoAnoLetivo: string) {
    setAnoLetivo(novoAnoLetivo)
    setPesquisa((anterior) =>
      anterior ? { ...anterior, anoLetivo: novoAnoLetivo } : null,
    )
  }

  function alterarOrigem(novaOrigem: string) {
    setOrigem(novaOrigem)
    setPesquisa((anterior) =>
      anterior ? { ...anterior, origem: novaOrigem } : null,
    )
  }

  function alterarOrdenacao(novaOrdenacao: 'data' | 'relevancia') {
    setOrdenacao(novaOrdenacao)
    setPesquisa((anterior) =>
      anterior ? { ...anterior, ordenacao: novaOrdenacao } : null,
    )
  }

  function submeterPesquisa(evento: React.SubmitEvent<HTMLFormElement>) {
    evento.preventDefault()
    const q = termo.trim()
    if (!q) return

    setPesquisa({ q, ucId, categoria, anoLetivo, origem, ordenacao })
  }

  const chaveAtual = pesquisa ? JSON.stringify(pesquisa) : null
  const resultadoAtual = resultado?.chave === chaveAtual ? resultado : null
  const aPesquisar = pesquisa !== null && resultadoAtual === null

  return (
    <section className="card" aria-labelledby="pesquisa-titulo">
      <h2 id="pesquisa-titulo">Pesquisar materiais</h2>
      <p className="section-intro">
        Pesquisa materiais académicos e filtra os resultados por unidade curricular, categoria, ano letivo e origem.
      </p>

      <form onSubmit={submeterPesquisa}>
        <div className="field">
          <label htmlFor="pesquisa-termo">Palavras-chave</label>
          <input
            id="pesquisa-termo"
            type="search"
            value={termo}
            onChange={(evento) => setTermo(evento.target.value)}
            placeholder="Ex.: algoritmos distribuídos"
            maxLength={200}
            required
          />
        </div>

        <div className="field uc-select">
          <label htmlFor="pesquisa-uc">Unidade curricular (opcional)</label>
          <select
            id="pesquisa-uc"
            value={ucId}
            onChange={(evento) => alterarFiltro(evento.target.value)}
            disabled={unidadesLoading || unidadesErro !== null}
          >
            <option value="">Todas as unidades curriculares</option>
            {unidades.map((uc) => (
              <option key={uc.id} value={uc.id}>
                {uc.nome} ({uc.codigo})
              </option>
            ))}
          </select>
        </div>

        <div className="field">
          <label htmlFor="pesquisa-categoria">Categoria (opcional)</label>
          <select
            id="pesquisa-categoria"
            value={categoria}
            onChange={(evento) => alterarCategoria(evento.target.value)}
          >
            <option value="">Todas as categorias</option>
            {Object.entries(CATEGORIAS).map(([valor, nome]) => (
              <option key={valor} value={valor}>
                {nome}
              </option>
            ))}
          </select>
        </div>

        <div className="field uc-select">
          <label htmlFor="pesquisa-ano-letivo">Ano letivo (opcional)</label>
          <select
            id="pesquisa-ano-letivo"
            value={anoLetivo}
            onChange={(evento) => alterarFiltroAnoLetivo(evento.target.value)}
            disabled={anosLoading || anosErro !== null}
          >
            <option value="">Todos os anos letivos</option>
            {anosLetivos.map((ano) => (
              <option key={ano.id} value={`${ano.ano_inicio}/${ano.ano_fim}`}>
                {ano.ano_inicio}/{ano.ano_fim}
              </option>
            ))}
          </select>
        </div>

        <div className="field">
          <label htmlFor="pesquisa-origem">Origem (opcional)</label>
          <select
            id="pesquisa-origem"
            value={origem}
            onChange={(evento) => alterarOrigem(evento.target.value)}
          >
            <option value="">Todas as origens</option>
            <option value="comunidade">Comunidade</option>
            <option value="elearning">eLearning</option>
          </select>
        </div>

        <div className="field">
          <label htmlFor="pesquisa-ordenacao">Ordenar por</label>
          <select
            id="pesquisa-ordenacao"
            value={ordenacao}
            onChange={(evento) =>
              alterarOrdenacao(evento.target.value as 'data' | 'relevancia')
            }
          >
            <option value="data">Data de publicação (mais recentes)</option>
            <option value="relevancia">Relevância</option>
          </select>
        </div>

        {anosLoading && <p>A carregar anos letivos…</p>}
        {anosErro && (
          <p className="status status-error" role="alert">
            {anosErro}
          </p>
        )}

        {unidadesLoading && <p>A carregar unidades curriculares…</p>}
        {unidadesErro && (
          <p className="status status-error" role="alert">
            {unidadesErro}
          </p>
        )}

        {ucId && (
          <button
            type="button"
            className="button"
            onClick={() => alterarFiltro('')}
          >
            Remover filtro
          </button>
        )}

        {categoria && (
          <button
            type="button"
            className="button"
            onClick={() => alterarCategoria('')}
          >
            Remover categoria
          </button>
        )}

        {anoLetivo && (
          <button
            type="button"
            className="button"
            onClick={() => alterarFiltroAnoLetivo('')}
          >
            Remover filtro de ano letivo
          </button>
        )}

        {origem && (
          <button
            type="button"
            className="button"
            onClick={() => alterarOrigem('')}
          >
            Remover origem
          </button>
        )}

        <button type="submit" className="button">
          Pesquisar
        </button>
      </form>

      <section className="subsection" aria-labelledby="pesquisa-resultados">
        <h3 id="pesquisa-resultados">Resultados</h3>

        <div aria-live="polite">
          {!pesquisa && <p>Introduz palavras-chave para pesquisar.</p>}
          {aPesquisar && <p>A pesquisar materiais…</p>}

          {resultadoAtual?.erro && (
            <p className="status status-error" role="alert">
              {resultadoAtual.erro}
            </p>
          )}

          {resultadoAtual?.materiais?.length === 0 && (
            <p>Não foram encontrados materiais para esta pesquisa.</p>
          )}

          {resultadoAtual?.materiais && resultadoAtual.materiais.length > 0 && (
            <>
              <p>{resultadoAtual.materiais.length} resultado(s) apresentado(s).</p>
              <ul className="nav-list">
                {resultadoAtual.materiais.map((material) => {
                  const uc = unidades.find((item) => item.id === material.uc_id)

                  return (
                    <li key={material.id} className="material-item">
                      <strong>{material.titulo}</strong>
                      {material.descricao && <p>{material.descricao}</p>}
                      <p className="material-meta">
                        {CATEGORIAS[material.categoria] ?? material.categoria}
                        {uc && ` · ${uc.nome}`}
                        {material.ano_letivo && ` · ${material.ano_letivo}`}
                        {' · '}publicado a {formatarData(material.publicado_em)}
                      </p>
                    </li>
                  )
                })}
              </ul>
            </>
          )}
        </div>
      </section>
    </section>
  )
}
