import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { CadeirasCarrossel } from './CadeirasCarrossel'

const LEI = { id: 'c1', codigo: 'LEI', nome: 'Licenciatura em Engenharia Informática' }
const LECI = { id: 'c2', codigo: 'LECI', nome: 'Licenciatura em Engenharia de Computadores e Informática' }
const AC1 = { id: 'uc3', codigo: 'AC1', nome: 'Arquitetura de Computadores I', curso_id: 'c2' }
const AED = { id: 'uc1', codigo: 'AED', nome: 'Algoritmos e Estruturas de Dados', curso_id: 'c1' }
const SEM_CURSO = { id: 'uc2', codigo: 'X', nome: 'UC sem curso', curso_id: null }

function json(body: unknown): Response {
  return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
}

describe('CadeirasCarrossel', () => {
  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
  })

  it('mostra as cadeiras num carrossel e abre a escolhida no seu curso', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => (String(input).endsWith('/cursos') ? json([LEI]) : json([AED, SEM_CURSO]))),
    )
    const onAbrirUc = vi.fn()
    render(<CadeirasCarrossel onAbrirUc={onAbrirUc} />)

    const cadeiras = await screen.findByRole('region', { name: 'Cadeiras' })
    // Uma UC sem curso não tem para onde levar, por isso não aparece no carrossel.
    expect(within(cadeiras).queryByText('UC sem curso')).not.toBeInTheDocument()

    fireEvent.click(within(cadeiras).getByRole('button', { name: /Algoritmos e Estruturas de Dados/ }))
    expect(onAbrirUc).toHaveBeenCalledWith(AED, LEI)
  })

  it('não mostra nada quando ainda não há cadeiras', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => json([])))
    const { container } = render(<CadeirasCarrossel onAbrirUc={vi.fn()} />)

    await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(2))
    expect(container).toBeEmptyDOMElement()
  })

  it('filtra as cadeiras pelo curso escolhido', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => (String(input).endsWith('/cursos') ? json([LEI, LECI]) : json([AED, AC1]))),
    )
    render(<CadeirasCarrossel onAbrirUc={vi.fn()} />)

    const filtro = await screen.findByRole('group', { name: 'Filtrar cadeiras por curso' })
    expect(within(filtro).getByRole('button', { name: 'Todas' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: /Arquitetura de Computadores I/ })).toBeInTheDocument()

    fireEvent.click(within(filtro).getByRole('button', { name: 'LEI' }))

    expect(within(filtro).getByRole('button', { name: 'LEI' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: /Algoritmos e Estruturas de Dados/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Arquitetura de Computadores I/ })).not.toBeInTheDocument()
  })
})
