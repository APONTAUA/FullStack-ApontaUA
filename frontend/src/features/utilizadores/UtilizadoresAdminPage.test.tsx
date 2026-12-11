import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { UtilizadoresAdminPage } from './UtilizadoresAdminPage'
import type { Papel, Utilizador } from './api'

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function utilizador(id: string, nome: string, papeis: Papel[]): Utilizador {
  return {
    id,
    nome_visivel: nome,
    email: null,
    categoria: 'desconhecida',
    estado_verificacao: 'nao_verificado',
    estado_conta: 'ativa',
    criado_em: '2026-11-30T00:00:00Z',
    papeis,
  }
}

let utilizadores: Utilizador[]
let override: ((url: string, init: RequestInit) => Response | undefined) | null

const fetchMock = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
  const url = String(input)
  const custom = override?.(url, init)
  if (custom) return custom
  if (/\/utilizadores(\?.*)?$/.test(url) && (init.method ?? 'GET') === 'GET') {
    const q = new URL(url, 'http://localhost').searchParams.get('q')?.toLowerCase()
    return json(q ? utilizadores.filter((u) => u.nome_visivel.toLowerCase().includes(q)) : utilizadores)
  }
  const estado = url.match(/\/utilizadores\/(\w+)\/estado$/)
  if (estado && init.method === 'PATCH') {
    const { estado_conta } = JSON.parse(String(init.body)) as { estado_conta: string }
    const alvo = utilizadores.find((u) => u.id === estado[1])!
    alvo.estado_conta = estado_conta
    return json(alvo)
  }
  const atribuir = url.match(/\/utilizadores\/(\w+)\/papeis$/)
  if (atribuir && init.method === 'POST') {
    const { papel } = JSON.parse(String(init.body)) as { papel: Papel }
    const alvo = utilizadores.find((u) => u.id === atribuir[1])!
    alvo.papeis = [...alvo.papeis, papel]
    return json(alvo, 201)
  }
  const revogar = url.match(/\/utilizadores\/(\w+)\/papeis\/(\w+)$/)
  if (revogar && init.method === 'DELETE') {
    const alvo = utilizadores.find((u) => u.id === revogar[1])!
    alvo.papeis = alvo.papeis.filter((p) => p !== revogar[2])
    return new Response(null, { status: 204 })
  }
  return json({ detail: 'not found' }, 404)
})

