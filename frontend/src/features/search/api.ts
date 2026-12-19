import { apiRequest } from '../../services/api/client'

// US-034 — Dados devolvidos pela pesquisa de materiais.
export type MaterialPesquisa = {
  id: string
  titulo: string
  descricao: string | null
  categoria: string
  origem: string
  ano_letivo: string | null
  uc_id: string
  topico_id: string
  autor_id: string | null
  publicado_em: string
}

export function pesquisarMateriais(
  pesquisa: string,
  ucId?: string,
  categoria?: string,
  anoLetivo?: string,
  origem?: string,
  ordenacao?: 'data' | 'relevancia',
): Promise<MaterialPesquisa[]> {
  const params = new URLSearchParams({
    q: pesquisa.trim(),
  })

  if (ucId) {
    params.set('uc_id', ucId)
  }
  if (categoria) {
    params.set('categoria', categoria)
  }
  if (origem) {
    params.set('origem', origem)
  }

  if (anoLetivo) {
    params.set('ano_letivo', anoLetivo)
  }
  if (ordenacao) {
    params.set('ordenacao', ordenacao)
  }

  return apiRequest<MaterialPesquisa[]>(
    `/materiais/pesquisa?${params.toString()}`,
  )
}
