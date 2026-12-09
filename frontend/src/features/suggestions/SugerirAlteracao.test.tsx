import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { SugerirAlteracao } from './SugerirAlteracao'

const MATERIAL = '11111111-1111-4111-8111-111111111111'
const fetchMock = vi.fn()

function resposta(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function abrir() {
  render(<SugerirAlteracao materialId={MATERIAL} materialTitulo="Resumo de requisitos" />)
  fireEvent.click(screen.getByRole('button', { name: 'Sugerir alteração' }))
}

function preencher() {
  fireEvent.change(screen.getByLabelText('Título'), { target: { value: 'Corrigir a definição' } })
  fireEvent.change(screen.getByLabelText('O que propões alterar ou melhorar'), {
    target: { value: 'A definição de RNF está incompleta.' },
  })
}

describe('SugerirAlteracao', () => {
  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
  })

  it('abre o formulário e indica os campos obrigatórios', () => {
    abrir()

    expect(screen.getByRole('button', { name: 'Sugerir alteração' })).toHaveAttribute('aria-expanded', 'true')
    fireEvent.click(screen.getByRole('button', { name: 'Enviar sugestão' }))

    expect(screen.getByText('Indica um título para a sugestão.')).toBeInTheDocument()
    expect(screen.getByText('Descreve a alteração ou melhoria que propões.')).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('envia a sugestão com o anexo e confirma o envio', async () => {
    fetchMock.mockResolvedValue(resposta(201, { id: 'x', estado: 'pendente' }))
    abrir()
    preencher()
    const ficheiro = new File(['%PDF-1.7'], 'proposta.pdf', { type: 'application/pdf' })
    fireEvent.change(screen.getByLabelText('Ficheiro de apoio (opcional)'), { target: { files: [ficheiro] } })

    fireEvent.click(screen.getByRole('button', { name: 'Enviar sugestão' }))

    expect(await screen.findByText(/Sugestão enviada/)).toBeInTheDocument()
    const [url, opcoes] = fetchMock.mock.calls[0]
    expect(url).toContain(`/materiais/${MATERIAL}/sugestoes`)
    const corpo = opcoes.body as FormData
    expect(corpo.get('titulo')).toBe('Corrigir a definição')
    expect((corpo.get('anexo') as File).name).toBe('proposta.pdf')
    expect(screen.queryByRole('form')).not.toBeInTheDocument()
  })

  it('mostra o erro quando o material é da própria pessoa', async () => {
    fetchMock.mockResolvedValue(resposta(403, { detail: 'You cannot suggest changes to your own material.' }))
    abrir()
    preencher()

    fireEvent.click(screen.getByRole('button', { name: 'Enviar sugestão' }))

    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent('Não podes sugerir alterações a um material teu.'),
    )
  })
})