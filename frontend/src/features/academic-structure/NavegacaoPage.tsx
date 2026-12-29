import { useEffect, useRef, useState } from 'react'

import { ApiError } from '../../services/api/client'
import { BotaoDescarregar } from '../materiais/BotaoDescarregar'
import { GerirMaterial } from '../materiais/GerirMaterial'
import { MateriaisRelacionados } from '../materiais/MateriaisRelacionados'
import { PublicarMaterialForm } from '../materiais/PublicarMaterialForm'
import {
  listAnosLetivos,
  listCursos,
  listMateriaisDoTopico,
  listSemestres,
  listTopicos,
  listUnidadesDoCurso,
  type AnoLetivo,
  type Curso,
  type MaterialResumo,
  type Semestre,
  type Topico,
  type UnidadeCurricular,
} from './api'
import { SugerirAlteracao } from '../suggestions/SugerirAlteracao'
import { PedirRevisao } from '../review-requests/PedirRevisao'
import { EditarMetadadosMaterialForm } from '../materiais/EditarMetadadosMaterialForm'
import type { CategoriaMaterial } from '../materiais/api'

type Carregamento<T> = { data: T; loading: boolean; error: string | null }

const CATEGORIAS: Record<string, string> = {
  apontamentos: 'Apontamentos',
  apresentacao: 'Apresentação',
  exercicios: 'Exercícios',
  exame: 'Exame',
  solucoes: 'Soluções',
  outro: 'Outro',
}

function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'Tens de iniciar sessão para navegar na estrutura académica.'
    if (error.status === 404) return 'Este elemento já não existe. Volta atrás e escolhe outro.'
  }
  return 'Não foi possível contactar o servidor. Tenta novamente.'
}

type Resultado<T> = { chave: string; data?: T; error?: string }

/**
 * Carrega dados sempre que `chave` muda; uma chave nula significa «nada para carregar».
 * O resultado guarda a chave a que pertence, por isso dados de um pedido antigo nunca aparecem.
 */
function useCarregar<T>(chave: string | null, carregar: () => Promise<T[]>): Carregamento<T[]> {
  const [resultado, setResultado] = useState<Resultado<T[]> | null>(null)
  const carregarRef = useRef(carregar)

  useEffect(() => {
    carregarRef.current = carregar
  })

  useEffect(() => {
    if (chave === null) return
    let active = true
    carregarRef
      .current()
      .then((data) => {
        if (active) setResultado({ chave, data })
      })
      .catch((error: unknown) => {
        if (active) setResultado({ chave, error: describeError(error) })
      })
    return () => {
      active = false
    }
  }, [chave])

  if (chave === null) return { data: [], loading: false, error: null }
  if (resultado?.chave !== chave) return { data: [], loading: true, error: null }
  return { data: resultado.data ?? [], loading: false, error: resultado.error ?? null }
}

function formatarData(iso: string): string {
  return new Date(iso).toLocaleDateString('pt-PT', { day: 'numeric', month: 'long', year: 'numeric' })
}

function focusLater(elementId: string) {
  requestAnimationFrame(() => document.getElementById(elementId)?.focus())
}

function Estado({ carregamento, aCarregar, vazio }: { carregamento: Carregamento<unknown[]>; aCarregar: string; vazio: string }) {
  if (carregamento.loading) return <p>{aCarregar}</p>
  if (carregamento.error)
    return (
      <div className="status status-error" role="alert">
        {carregamento.error}
      </div>
    )
  if (carregamento.data.length === 0) return <p>{vazio}</p>
  return null
}

