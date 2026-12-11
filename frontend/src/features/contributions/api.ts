import { apiRequest } from '../../services/api/client'

export type Categoria = 'apontamentos' | 'apresentacao' | 'exercicios' | 'exame' | 'solucoes' | 'outro'

export type MaterialContribuido = {
  id: string
  titulo: string
  categoria: Categoria
  uc_id: string
  uc_codigo: string
  uc_nome: string
  topico_id: string
  topico_nome: string
  versao_atual: number
  publicado_em: string
}

export type Contribuicoes = {
  autor_id: string
  materiais_publicados: number
  materiais_elearning: number
  materiais: MaterialContribuido[]
}

export function getContribuicoes(autorId: string): Promise<Contribuicoes> {
  return apiRequest<Contribuicoes>(`/utilizadores/${encodeURIComponent(autorId)}/contribuicoes`)
}
