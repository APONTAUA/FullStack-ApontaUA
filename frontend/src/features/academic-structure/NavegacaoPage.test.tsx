import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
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
  pode_editar_metadados: false,
  versao_atual: { numero: 2, ficheiro: { nome_original: 'resumo.pdf', tipo: 'application/pdf', tamanho_bytes: 10 } },
}

let cursos: Curso[]
let materiais: MaterialResumo[]
let pedidos: string[]
let requisicoes: RequestInit[]
let corpoPublicacao: FormData | undefined
let erroPublicacao = false

const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
  const url = String(input)
  pedidos.push(url)
  requisicoes.push(init ?? {})
  if (url.endsWith('/materiais') && init?.method === 'POST') {
    corpoPublicacao = init.body as FormData
    if (erroPublicacao) return json({ detail: 'Formato ou conteúdo inválido.' }, 415)
    materiais = [
      {
        ...MATERIAL,
        id: 'm2',
        titulo: String(corpoPublicacao.get('titulo')),
        descricao: String(corpoPublicacao.get('descricao')),
        categoria: 'apontamentos',
        publicado_em: '2026-12-09T10:00:00Z',
        versao_atual: {
          numero: 1,
          ficheiro: {
            nome_original: 'notas.pdf',
            tipo: 'application/pdf',
            tamanho_bytes: 12,
          },
        },
      },
      ...materiais,
    ]
    return json(
      {
        id: 'm2',
        titulo: String(corpoPublicacao.get('titulo')),
        origem: 'comunidade',
        publicado_em: '2026-12-09T10:00:00Z',
      },
      201,
    )
  }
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
  if (url.endsWith('/materiais/m1/relacionados')) {
    return json([{
      id: 'm2',
      titulo: 'Exercícios relacionados',
      descricao: 'Exercícios complementares',
      categoria: 'exercicios',
      ano_letivo: '2026/2027',
      uc_id: 'uc1',
      topico_id: 't2',
      publicado_em: MATERIAL.publicado_em,
    }])
  }

  if (url.endsWith('/materiais/m2/relacionados')) return json([])

  if (url.endsWith('/materiais/m2')) {
    return json({
      ...MATERIAL,
      id: 'm2',
      titulo: 'Exercícios relacionados',
      categoria: 'exercicios',
      topico_id: 't2',
    })
  }

  if (url.endsWith('/materiais/m1') && init?.method !== 'PATCH') {
    return json(MATERIAL)
  }

  if (url.endsWith('/materiais/m1')) {
    if (init?.method === 'PATCH') {
      const updated = JSON.parse(String(init.body)) as Partial<MaterialResumo>
      materiais = [{ ...materiais[0], ...updated }]
      return json({ id: 'm1', titulo: materiais[0].titulo })
    }
    return json({ id: 'm1', titulo: 'Resumo revisto', origem: 'comunidade', publicado_em: MATERIAL.publicado_em })
  }
  if (url.endsWith('/materiais/m1/sugestoes')) return json({ id: 'suggestion-1' }, 201)
  if (url.endsWith('/materiais/m1/pedidos-revisao')) return json({ id: 'review-1' }, 201)
  return json({ detail: 'not found' }, 404)
})

