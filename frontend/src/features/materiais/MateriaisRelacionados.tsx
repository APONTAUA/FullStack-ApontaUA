import { useEffect, useState } from 'react'
import { BotaoDescarregar } from './BotaoDescarregar'
import {
  consultarMaterial,
  listarMateriaisRelacionados,
  type MaterialDetalhe,
  type MaterialRelacionado,
} from './api'

type Resultado = {
  id: string
  detalhe?: MaterialDetalhe
  relacionados?: MaterialRelacionado[]
  erro?: string
}

export function MateriaisRelacionados({ materialId }: { materialId: string }) {
  const [selecionadoId, setSelecionadoId] = useState(materialId)
  const [resultado, setResultado] = useState<Resultado | null>(null)

  useEffect(() => {
    let ativo = true

    Promise.all([
      consultarMaterial(selecionadoId),
      listarMateriaisRelacionados(selecionadoId),
    ])
      .then(([detalhe, relacionados]) => {
        if (ativo) setResultado({ id: selecionadoId, detalhe, relacionados })
      })
      .catch(() => {
        if (ativo) {
          setResultado({
            id: selecionadoId,
            erro: 'Não foi possível carregar os materiais relacionados.',
          })
        }
      })

    return () => {
      ativo = false
    }
  }, [selecionadoId])

  const atual = resultado?.id === selecionadoId ? resultado : null

  return (
    <section className="subsection" aria-label="Materiais relacionados">
      {selecionadoId !== materialId && (
        <button
          type="button"
          className="button-link"
          onClick={() => setSelecionadoId(materialId)}
        >
          Voltar ao material inicial
        </button>
      )}

      {!atual && <p>A carregar os detalhes do material…</p>}

      {atual?.erro && <p role="alert">{atual.erro}</p>}

      {atual?.detalhe && atual.relacionados && (
        <>
          <h4>Detalhes: {atual.detalhe.titulo}</h4>
          {atual.detalhe.descricao && <p>{atual.detalhe.descricao}</p>}
          <p>
            Categoria: {atual.detalhe.categoria}
            {atual.detalhe.ano_letivo &&
              ` · Ano letivo: ${atual.detalhe.ano_letivo}`}
          </p>
          <p>
            Ficheiro: {atual.detalhe.versao_atual.ficheiro.nome_original}
          </p>

          <BotaoDescarregar
            materialId={atual.detalhe.id}
            titulo={atual.detalhe.titulo}
            nomeFicheiro={atual.detalhe.versao_atual.ficheiro.nome_original}
          />

          <h4>Materiais relacionados</h4>

          {atual.relacionados.length === 0 ? (
            <p>Não existem materiais relacionados.</p>
          ) : (
            <ul className="nav-list">
              {atual.relacionados.map((material) => (
                <li key={material.id}>
                  <button
                    type="button"
                    className="nav-item"
                    onClick={() => setSelecionadoId(material.id)}
                  >
                    <strong>{material.titulo}</strong>
                    <span>{material.categoria}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  )
}
