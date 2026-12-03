import { apiRequest } from '../../services/api/client'

export type Download = {
  url: string
  expira_em: string
  nome_original: string
  tipo: string
  tamanho_bytes: number
  sha256: string
}

/** US-030 — link temporário para o ficheiro original da versão atual. */
export function getDownload(materialId: string): Promise<Download> {
  return apiRequest<Download>(`/materiais/${materialId}/download`)
}

/** Abre o link; o servidor de ficheiros envia-o como anexo, por isso a página não muda. */
export function abrirDownload(url: string): void {
  window.location.assign(url)
}