/** US-021 — navegação curso → unidade curricular → tópico → notas de estudo (RN-031, RN-034). */
export function NavegacaoPage() {
  const [curso, setCurso] = useState<Curso | null>(null)
  const [anoId, setAnoId] = useState('')
  const [semestreId, setSemestreId] = useState('')
  const [uc, setUc] = useState<UnidadeCurricular | null>(null)
  const [topico, setTopico] = useState<Topico | null>(null)
  const [materialEmEdicao, setMaterialEmEdicao] = useState<MaterialResumo | null>(null)
  const [materialSelecionadoId, setMaterialSelecionadoId] = useState<string | null>(null)
  const [refreshMateriais, setRefreshMateriais] = useState(0)
  const [avisoGestao, setAvisoGestao] = useState<string | null>(null)

  const cursos = useCarregar<Curso>('cursos', listCursos)
  const anos = useCarregar<AnoLetivo>(curso ? 'anos' : null, listAnosLetivos)
  const semestres = useCarregar<Semestre>(anoId || null, () => listSemestres(anoId))
  const unidades = useCarregar<UnidadeCurricular>(
    curso ? `${curso.id}:${anoId}:${semestreId}` : null,
    () => listUnidadesDoCurso(curso!.id, anoId || undefined, semestreId || undefined),
  )
  const topicos = useCarregar<Topico>(uc?.id ?? null, () => listTopicos(uc!.id))
  const materiais = useCarregar<MaterialResumo>(
    topico ? `${topico.id}:${refreshMateriais}` : null,
    () => listMateriaisDoTopico(topico!.id),
  )

  function irParaCursos() {
    setCurso(null)
    setAnoId('')
    setSemestreId('')
    setUc(null)
    setTopico(null)
    focusLater('navegacao-titulo-nivel')
  }

  function irParaCurso(next: Curso) {
    setCurso(next)
    setUc(null)
    setTopico(null)
    focusLater('navegacao-titulo-nivel')
  }

  function irParaUc(next: UnidadeCurricular | null) {
    setUc(next)
    setTopico(null)
    focusLater('navegacao-titulo-nivel')
  }

  function irParaTopico(next: Topico) {
    setTopico(next)
    setMaterialEmEdicao(null)
    setMaterialSelecionadoId(null)
    setAvisoGestao(null)
    focusLater('navegacao-titulo-nivel')
  }

  /** US-031 — a mensagem fica aqui porque o cartão é recriado (ou desaparece) com a recarga. */
  function materialGerido(aviso: string) {
    setAvisoGestao(aviso)
    setRefreshMateriais((version) => version + 1)
    focusLater('navegacao-titulo-nivel')
  }

  function escolherAno(next: string) {
    setAnoId(next)
    setSemestreId('')
  }

  const percurso: { label: string; onClick?: () => void }[] = [{ label: 'Cursos', onClick: curso ? irParaCursos : undefined }]
  if (curso) percurso.push({ label: curso.nome, onClick: uc ? () => irParaUc(null) : undefined })
  if (uc) percurso.push({ label: uc.nome, onClick: topico ? () => irParaUc(uc) : undefined })
  if (topico) percurso.push({ label: topico.nome })

  return (
    <section aria-labelledby="navegacao-titulo" className="card">
      <h2 id="navegacao-titulo">Navegar</h2>
      <p className="section-intro">
        Explora os cursos, as unidades curriculares e os tópicos para encontrares as notas de estudo.
      </p>

      <nav aria-label="Percurso" className="breadcrumb">
        <ol>
          {percurso.map((passo, index) => (
            <li key={`${index}-${passo.label}`}>
              {passo.onClick ? (
                <button type="button" className="button-link" onClick={passo.onClick}>
                  {passo.label}
                </button>
              ) : (
                <span aria-current="location">{passo.label}</span>
              )}
            </li>
          ))}
        </ol>
      </nav>

      {!curso && (
        <section aria-labelledby="navegacao-titulo-nivel" className="subsection">
          <h3 id="navegacao-titulo-nivel" tabIndex={-1}>
            Cursos
          </h3>
          <Estado carregamento={cursos} aCarregar="A carregar os cursos…" vazio="Ainda não há cursos registados." />
          {cursos.data.length > 0 && (
            <ul className="nav-list">
              {cursos.data.map((item) => (
                <li key={item.id}>
                  <button type="button" className="nav-item" onClick={() => irParaCurso(item)}>
                    <strong>{item.nome}</strong>
                    <span>{item.codigo}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {curso && !uc && (
        <section aria-labelledby="navegacao-titulo-nivel" className="subsection">
          <h3 id="navegacao-titulo-nivel" tabIndex={-1}>
            Unidades curriculares de {curso.nome}
          </h3>

          <fieldset className="period-filter">
            <legend>Filtrar por período (opcional)</legend>
            <div className="field uc-select">
              <label htmlFor="navegacao-ano">Ano letivo</label>
              <select id="navegacao-ano" value={anoId} onChange={(event) => escolherAno(event.target.value)}>
                <option value="">Todos os anos letivos</option>
                {anos.data.map((ano) => (
                  <option key={ano.id} value={ano.id}>
                    {ano.ano_inicio}/{ano.ano_fim}
                  </option>
                ))}
              </select>
            </div>
            <div className="field uc-select">
              <label htmlFor="navegacao-semestre">Semestre</label>
              <select
                id="navegacao-semestre"
                value={semestreId}
                disabled={!anoId}
                onChange={(event) => setSemestreId(event.target.value)}
              >
                <option value="">Todos os semestres</option>
                {semestres.data.map((semestre) => (
                  <option key={semestre.id} value={semestre.id}>
                    {semestre.numero}.º semestre
                  </option>
                ))}
              </select>
            </div>
          </fieldset>

          <Estado
            carregamento={unidades}
            aCarregar="A carregar as unidades curriculares…"
            vazio={
              semestreId
                ? 'Este curso não tem unidades curriculares neste semestre.'
                : 'Este curso ainda não tem unidades curriculares.'
            }
          />
          {unidades.data.length > 0 && (
            <ul className="nav-list">
              {unidades.data.map((item) => (
                <li key={item.id}>
                  <button type="button" className="nav-item" onClick={() => irParaUc(item)}>
                    <strong>{item.nome}</strong>
                    <span>{item.codigo}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {uc && !topico && (
        <section aria-labelledby="navegacao-titulo-nivel" className="subsection">
          <h3 id="navegacao-titulo-nivel" tabIndex={-1}>
            Tópicos de {uc.nome}
          </h3>
          <Estado
            carregamento={topicos}
            aCarregar="A carregar os tópicos…"
            vazio="Esta unidade curricular ainda não tem tópicos."
          />
          {topicos.data.length > 0 && (
            <ol className="nav-list">
              {topicos.data.map((item) => (
                <li key={item.id}>
                  <button type="button" className="nav-item" onClick={() => irParaTopico(item)}>
                    <strong>{item.nome}</strong>
                    {item.descricao && <span>{item.descricao}</span>}
                  </button>
                </li>
              ))}
            </ol>
          )}
        </section>
      )}

      {topico && (
        <section aria-labelledby="navegacao-titulo-nivel" className="subsection">
          <h3 id="navegacao-titulo-nivel" tabIndex={-1}>
            Notas de estudo de {topico.nome}
          </h3>
          <Estado
            carregamento={materiais}
            aCarregar="A carregar as notas de estudo…"
            vazio="Este tópico ainda não tem notas de estudo publicadas."
          />
          {avisoGestao && (
            <p className="status status-success" role="status">
              {avisoGestao}
            </p>
          )}
          {materialEmEdicao && (
            <div>
              <EditarMetadadosMaterialForm
                key={materialEmEdicao.id}
                material={{
                  id: materialEmEdicao.id,
                  titulo: materialEmEdicao.titulo,
                  descricao: materialEmEdicao.descricao,
                  categoria: materialEmEdicao.categoria as CategoriaMaterial,
                  ano_letivo: materialEmEdicao.ano_letivo,
                }}
                onUpdated={() => {
                  setRefreshMateriais((version) => version + 1)
                }}
              />
              <button type="button" className="button-link" onClick={() => setMaterialEmEdicao(null)}>
                Cancelar edição
              </button>
            </div>
          )}
          {materiais.data.length > 0 && (
            <ul className="nav-list">
              {materiais.data.map((material) => (
                <li key={material.id} className="material-item">
                  <strong>{material.titulo}</strong>
                  {material.descricao && <p>{material.descricao}</p>}
                  <p className="material-meta">
                    {CATEGORIAS[material.categoria] ?? material.categoria}
                    {material.ano_letivo && ` · ${material.ano_letivo}`} · publicado a{' '}
                    {formatarData(material.publicado_em)} · versão {material.versao_atual.numero} (
                    {material.versao_atual.ficheiro.nome_original})
                  </p>
                  <div className="row-actions">
                    <BotaoDescarregar
                      materialId={material.id}
                      titulo={material.titulo}
                      nomeFicheiro={material.versao_atual.ficheiro.nome_original}
                    />
                    <button
                      type="button"
                      className="button-link"
                      aria-expanded={materialSelecionadoId === material.id}
                      onClick={() =>
                        setMaterialSelecionadoId((atual) =>
                          atual === material.id ? null : material.id,
                        )
                      }
                    >
                      {materialSelecionadoId === material.id
                        ? 'Ocultar relacionados'
                        : 'Ver relacionados'}
                    </button>
                    {material.pode_editar_metadados && (
                      <button
                        type="button"
                        className="button-link"
                        onClick={() => setMaterialEmEdicao(material)}
                      >
                        Editar metadados
                      </button>
                    )}
                    {material.pode_gerir && (
                      <GerirMaterial
                        material={material}
                        onNovaVersao={({ titulo, versao_atual }) =>
                          materialGerido(`A versão ${versao_atual.numero} de “${titulo}” foi publicada.`)
                        }
                        onRemovido={() => {
                          if (materialEmEdicao?.id === material.id) setMaterialEmEdicao(null)
                          materialGerido(`O material “${material.titulo}” foi removido.`)
                        }}
                      />
                    )}
                    {material.pode_sugerir && (
                      <>
                        <SugerirAlteracao
                          materialId={material.id}
                          materialTitulo={material.titulo}
                        />
                        <PedirRevisao
                          materialId={material.id}
                          materialTitulo={material.titulo}
                        />
                      </>
                    )}
                  </div>
                  {materialSelecionadoId === material.id && (
                    <MateriaisRelacionados
                      key={material.id}
                      materialId={material.id}
                    />
                  )}
                </li>
              ))}
            </ul>
          )}
          <PublicarMaterialForm
            key={topico.id}
            ucId={topico.uc_id}
            topicoId={topico.id}
            onPublished={() => setRefreshMateriais((version) => version + 1)}
          />
        </section>
      )}
    </section>
  )
}
