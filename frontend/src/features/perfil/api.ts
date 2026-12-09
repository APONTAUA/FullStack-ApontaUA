import { apiRequest } from '../../services/api/client'
import type { Papel } from '../utilizadores/api'

export const NOME_MIN_LENGTH = 2
export const NOME_MAX_LENGTH = 120
export const ANOS_EXPERIENCIA_MAX = 60

export type Perfil = {
  id: string
  nome_visivel: string
  email: string | null
  categoria: 'estudante' | 'docente' | 'funcionario' | 'desconhecida'
  estado_verificacao: 'verificado' | 'nao_verificado'
  papeis: Papel[]
  curso: { id: string; codigo: string; nome: string } | null
  anos_experiencia_docente: number | null
  pode_indicar_experiencia_docente: boolean
}

/** Só os campos editáveis; os opcionais limpam-se com null. */
export type PerfilInput = {
  nome_visivel?: string
  curso_id?: string | null
  anos_experiencia_docente?: number | null
}

export const CATEGORIA_LABEL: Record<Perfil['categoria'], string> = {
  estudante: 'Estudante',
  docente: 'Docente',
  funcionario: 'Funcionário',
  desconhecida: 'Ainda não indicada pela UA',
}

/** US-010 — perfil do utilizador autenticado. */
export function getPerfil(): Promise<Perfil> {
  return apiRequest<Perfil>('/utilizadores/me/perfil')
}

export function updatePerfil(input: PerfilInput): Promise<Perfil> {
  return apiRequest<Perfil>('/utilizadores/me/perfil', { method: 'PATCH', body: input })
}
