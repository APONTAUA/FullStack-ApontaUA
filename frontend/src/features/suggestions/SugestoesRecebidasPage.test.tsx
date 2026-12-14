import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { SugestoesRecebidasPage } from './SugestoesRecebidasPage'

const fetchMock = vi.fn()

const SUGESTAO = {
  id: '22222222-2222-4222-8222-222222222222',
  material_id: '11111111-1111-4111-8111-111111111111',
  autor_id: '33333333-3333-4333-8333-333333333333',
  titulo: 'Corrigir a definição',
  descricao: 'A definição de RNF está incompleta.',
  estado: 'pendente',
  submetida_em: '2026-05-01T10:00:00Z',
  decidida_em: null,
  anexo: null,
  material_titulo: 'Resumo de requisitos',
}

function resposta(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

describe('SugestoesRecebidasPage', () => {
  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
  })

  it('mostra as sugestões recebidas', async () => {
    fetchMock.mockResolvedValue(resposta(200, [SUGESTAO]))

    render(<SugestoesRecebidasPage />)

    expect(await screen.findByText('Corrigir a definição')).toBeInTheDocument()
    expect(screen.getByText(/Resumo de requisitos/)).toBeInTheDocument()
    expect(screen.getByText('Pendente')).toBeInTheDocument()
  })

  it('mostra a mensagem de lista vazia', async () => {
    fetchMock.mockResolvedValue(resposta(200, []))

    render(<SugestoesRecebidasPage />)

    expect(await screen.findByText('Ainda não recebeste sugestões.')).toBeInTheDocument()
  })

  it('aceita a sugestão depois de confirmar', async () => {
    fetchMock
      .mockResolvedValueOnce(resposta(200, [SUGESTAO]))
      .mockResolvedValueOnce(resposta(200, { ...SUGESTAO, estado: 'aceite', decidida_em: '2026-05-02T10:00:00Z' }))
    render(<SugestoesRecebidasPage />)

    fireEvent.click(await screen.findByRole('button', { name: 'Aceitar a sugestão Corrigir a definição' }))
    fireEvent.click(screen.getByRole('button', { name: 'Confirmar aceitação' }))

    expect(await screen.findByText('Aceite')).toBeInTheDocument()
    const [url, opcoes] = fetchMock.mock.calls[1]
    expect(url).toContain(`/sugestoes/${SUGESTAO.id}/decisao`)
    expect(opcoes.method).toBe('PATCH')
    expect(opcoes.body).toBe(JSON.stringify({ decisao: 'aceite' }))
    expect(screen.queryByRole('button', { name: /Aceitar a sugestão/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Rejeitar a sugestão/ })).not.toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('aceite')
  })

  it('não faz nenhum pedido se a confirmação for cancelada', async () => {
    fetchMock.mockResolvedValue(resposta(200, [SUGESTAO]))
    render(<SugestoesRecebidasPage />)

    fireEvent.click(await screen.findByRole('button', { name: 'Rejeitar a sugestão Corrigir a definição' }))
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }))

    expect(screen.getByRole('button', { name: 'Aceitar a sugestão Corrigir a definição' })).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('mostra o erro quando a sugestão já foi decidida', async () => {
    fetchMock
      .mockResolvedValueOnce(resposta(200, [SUGESTAO]))
      .mockResolvedValueOnce(resposta(409, { detail: 'This suggestion has already been decided.' }))
    render(<SugestoesRecebidasPage />)

    fireEvent.click(await screen.findByRole('button', { name: 'Rejeitar a sugestão Corrigir a definição' }))
    fireEvent.click(screen.getByRole('button', { name: 'Confirmar rejeição' }))

    expect(await screen.findByText('Esta sugestão já foi decidida.')).toBeInTheDocument()
  })

  it('mostra o erro quando o material já não aceita decisões', async () => {
    fetchMock
      .mockResolvedValueOnce(resposta(200, [SUGESTAO]))
      .mockResolvedValueOnce(resposta(409, { detail: 'This material no longer accepts decisions on suggestions.' }))
    render(<SugestoesRecebidasPage />)

    fireEvent.click(await screen.findByRole('button', { name: 'Aceitar a sugestão Corrigir a definição' }))
    fireEvent.click(screen.getByRole('button', { name: 'Confirmar aceitação' }))

    expect(await screen.findByText('Este material já não aceita decisões sobre sugestões.')).toBeInTheDocument()
  })

  it('filtra pelo estado', async () => {
    fetchMock.mockImplementation(async () => resposta(200, []))
    render(<SugestoesRecebidasPage />)
    await screen.findByText('Ainda não recebeste sugestões.')

    fireEvent.change(screen.getByLabelText('Estado'), { target: { value: 'pendente' } })

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2))
    expect(fetchMock.mock.calls[1][0]).toContain('/sugestoes/recebidas?estado=pendente')
    expect(await screen.findByText('Não há sugestões neste estado.')).toBeInTheDocument()
  })
})
