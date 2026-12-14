import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import * as api from './api'
import { BotaoDescarregar } from './BotaoDescarregar'

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const DOWNLOAD = {
  url: 'https://ficheiros.example/materiais/m1.pdf?assinatura=x',
  expira_em: '2026-11-30T12:05:00Z',
  nome_original: 'resumo.pdf',
  tipo: 'application/pdf',
  tamanho_bytes: 10,
  sha256: 'a'.repeat(64),
}

let resposta: Response
const fetchMock = vi.fn(async (_input: RequestInfo | URL) => resposta)

beforeEach(() => {
  resposta = json(DOWNLOAD)
  fetchMock.mockClear()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

function renderBotao() {
  render(<BotaoDescarregar materialId="m1" titulo="Resumo de requisitos" nomeFicheiro="resumo.pdf" />)
  return screen.getByRole('button', { name: 'Descarregar Resumo de requisitos (resumo.pdf)' })
}

describe('BotaoDescarregar', () => {
  it('pede o link temporário e abre-o', async () => {
    const abrir = vi.spyOn(api, 'abrirDownload').mockImplementation(() => {})

    fireEvent.click(renderBotao())

    await vi.waitFor(() => expect(abrir).toHaveBeenCalledWith(DOWNLOAD.url))
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/materiais\/m1\/download$/)
  })

  it.each([
    [401, 'Missing X-Dev-User-Id header (development only).', 'Tens de iniciar sessão para descarregar materiais.'],
    [403, 'The account is suspended.', 'Não tens permissão para descarregar este material.'],
  ])('avisa quando o pedido é recusado com %i', async (status, detail, mensagem) => {
    resposta = json({ detail }, status)
    const abrir = vi.spyOn(api, 'abrirDownload').mockImplementation(() => {})

    fireEvent.click(renderBotao())

    expect(await screen.findByRole('alert')).toHaveTextContent(mensagem)
    expect(abrir).not.toHaveBeenCalled()
  })

  it('avisa quando o ficheiro já não está disponível', async () => {
    resposta = json({ detail: 'The file for this material is not available.' }, 404)
    const abrir = vi.spyOn(api, 'abrirDownload').mockImplementation(() => {})

    fireEvent.click(renderBotao())

    expect(await screen.findByRole('alert')).toHaveTextContent('Este material ou o seu ficheiro já não está disponível.')
    expect(abrir).not.toHaveBeenCalled()
  })

  it('avisa quando o armazenamento está indisponível', async () => {
    resposta = json({ detail: 'File storage is temporarily unavailable.' }, 503)
    vi.spyOn(api, 'abrirDownload').mockImplementation(() => {})

    fireEvent.click(renderBotao())

    expect(await screen.findByRole('alert')).toHaveTextContent('O armazenamento de ficheiros está temporariamente indisponível. Tenta mais tarde.')
  })
})
