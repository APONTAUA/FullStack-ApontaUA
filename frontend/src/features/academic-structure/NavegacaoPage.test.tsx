import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { NavegacaoPage } from './NavegacaoPage'
import type { Curso, MaterialResumo, Topico, UnidadeCurricular } from './api'

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const LEI: Curso = { id: 'c1', codigo: '8295', nome: 'Engenharia Informática' }
const PEI: UnidadeCurricular = { id: 'uc1', codigo: '40337', nome: 'Projeto em Engenharia Informática' }
const IES: UnidadeCurricular = { id: 'uc2', codigo: '40384', nome: 'Engenharia de Software' }
const REQUISITOS: Topico = { id: 't1', uc_id: 'uc1', nome: 'Requisitos', descricao: 'Levantamento', ordem: 0 }
const MATERIAL: MaterialResumo = {
  id: 'm1',
  titulo: 'Resumo de requisitos',
  descricao: 'Capítulos 1 a 3',
  categoria: 'apontamentos',
  origem: 'comunidade',
  ano_letivo: '2026/2027',
  uc_id: 'uc1',
  topico_id: 't1',
  publicado_em: '2026-11-20T10:00:00Z',
  pode_sugerir: true,
  pode_editar_metadados: true,
  versao_atual: { numero: 2, ficheiro: { nome_original: 'resumo.pdf', tipo: 'application/pdf', tamanho_bytes: 10 } },
}

let cursos: Curso[]
let materiais: MaterialResumo[]
let pedidos: string[]
let requisicoes: RequestInit[]

const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
  const url = String(input)
  pedidos.push(url)
  requisicoes.push(init ?? {})
  if (url.endsWith('/cursos')) return json(cursos)
  if (url.endsWith('/anos-letivos'))
    return json([
      { id: 'a1', ano_inicio: 2026, ano_fim: 2027 },
      { id: 'a2', ano_inicio: 2027, ano_fim: 2028 },
    ])
  if (url.endsWith('/anos-letivos/a1/semestres')) return json([{ id: 's1', numero: 1, ano_letivo_id: 'a1' }])
  if (url.endsWith('/anos-letivos/a2/semestres')) return json([{ id: 's2', numero: 2, ano_letivo_id: 'a2' }])
  if (url.endsWith('/cursos/c1/unidades-curriculares?ano_letivo_id=a1&semestre_id=s1')) return json([PEI])
  if (url.endsWith('/cursos/c1/unidades-curriculares?ano_letivo_id=a1')) return json([PEI])
  if (url.endsWith('/cursos/c1/unidades-curriculares?ano_letivo_id=a2')) return json([IES])
  if (url.endsWith('/cursos/c1/unidades-curriculares')) return json([IES, PEI])
  if (url.endsWith('/unidades-curriculares/uc1/topicos')) return json([REQUISITOS])
  if (url.endsWith('/materiais?topico_id=t1')) return json(materiais)
  if (url.endsWith('/materiais/m1')) return json({ id: 'm1', titulo: 'Resumo revisto', origem: 'comunidade', publicado_em: MATERIAL.publicado_em })
  return json({ detail: 'not found' }, 404)
})

