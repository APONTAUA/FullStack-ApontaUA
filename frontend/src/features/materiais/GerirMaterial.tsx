import { useState, type FormEvent } from 'react'

import { ApiError } from '../../services/api/client'
import { criarVersao, removerMaterial, type MaterialDetalhe } from './api'
import { FORMATOS, TAMANHO_MAXIMO_BYTES, TAMANHO_MAXIMO_TEXTO } from './ficheiros'

const CONFIRMACAO = 'Tens a certeza? O material deixa de estar visível, mas o histórico é guardado.'
const FICHEIRO_GRANDE = `O ficheiro excede o limite máximo de ${TAMANHO_MAXIMO_TEXTO}.`

function mensagemErro(error: unknown, fallback: string): string {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'Inicia sessão para gerir este material.'
    if (error.status === 403) return 'Só o autor pode alterar ou remover este material.'
    if (error.status === 404) return 'Este material já não existe.'
    if (error.status === 409)
      return 'Este material foi removido ou alterado entretanto. Atualiza a página e tenta novamente.'
    if (error.status === 413) return 'O ficheiro excede o tamanho máximo permitido.'
    if (error.status === 415) return 'Formato não suportado ou conteúdo incompatível com a extensão. Escolhe PDF, Markdown, Word, Excel, PowerPoint, JPEG ou PNG.'
    if (error.status === 422) return 'Verifica o ficheiro (não pode estar vazio) e o resumo da alteração.'
    if (error.status === 503) return 'O armazenamento de ficheiros está indisponível. Tenta novamente mais tarde.'
  }
  return fallback
}

/** US-031 — ações do autor sobre o seu material: nova versão e remoção. */
export function GerirMaterial({
  material,
  onNovaVersao,
  onRemovido,
}: {
  material: { id: string; titulo: string }
  onNovaVersao: (atualizado: MaterialDetalhe) => void
  onRemovido: () => void
}) {
  const [aberto, setAberto] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const prefix = `nova-versao-${material.id}`

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)

    const form = event.currentTarget
    const ficheiro = (form.elements.namedItem('ficheiro') as HTMLInputElement).files?.[0]
    const resumo = (form.elements.namedItem('resumo_alteracao') as HTMLTextAreaElement).value.trim()
    if (!ficheiro || ficheiro.size === 0) {
      setError('Seleciona um ficheiro não vazio.')
      return
    }
    if (ficheiro.size > TAMANHO_MAXIMO_BYTES) {
      setError(FICHEIRO_GRANDE)
      return
    }

    setBusy(true)
    try {
      const atualizado = await criarVersao(material.id, ficheiro, resumo || undefined)
      setAberto(false)
      onNovaVersao(atualizado)
    } catch (requestError) {
      setError(mensagemErro(requestError, 'Não foi possível publicar a nova versão. Tenta novamente.'))
    } finally {
      setBusy(false)
    }
  }

  async function remover() {
    if (!window.confirm(CONFIRMACAO)) return
    setError(null)
    setBusy(true)
    try {
      await removerMaterial(material.id)
      onRemovido()
    } catch (requestError) {
      setError(mensagemErro(requestError, 'Não foi possível remover o material. Tenta novamente.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <div className="row-actions">
        <button
          type="button"
          className="button-link"
          aria-expanded={aberto}
          disabled={busy}
          onClick={() => {
            setAberto((atual) => !atual)
            setError(null)
          }}
        >
          Nova versão
        </button>
        <button type="button" className="button-link" disabled={busy} onClick={() => void remover()}>
          Remover
        </button>
      </div>

      {aberto && (
        <form
          aria-label={`Nova versão de ${material.titulo}`}
          className="curso-form material-publication-form"
          onSubmit={(event) => void submit(event)}
        >
          <div className="field">
            <label htmlFor={`${prefix}-ficheiro`}>Ficheiro</label>
            <input
              id={`${prefix}-ficheiro`}
              name="ficheiro"
              type="file"
              accept={FORMATOS}
              required
              aria-describedby={`${prefix}-ficheiro-ajuda`}
            />
            <p id={`${prefix}-ficheiro-ajuda`} className="field-help">
              Os mesmos formatos aceites na publicação. Tamanho máximo: {TAMANHO_MAXIMO_TEXTO}.
            </p>
          </div>
          <div className="field">
            <label htmlFor={`${prefix}-resumo`}>Resumo da alteração (opcional)</label>
            <textarea id={`${prefix}-resumo`} name="resumo_alteracao" maxLength={500} rows={3} />
          </div>
          <div className="form-actions">
            <button type="submit" className="button button-primary" disabled={busy}>
              {busy ? 'A publicar…' : 'Publicar versão'}
            </button>
          </div>
        </form>
      )}

      {error && <p className="status status-error" role="alert">{error}</p>}
    </div>
  )
}
