import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MateriaisRelacionados } from './MateriaisRelacionados'

function json(body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  })
}

const principal = {
  id: 'm1',
  titulo: 'Material principal',
  descricao: 'Resumo da matéria',
  categoria: 'apontamentos',
  ano_letivo: '2026/2027',
  uc_id: 'uc1',
  topico_id: 't1',
  publicado_em: '2026-12-01T10:00:00Z',
  versao_atual: {
    numero: 1,
    ficheiro: {
      nome_original: 'principal.pdf',
      tipo: 'application/pdf',
      tamanho_bytes: 100,
    },
  },
}

const relacionado = {
  ...principal,
  id: 'm2',
  titulo: 'Material relacionado',
  categoria: 'exercicios',
  topico_id: 't2',
  versao_atual: {
    ...principal.versao_atual,
    ficheiro: {
      ...principal.versao_atual.ficheiro,
      nome_original: 'exercicios.pdf',
    },
  },
}

let semRelacionados = false
let pedidos: string[]

const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
  const url = String(input)
  pedidos.push(url)

  if (url.endsWith('/materiais/m1/relacionados')) {
    return json(semRelacionados ? [] : [relacionado])
  }

  if (url.endsWith('/materiais/m2/relacionados')) {
    return json([])
  }

  if (url.endsWith('/materiais/m1')) return json(principal)
  if (url.endsWith('/materiais/m2')) return json(relacionado)

  return new Response(JSON.stringify({ detail: 'not found' }), {
    status: 404,
  })
})

beforeEach(() => {
  semRelacionados = false
  pedidos = []
  fetchMock.mockClear()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('MateriaisRelacionados — US-039', () => {
  it('apresenta relacionados e permite consultar outro material e voltar', async () => {
    render(<MateriaisRelacionados materialId="m1" />)

    expect(
      await screen.findByRole('heading', { name: 'Detalhes: Material principal' }),
    ).toBeInTheDocument()

    fireEvent.click(
      await screen.findByRole('button', { name: /Material relacionado/ }),
    )

    expect(
      await screen.findByRole('heading', { name: 'Detalhes: Material relacionado' }),
    ).toBeInTheDocument()

    expect(
      pedidos.some((url) => url.endsWith('/materiais/m2')),
    ).toBe(true)

    fireEvent.click(
      screen.getByRole('button', { name: 'Voltar ao material inicial' }),
    )

    expect(
      await screen.findByRole('heading', { name: 'Detalhes: Material principal' }),
    ).toBeInTheDocument()
  })

  it('informa quando não existem materiais relacionados', async () => {
    semRelacionados = true

    render(<MateriaisRelacionados materialId="m1" />)

    expect(
      await screen.findByText('Não existem materiais relacionados.'),
    ).toBeInTheDocument()
  })
})
