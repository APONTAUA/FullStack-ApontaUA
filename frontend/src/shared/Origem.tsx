/** Origem de um material (US-028): publicado por estudantes ou importado do eLearning dos professores. */
export type Origem = 'comunidade' | 'elearning'

const ROTULOS: Record<string, string> = {
  elearning: 'Professores · eLearning',
  comunidade: 'Comunidade',
}

export function EtiquetaOrigem({ origem }: { origem: string }) {
  return (
    <span className={`etiqueta-origem origem-${origem}`}>
      <span className="visually-hidden">Origem: </span>
      {ROTULOS[origem] ?? origem}
    </span>
  )
}
