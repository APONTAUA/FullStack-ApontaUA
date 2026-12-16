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

function dadosMultipart(input: PublicacaoMaterial): FormData {
  const form = new FormData()
  form.set('titulo', input.titulo)
  form.set('descricao', input.descricao ?? '')
  form.set('categoria', input.categoria)
  form.set('uc_id', input.uc_id)
  form.set('topico_id', input.topico_id)
  form.set('ano_letivo', input.ano_letivo ?? '')
  form.set('ficheiro', input.ficheiro)
  return form
}

/** US-022/US-024 — publica metadados e o ficheiro original em multipart/form-data. */
export function publicarMaterial(input: PublicacaoMaterial): Promise<MaterialPublicado> {
  return apiRequest<MaterialPublicado>('/materiais', {
    method: 'POST',
    body: dadosMultipart(input),
  })
}

/** US-025 — importa manualmente um material e regista a origem como eLearning. */
export function importarMaterialElearning(input: PublicacaoMaterial): Promise<MaterialPublicado> {
  return apiRequest<MaterialPublicado>('/materiais/importacao-elearning', {
    method: 'POST',
    body: dadosMultipart(input),
  })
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
