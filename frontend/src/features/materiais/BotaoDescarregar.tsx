import { useState } from 'react'

import { ApiError } from '../../services/api/client'
import { abrirDownload, getDownload } from './api'

type Props = {
  materialId: string
  titulo: string
  nomeFicheiro: string
}

function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'Tens de iniciar sessão para descarregar materiais.'
    if (error.status === 403) return 'Não tens permissão para descarregar este material.'
    if (error.status === 404) return 'Este material ou o seu ficheiro já não está disponível.'
    if (error.status === 503) return 'O armazenamento de ficheiros está temporariamente indisponível. Tenta mais tarde.'
  }
  return 'Não foi possível contactar o servidor. Tenta novamente.'
}

/** US-030 — descarrega o ficheiro original de um material. */
export function BotaoDescarregar({ materialId, titulo, nomeFicheiro }: Props) {
  const [busy, setBusy] = useState(false)
  const [erro, setErro] = useState<string | null>(null)

  async function descarregar() {
    setBusy(true)
    setErro(null)
    try {
      const download = await getDownload(materialId)
      abrirDownload(download.url)
    } catch (error) {
      setErro(describeError(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="download">
      <button
        type="button"
        className="button"
        disabled={busy}
        aria-label={`Descarregar ${titulo} (${nomeFicheiro})`}
        onClick={() => void descarregar()}
      >
        {busy ? 'A preparar…' : 'Descarregar'}
      </button>
      {erro && (
        <p className="field-error" role="alert">
          {erro}
        </p>
      )}
    </div>
  )
}
