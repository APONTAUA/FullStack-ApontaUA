import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { AuditoriaPage } from './AuditoriaPage'
import type { RegistoAuditoria } from './api'

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function registo(id: string, operacao: string, papel: string): RegistoAuditoria {
  return {
    id,
    operacao,
    entidade: 'utilizador',
    entidade_id: 'u2',
    detalhes: { papel, utilizador: 'Bruno' },
    registado_em: '2026-12-06T10:00:00Z',
    responsavel: { id: 'admin', nome_visivel: 'Ana Administradora' },
  }
}

let resposta: (url: URL) => Response
const fetchMock = vi.fn(async (input: RequestInfo | URL) => resposta(new URL(String(input), 'http://localhost')))

beforeEach(() => {
  resposta = () => json([registo('r1', 'papel_revogado', 'moderador'), registo('r2', 'papel_atribuido', 'moderador')])
  fetchMock.mockClear()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('AuditoriaPage', () => {
  it('mostra quem fez cada operação, o quê e sobre quem', async () => {
    render(<AuditoriaPage />)

    const linhas = await screen.findAllByRole('row')
    expect(linhas).toHaveLength(3)
    const primeira = within(linhas[1])
    expect(primeira.getByRole('rowheader')).toHaveTextContent('Papel revogado')
    expect(primeira.getByText('Ana Administradora')).toBeInTheDocument()
    expect(primeira.getByText('Bruno · Moderador')).toBeInTheDocument()
    expect(linhas[1].querySelector('time')).toHaveAttribute('dateTime', '2026-12-06T10:00:00Z')
  })

  it('filtra por operação', async () => {
    render(<AuditoriaPage />)
    await screen.findAllByRole('row')

    resposta = () => json([registo('r2', 'papel_atribuido', 'moderador')])
    fireEvent.change(screen.getByLabelText('Operação'), { target: { value: 'papel_atribuido' } })

    await vi.waitFor(() => expect(screen.getAllByRole('row')).toHaveLength(2))
    const url = new URL(String(fetchMock.mock.calls.at(-1)![0]), 'http://localhost')
    expect(url.searchParams.get('operacao')).toBe('papel_atribuido')
  })

  it('carrega a página seguinte quando há mais registos', async () => {
    const pagina = (offset: number, n: number) =>
      Array.from({ length: n }, (_, i) => registo(`r${offset + i}`, 'papel_atribuido', 'estudante'))
    resposta = (url) => json(url.searchParams.get('offset') === '0' ? pagina(0, 50) : pagina(50, 3))
    render(<AuditoriaPage />)

    fireEvent.click(await screen.findByRole('button', { name: 'Mostrar mais registos' }))

    await vi.waitFor(() => expect(screen.getAllByRole('row')).toHaveLength(54))
    expect(screen.queryByRole('button', { name: 'Mostrar mais registos' })).not.toBeInTheDocument()
  })

  it('avisa quando o utilizador não é administrador', async () => {
    resposta = () => json({ detail: 'Forbidden' }, 403)
    render(<AuditoriaPage />)

    expect(await screen.findByRole('alert')).toHaveTextContent('Só os administradores')
  })
})
