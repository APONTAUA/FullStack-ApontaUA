export type Area = 'professores' | 'comunidade'

type Props = { onAbrir: (area: Area) => void }

// As duas áreas de materiais do site, explicadas na página inicial para que se perceba
// logo onde fica cada tipo de material.
const AREAS: { id: Area; icone: string; titulo: string; texto: string; exemplos: string[]; acao: string }[] = [
  {
    id: 'professores',
    icone: '🎓',
    titulo: 'Materiais dos professores',
    texto: 'Material oficial das cadeiras, importado do eLearning pelos representantes de curso.',
    exemplos: ['Slides das aulas', 'Enunciados', 'Exames de anos anteriores'],
    acao: 'Abrir materiais dos professores',
  },
  {
    id: 'comunidade',
    icone: '🤝',
    titulo: 'Materiais da comunidade',
    texto: 'Notas partilhadas por estudantes. Aqui também podes publicar as tuas e sugerir melhorias.',
    exemplos: ['Resumos', 'Exercícios resolvidos', 'Soluções'],
    acao: 'Abrir materiais da comunidade',
  },
]

export function InicioPage({ onAbrir }: Props) {
  return (
    <section className="areas" aria-label="Onde encontrar materiais">
      {AREAS.map((area) => (
        <article key={area.id} className={`area area-${area.id}`} aria-labelledby={`area-${area.id}`}>
          <span className="area-icone" aria-hidden="true">
            {area.icone}
          </span>
          <h2 id={`area-${area.id}`}>{area.titulo}</h2>
          <p>{area.texto}</p>
          <ul>
            {area.exemplos.map((exemplo) => (
              <li key={exemplo}>{exemplo}</li>
            ))}
          </ul>
          <button type="button" className="button button-primary" onClick={() => onAbrir(area.id)}>
            {area.acao}
          </button>
        </article>
      ))}
    </section>
  )
}
