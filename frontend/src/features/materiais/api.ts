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

export type PublicacaoMaterial = {
  titulo: string
  descricao: string | null
  categoria: CategoriaMaterial
  uc_id: string
  topico_id: string
  ano_letivo: string | null
  ficheiro: File
}

export type MaterialPublicado = {
  id: string
  titulo: string
  origem: string
  publicado_em: string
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

/** US-022/US-024 — publica metadados e o ficheiro original em multipart/form-data. */
export function publicarMaterial(input: PublicacaoMaterial): Promise<MaterialPublicado> {
  const form = new FormData()
  form.set('titulo', input.titulo)
  form.set('descricao', input.descricao ?? '')
  form.set('categoria', input.categoria)
  form.set('uc_id', input.uc_id)
  form.set('topico_id', input.topico_id)
  form.set('ano_letivo', input.ano_letivo ?? '')
  form.set('ficheiro', input.ficheiro)

  return apiRequest<MaterialPublicado>('/materiais', { method: 'POST', body: form })
}


/** US-039 — materiais relacionados com o material selecionado. */
export type MaterialRelacionado = {
  id: string
  titulo: string
  descricao: string | null
  categoria: CategoriaMaterial
  ano_letivo: string | null
  uc_id: string
  topico_id: string
  publicado_em: string
}

export function listarMateriaisRelacionados(
  materialId: string,
): Promise<MaterialRelacionado[]> {
  return apiRequest<MaterialRelacionado[]>(
    `/materiais/${encodeURIComponent(materialId)}/relacionados`,
  )
}
/** US-039 — detalhes de um material publicado. */
export type MaterialDetalhe = {
  id: string
  titulo: string
  descricao: string | null
  categoria: CategoriaMaterial
  ano_letivo: string | null
  uc_id: string
  topico_id: string
  publicado_em: string
  versao_atual: {
    numero: number
    ficheiro: {
      nome_original: string
      tipo: string
      tamanho_bytes: number
    }
  }
}

export function consultarMaterial(
  materialId: string,
): Promise<MaterialDetalhe> {
  return apiRequest<MaterialDetalhe>(
    `/materiais/${encodeURIComponent(materialId)}`,
  )
}

/** US-031 — o autor remove o seu material; o histórico fica guardado no servidor. */
export function removerMaterial(id: string): Promise<void> {
  return apiRequest<void>(`/materiais/${encodeURIComponent(id)}`, { method: 'DELETE' })
}

/** US-031 — o autor publica uma nova versão do ficheiro em multipart/form-data. */
export function criarVersao(id: string, ficheiro: File, resumo?: string): Promise<MaterialDetalhe> {
  const form = new FormData()
  form.set('ficheiro', ficheiro)
  if (resumo) form.set('resumo_alteracao', resumo)

  return apiRequest<MaterialDetalhe>(`/materiais/${encodeURIComponent(id)}/versoes`, {
    method: 'POST',
    body: form,
  })
}
