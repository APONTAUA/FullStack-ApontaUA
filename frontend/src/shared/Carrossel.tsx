import { useCallback, useEffect, useRef, useState, type PointerEvent, type ReactNode } from 'react'

type Props = {
  id: string
  titulo: string
  descricao?: string
  /** Avança sozinho de tempos a tempos (pára com o rato por cima, com foco ou se o utilizador pausar). */
  autoplay?: boolean
  intervaloMs?: number
  /** Conteúdo extra por baixo do título, por exemplo filtros. */
  filtros?: ReactNode
  /** Quando muda (por exemplo, ao mudar um filtro), o carrossel volta ao início. */
  reiniciarCom?: string
  children: ReactNode
}

function prefereMenosMovimento(): boolean {
  return typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches === true
}

/**
 * Carrossel horizontal acessível. Desliza com o dedo, a roda do rato, arrastando com o rato,
 * com as setas ou com os pontos de página. Os filhos devem ser elementos <li>.
 * O avanço automático respeita o WCAG 2.2.2: há botão de pausa e pára com rato ou foco.
 */
export function Carrossel({ id, titulo, descricao, autoplay = false, intervaloMs = 5000, filtros, reiniciarCom, children }: Props) {
  const pista = useRef<HTMLUListElement>(null)
  const arrasto = useRef<{ x: number; scroll: number; moveu: boolean } | null>(null)
  const [pagina, setPagina] = useState(0)
  const [totalPaginas, setTotalPaginas] = useState(1)
  const [pausado, setPausado] = useState(false)
  const [emUso, setEmUso] = useState(false)
  const [aArrastar, setAArrastar] = useState(false)
  const [semMovimento] = useState(prefereMenosMovimento)

  const medir = useCallback(() => {
    const el = pista.current
    if (!el || el.clientWidth === 0) return
    const total = Math.max(1, Math.ceil((el.scrollWidth - 4) / el.clientWidth))
    const noFim = el.scrollLeft + el.clientWidth >= el.scrollWidth - 4
    setTotalPaginas(total)
    setPagina(noFim ? total - 1 : Math.min(total - 1, Math.round(el.scrollLeft / el.clientWidth)))
  }, [])

  useEffect(() => {
    medir()
    window.addEventListener('resize', medir)
    return () => window.removeEventListener('resize', medir)
  }, [medir, children])

  useEffect(() => {
    pista.current?.scrollTo?.({ left: 0 })
  }, [reiniciarCom])

  const irPara = useCallback((destino: number) => {
    const el = pista.current
    if (!el) return
    el.scrollTo?.({ left: destino * el.clientWidth, behavior: 'smooth' })
  }, [])

  const ativo = autoplay && !pausado && !emUso && !semMovimento && totalPaginas > 1

  useEffect(() => {
    if (!ativo) return
    const temporizador = window.setInterval(() => {
      irPara(pagina + 1 >= totalPaginas ? 0 : pagina + 1)
    }, intervaloMs)
    return () => window.clearInterval(temporizador)
  }, [ativo, pagina, totalPaginas, intervaloMs, irPara])

  // Arrastar com o rato (no ecrã tátil o scroll nativo já faz isto).
  function comecarArrasto(evento: PointerEvent<HTMLUListElement>) {
    if (evento.pointerType !== 'mouse' || !pista.current) return
    arrasto.current = { x: evento.clientX, scroll: pista.current.scrollLeft, moveu: false }
  }

  function arrastar(evento: PointerEvent<HTMLUListElement>) {
    const estado = arrasto.current
    if (!estado || !pista.current) return
    const dx = evento.clientX - estado.x
    if (!estado.moveu && Math.abs(dx) > 5) {
      estado.moveu = true
      setAArrastar(true)
      pista.current.setPointerCapture?.(evento.pointerId)
    }
    if (estado.moveu) pista.current.scrollLeft = estado.scroll - dx
  }

  function terminarArrasto() {
    if (arrasto.current?.moveu) {
      setAArrastar(false)
      // Deixa o snap acertar no cartão mais próximo depois de largar.
      requestAnimationFrame(() => irPara(Math.round((pista.current?.scrollLeft ?? 0) / (pista.current?.clientWidth || 1))))
    }
    window.setTimeout(() => {
      arrasto.current = null
    })
  }

  return (
    <section
      className="carrossel"
      aria-labelledby={id}
      aria-roledescription="carrossel"
      onMouseEnter={() => setEmUso(true)}
      onMouseLeave={() => setEmUso(false)}
      onFocus={() => setEmUso(true)}
      onBlur={(evento) => {
        if (!evento.currentTarget.contains(evento.relatedTarget as Node | null)) setEmUso(false)
      }}
    >
      <div className="carrossel-cabecalho">
        <div>
          <h3 id={id}>{titulo}</h3>
          {descricao && <p>{descricao}</p>}
        </div>
        <div className="carrossel-controlos">
          {autoplay && !semMovimento && totalPaginas > 1 && (
            <button
              type="button"
              className="carrossel-botao"
              aria-pressed={pausado}
              aria-label={pausado ? `Retomar avanço automático: ${titulo}` : `Pausar avanço automático: ${titulo}`}
              onClick={() => setPausado((valor) => !valor)}
            >
              {pausado ? '▶' : '❚❚'}
            </button>
          )}
          <button
            type="button"
            className="carrossel-botao"
            aria-label={`Anterior: ${titulo}`}
            disabled={pagina === 0}
            onClick={() => irPara(pagina - 1)}
          >
            ←
          </button>
          <button
            type="button"
            className="carrossel-botao"
            aria-label={`Seguinte: ${titulo}`}
            disabled={pagina >= totalPaginas - 1}
            onClick={() => irPara(pagina + 1)}
          >
            →
          </button>
        </div>
      </div>
      {filtros}

      <ul
        ref={pista}
        className={`carrossel-pista${aArrastar ? ' a-arrastar' : ''}`}
        onScroll={medir}
        onPointerDown={comecarArrasto}
        onPointerMove={arrastar}
        onPointerUp={terminarArrasto}
        onPointerCancel={terminarArrasto}
        onClickCapture={(evento) => {
          // Um arrasto não deve abrir o cartão onde o rato foi largado.
          if (arrasto.current?.moveu) {
            evento.preventDefault()
            evento.stopPropagation()
          }
        }}
      >
        {children}
      </ul>

      {totalPaginas > 1 && (
        <div className="carrossel-pontos">
          {Array.from({ length: totalPaginas }, (_, indice) => (
            <button
              key={indice}
              type="button"
              className="carrossel-ponto"
              aria-label={`Página ${indice + 1} de ${totalPaginas}: ${titulo}`}
              aria-current={indice === pagina ? 'true' : undefined}
              onClick={() => irPara(indice)}
            >
              {indice === pagina && ativo && (
                <span key={pagina} className="carrossel-progresso" style={{ animationDuration: `${intervaloMs}ms` }} />
              )}
            </button>
          ))}
        </div>
      )}
    </section>
  )
}
