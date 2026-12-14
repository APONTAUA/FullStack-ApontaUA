import { cleanup } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { apiRequest, DEV_USERS } from './client'

const auth = vi.hoisted(() => ({ mode: 'dev' as 'dev' | 'keycloak' }))

vi.mock('../auth/keycloak', () => ({
  get AUTH_MODE() {
    return auth.mode
  },
  obterToken: vi.fn(async () => 'token-de-teste'),
}))

async function cabecalhosEnviados(): Promise<Record<string, string>> {
  const fetchMock = vi.fn(async (_url: string, _init: RequestInit) => new Response('{}', { status: 200 }))
  vi.stubGlobal('fetch', fetchMock)
  await apiRequest('/utilizadores/me')
  return fetchMock.mock.calls[0][1].headers as Record<string, string>
}

describe('apiRequest', () => {
  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
    auth.mode = 'dev'
  })

  it('envia o Bearer, e não o X-Dev-User-Id, no modo keycloak', async () => {
    auth.mode = 'keycloak'

    const headers = await cabecalhosEnviados()

    expect(headers.Authorization).toBe('Bearer token-de-teste')
    expect(headers).not.toHaveProperty('X-Dev-User-Id')
  })

  it('envia o X-Dev-User-Id, e não o Bearer, no modo dev', async () => {
    const headers = await cabecalhosEnviados()

    expect(headers['X-Dev-User-Id']).toBe(DEV_USERS[0].id)
    expect(headers).not.toHaveProperty('Authorization')
  })
})
