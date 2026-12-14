import { useEffect, useMemo, useState, type CSSProperties } from 'react'

import { Carrossel } from '../../shared/Carrossel'
import { listCursos, listUnidadesCurriculares, type Curso, type UnidadeCurricular } from '../academic-structure/api'

type Props = {
  onAbrirUc: (uc: UnidadeCurricular, curso: Curso) => void
  /** Página onde o carrossel aparece; muda as cores e o texto de apoio. */
  area?: 'professores' | 'comunidade'
}

const PALETA = ['lima', 'lilas', 'pessego', 'azul', 'rosa']

const TEXTOS = {
  professores: 'Salta para os materiais oficiais de uma cadeira.',
  comunidade: 'Salta para as notas dos colegas de uma cadeira.',
}

/**
 * Atalho das páginas de materiais: as cadeiras de todos os cursos num carrossel, com filtro por
 * curso, para saltar diretamente para os tópicos sem passar pela lista de cursos.
 */
export function CadeirasCarrossel({ onAbrirUc, area }: Props) {
  const [dados, setDados] = useState<{ cursos: Curso[]; unidades: UnidadeCurricular[] }>({ cursos: [], unidades: [] })
  const [cursoFiltro, setCursoFiltro] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    Promise.all([listCursos(), listUnidadesCurriculares()])
      .then(([cursos, unidades]) => {
        if (active) setDados({ cursos, unidades })
      })
      .catch(() => {
        // Sem dados, o atalho simplesmente não aparece; a navegação mostra o erro.
      })
    return () => {
      active = false
    }
  }, [])

  const cursoPorId = useMemo(() => new Map(dados.cursos.map((curso) => [curso.id, curso])), [dados.cursos])
  const comCurso = dados.unidades.filter((uc) => uc.curso_id && cursoPorId.has(uc.curso_id))
  const cursosComUcs = dados.cursos.filter((curso) => comCurso.some((uc) => uc.curso_id === curso.id))
  const unidades = cursoFiltro ? comCurso.filter((uc) => uc.curso_id === cursoFiltro) : comCurso

  if (comCurso.length === 0) return null

  const filtros = cursosComUcs.length > 1 && (
    <div className="chips" role="group" aria-label="Filtrar cadeiras por curso">
      <button type="button" className="chip" aria-pressed={cursoFiltro === null} onClick={() => setCursoFiltro(null)}>
        Todas
      </button>
      {cursosComUcs.map((curso) => (
        <button
          key={curso.id}
          type="button"
          className="chip"
          aria-pressed={cursoFiltro === curso.id}
          title={curso.nome}
          onClick={() => setCursoFiltro(curso.id)}
        >
          {curso.codigo}
        </button>
      ))}
    </div>
  )

  return (
    <div className={`cadeiras${area ? ` cadeiras-${area}` : ''}`}>
      <Carrossel
        id="carrossel-ucs"
        titulo="Cadeiras"
        descricao={area && TEXTOS[area]}
        filtros={filtros}
        reiniciarCom={cursoFiltro ?? 'todas'}
        autoplay
      >
        {unidades.map((uc, index) => {
          const curso = cursoPorId.get(uc.curso_id!)!
          return (
            // A key inclui o filtro para os cartões voltarem a entrar com animação ao mudar de curso.
            <li
              key={`${cursoFiltro ?? 'todas'}-${uc.id}`}
              className="carrossel-item carrossel-item-estreito"
              style={{ '--i': Math.min(index, 8) } as CSSProperties}
            >
              <button
                type="button"
                className={`cartao-uc tom-${PALETA[index % PALETA.length]}`}
                data-codigo={uc.codigo}
                onClick={() => onAbrirUc(uc, curso)}
              >
                <span className="cartao-codigo">{uc.codigo}</span>
                <strong>{uc.nome}</strong>
                <span className="cartao-uc-rodape">
                  <span className="cartao-curso-nome">{curso.codigo}</span>
                  <span className="cartao-uc-seta" aria-hidden="true">
                    →
                  </span>
                </span>
              </button>
            </li>
          )
        })}
      </Carrossel>
    </div>
  )
}
