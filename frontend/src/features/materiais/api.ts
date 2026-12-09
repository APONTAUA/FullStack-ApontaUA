import { apiRequest } from '../../services/api/client'

export type Download = {
  url: string
  expira_em: string
  nome_original: string
  tipo: string
  tamanho_bytes: number
  sha256: string
}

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

/** US-030 — link temporário para o ficheiro original da versão atual. */
export function getDownload(materialId: string): Promise<Download> {
  return apiRequest<Download>(`/materiais/${materialId}/download`)
}

/** Abre o link; o servidor de ficheiros envia-o como anexo, por isso a página não muda. */
export function abrirDownload(url: string): void {
  window.location.assign(url)
}

/** US-023 — atualiza apenas os metadados enviados pelo autor. */
export function atualizarMaterial(
  id: string,
  input: Partial<MetadadosMaterial>,
): Promise<MaterialAtualizado> {
  return apiRequest<MaterialAtualizado>(`/materiais/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: input,
  })
}
