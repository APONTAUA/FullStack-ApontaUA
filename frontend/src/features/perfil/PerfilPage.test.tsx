import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { PerfilPage } from './PerfilPage'
import type { Perfil } from './api'

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const ESTUDANTE: Perfil = {
  id: 'u1',
  nome_visivel: 'Rita Rocha',
  email: 'rita@ua.pt',
  categoria: 'desconhecida',
  estado_verificacao: 'nao_verificado',
  papeis: ['estudante'],
  curso: null,
  anos_experiencia_docente: null,
  pode_indicar_experiencia_docente: false,
}

let perfil: Perfil
let pedidos: { url: string; init: RequestInit }[]

const fetchMock = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
  const url = String(input)
  pedidos.push({ url, init })
  if (url.endsWith('/cursos')) return json([{ id: 'lei', codigo: 'LEI', nome: 'Engenharia Informática' }])
  if (url.endsWith('/utilizadores/me/perfil') && init.method === 'PATCH') {
    const body = JSON.parse(String(init.body)) as { nome_visivel: string; curso_id: string | null }
    perfil = {
      ...perfil,
      nome_visivel: body.nome_visivel,
      curso: body.curso_id ? { id: 'lei', codigo: 'LEI', nome: 'Engenharia Informática' } : null,
    }
    return json(perfil)
  }
  if (url.endsWith('/utilizadores/me/perfil')) return json(perfil)
  return json({ detail: 'not found' }, 404)
})

beforeEach(() => {
  perfil = { ...ESTUDANTE }
  pedidos = []
  fetchMock.mockClear()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('PerfilPage', () => {
  it('mostra os dados institucionais só para leitura', async () => {
    render(<PerfilPage />)

    const institucional = await screen.findByRole('region', { name: 'Dados institucionais' })
    expect(within(institucional).getByText('rita@ua.pt')).toBeInTheDocument()
    expect(within(institucional).getByText('Ainda não confirmado')).toBeInTheDocument()
    expect(within(institucional).queryByRole('textbox')).not.toBeInTheDocument()
  })

  it('guarda o nome visível e o curso sem enviar dados institucionais', async () => {
    render(<PerfilPage />)
    const nome = await screen.findByLabelText('Nome visível')

    fireEvent.change(nome, { target: { value: '  Rita R.  ' } })
    fireEvent.change(screen.getByLabelText('Curso (opcional)'), { target: { value: 'lei' } })
    fireEvent.click(screen.getByRole('button', { name: 'Guardar perfil' }))

    expect(await screen.findByText('Perfil atualizado.')).toBeInTheDocument()
    const patch = pedidos.find((p) => p.init.method === 'PATCH')!
    expect(JSON.parse(String(patch.init.body))).toEqual({ nome_visivel: 'Rita R.', curso_id: 'lei' })
  })

  it('valida o nome antes de enviar', async () => {
    render(<PerfilPage />)
    fireEvent.change(await screen.findByLabelText('Nome visível'), { target: { value: ' ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Guardar perfil' }))

    expect(screen.getByText(/pelo menos 2 caracteres/)).toBeInTheDocument()
    expect(pedidos.some((p) => p.init.method === 'PATCH')).toBe(false)
  })

  it('só mostra os anos de experiência a quem é docente', async () => {
    render(<PerfilPage />)
    await screen.findByLabelText('Nome visível')
    expect(screen.queryByLabelText(/Anos de experiência/)).not.toBeInTheDocument()

    cleanup()
    perfil = { ...ESTUDANTE, papeis: ['docente'], pode_indicar_experiencia_docente: true }
    render(<PerfilPage />)
    expect(await screen.findByLabelText(/Anos de experiência/)).toBeInTheDocument()
  })
})
