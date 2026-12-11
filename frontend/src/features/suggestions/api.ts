import { apiRequest } from '../../services/api/client'

export type EstadoSugestao = 'pendente' | 'aceite' | 'rejeitada'

export type Sugestao = {
  id: string
  material_id: string
  autor_id: string | null
  titulo: string
  descricao: string
  estado: EstadoSugestao
  submetida_em: string
  decidida_em: string | null
  anexo: { nome_original: string; tipo: string; tamanho_bytes: number; sha256: string } | null
}

export type SugestaoRecebida = Sugestao & { material_titulo: string }

export type NovaSugestao = { titulo: string; descricao: string; anexo: File | null }

export function sugerirAlteracao(materialId: string, dados: NovaSugestao): Promise<Sugestao> {
  const formulario = new FormData()
  formulario.append('titulo', dados.titulo)
  formulario.append('descricao', dados.descricao)
  if (dados.anexo) formulario.append('anexo', dados.anexo)
  return apiRequest<Sugestao>(`/materiais/${materialId}/sugestoes`, { method: 'POST', body: formulario })
}

export function listarRecebidas(estado?: EstadoSugestao): Promise<SugestaoRecebida[]> {
  const consulta = estado ? `?estado=${estado}` : ''
  return apiRequest<SugestaoRecebida[]>(`/sugestoes/recebidas${consulta}`)
}

export function decidirSugestao(id: string, decisao: 'aceite' | 'rejeitada'): Promise<SugestaoRecebida> {
  return apiRequest<SugestaoRecebida>(`/sugestoes/${id}/decisao`, { method: 'PATCH', body: { decisao } })
}