beforeEach(() => {
  cursos = [LEI]
  materiais = [MATERIAL]
  pedidos = []
  requisicoes = []
  corpoPublicacao = undefined
  erroPublicacao = false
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

  it('na página dos professores mostra só materiais do eLearning e não deixa publicar', async () => {
    materiais = [MATERIAL, { ...MATERIAL, id: 'm3', titulo: 'Slides da aula 1', origem: 'elearning' }]
    render(<NavegacaoPage origem="elearning" titulo="Materiais dos professores" />)
    fireEvent.click(await screen.findByRole('button', { name: /Engenharia Informática/ }))
    fireEvent.click(await screen.findByRole('button', { name: /Projeto em Engenharia Informática/ }))
    fireEvent.click(await screen.findByRole('button', { name: /Requisitos/ }))

    expect(await screen.findByText('Slides da aula 1')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Materiais dos professores de Requisitos' })).toBeInTheDocument()
    expect(screen.getByText('Professores · eLearning')).toBeInTheDocument()
    expect(screen.queryByText('Resumo de requisitos')).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Publicar material neste tópico' })).not.toBeInTheDocument()
  })

  it('na página da comunidade mostra só materiais de estudantes e o formulário de publicação', async () => {
    materiais = [MATERIAL, { ...MATERIAL, id: 'm3', titulo: 'Slides da aula 1', origem: 'elearning' }]
    render(<NavegacaoPage origem="comunidade" titulo="Materiais da comunidade" />)
    fireEvent.click(await screen.findByRole('button', { name: /Engenharia Informática/ }))
    fireEvent.click(await screen.findByRole('button', { name: /Projeto em Engenharia Informática/ }))
    fireEvent.click(await screen.findByRole('button', { name: /Requisitos/ }))

    expect(await screen.findByText('Resumo de requisitos')).toBeInTheDocument()
    expect(screen.queryByText('Slides da aula 1')).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Publicar material neste tópico' })).toBeInTheDocument()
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
    expect(screen.queryByRole('navigation', { name: 'Percurso' })).not.toBeInTheDocument()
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
    materiais = [{ ...MATERIAL, pode_sugerir: false, pode_editar_metadados: true }]
    await abrirCurso()
    fireEvent.click(screen.getByRole('button', { name: /Projeto em Engenharia Informática/ }))
    fireEvent.click(await screen.findByRole('button', { name: /Requisitos/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Editar metadados' }))

    expect(screen.queryByRole('button', { name: 'Sugerir alteração' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Pedir revisão' })).not.toBeInTheDocument()

    const editor = screen.getByRole('region', { name: 'Editar metadados do material' })
    fireEvent.change(within(editor).getByLabelText('Título'), { target: { value: 'Resumo revisto' } })
    fireEvent.click(within(editor).getByRole('button', { name: 'Guardar metadados' }))

    expect(await screen.findByText(/foram atualizados/)).toBeInTheDocument()
    expect(await screen.findByText('Resumo revisto')).toBeInTheDocument()
    const patchIndex = requisicoes.findIndex((_, index) => pedidos[index].endsWith('/materiais/m1'))
    expect(requisicoes[patchIndex].method).toBe('PATCH')
    expect(JSON.parse(String(requisicoes[patchIndex].body))).toEqual({ titulo: 'Resumo revisto' })
    expect(String(requisicoes[patchIndex].body)).not.toMatch(/ficheiro|autor_id|uc_id|topico_id/)
    expect(within(editor).queryByLabelText('Ficheiro')).not.toBeInTheDocument()
  })

  it('não envia um PATCH quando o formulário é guardado sem alterações', async () => {
    materiais = [{ ...MATERIAL, pode_sugerir: false, pode_editar_metadados: true }]
    await abrirCurso()
    fireEvent.click(screen.getByRole('button', { name: /Projeto em Engenharia Informática/ }))
    fireEvent.click(await screen.findByRole('button', { name: /Requisitos/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Editar metadados' }))

    const editor = screen.getByRole('region', { name: 'Editar metadados do material' })
    fireEvent.click(within(editor).getByRole('button', { name: 'Guardar metadados' }))

    expect(await screen.findByText('Não foram detetadas alterações aos metadados.')).toBeInTheDocument()
    expect(pedidos.some((url) => url.endsWith('/materiais/m1'))).toBe(false)
  })

  it('agrupa download, sugestão e pedido de revisão, respeitando a capacidade da API', async () => {
    await abrirCurso()
    fireEvent.click(screen.getByRole('button', { name: /Projeto em Engenharia Informática/ }))
    fireEvent.click(await screen.findByRole('button', { name: /Requisitos/ }))
    expect(await screen.findByText('Resumo de requisitos')).toBeInTheDocument()

    const actions = document.querySelector('.row-actions')
    expect(actions).not.toBeNull()
    expect(within(actions as HTMLElement).getByRole('button', { name: /Descarregar Resumo de requisitos/ })).toBeInTheDocument()
    expect(within(actions as HTMLElement).getByRole('button', { name: 'Sugerir alteração' })).toBeInTheDocument()
    expect(within(actions as HTMLElement).getByRole('button', { name: 'Pedir revisão' })).toBeInTheDocument()
    expect(within(actions as HTMLElement).queryByRole('button', { name: 'Editar metadados' })).not.toBeInTheDocument()

    fireEvent.click(within(actions as HTMLElement).getByRole('button', { name: 'Sugerir alteração' }))
    const suggestionForm = screen.getByRole('form', { name: 'Sugerir alteração a Resumo de requisitos' })
    fireEvent.change(within(suggestionForm).getByLabelText('Título'), {
      target: { value: 'Atualizar exemplo' },
    })
    fireEvent.change(within(suggestionForm).getByLabelText('O que propões alterar ou melhorar'), {
      target: { value: 'O exemplo deve refletir a regra atual.' },
    })
    fireEvent.click(within(suggestionForm).getByRole('button', { name: 'Enviar sugestão' }))
    expect(await screen.findByText(/Sugestão enviada/)).toBeInTheDocument()

    fireEvent.click(within(actions as HTMLElement).getByRole('button', { name: 'Pedir revisão' }))
    const reviewForm = screen.getByRole('form', { name: 'Pedir revisão de Resumo de requisitos' })
    fireEvent.change(within(reviewForm).getByLabelText('O que deve ser melhorado'), {
      target: { value: 'Rever o exemplo do capítulo 2.' },
    })
    fireEvent.click(within(reviewForm).getByRole('button', { name: 'Enviar pedido' }))
    expect(await screen.findByText(/Pedido de revisão enviado/)).toBeInTheDocument()

    expect(pedidos.some((url) => url.endsWith('/materiais/m1/sugestoes'))).toBe(true)
    expect(pedidos.some((url) => url.endsWith('/materiais/m1/pedidos-revisao'))).toBe(true)
  })

  it('publica um ficheiro no tópico atual e atualiza a lista sem campos de autoria', async () => {
    const user = userEvent.setup()
    await abrirCurso()
    fireEvent.click(screen.getByRole('button', { name: /Projeto em Engenharia Informática/ }))
    fireEvent.click(await screen.findByRole('button', { name: /Requisitos/ }))

    const form = screen.getByRole('form')
    fireEvent.change(within(form).getByLabelText('Título'), { target: { value: 'Resumo publicado' } })
    fireEvent.change(within(form).getByLabelText('Categoria'), { target: { value: 'apontamentos' } })
    const file = new window.File(['%PDF-1.7'], 'notas.pdf', { type: 'application/pdf' })
    const fileInput = within(form).getByLabelText('Ficheiro') as HTMLInputElement
    await user.upload(fileInput, file)
    expect(fileInput.files).toHaveLength(1)
    expect(fileInput.files?.[0].size).toBeGreaterThan(0)
    fireEvent.submit(form)

    expect(await screen.findByText('“Resumo publicado” foi publicado e já pode ser consultado neste tópico.')).toBeInTheDocument()
    expect(await screen.findByText('Resumo publicado')).toBeInTheDocument()
    expect(corpoPublicacao).toBeInstanceOf(FormData)
    expect(corpoPublicacao?.get('titulo')).toBe('Resumo publicado')
    expect(corpoPublicacao?.get('uc_id')).toBe('uc1')
    expect(corpoPublicacao?.get('topico_id')).toBe('t1')
    expect(corpoPublicacao?.get('ficheiro')).toMatchObject({ name: 'notas.pdf', type: 'application/pdf' })
    expect([...corpoPublicacao?.keys() ?? []]).not.toEqual(
      expect.arrayContaining(['autor_id', 'origem', 'estado', 'publicado_em']),
    )

    const postIndex = requisicoes.findIndex(
      (request, index) => pedidos[index].endsWith('/materiais') && request.method === 'POST',
    )
    expect(postIndex).toBeGreaterThanOrEqual(0)
    expect(new Headers(requisicoes[postIndex].headers).has('Content-Type')).toBe(false)
    expect(pedidos.filter((url) => url.endsWith('/materiais?topico_id=t1'))).toHaveLength(2)
  })

  it('apresenta a rejeição de formato comunicada pela API', async () => {
    const user = userEvent.setup()
    erroPublicacao = true
    await abrirCurso()
    fireEvent.click(screen.getByRole('button', { name: /Projeto em Engenharia Informática/ }))
    fireEvent.click(await screen.findByRole('button', { name: /Requisitos/ }))

    const form = screen.getByRole('form')
    fireEvent.change(within(form).getByLabelText('Título'), { target: { value: 'Ficheiro inválido' } })
    fireEvent.change(within(form).getByLabelText('Categoria'), { target: { value: 'apontamentos' } })
    const fileInput = within(form).getByLabelText('Ficheiro') as HTMLInputElement
    await user.upload(fileInput, new window.File(['invalid'], 'notas.pdf', { type: 'application/pdf' }))
    expect(fileInput.files).toHaveLength(1)
    fireEvent.submit(form)

    expect(await screen.findByText(/Formato não suportado ou conteúdo incompatível/)).toBeInTheDocument()
  })

  it('mostra um erro quando o servidor falha', async () => {
    fetchMock.mockImplementationOnce(async () => {
      throw new TypeError('offline')
    })
    render(<NavegacaoPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Não foi possível contactar o servidor.')
  })

  it('abre materiais relacionados a partir da navegação', async () => {
    await abrirCurso()

    fireEvent.click(
      screen.getByRole('button', { name: /Projeto em Engenharia Informática/ }),
    )
    fireEvent.click(
      await screen.findByRole('button', { name: /Requisitos/ }),
    )

    await screen.findByText('Resumo de requisitos')

    fireEvent.click(
      screen.getByRole('button', { name: 'Ver relacionados' }),
    )

    const secao = screen.getByRole('region', {
      name: 'Materiais relacionados',
    })

    expect(
      await within(secao).findByRole('heading', {
        name: 'Detalhes: Resumo de requisitos',
      }),
    ).toBeInTheDocument()

    fireEvent.click(
      await within(secao).findByRole('button', {
        name: /Exercícios relacionados/,
      }),
    )

    expect(
      await within(secao).findByRole('heading', {
        name: 'Detalhes: Exercícios relacionados',
      }),
    ).toBeInTheDocument()

    expect(
      pedidos.some((url) => url.endsWith('/materiais/m2')),
    ).toBe(true)

    fireEvent.click(
      screen.getByRole('button', { name: 'Ocultar relacionados' }),
    )

    expect(
      screen.queryByRole('region', { name: 'Materiais relacionados' }),
    ).not.toBeInTheDocument()
  })

})
