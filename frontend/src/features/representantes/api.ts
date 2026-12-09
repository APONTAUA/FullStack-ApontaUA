import { apiRequest } from '../../services/api/client'

export type Alvo = { id: string; codigo: string; nome: string }

export type Ambito = {
  id: string
  curso: Alvo | null
  unidade_curricular: Alvo | null
  atribuido_em: string
}

export type Representante = {
  utilizador_id: string
  nome_visivel: string
  email: string | null
  ambitos: Ambito[]
}

export type TipoAlvo = 'curso' | 'unidade_curricular'

/** US-011 — representantes de curso e os cursos ou UC pelos quais respondem. */
export function listRepresentantes(): Promise<Representante[]> {
  return apiRequest<Representante[]>('/representantes')
}

/** US-012 — cursos e UC pelos quais o utilizador autenticado responde (vazio se não for representante). */
export function listMeusAmbitos(): Promise<Ambito[]> {
  return apiRequest<Ambito[]>('/representantes/me')
}

/** Uma UC está no âmbito se foi atribuída diretamente ou se pertence a um curso atribuído. */
export function abrangeUc(ambitos: Ambito[], uc: { id: string; curso_id?: string | null }): boolean {
  return ambitos.some(
    (ambito) =>
      ambito.unidade_curricular?.id === uc.id || (uc.curso_id != null && ambito.curso?.id === uc.curso_id),
  )
}

export function nomearRepresentante(utilizadorId: string, tipo: TipoAlvo, alvoId: string): Promise<Ambito> {
  const alvo = tipo === 'curso' ? { curso_id: alvoId } : { unidade_curricular_id: alvoId }
  return apiRequest<Ambito>('/representantes/ambitos', {
    method: 'POST',
    body: { utilizador_id: utilizadorId, ...alvo },
  })
}

export function removerAmbito(ambitoId: string): Promise<void> {
  return apiRequest<void>(`/representantes/ambitos/${ambitoId}`, { method: 'DELETE' })
}

export function descreverAmbito(ambito: Ambito): string {
  if (ambito.curso) return `Curso ${ambito.curso.codigo} — ${ambito.curso.nome}`
  if (ambito.unidade_curricular) return `UC ${ambito.unidade_curricular.codigo} — ${ambito.unidade_curricular.nome}`
  return 'Âmbito desconhecido'
}
