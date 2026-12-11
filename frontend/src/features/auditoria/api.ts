import { apiRequest } from '../../services/api/client'

export const OPERACOES = ['papel_atribuido', 'papel_revogado', 'conta_suspensa', 'conta_reativada', 'representante_atribuido', 'representante_removido'] as const
export type Operacao = (typeof OPERACOES)[number]

export const OPERACAO_LABEL: Record<Operacao, string> = {
  papel_atribuido: 'Papel atribuído',
  papel_revogado: 'Papel revogado',
  conta_suspensa: 'Conta suspensa',
  conta_reativada: 'Conta reativada',
  representante_atribuido: 'Representante nomeado',
  representante_removido: 'Representante removido',
}

export type RegistoAuditoria = {
  id: string
  operacao: string
  entidade: string
  entidade_id: string | null
  detalhes: Record<string, unknown>
  registado_em: string
  responsavel: { id: string; nome_visivel: string }
}

export const TAMANHO_PAGINA = 50

/** US-014 — operações administrativas registadas, da mais recente para a mais antiga. */
export function listRegistos(operacao: Operacao | '', offset = 0): Promise<RegistoAuditoria[]> {
  const params = new URLSearchParams({ limit: String(TAMANHO_PAGINA), offset: String(offset) })
  if (operacao) params.set('operacao', operacao)
  return apiRequest<RegistoAuditoria[]>(`/auditoria?${params.toString()}`)
}
