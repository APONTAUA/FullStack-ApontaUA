import { apiRequest } from '../../services/api/client'

export type PedidoRevisao = {
  id: string
  material_id: string
  autor_id: string | null
  motivo: string
  submetido_em: string
}

export function pedirRevisao(materialId: string, motivo: string): Promise<PedidoRevisao> {
  return apiRequest<PedidoRevisao>(`/materiais/${materialId}/pedidos-revisao`, {
    method: 'POST',
    body: { motivo },
  })
}