beforeEach(() => {
  cursos = [LEI]
  materiais = [MATERIAL]
  pedidos = []
  requisicoes = []
  fetchMock.mockClear()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function percurso(): string[] {
  return within(screen.getByRole('navigation', { name: 'Percurso' }))
    .getAllByRole('listitem')
    .map((item) => item.textContent ?? '')
}

async function abrirCurso() {
  render(<NavegacaoPage />)
  fireEvent.click(await screen.findByRole('button', { name: /Engenharia Informática/ }))
  await screen.findByRole('button', { name: /Engenharia de Software/ })
}

describe('NavegacaoPage', () => {
  it('navega do curso até às notas de estudo de um tópico', async () => {
    await abrirCurso()

    fireEvent.click(screen.getByRole('button', { name: /Projeto em Engenharia Informática/ }))
    fireEvent.click(await screen.findByRole('button', { name: /Requisitos/ }))

    expect(await screen.findByText('Resumo de requisitos')).toBeInTheDocument()
    expect(screen.getByText(/Apontamentos · 2026\/2027/)).toBeInTheDocument()
    expect(screen.getByText(/versão 2 \(resumo\.pdf\)/)).toBeInTheDocument()
    expect(percurso()).toEqual(['Cursos', 'Engenharia Informática', 'Projeto em Engenharia Informática', 'Requisitos'])
  })

  it('filtra as unidades curriculares por ano letivo e semestre', async () => {
    await abrirCurso()

    expect(screen.getByLabelText('Semestre')).toBeDisabled()
    fireEvent.change(screen.getByLabelText('Ano letivo'), { target: { value: 'a1' } })
    await screen.findByRole('option', { name: '1.º semestre' })
    expect(await screen.findByRole('button', { name: /Projeto em Engenharia Informática/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Engenharia de Software/ })).not.toBeInTheDocument()
    expect(pedidos.some((url) => url.endsWith('ano_letivo_id=a1'))).toBe(true)

    fireEvent.change(screen.getByLabelText('Semestre'), { target: { value: 's1' } })

    expect(await screen.findByRole('button', { name: /Projeto em Engenharia Informática/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Engenharia de Software/ })).not.toBeInTheDocument()
    expect(pedidos.some((url) => url.endsWith('ano_letivo_id=a1&semestre_id=s1'))).toBe(true)
  })

  it('volta atrás pelo percurso', async () => {
    await abrirCurso()
    fireEvent.click(screen.getByRole('button', { name: /Projeto em Engenharia Informática/ }))
    await screen.findByRole('button', { name: /Requisitos/ })

    fireEvent.click(within(screen.getByRole('navigation', { name: 'Percurso' })).getByRole('button', { name: 'Cursos' }))

    expect(await screen.findByRole('heading', { name: 'Cursos' })).toBeInTheDocument()
    expect(percurso()).toEqual(['Cursos'])
  })

  it('avisa quando não há cursos', async () => {
    cursos = []
    render(<NavegacaoPage />)
    expect(await screen.findByText('Ainda não há cursos registados.')).toBeInTheDocument()
  })

  it('avisa quando o tópico não tem notas de estudo', async () => {
    materiais = []
    await abrirCurso()
    fireEvent.click(screen.getByRole('button', { name: /Projeto em Engenharia Informática/ }))
    fireEvent.click(await screen.findByRole('button', { name: /Requisitos/ }))

    expect(await screen.findByText('Este tópico ainda não tem notas de estudo publicadas.')).toBeInTheDocument()
  })

  it('permite ao autor editar metadados sem enviar ficheiro ou associação', async () => {
    await abrirCurso()
    fireEvent.click(screen.getByRole('button', { name: /Projeto em Engenharia Informática/ }))
    fireEvent.click(await screen.findByRole('button', { name: /Requisitos/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Editar metadados' }))

    const editor = screen.getByRole('region', { name: 'Editar metadados do material' })
    fireEvent.change(within(editor).getByLabelText('Título'), { target: { value: 'Resumo revisto' } })
    fireEvent.click(within(editor).getByRole('button', { name: 'Guardar metadados' }))

    expect(await screen.findByText(/foram atualizados/)).toBeInTheDocument()
    const patchIndex = requisicoes.findIndex((_, index) => pedidos[index].endsWith('/materiais/m1'))
    expect(requisicoes[patchIndex].method).toBe('PATCH')
    expect(JSON.parse(String(requisicoes[patchIndex].body))).toEqual({ titulo: 'Resumo revisto' })
    expect(String(requisicoes[patchIndex].body)).not.toMatch(/ficheiro|autor_id|uc_id|topico_id/)
    expect(within(editor).queryByLabelText('Ficheiro')).not.toBeInTheDocument()
  })

  it('não envia um PATCH quando o formulário é guardado sem alterações', async () => {
    await abrirCurso()
    fireEvent.click(screen.getByRole('button', { name: /Projeto em Engenharia Informática/ }))
    fireEvent.click(await screen.findByRole('button', { name: /Requisitos/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Editar metadados' }))

    const editor = screen.getByRole('region', { name: 'Editar metadados do material' })
    fireEvent.click(within(editor).getByRole('button', { name: 'Guardar metadados' }))

    expect(await screen.findByText('Não foram detetadas alterações aos metadados.')).toBeInTheDocument()
    expect(pedidos.some((url) => url.endsWith('/materiais/m1'))).toBe(false)
  })

  it('mostra um erro quando o servidor falha', async () => {
    fetchMock.mockImplementationOnce(async () => {
      throw new TypeError('offline')
    })
    render(<NavegacaoPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Não foi possível contactar o servidor.')
  })
})
