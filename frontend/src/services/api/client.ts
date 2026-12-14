import { AUTH_MODE, obterToken } from '../auth/keycloak'
import { API_BASE_URL } from './baseUrl'

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

/*
 * Utilizador provisório (US-009): com AUTH_MODE=dev (por defeito), o backend identifica o
 * utilizador pelo cabeçalho X-Dev-User-Id, apenas em development e test, e lê os papéis dele da
 * base de dados. Os utilizadores abaixo são criados com
 * `python -m backend.app.modules.utilizadores.seed dev`.
 */
export const DEV_USERS = [
  { id: '00000000-0000-4000-8000-000000000001', nome: 'Ana Administradora (administrador)' },
  { id: '00000000-0000-4000-8000-000000000002', nome: 'Rui Representante (representante)' },
  { id: '00000000-0000-4000-8000-000000000003', nome: 'Marta Moderadora (moderador)' },
  { id: '00000000-0000-4000-8000-000000000004', nome: 'Daniela Docente (docente)' },
  { id: '00000000-0000-4000-8000-000000000005', nome: 'Eduardo Estudante (estudante)' },
] as const

let devUserId: string = DEV_USERS[0].id

export function getDevUserId(): string {
  return devUserId
}

export function setDevUserId(id: string): void {
  devUserId = id
}

type RequestOptions = {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  body?: unknown
}

function errorMessage(payload: unknown, fallback: string): string {
  if (payload && typeof payload === 'object' && 'detail' in payload) {
    const detail = (payload as { detail: unknown }).detail
    if (typeof detail === 'string') return detail
  }
  return fallback
}

export async function apiRequest<T>(path: string, { method = 'GET', body }: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  // Com FormData (ficheiros), é o browser que define o Content-Type multipart.
  const isMultipart = typeof FormData !== 'undefined' && body instanceof FormData
  if (body !== undefined && !isMultipart) headers['Content-Type'] = 'application/json'
  if (AUTH_MODE === 'keycloak') headers.Authorization = `Bearer ${await obterToken()}`
  else if (import.meta.env.DEV) headers['X-Dev-User-Id'] = devUserId

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : isMultipart ? body : JSON.stringify(body),
  })

  if (response.status === 204) return undefined as T
  const payload: unknown = await response.json().catch(() => null)
  if (!response.ok) throw new ApiError(response.status, errorMessage(payload, response.statusText))
  return payload as T
}