beforeEach(() => {
  utilizadores = [utilizador('admin', 'Ana Administradora', ['administrador']), utilizador('u2', 'Bruno', ['estudante'])]
  override = null
  fetchMock.mockClear()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function linha(nome: string) {
  return screen.getByRole('rowheader', { name: new RegExp(nome) }).closest('tr') as HTMLElement
}

describe('UtilizadoresAdminPage', () => {
  it('lista os utilizadores com os seus papéis', async () => {
    render(<UtilizadoresAdminPage utilizadorAtualId="admin" />)

    expect(await screen.findByRole('rowheader', { name: /Bruno/ })).toBeInTheDocument()
    expect(within(linha('Bruno')).getByText('Estudante')).toBeInTheDocument()
    expect(within(linha('Ana')).getByText('tu')).toBeInTheDocument()
  })

  it('atribui um segundo papel a um utilizador', async () => {
    render(<UtilizadoresAdminPage utilizadorAtualId="admin" />)
    await screen.findByRole('rowheader', { name: /Bruno/ })

    fireEvent.change(screen.getByLabelText('Papel a atribuir a Bruno'), { target: { value: 'representante' } })
    fireEvent.click(screen.getByRole('button', { name: 'Atribuir papel a Bruno' }))

    expect(await screen.findByText('Papel «Representante de curso» atribuído a Bruno.')).toBeInTheDocument()
    expect(within(linha('Bruno')).getByText('Representante de curso')).toBeInTheDocument()
    expect(within(linha('Bruno')).getByText('Estudante')).toBeInTheDocument()
  })

  it('revoga um papel', async () => {
    render(<UtilizadoresAdminPage utilizadorAtualId="admin" />)
    await screen.findByRole('rowheader', { name: /Bruno/ })

    fireEvent.click(screen.getByRole('button', { name: 'Revogar Estudante a Bruno' }))

    expect(await screen.findByText('Papel «Estudante» revogado a Bruno.')).toBeInTheDocument()
    expect(within(linha('Bruno')).getByText('Sem papéis')).toBeInTheDocument()
  })

  it('não deixa o administrador retirar a si próprio o papel de administrador', async () => {
    render(<UtilizadoresAdminPage utilizadorAtualId="admin" />)
    await screen.findByRole('rowheader', { name: /Bruno/ })

    expect(screen.getByRole('button', { name: 'Revogar Administrador a Ana Administradora' })).toBeDisabled()
  })

  it('o botão de atribuir só fica ativo depois de escolher um papel', async () => {
    render(<UtilizadoresAdminPage utilizadorAtualId="admin" />)
    await screen.findByRole('rowheader', { name: /Bruno/ })

    expect(screen.getByRole('button', { name: 'Atribuir papel a Bruno' })).toBeDisabled()
    const opcoes = within(screen.getByLabelText('Papel a atribuir a Bruno')).getAllByRole('option')
    expect(opcoes.map((o) => o.textContent)).not.toContain('Estudante')
  })

  it('mostra o erro do servidor quando a atribuição falha', async () => {
    override = (_url, init) =>
      init.method === 'POST' ? json({ detail: 'The user already has this role.' }, 409) : undefined
    render(<UtilizadoresAdminPage utilizadorAtualId="admin" />)
    await screen.findByRole('rowheader', { name: /Bruno/ })

    fireEvent.change(screen.getByLabelText('Papel a atribuir a Bruno'), { target: { value: 'docente' } })
    fireEvent.click(screen.getByRole('button', { name: 'Atribuir papel a Bruno' }))

    expect(await screen.findByText('The user already has this role.')).toBeInTheDocument()
  })

  it('avisa quem não é administrador', async () => {
    override = () => json({ detail: 'forbidden' }, 403)
    render(<UtilizadoresAdminPage utilizadorAtualId="u2" />)

    expect(await screen.findByRole('alert')).toHaveTextContent('Só os administradores podem gerir utilizadores e papéis.')
  })

  it('pesquisa utilizadores por nome', async () => {
    render(<UtilizadoresAdminPage utilizadorAtualId="admin" />)
    await screen.findByRole('rowheader', { name: /Bruno/ })

    fireEvent.change(screen.getByLabelText('Nome ou email'), { target: { value: 'bru' } })
    fireEvent.change(screen.getByLabelText('Estado da conta'), { target: { value: 'ativa' } })
    fireEvent.click(screen.getByRole('button', { name: 'Pesquisar' }))

    await vi.waitFor(() => expect(screen.queryByRole('rowheader', { name: /Ana/ })).not.toBeInTheDocument())
    expect(screen.getByRole('rowheader', { name: /Bruno/ })).toBeInTheDocument()
    const pedido = new URL(String(fetchMock.mock.calls.at(-1)![0]), 'http://localhost')
    expect(pedido.searchParams.get('q')).toBe('bru')
    expect(pedido.searchParams.get('estado_conta')).toBe('ativa')
  })

  it('suspende uma conta com motivo e volta a reativá-la', async () => {
    render(<UtilizadoresAdminPage utilizadorAtualId="admin" />)
    await screen.findByRole('rowheader', { name: /Bruno/ })

    fireEvent.click(screen.getByRole('button', { name: 'Suspender a conta de Bruno' }))
    fireEvent.change(screen.getByLabelText('Motivo da suspensão de Bruno (opcional)'), { target: { value: 'Spam' } })
    fireEvent.click(screen.getByRole('button', { name: 'Confirmar suspensão' }))

    expect(await screen.findByText('Conta de Bruno suspensa.')).toBeInTheDocument()
    const patch = fetchMock.mock.calls.find(([, init]) => init?.method === 'PATCH')!
    expect(JSON.parse(String(patch[1]!.body))).toEqual({ estado_conta: 'suspensa', motivo: 'Spam' })

    fireEvent.click(await screen.findByRole('button', { name: 'Reativar a conta de Bruno' }))
    expect(await screen.findByText('Conta de Bruno reativada.')).toBeInTheDocument()
  })

  it('não mostra a opção de o administrador se suspender a si próprio', async () => {
    render(<UtilizadoresAdminPage utilizadorAtualId="admin" />)
    await screen.findByRole('rowheader', { name: /Bruno/ })

    expect(screen.queryByRole('button', { name: 'Suspender a conta de Ana Administradora' })).not.toBeInTheDocument()
  })
})
