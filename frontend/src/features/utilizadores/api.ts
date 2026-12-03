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

export function listUtilizadores(): Promise<Utilizador[]> {
  return apiRequest<Utilizador[]>('/utilizadores')
}

export function atribuirPapel(utilizadorId: string, papel: Papel): Promise<Utilizador> {
  return apiRequest<Utilizador>(`/utilizadores/${utilizadorId}/papeis`, { method: 'POST', body: { papel } })
}

export function revogarPapel(utilizadorId: string, papel: Papel): Promise<void> {
  return apiRequest<void>(`/utilizadores/${utilizadorId}/papeis/${papel}`, { method: 'DELETE' })
}
