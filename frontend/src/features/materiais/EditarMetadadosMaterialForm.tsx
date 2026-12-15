import { useState, type FormEvent } from 'react'

import { ApiError } from '../../services/api/client'
import { atualizarMaterial, type CategoriaMaterial } from './api'

const CATEGORIAS: { value: CategoriaMaterial; label: string }[] = [
  { value: 'apontamentos', label: 'Apontamentos' },
  { value: 'apresentacao', label: 'Apresentação' },
  { value: 'exercicios', label: 'Exercícios' },
  { value: 'exame', label: 'Exame' },
  { value: 'solucoes', label: 'Soluções' },
  { value: 'outro', label: 'Outro' },
]

function mensagemErro(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'Inicia sessão para gerir este material.'
    if (error.status === 403) return 'Só o autor pode editar os metadados.'
    if (error.status === 404) return 'Este material já não existe.'
    if (error.status === 409) return 'Este material foi removido e já não pode ser editado.'
    if (error.status === 422) return 'Verifica o título, a categoria e o ano letivo.'
  }
  return 'Não foi possível atualizar o material. Tenta novamente.'
}

export function EditarMetadadosMaterialForm({
  material,
  onUpdated,
}: {
  material: {
    id: string
    titulo: string
    descricao: string | null
    categoria: CategoriaMaterial
    ano_letivo: string | null
  }
  onUpdated: () => void
}) {
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)
  const idPrefix = `editar-material-${material.id}`

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setSuccess(null)
    setSubmitting(true)

    const values = new FormData(event.currentTarget)
    const valores = {
      titulo: String(values.get('titulo') ?? '').trim(),
      descricao: String(values.get('descricao') ?? '').trim() || null,
      categoria: String(values.get('categoria')) as CategoriaMaterial,
      ano_letivo: String(values.get('ano_letivo') ?? '').trim() || null,
    }
    const dados: Partial<{
      titulo: string
      descricao: string | null
      categoria: CategoriaMaterial
      ano_letivo: string | null
    }> = {}

    if (valores.titulo !== material.titulo) dados.titulo = valores.titulo
    if (valores.descricao !== material.descricao) dados.descricao = valores.descricao
    if (valores.categoria !== material.categoria) dados.categoria = valores.categoria
    if (valores.ano_letivo !== material.ano_letivo) dados.ano_letivo = valores.ano_letivo

    try {
      if (Object.keys(dados).length === 0) {
        setSuccess('Não foram detetadas alterações aos metadados.')
        return
      }
      await atualizarMaterial(material.id, dados)
      setSuccess(`Os metadados de “${valores.titulo}” foram atualizados.`)
      onUpdated()
    } catch (requestError) {
      setError(mensagemErro(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section aria-labelledby={`${idPrefix}-heading`} className="subsection">
      <h4 id={`${idPrefix}-heading`}>Editar metadados do material</h4>
      <form className="curso-form material-metadata-form" onSubmit={(event) => void submit(event)}>
        <div className="field">
          <label htmlFor={`${idPrefix}-titulo`}>Título</label>
          <input
            id={`${idPrefix}-titulo`}
            name="titulo"
            required
            maxLength={200}
            defaultValue={material.titulo}
          />
        </div>
        <div className="field">
          <label htmlFor={`${idPrefix}-descricao`}>Descrição (opcional)</label>
          <textarea
            id={`${idPrefix}-descricao`}
            name="descricao"
            maxLength={2000}
            rows={3}
            defaultValue={material.descricao ?? ''}
          />
        </div>
        <div className="field">
          <label htmlFor={`${idPrefix}-categoria`}>Categoria</label>
          <select
            id={`${idPrefix}-categoria`}
            name="categoria"
            required
            defaultValue={material.categoria}
          >
            {CATEGORIAS.map(({ value, label }) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor={`${idPrefix}-ano-letivo`}>Ano letivo do material (opcional)</label>
          <input
            id={`${idPrefix}-ano-letivo`}
            name="ano_letivo"
            inputMode="numeric"
            pattern="[0-9]{4}/[0-9]{4}"
            placeholder="2026/2027"
            defaultValue={material.ano_letivo ?? ''}
            aria-describedby={`${idPrefix}-ano-letivo-help`}
          />
          <p id={`${idPrefix}-ano-letivo-help`} className="field-help">
            Indica o ano a que o conteúdo se refere, no formato AAAA/AAAA.
          </p>
        </div>
        <div className="form-actions">
          <button type="submit" className="button button-primary" disabled={submitting}>
            {submitting ? 'A guardar…' : 'Guardar metadados'}
          </button>
        </div>
      </form>
      {error && <p className="status status-error" role="alert">{error}</p>}
      {success && <p className="status status-success" role="status">{success}</p>}
    </section>
  )
}
