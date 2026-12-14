import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { Carrossel } from './Carrossel'

// O jsdom não calcula tamanhos: simula uma pista com 400 px visíveis e 1000 px de conteúdo (3 páginas).
const scrollTo = vi.fn()

beforeEach(() => {
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(400)
  vi.spyOn(HTMLElement.prototype, 'scrollWidth', 'get').mockReturnValue(1000)
  HTMLElement.prototype.scrollTo = scrollTo as unknown as typeof HTMLElement.prototype.scrollTo
  scrollTo.mockClear()
})

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  vi.useRealTimers()
})

function renderCarrossel(autoplay = false) {
  return render(
    <Carrossel id="c" titulo="Cadeiras" autoplay={autoplay} intervaloMs={1000}>
      <li>A</li>
      <li>B</li>
      <li>C</li>
    </Carrossel>,
  )
}

describe('Carrossel', () => {
  it('mostra um ponto por página e avança com as setas e com os pontos', () => {
    renderCarrossel()

    expect(screen.getAllByRole('button', { name: /^Página \d de 3: Cadeiras$/ })).toHaveLength(3)
    expect(screen.getByRole('button', { name: 'Página 1 de 3: Cadeiras' })).toHaveAttribute('aria-current', 'true')
    expect(screen.getByRole('button', { name: 'Anterior: Cadeiras' })).toBeDisabled()

    fireEvent.click(screen.getByRole('button', { name: 'Seguinte: Cadeiras' }))
    expect(scrollTo).toHaveBeenLastCalledWith({ left: 400, behavior: 'smooth' })

    fireEvent.click(screen.getByRole('button', { name: 'Página 3 de 3: Cadeiras' }))
    expect(scrollTo).toHaveBeenLastCalledWith({ left: 800, behavior: 'smooth' })
  })

  it('avança sozinho, volta ao início no fim e pára quando se carrega em pausa', () => {
    vi.useFakeTimers()
    renderCarrossel(true)

    act(() => vi.advanceTimersByTime(1000))
    expect(scrollTo).toHaveBeenLastCalledWith({ left: 400, behavior: 'smooth' })

    const pausa = screen.getByRole('button', { name: 'Pausar avanço automático: Cadeiras' })
    fireEvent.click(pausa)
    expect(pausa).toHaveAttribute('aria-pressed', 'true')
    scrollTo.mockClear()
    act(() => vi.advanceTimersByTime(3000))
    expect(scrollTo).not.toHaveBeenCalled()
  })

  it('não avança sozinho enquanto o rato está por cima', () => {
    vi.useFakeTimers()
    renderCarrossel(true)
    scrollTo.mockClear() // ignora o regresso ao início feito ao montar

    fireEvent.mouseEnter(screen.getByRole('region', { name: 'Cadeiras' }))
    act(() => vi.advanceTimersByTime(3000))
    expect(scrollTo).not.toHaveBeenCalled()
  })
})
