import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { RepresentantesAdminPage } from './RepresentantesAdminPage'
import type { Ambito, Representante } from './api'

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const LEI = { id: 'c1', codigo: 'LEI', nome: 'Engenharia Informática' }
const PEI = { id: 'uc1', codigo: 'PEI', nome: 'Projeto em Engenharia' }
const RITA = {
  id: 'u1',
  nome_visivel: 'Rita Rocha',
  email: 'rita@ua.pt',
  categoria: 'desconhecida',
  estado_verificacao: 'nao_verificado',
  estado_conta: 'ativa',
  criado_em: '2026-12-01T00:00:00Z',
  papeis: [],
}

let representantes: Representante[]
let pedidos: { url: string; init: RequestInit }[]
let override: ((url: string, init: RequestInit) => Response | undefined) | null

const fetchMock = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
  const url = String(input)
  pedidos.push({ url, init })
  const custom = override?.(url, init)
  if (custom) return custom
  if (url.endsWith('/representantes')) return json(representantes)
  if (url.includes('/utilizadores?')) return json([RITA])
  if (url.endsWith('/cursos')) return json([LEI])
  if (url.endsWith('/unidades-curriculares')) return json([PEI])
  if (url.endsWith('/representantes/ambitos') && init.method === 'POST') {
    const corpo = JSON.parse(String(init.body)) as { curso_id?: string; unidade_curricular_id?: string }
    const ambito: Ambito = {
      id: `a${Math.random()}`,
      curso: corpo.curso_id ? LEI : null,
      unidade_curricular: corpo.unidade_curricular_id ? PEI : null,
      atribuido_em: '2026-12-07T00:00:00Z',
    }
    const atual = representantes.find((r) => r.utilizador_id === RITA.id)
    if (atual) atual.ambitos.push(ambito)
    else representantes.push({ utilizador_id: RITA.id, nome_visivel: RITA.nome_visivel, email: RITA.email, ambitos: [ambito] })
    return json(ambito, 201)
  }
  const remover = url.match(/\/representantes\/ambitos\/(.+)$/)
  if (remover && init.method === 'DELETE') {
    representantes = representantes
      .map((r) => ({ ...r, ambitos: r.ambitos.filter((a) => a.id !== remover[1]) }))
      .filter((r) => r.ambitos.length > 0)
    return new Response(null, { status: 204 })
  }
  return json({ detail: 'not found' }, 404)
})

beforeEach(() => {
  representantes = []
  pedidos = []
  override = null
  fetchMock.mockClear()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

async function abrir() {
  render(<RepresentantesAdminPage />)
  await screen.findByText('Ainda não há representantes nomeados.')
}

describe('RepresentantesAdminPage', () => {
  it('nomeia um representante para um curso', async () => {
    await abrir()

    fireEvent.change(screen.getByLabelText('Utilizador'), { target: { value: 'u1' } })
    fireEvent.change(screen.getByLabelText('Curso'), { target: { value: 'c1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Nomear' }))

    expect(await screen.findByText('Rita Rocha é agora representante: Curso LEI — Engenharia Informática.')).toBeInTheDocument()
    const linha = screen.getByRole('rowheader', { name: /Rita Rocha/ }).closest('tr') as HTMLElement
    expect(within(linha).getByText(/Curso LEI/)).toBeInTheDocument()
    const post = pedidos.find((p) => p.init.method === 'POST')!
    expect(JSON.parse(String(post.init.body))).toEqual({ utilizador_id: 'u1', curso_id: 'c1' })
  })

  it('nomeia para uma unidade curricular', async () => {
    await abrir()

    fireEvent.change(screen.getByLabelText('Utilizador'), { target: { value: 'u1' } })
    fireEvent.change(screen.getByLabelText('Responsável por'), { target: { value: 'unidade_curricular' } })
    fireEvent.change(screen.getByLabelText('Unidade curricular'), { target: { value: 'uc1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Nomear' }))

    expect(await screen.findByText(/UC PEI — Projeto em Engenharia\.$/)).toBeInTheDocument()
    const post = pedidos.find((p) => p.init.method === 'POST')!
    expect(JSON.parse(String(post.init.body))).toEqual({ utilizador_id: 'u1', unidade_curricular_id: 'uc1' })
  })

  it('pede o curso antes de nomear', async () => {
    await abrir()

    fireEvent.change(screen.getByLabelText('Utilizador'), { target: { value: 'u1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Nomear' }))

    expect(screen.getByText('Escolhe o curso.')).toBeInTheDocument()
    expect(screen.getByLabelText('Curso')).toHaveAttribute('aria-invalid', 'true')
    expect(pedidos.some((p) => p.init.method === 'POST')).toBe(false)
  })

  it('retira o último curso e avisa que deixou de ser representante', async () => {
    representantes = [
      {
        utilizador_id: 'u1',
        nome_visivel: 'Rita Rocha',
        email: null,
        ambitos: [{ id: 'a1', curso: LEI, unidade_curricular: null, atribuido_em: '2026-12-07T00:00:00Z' }],
      },
    ]
    render(<RepresentantesAdminPage />)

    fireEvent.click(await screen.findByRole('button', { name: 'Retirar Curso LEI — Engenharia Informática a Rita Rocha' }))

    expect(
      await screen.findByText('Rita Rocha deixou de ser representante (Curso LEI — Engenharia Informática).'),
    ).toBeInTheDocument()
    expect(screen.getByText('Ainda não há representantes nomeados.')).toBeInTheDocument()
  })

  it('mostra o conflito quando o âmbito já está atribuído', async () => {
    override = (_url, init) => (init.method === 'POST' ? json({ detail: 'dup' }, 409) : undefined)
    await abrir()

    fireEvent.change(screen.getByLabelText('Utilizador'), { target: { value: 'u1' } })
    fireEvent.change(screen.getByLabelText('Curso'), { target: { value: 'c1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Nomear' }))

    expect(await screen.findByText('Este utilizador já representa esse curso ou unidade curricular.')).toBeInTheDocument()
  })
})
