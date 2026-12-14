import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { terminarSessao } from '../services/auth/keycloak'
import { App } from './App'

vi.mock('../services/auth/keycloak', () => ({
  AUTH_MODE: 'keycloak',
  obterToken: vi.fn(async () => 'token-de-teste'),
  utilizadorAtual: () => ({ id: 'u5', nome: 'Eduardo Estudante' }),
  terminarSessao: vi.fn(async () => {}),
}))

describe('App com Keycloak', () => {
  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
  })

  it('esconde o utilizador simulado, mostra o nome e permite sair', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const body = String(input).endsWith('/utilizadores/me')
          ? { id: 'u5', nome_visivel: 'Edu do Perfil', papeis: [] }
          : []
        return new Response(JSON.stringify(body), { status: 200 })
      }),
    )

    render(<App />)
    await screen.findByText('Ainda não há cursos registados.')

    expect(screen.queryByLabelText(/Utilizador simulado/)).not.toBeInTheDocument()
    expect(await screen.findByText('Edu do Perfil')).toBeInTheDocument()
    expect(screen.queryByText('Eduardo Estudante')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Sair' }))
    expect(terminarSessao).toHaveBeenCalled()
  })
})
