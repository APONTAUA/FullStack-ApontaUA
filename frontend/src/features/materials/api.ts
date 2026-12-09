import { apiRequest } from '../../services/api/client'

export type CategoriaMaterial =
  | 'apontamentos'
  | 'apresentacao'
  | 'exercicios'
  | 'exame'
  | 'solucoes'
  | 'outro'

export type MetadadosMaterial = {
  titulo: string
  descricao: string | null
  categoria: CategoriaMaterial
  ano_letivo: string | null
}

export type MaterialAtualizado = {
  id: string
  titulo: string
}

export function atualizarMaterial(
  id: string,
  input: MetadadosMaterial,
): Promise<MaterialAtualizado> {
  return apiRequest<MaterialAtualizado>(`/materiais/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: input,
  })
}
