import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { PublicarMaterialForm } from './PublicarMaterialForm'

const LIMITE = 25 * 1024 * 1024

function preparar() {
  const onPublished = vi.fn()
  render(<PublicarMaterialForm ucId="uc-1" topicoId="topic-1" onPublished={onPublished} />)
  fireEvent.change(screen.getByLabelText('Título'), { target: { value: 'Resumo' } })
  fireEvent.change(screen.getByLabelText('Categoria'), { target: { value: 'apontamentos' } })
  return { form: screen.getByRole('form', { name: 'Publicar material' }), onPublished }
}

function selecionar(tamanho: number) {
  const file = new File([new Uint8Array(tamanho)], 'resumo.pdf', { type: 'application/pdf' })
  fireEvent.change(screen.getByLabelText('Ficheiro'), { target: { files: [file] } })
}

function resposta(status = 201): Response {
  return new Response(
    JSON.stringify({ id: 'material-1', titulo: 'Resumo', origem: 'comunidade', publicado_em: '2026-12-10T10:00:00Z' }),
    { status, headers: { 'Content-Type': 'application/json' } },
  )
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('PublicarMaterialForm', () => {
  it('associa o campo de ficheiro à ajuda acessível e anuncia o limite exato', () => {
    preparar()
    const input = screen.getByLabelText('Ficheiro')
    const ids = input.getAttribute('aria-describedby')?.split(' ') ?? []
    expect(ids).toHaveLength(2)
    expect(ids.map((id) => document.getElementById(id)?.textContent).join(' ')).toContain(
      '25 MiB (26 214 400 bytes)',
    )
  })

  it('rejeita localmente ficheiros acima de 25 MiB sem chamar a API', () => {
    const { form } = preparar()
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    selecionar(LIMITE + 1)
    expect(screen.getByLabelText('Ficheiro')).toHaveAttribute('aria-invalid', 'true')
    fireEvent.submit(form)
    expect(screen.getByText(/excede o limite máximo de 25 MiB/)).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it.each([LIMITE - 1, LIMITE])('permite submeter um ficheiro de %i bytes', async (size) => {
    const { form, onPublished } = preparar()
    const fetchMock = vi.fn(
      (_input: RequestInfo | URL, _init?: RequestInit) => Promise.resolve(resposta()),
    )
    vi.stubGlobal('fetch', fetchMock)
    selecionar(size)
    fireEvent.submit(form)
    expect(await screen.findByRole('status')).toHaveTextContent('foi publicado')
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(onPublished).toHaveBeenCalledTimes(1)
  })

  it('importa eLearning por uma operação separada da publicação comunitária', async () => {
    const onPublished = vi.fn()
    render(
      <PublicarMaterialForm
        ucId="uc-1"
        topicoId="topic-1"
        origem="elearning"
        onPublished={onPublished}
      />,
    )
    const fetchMock = vi.fn().mockResolvedValue(resposta())
    vi.stubGlobal('fetch', fetchMock)
    fireEvent.change(screen.getByLabelText('Título'), { target: { value: 'Material importado' } })
    fireEvent.change(screen.getByLabelText('Categoria'), { target: { value: 'apontamentos' } })
    selecionar(10)
    fireEvent.submit(screen.getByRole('form', { name: 'Importar material do eLearning' }))

    expect(await screen.findByRole('status')).toHaveTextContent('foi importado do eLearning')
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(String(fetchMock.mock.calls[0][0])).toContain('/materiais/importacao-elearning')
    const request = fetchMock.mock.calls[0][1]!
    expect(request.method).toBe('POST')
    expect(request.body).toBeInstanceOf(FormData)
    expect((request.body as FormData).get('uc_id')).toBe('uc-1')
    expect((request.body as FormData).get('topico_id')).toBe('topic-1')
    expect(onPublished).toHaveBeenCalledTimes(1)
  })

  it('permite substituir um ficheiro excessivo e mostra o 413 do servidor', async () => {
    const { form } = preparar()
    const fetchMock = vi.fn().mockResolvedValue(resposta(413))
    vi.stubGlobal('fetch', fetchMock)
    selecionar(LIMITE + 1)
    selecionar(10)
    expect(screen.queryByText(/excede o limite máximo de 25 MiB/)).not.toBeInTheDocument()
    fireEvent.submit(form)
    expect(await screen.findByRole('alert')).toHaveTextContent('O ficheiro excede o tamanho máximo permitido.')
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(screen.getByLabelText('Ficheiro')).toHaveAttribute('aria-invalid', 'true')
  })
})
