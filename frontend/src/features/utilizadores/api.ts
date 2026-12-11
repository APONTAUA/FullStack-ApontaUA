import { apiRequest } from '../../services/api/client'

export const PAPEIS = ['estudante', 'docente', 'representante', 'moderador', 'administrador'] as const
export type Papel = (typeof PAPEIS)[number]

export const PAPEL_LABEL: Record<Papel, string> = {
  estudante: 'Estudante',
  docente: 'Docente',
  representante: 'Representante de curso',
  moderador: 'Moderador',
  administrador: 'Administrador',
}

export type Utilizador = {
  id: string
  nome_visivel: string
  email: string | null
  categoria: string
  estado_verificacao: string
  estado_conta: string
  criado_em: string
  papeis: Papel[]
}

export function getUtilizadorAtual(): Promise<Utilizador> {
  return apiRequest<Utilizador>('/utilizadores/me')
}

export type EstadoConta = 'ativa' | 'suspensa'

export type FiltrosUtilizadores = {
  q?: string
  papel?: Papel | ''
  estado_conta?: EstadoConta | ''
}

/** US-013 — contas registadas, com pesquisa por nome ou email e filtros. */
export function listUtilizadores(filtros: FiltrosUtilizadores = {}): Promise<Utilizador[]> {
  const params = new URLSearchParams()
  if (filtros.q?.trim()) params.set('q', filtros.q.trim())
  if (filtros.papel) params.set('papel', filtros.papel)
  if (filtros.estado_conta) params.set('estado_conta', filtros.estado_conta)
  const query = params.toString()
  return apiRequest<Utilizador[]>(`/utilizadores${query ? `?${query}` : ''}`)
}

/** US-013 — suspende ou reativa uma conta; o motivo fica na auditoria. */
export function alterarEstadoConta(utilizadorId: string, estado: EstadoConta, motivo?: string): Promise<Utilizador> {
  const body = motivo?.trim() ? { estado_conta: estado, motivo: motivo.trim() } : { estado_conta: estado }
  return apiRequest<Utilizador>(`/utilizadores/${utilizadorId}/estado`, { method: 'PATCH', body })
}

export function atribuirPapel(utilizadorId: string, papel: Papel): Promise<Utilizador> {
  return apiRequest<Utilizador>(`/utilizadores/${utilizadorId}/papeis`, { method: 'POST', body: { papel } })
}

export function revogarPapel(utilizadorId: string, papel: Papel): Promise<void> {
  return apiRequest<void>(`/utilizadores/${utilizadorId}/papeis/${papel}`, { method: 'DELETE' })
}
