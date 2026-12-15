import { useRef, useState, type FormEvent } from 'react'

import { ApiError } from '../../services/api/client'
import {
  importarMaterialElearning,
  publicarMaterial,
  type CategoriaMaterial,
} from './api'

const CATEGORIAS: { value: CategoriaMaterial; label: string }[] = [
  { value: 'apontamentos', label: 'Apontamentos' },
  { value: 'apresentacao', label: 'Apresentação' },
  { value: 'exercicios', label: 'Exercícios' },
  { value: 'exame', label: 'Exame' },
  { value: 'solucoes', label: 'Soluções' },
  { value: 'outro', label: 'Outro' },
]

const FORMATOS = '.pdf,.md,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.jpg,.jpeg,.png'
const TAMANHO_MAXIMO_BYTES = 25 * 1024 * 1024
const TAMANHO_MAXIMO_TEXTO = '25 MiB (26 214 400 bytes)'

function isFile(value: FormDataEntryValue | null): value is File {
  return (
    value !== null &&
    typeof value === 'object' &&
    'name' in value &&
    typeof value.name === 'string' &&
    'size' in value &&
    typeof value.size === 'number'
  )
}

function mensagemErro(error: unknown, importing: boolean): string {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'Inicia sessão para continuar.'
    if (error.status === 403)
      return importing
        ? 'Não tens permissão para importar materiais nesta unidade curricular.'
        : 'Não tens permissão para publicar materiais.'
    if (error.status === 404) return 'A unidade curricular, o tópico ou o ano letivo já não existe.'
    if (error.status === 413) return 'O ficheiro excede o tamanho máximo permitido.'
    if (error.status === 415) return 'Formato não suportado ou conteúdo incompatível com a extensão. Escolhe PDF, Markdown, Word, Excel, PowerPoint, JPEG ou PNG.'
    if (error.status === 422) return 'Verifica os campos obrigatórios, o ano letivo e a associação académica.'
    if (error.status === 503) return 'O armazenamento de ficheiros está indisponível. Tenta novamente mais tarde.'
  }
  return 'Não foi possível publicar o material. Tenta novamente.'
}

