import { useId, useRef, useState, type FormEvent } from 'react'

import { ApiError } from '../../services/api/client'
import { pedirRevisao } from './api'

function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'Tens de iniciar sessão para pedir revisões.'
    if (error.status === 403) return 'Não podes pedir a revisão de um material teu.'
    if (error.status === 404) return 'Este material já não existe.'
    if (error.status === 409) return 'Este material já não aceita pedidos de revisão.'
    if (error.status === 422) return 'Indica o que deve ser melhorado.'
  }
  return 'Não foi possível contactar o servidor. Tenta novamente.'
}

/** US-044 — pedir ao autor a revisão de um material, com o que deve ser melhorado (RF-047). */
export function PedirRevisao({ materialId, materialTitulo }: { materialId: string; materialTitulo: string }) {
  const id = useId()
  const botaoRef = useRef<HTMLButtonElement>(null)
  const [aberto, setAberto] = useState(false)
  const [motivo, setMotivo] = useState('')
  const [erroMotivo, setErroMotivo] = useState<string | null>(null)
  const [erroEnvio, setErroEnvio] = useState<string | null>(null)
  const [aEnviar, setAEnviar] = useState(false)
  const [sucesso, setSucesso] = useState('')

  function abrir() {
    setAberto(true)
    setSucesso('')
    requestAnimationFrame(() => document.getElementById(`${id}-motivo`)?.focus())
  }

  function fechar() {
    setAberto(false)
    setMotivo('')
    setErroMotivo(null)
    setErroEnvio(null)
    botaoRef.current?.focus()
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!motivo.trim()) {
      setErroMotivo('Indica o que deve ser melhorado neste material.')
      document.getElementById(`${id}-motivo`)?.focus()
      return
    }

    setErroMotivo(null)
    setAEnviar(true)
    setErroEnvio(null)
    try {
      await pedirRevisao(materialId, motivo.trim())
      fechar()
      setSucesso('Pedido de revisão enviado. O autor do material vai considerá-lo.')
    } catch (error) {
      setErroEnvio(describeError(error))
    } finally {
      setAEnviar(false)
    }
  }

  return (
    <div className="pedido-revisao">
      <button
        ref={botaoRef}
        type="button"
        className="button"
        aria-expanded={aberto}
        aria-controls={`${id}-form`}
        onClick={aberto ? fechar : abrir}
      >
        Pedir revisão
      </button>

      <p className={sucesso ? 'status' : 'visually-hidden'} role="status" aria-live="polite">
        {sucesso}
      </p>

      {aberto && (
        <form
          id={`${id}-form`}
          className="curso-form"
          aria-label={`Pedir revisão de ${materialTitulo}`}
          noValidate
          onSubmit={(event) => void handleSubmit(event)}
        >
          <div className="field">
            <label htmlFor={`${id}-motivo`}>O que deve ser melhorado</label>
            <textarea
              id={`${id}-motivo`}
              value={motivo}
              rows={4}
              maxLength={4000}
              onChange={(event) => setMotivo(event.target.value)}
              aria-invalid={erroMotivo ? 'true' : undefined}
              aria-describedby={erroMotivo ? `${id}-motivo-erro` : undefined}
            />
            {erroMotivo && (
              <p id={`${id}-motivo-erro`} className="field-error">
                {erroMotivo}
              </p>
            )}
          </div>

          {erroEnvio && (
            <div className="status status-error" role="alert">
              {erroEnvio}
            </div>
          )}

          <div className="form-actions">
            <button type="submit" className="button button-primary" disabled={aEnviar}>
              {aEnviar ? 'A enviar…' : 'Enviar pedido'}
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