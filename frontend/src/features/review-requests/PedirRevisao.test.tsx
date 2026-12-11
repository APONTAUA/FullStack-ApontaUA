import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { PedirRevisao } from './PedirRevisao'

const MATERIAL = '11111111-1111-4111-8111-111111111111'
const fetchMock = vi.fn()

function resposta(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function abrir() {
  render(<PedirRevisao materialId={MATERIAL} materialTitulo="Resumo de requisitos" />)
  fireEvent.click(screen.getByRole('button', { name: 'Pedir revisão' }))
}

describe('PedirRevisao', () => {
  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
  })

  it('abre o formulário e exige o motivo', () => {
    abrir()

    expect(screen.getByRole('button', { name: 'Pedir revisão' })).toHaveAttribute('aria-expanded', 'true')
    fireEvent.click(screen.getByRole('button', { name: 'Enviar pedido' }))

    expect(screen.getByText('Indica o que deve ser melhorado neste material.')).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('envia o pedido e confirma o envio', async () => {
    fetchMock.mockResolvedValue(resposta(201, { id: 'x' }))
    abrir()
    fireEvent.change(screen.getByLabelText('O que deve ser melhorado'), {
      target: { value: 'O exemplo do capítulo 2 tem um erro.' },
    })

    fireEvent.click(screen.getByRole('button', { name: 'Enviar pedido' }))

    expect(await screen.findByText(/Pedido de revisão enviado/)).toBeInTheDocument()
    const [url, opcoes] = fetchMock.mock.calls[0]
    expect(url).toContain(`/materiais/${MATERIAL}/pedidos-revisao`)
    expect(JSON.parse(opcoes.body)).toEqual({ motivo: 'O exemplo do capítulo 2 tem um erro.' })
  })

  it('mostra o erro quando o material é da própria pessoa', async () => {
    fetchMock.mockResolvedValue(resposta(403, { detail: 'You cannot request a review of your own material.' }))
    abrir()
    fireEvent.change(screen.getByLabelText('O que deve ser melhorado'), { target: { value: 'Corrigir.' } })

    fireEvent.click(screen.getByRole('button', { name: 'Enviar pedido' }))

    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent('Não podes pedir a revisão de um material teu.'),
    )
  })
})