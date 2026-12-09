import { useId, useRef, useState, type FormEvent } from 'react'

import { ApiError } from '../../services/api/client'
import { sugerirAlteracao } from './api'

type Erros = { titulo?: string; descricao?: string }

function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'Tens de iniciar sessão para sugerir alterações.'
    if (error.status === 403) return 'Não podes sugerir alterações a um material teu.'
    if (error.status === 404) return 'Este material já não existe.'
    if (error.status === 409) return 'Este material já não aceita sugestões.'
    if (error.status === 413) return 'O anexo é demasiado grande.'
    if (error.status === 415) return 'O formato do anexo não é aceite.'
    if (error.status === 422) return 'Verifica os campos: o título e a descrição são obrigatórios.'
  }
  return 'Não foi possível contactar o servidor. Tenta novamente.'
}

/** US-045 — sugerir uma alteração a um material de outro utilizador (RN-081, RN-082). */
export function SugerirAlteracao({ materialId, materialTitulo }: { materialId: string; materialTitulo: string }) {
  const id = useId()
  const botaoRef = useRef<HTMLButtonElement>(null)
  const [aberto, setAberto] = useState(false)
  const [titulo, setTitulo] = useState('')
  const [descricao, setDescricao] = useState('')
  const [anexo, setAnexo] = useState<File | null>(null)
  const [erros, setErros] = useState<Erros>({})
  const [erroEnvio, setErroEnvio] = useState<string | null>(null)
  const [aEnviar, setAEnviar] = useState(false)
  const [sucesso, setSucesso] = useState('')

  function abrir() {
    setAberto(true)
    setSucesso('')
    requestAnimationFrame(() => document.getElementById(`${id}-titulo`)?.focus())
  }

  function fechar() {
    setAberto(false)
    setTitulo('')
    setDescricao('')
    setAnexo(null)
    setErros({})
    setErroEnvio(null)
    botaoRef.current?.focus()
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const novos: Erros = {}
    if (!titulo.trim()) novos.titulo = 'Indica um título para a sugestão.'
    if (!descricao.trim()) novos.descricao = 'Descreve a alteração ou melhoria que propões.'
    setErros(novos)
    if (novos.titulo || novos.descricao) {
      document.getElementById(novos.titulo ? `${id}-titulo` : `${id}-descricao`)?.focus()
      return
    }

    setAEnviar(true)
    setErroEnvio(null)
    try {
      await sugerirAlteracao(materialId, { titulo: titulo.trim(), descricao: descricao.trim(), anexo })
      fechar()
      setSucesso('Sugestão enviada. O autor do material vai decidir se a aceita.')
    } catch (error) {
      setErroEnvio(describeError(error))
    } finally {
      setAEnviar(false)
    }
  }

  return (
    <div className="sugestao">
      <button
        ref={botaoRef}
        type="button"
        className="button"
        aria-expanded={aberto}
        aria-controls={`${id}-form`}
        onClick={aberto ? fechar : abrir}
      >
        Sugerir alteração
      </button>

      <p className={sucesso ? 'status' : 'visually-hidden'} role="status" aria-live="polite">
        {sucesso}
      </p>

      {aberto && (
        <form
          id={`${id}-form`}
          className="curso-form"
          aria-label={`Sugerir alteração a ${materialTitulo}`}
          noValidate
          onSubmit={(event) => void handleSubmit(event)}
        >
          <div className="field">
            <label htmlFor={`${id}-titulo`}>Título</label>
            <input
              id={`${id}-titulo`}
              value={titulo}
              maxLength={200}
              onChange={(event) => setTitulo(event.target.value)}
              aria-invalid={erros.titulo ? 'true' : undefined}
              aria-describedby={erros.titulo ? `${id}-titulo-erro` : undefined}
            />
            {erros.titulo && (
              <p id={`${id}-titulo-erro`} className="field-error">
                {erros.titulo}
              </p>
            )}
          </div>

          <div className="field">
            <label htmlFor={`${id}-descricao`}>O que propões alterar ou melhorar</label>
            <textarea
              id={`${id}-descricao`}
              value={descricao}
              rows={5}
              maxLength={4000}
              onChange={(event) => setDescricao(event.target.value)}
              aria-invalid={erros.descricao ? 'true' : undefined}
              aria-describedby={erros.descricao ? `${id}-descricao-erro` : undefined}
            />
            {erros.descricao && (
              <p id={`${id}-descricao-erro`} className="field-error">
                {erros.descricao}
              </p>
            )}
          </div>

          <div className="field">
            <label htmlFor={`${id}-anexo`}>Ficheiro de apoio (opcional)</label>
            <p id={`${id}-anexo-ajuda`} className="field-help">
              Os mesmos formatos aceites na publicação de materiais.
            </p>
            <input
              id={`${id}-anexo`}
              type="file"
              aria-describedby={`${id}-anexo-ajuda`}
              onChange={(event) => setAnexo(event.target.files?.[0] ?? null)}
            />
          </div>

          {erroEnvio && (
            <div className="status status-error" role="alert">
              {erroEnvio}
            </div>
          )}

          <div className="form-actions">
            <button type="submit" className="button button-primary" disabled={aEnviar}>
              {aEnviar ? 'A enviar…' : 'Enviar sugestão'}
            </button>
            <button type="button" className="button" onClick={fechar}>
              Cancelar
            </button>
          </div>
        </form>
      )}
    </div>
  )
}