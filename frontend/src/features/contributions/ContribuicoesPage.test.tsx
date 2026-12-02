import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ContribuicoesPage } from './ContribuicoesPage'
import type { Contribuicoes } from './api'

const AUTOR = '22222222-2222-4222-8222-222222222222'

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const CONTRIBUICOES: Contribuicoes = {
  autor_id: AUTOR,
  materiais_publicados: 2,
  materiais_elearning: 1,
  materiais: [
    {
      id: 'm1',
      titulo: 'Resumo recente',
      categoria: 'apontamentos',
      uc_id: 'uc1',
      uc_codigo: '40337',
      uc_nome: 'PEI',
      topico_id: 't1',
      topico_nome: 'Requisitos',
      versao_atual: 2,
      publicado_em: '2026-11-20T10:00:00Z',
    },
    {
      id: 'm2',
      titulo: 'Exame 2025',
      categoria: 'exame',
      uc_id: 'uc1',
      uc_codigo: '40337',
      uc_nome: 'PEI',
      topico_id: 't1',
      topico_nome: 'Requisitos',
      versao_atual: 1,
      publicado_em: '2026-11-10T10:00:00Z',
    },
  ],
}

let responder: () => Response
const fetchMock = vi.fn(async (_input: RequestInfo | URL) => responder())

beforeEach(() => {
  responder = () => json(CONTRIBUICOES)
  fetchMock.mockClear()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function procurar(id = AUTOR) {
  fireEvent.change(screen.getByLabelText('Identificador do utilizador'), { target: { value: id } })
  fireEvent.click(screen.getByRole('button', { name: 'Ver contribuições' }))
}

describe('ContribuicoesPage', () => {
  it('mostra os indicadores e os materiais publicados do utilizador', async () => {
    render(<ContribuicoesPage />)
    procurar()

    const itens = within(await screen.findByRole('list')).getAllByRole('listitem')
    expect(itens.map((item) => item.querySelector('strong')?.textContent)).toEqual(['Resumo recente', 'Exame 2025'])
    expect(itens[0]).toHaveTextContent('Apontamentos')
    expect(itens[0]).toHaveTextContent('40337 — PEI')
    expect(itens[0]).toHaveTextContent('Requisitos')
    expect(itens[0]).toHaveTextContent('Versão 2')
    expect(screen.getByText('Materiais publicados', { selector: 'dt' }).nextElementSibling).toHaveTextContent('2')
    expect(
      screen.getByText('Materiais do eLearning organizados', { selector: 'dt' }).nextElementSibling,
    ).toHaveTextContent('1')
    expect(String(fetchMock.mock.calls[0][0])).toContain(`/utilizadores/${AUTOR}/contribuicoes`)
  })

  it('anuncia o resultado aos leitores de ecrã', async () => {
    render(<ContribuicoesPage />)
    procurar()

    await screen.findByRole('list')
    expect(screen.getByRole('status')).toHaveTextContent('2 materiais publicados encontrados.')
  })

  it('avisa quando o utilizador ainda não publicou materiais', async () => {
    responder = () => json({ ...CONTRIBUICOES, materiais_publicados: 0, materiais_elearning: 0, materiais: [] })
    render(<ContribuicoesPage />)
    procurar()

    expect(await screen.findByText('Ainda não publicou materiais.')).toBeInTheDocument()
  })

  it('valida o identificador antes de pedir ao servidor', () => {
    render(<ContribuicoesPage />)
    procurar('abc')

    const campo = screen.getByLabelText('Identificador do utilizador')
    expect(screen.getByText(/Indica um identificador válido/)).toBeInTheDocument()
    expect(campo).toHaveAttribute('aria-invalid', 'true')
    expect(campo).toHaveFocus()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('explica quando falta a sessão', async () => {
    responder = () => json({ detail: 'Missing header' }, 401)
    render(<ContribuicoesPage />)
    procurar()

    expect(await screen.findByRole('alert')).toHaveTextContent('Tens de iniciar sessão para ver as contribuições.')
  })
})