export function PublicarMaterialForm({
  ucId,
  topicoId,
  onPublished,
  origem = 'comunidade',
}: {
  ucId: string
  topicoId: string
  onPublished: () => void
  origem?: 'comunidade' | 'elearning'
}) {
  const importing = origem === 'elearning'
  const formRef = useRef<HTMLFormElement>(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [fileError, setFileError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setFileError(null)
    setSuccess(null)
    setSubmitting(true)

    const values = new FormData(event.currentTarget)
    const inputFicheiro = event.currentTarget.elements.namedItem('ficheiro') as HTMLInputElement | null
    const ficheiro = inputFicheiro?.files?.[0] ?? null
    if (!isFile(ficheiro) || ficheiro.size === 0) {
      setError(`Seleciona um ficheiro não vazio para ${importing ? 'importar' : 'publicar'}.`)
      setSubmitting(false)
      return
    }
    if (ficheiro.size > TAMANHO_MAXIMO_BYTES) {
      setFileError(`O ficheiro excede o limite máximo de ${TAMANHO_MAXIMO_TEXTO}.`)
      setSubmitting(false)
      return
    }

    try {
      const enviar = importing ? importarMaterialElearning : publicarMaterial
      const material = await enviar({
        titulo: String(values.get('titulo') ?? '').trim(),
        descricao: String(values.get('descricao') ?? '').trim() || null,
        categoria: String(values.get('categoria')) as CategoriaMaterial,
        uc_id: ucId,
        topico_id: topicoId,
        ano_letivo: String(values.get('ano_letivo') ?? '').trim() || null,
        ficheiro,
      })
      formRef.current?.reset()
      setSuccess(
        importing
          ? `“${material.titulo}” foi importado do eLearning e já pode ser consultado neste tópico.`
          : `“${material.titulo}” foi publicado e já pode ser consultado neste tópico.`,
      )
      onPublished()
    } catch (requestError) {
      setError(mensagemErro(requestError, importing))
      if (requestError instanceof ApiError && requestError.status === 413) {
        setFileError(mensagemErro(requestError, importing))
      }
    } finally {
      setSubmitting(false)
    }
  }

  const prefix = `${importing ? 'importar-elearning' : 'publicar-material'}-${topicoId}`
  const submitLabel = importing ? 'Importar material' : 'Publicar material'
  const submittingLabel = importing ? 'A importar…' : 'A publicar…'

  return (
    <section aria-labelledby={`${prefix}-titulo`} className="subsection">
      <h4 id={`${prefix}-titulo`}>
        {importing ? 'Importar material do eLearning neste tópico' : 'Publicar material neste tópico'}
      </h4>
      <p className="form-hint">
        O material fica associado à unidade curricular e ao tópico selecionados. O autor e a data
        são atribuídos pelo servidor.
        {importing && ' A origem será registada como eLearning; não conta como publicação da comunidade.'}
      </p>
      <form
        ref={formRef}
        aria-label={importing ? 'Importar material do eLearning' : 'Publicar material'}
        className="curso-form material-publication-form"
        onSubmit={(e) => void submit(e)}
      >
        <div className="field">
          <label htmlFor={`${prefix}-titulo-input`}>Título</label>
          <input id={`${prefix}-titulo-input`} name="titulo" required maxLength={200} />
        </div>
        <div className="field">
          <label htmlFor={`${prefix}-descricao`}>Descrição (opcional)</label>
          <textarea id={`${prefix}-descricao`} name="descricao" maxLength={2000} rows={3} />
        </div>
        <div className="field">
          <label htmlFor={`${prefix}-categoria`}>Categoria</label>
          <select id={`${prefix}-categoria`} name="categoria" required defaultValue="">
            <option value="" disabled>Seleciona uma categoria</option>
            {CATEGORIAS.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor={`${prefix}-ano-letivo`}>Ano letivo do material (opcional)</label>
          <input
            id={`${prefix}-ano-letivo`}
            name="ano_letivo"
            inputMode="numeric"
            pattern="[0-9]{4}/[0-9]{4}"
            placeholder="2026/2027"
            aria-describedby={`${prefix}-ano-letivo-ajuda`}
          />
          <p id={`${prefix}-ano-letivo-ajuda`} className="field-help">
            Indica o ano do conteúdo, no formato AAAA/AAAA.
          </p>
        </div>
        <div className="field">
          <label htmlFor={`${prefix}-ficheiro`}>Ficheiro</label>
          <input
            id={`${prefix}-ficheiro`}
            name="ficheiro"
            type="file"
            accept={FORMATOS}
            required
            aria-describedby={`${prefix}-ficheiro-ajuda ${prefix}-ficheiro-erro`}
            aria-invalid={fileError ? true : undefined}
            onChange={(event) => {
              const selected = event.currentTarget.files?.[0]
              setFileError(
                selected && selected.size > TAMANHO_MAXIMO_BYTES
                  ? `O ficheiro excede o limite máximo de ${TAMANHO_MAXIMO_TEXTO}.`
                  : null,
              )
              setError(null)
            }}
          />
          <p id={`${prefix}-ficheiro-ajuda`} className="field-help">
            Formatos aceites: PDF, Markdown, Word, Excel, PowerPoint, JPEG e PNG. O conteúdo é
            validado pelo servidor. Tamanho máximo: {TAMANHO_MAXIMO_TEXTO}.
          </p>
          <p id={`${prefix}-ficheiro-erro`} className="field-error" aria-live="polite">
            {fileError}
          </p>
        </div>
        <div className="form-actions">
          <button type="submit" className="button button-primary" disabled={submitting}>
            {submitting ? submittingLabel : submitLabel}
          </button>
        </div>
      </form>
      {error && <p className="status status-error" role="alert">{error}</p>}
      {success && <p className="status status-success" role="status">{success}</p>}
    </section>
  )
}
