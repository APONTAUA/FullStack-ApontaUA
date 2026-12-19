import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { UnidadeCurricular } from '../academic-structure/api'
import { PesquisaPage } from './PesquisaPage'
import type { MaterialPesquisa } from './api'

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

const PEI: UnidadeCurricular = {
  id: 'uc1',
  codigo: '40337',
  nome: 'Projeto em Engenharia Informática',
}

const IES: UnidadeCurricular = {
  id: 'uc2',
  codigo: '40384',
  nome: 'Engenharia de Software',
}

const MATERIAIS: MaterialPesquisa[] = [
  {
    id: 'm1',
    titulo: 'Algoritmos distribuídos',
    descricao: 'Resumo de algoritmos',
    categoria: 'apontamentos',
    origem: 'comunidade',
    ano_letivo: '2025/2026',
    uc_id: 'uc1',
    topico_id: 't1',
    autor_id: null,
    publicado_em: '2026-11-20T10:00:00Z',
  },
  {
    id: 'm2',
    titulo: 'Algoritmos e redes',
    descricao: null,
    categoria: 'exercicios',
    origem: 'elearning',
    ano_letivo: '2026/2027',
    uc_id: 'uc2',
    topico_id: 't2',
    autor_id: null,
    publicado_em: '2026-11-21T10:00:00Z',
  },
  {
    id: 'm3',
    titulo: 'Sistemas operativos',
    descricao: null,
    categoria: 'apontamentos',
    origem: 'comunidade',
    ano_letivo: '2026/2027',
    uc_id: 'uc2',
    topico_id: 't2',
    autor_id: null,
    publicado_em: '2026-11-22T10:00:00Z',
  },
  {
    id: 'm4',
    titulo: 'Algoritmos sem ano',
    descricao: null,
    categoria: 'apontamentos',
    origem: 'comunidade',
    ano_letivo: null,
    uc_id: 'uc1',
    topico_id: 't1',
    autor_id: null,
    publicado_em: '2026-11-23T10:00:00Z',
  },
]

let consultas: URL[]
let falharPesquisa: boolean

const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
  const url = new URL(String(input), 'http://localhost')

  if (url.pathname.endsWith('/unidades-curriculares')) {
    return json([PEI, IES])
  }

  if (url.pathname.endsWith('/anos-letivos')) {
    return json([
      { id: 'ano1', ano_inicio: 2025, ano_fim: 2026 },
      { id: 'ano2', ano_inicio: 2026, ano_fim: 2027 },
    ])
  }

  if (url.pathname.endsWith('/materiais/pesquisa')) {
    consultas.push(url)

    if (falharPesquisa) {
      return json({ detail: 'Erro interno' }, 500)
    }

    const q = (url.searchParams.get('q') ?? '').toLowerCase()
    const ucId = url.searchParams.get('uc_id')
    const categoria = url.searchParams.get('categoria')
    const anoLetivo = url.searchParams.get('ano_letivo')
    const origem = url.searchParams.get('origem')

    return json(
      MATERIAIS.filter(
        (material) =>
          material.titulo.toLowerCase().includes(q) &&
          (!ucId || material.uc_id === ucId) &&
          (!categoria || material.categoria === categoria) &&
          (!anoLetivo || material.ano_letivo === anoLetivo) &&
          (!origem || material.origem === origem),
      ),
    )
  }

  return json({ detail: 'not found' }, 404)
})

beforeEach(() => {
  consultas = []
  falharPesquisa = false
  fetchMock.mockClear()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function escreverPesquisa(termo: string) {
  fireEvent.change(screen.getByRole('searchbox', { name: 'Palavras-chave' }), {
    target: { value: termo },
  })
  fireEvent.click(screen.getByRole('button', { name: 'Pesquisar' }))
}

describe('PesquisaPage — US-034', () => {
  it('pesquisa materiais por palavra-chave sem filtro de UC', async () => {
    render(<PesquisaPage />)

    escreverPesquisa('algoritmos')

    expect(await screen.findByText('Algoritmos distribuídos')).toBeInTheDocument()
    expect(screen.getByText('Algoritmos e redes')).toBeInTheDocument()
    expect(screen.queryByText('Sistemas operativos')).not.toBeInTheDocument()

    expect(consultas[0].searchParams.get('q')).toBe('algoritmos')
    expect(consultas[0].searchParams.has('uc_id')).toBe(false)
  })

  it('combina a pesquisa com a UC e permite remover o filtro', async () => {
    render(<PesquisaPage />)

    await screen.findByRole('option', { name: /Engenharia de Software/ })

    fireEvent.change(screen.getByLabelText('Unidade curricular (opcional)'), {
      target: { value: 'uc2' },
    })

    escreverPesquisa('algoritmos')

    expect(await screen.findByText('Algoritmos e redes')).toBeInTheDocument()
    expect(screen.queryByText('Algoritmos distribuídos')).not.toBeInTheDocument()

    expect(consultas[0].searchParams.get('q')).toBe('algoritmos')
    expect(consultas[0].searchParams.get('uc_id')).toBe('uc2')

    fireEvent.click(screen.getByRole('button', { name: 'Remover filtro' }))

    expect(await screen.findByText('Algoritmos distribuídos')).toBeInTheDocument()
    expect(screen.getByText('Algoritmos e redes')).toBeInTheDocument()

    await waitFor(() => {
      expect(consultas).toHaveLength(2)
    })

    expect(consultas[1].searchParams.get('q')).toBe('algoritmos')
    expect(consultas[1].searchParams.has('uc_id')).toBe(false)
  })

  it('informa quando não existem resultados', async () => {
    render(<PesquisaPage />)

    escreverPesquisa('palavra-inexistente')

    expect(
      await screen.findByText('Não foram encontrados materiais para esta pesquisa.'),
    ).toBeInTheDocument()
  })

  it('mostra um erro quando a pesquisa falha', async () => {
    falharPesquisa = true
    render(<PesquisaPage />)

    escreverPesquisa('algoritmos')

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Não foi possível contactar o servidor.',
    )
  })
})

describe('PesquisaPage — US-035', () => {
  it('permite selecionar e pesquisar por categoria', async () => {
    render(<PesquisaPage />)

    for (const nome of [
      'Apontamentos',
      'Apresentação',
      'Exercícios',
      'Exame',
      'Soluções',
      'Outro',
    ]) {
      expect(screen.getByRole('option', { name: nome })).toBeInTheDocument()
    }

    fireEvent.change(screen.getByLabelText('Categoria (opcional)'), {
      target: { value: 'apontamentos' },
    })

    escreverPesquisa('algoritmos')

    expect(await screen.findByText('Algoritmos distribuídos')).toBeInTheDocument()
    expect(screen.queryByText('Algoritmos e redes')).not.toBeInTheDocument()

    expect(consultas[0].searchParams.get('categoria')).toBe('apontamentos')
    expect(consultas[0].searchParams.get('q')).toBe('algoritmos')
  })

  it('combina categoria e UC e permite remover apenas a categoria', async () => {
    render(<PesquisaPage />)

    await screen.findByRole('option', { name: /Engenharia de Software/ })

    fireEvent.change(screen.getByLabelText('Unidade curricular (opcional)'), {
      target: { value: 'uc2' },
    })

    fireEvent.change(screen.getByLabelText('Categoria (opcional)'), {
      target: { value: 'apontamentos' },
    })

    escreverPesquisa('algoritmos')

    expect(
      await screen.findByText('Não foram encontrados materiais para esta pesquisa.'),
    ).toBeInTheDocument()

    expect(consultas[0].searchParams.get('uc_id')).toBe('uc2')
    expect(consultas[0].searchParams.get('categoria')).toBe('apontamentos')

    fireEvent.click(screen.getByRole('button', { name: 'Remover categoria' }))

    expect(await screen.findByText('Algoritmos e redes')).toBeInTheDocument()

    await waitFor(() => {
      expect(consultas).toHaveLength(2)
    })

    expect(consultas[1].searchParams.get('uc_id')).toBe('uc2')
    expect(consultas[1].searchParams.has('categoria')).toBe(false)
    expect(screen.getByLabelText('Categoria (opcional)')).toHaveValue('')
    expect(screen.getByLabelText('Unidade curricular (opcional)')).toHaveValue('uc2')
  })
})

describe('PesquisaPage — US-036', () => {
  it('filtra por ano letivo e permite remover o filtro', async () => {
    render(<PesquisaPage />)

    await screen.findByRole('option', { name: '2025/2026' })
    escreverPesquisa('algoritmos')

    expect(await screen.findByText('Algoritmos sem ano')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Ano letivo (opcional)'), {
      target: { value: '2025/2026' },
    })

    await waitFor(() => {
      expect(consultas).toHaveLength(2)
      expect(screen.getByText('Algoritmos distribuídos')).toBeInTheDocument()
      expect(screen.queryByText('Algoritmos e redes')).not.toBeInTheDocument()
      expect(screen.queryByText('Algoritmos sem ano')).not.toBeInTheDocument()
    })

    expect(consultas[1].searchParams.get('ano_letivo')).toBe('2025/2026')

    fireEvent.change(screen.getByLabelText('Ano letivo (opcional)'), {
      target: { value: '2026/2027' },
    })

    await waitFor(() => {
      expect(consultas).toHaveLength(3)
      expect(screen.getByText('Algoritmos e redes')).toBeInTheDocument()
      expect(screen.queryByText('Algoritmos distribuídos')).not.toBeInTheDocument()
      expect(screen.queryByText('Algoritmos sem ano')).not.toBeInTheDocument()
    })

    fireEvent.click(
      screen.getByRole('button', { name: 'Remover filtro de ano letivo' }),
    )

    expect(await screen.findByText('Algoritmos sem ano')).toBeInTheDocument()

    await waitFor(() => {
      expect(consultas).toHaveLength(4)
    })

    expect(consultas[3].searchParams.has('ano_letivo')).toBe(false)
  })

  it('combina ano letivo com unidade curricular e palavra-chave', async () => {
    render(<PesquisaPage />)

    await screen.findByRole('option', { name: /Engenharia de Software/ })
    await screen.findByRole('option', { name: '2026/2027' })

    fireEvent.change(screen.getByLabelText('Unidade curricular (opcional)'), {
      target: { value: 'uc2' },
    })

    fireEvent.change(screen.getByLabelText('Ano letivo (opcional)'), {
      target: { value: '2026/2027' },
    })

    escreverPesquisa('algoritmos')

    expect(await screen.findByText('Algoritmos e redes')).toBeInTheDocument()

    expect(consultas[0].searchParams.get('q')).toBe('algoritmos')
    expect(consultas[0].searchParams.get('uc_id')).toBe('uc2')
    expect(consultas[0].searchParams.get('ano_letivo')).toBe('2026/2027')

    fireEvent.change(screen.getByLabelText('Ano letivo (opcional)'), {
      target: { value: '2025/2026' },
    })

    expect(
      await screen.findByText('Não foram encontrados materiais para esta pesquisa.'),
    ).toBeInTheDocument()

    fireEvent.click(
      screen.getByRole('button', { name: 'Remover filtro de ano letivo' }),
    )

    expect(await screen.findByText('Algoritmos e redes')).toBeInTheDocument()

    await waitFor(() => {
      expect(consultas).toHaveLength(3)
    })

    expect(consultas[2].searchParams.get('uc_id')).toBe('uc2')
    expect(consultas[2].searchParams.has('ano_letivo')).toBe(false)
  })
})

describe('PesquisaPage — US-035 + US-036', () => {
  it('combina categoria e ano letivo e permite remover a categoria', async () => {
    render(<PesquisaPage />)

    await screen.findByRole('option', { name: '2025/2026' })

    fireEvent.change(screen.getByLabelText('Categoria (opcional)'), {
      target: { value: 'apontamentos' },
    })
    fireEvent.change(screen.getByLabelText('Ano letivo (opcional)'), {
      target: { value: '2025/2026' },
    })

    escreverPesquisa('algoritmos')

    expect(await screen.findByText('Algoritmos distribuídos')).toBeInTheDocument()
    expect(screen.queryByText('Algoritmos e redes')).not.toBeInTheDocument()
    expect(screen.queryByText('Algoritmos sem ano')).not.toBeInTheDocument()

    expect(consultas[0].searchParams.get('categoria')).toBe('apontamentos')
    expect(consultas[0].searchParams.get('ano_letivo')).toBe('2025/2026')

    fireEvent.click(screen.getByRole('button', { name: 'Remover categoria' }))

    await waitFor(() => {
      expect(consultas).toHaveLength(2)
    })

    expect(consultas[1].searchParams.has('categoria')).toBe(false)
    expect(consultas[1].searchParams.get('ano_letivo')).toBe('2025/2026')
    expect(screen.getByLabelText('Ano letivo (opcional)')).toHaveValue('2025/2026')
  })
})

describe('PesquisaPage — US-037', () => {
  it('filtra por comunidade e eLearning e permite remover a origem', async () => {
    render(<PesquisaPage />)

    expect(screen.getByRole('option', { name: 'Todas as origens' })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: 'Comunidade' })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: 'eLearning' })).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Origem (opcional)'), {
      target: { value: 'elearning' },
    })

    escreverPesquisa('algoritmos')

    expect(await screen.findByText('Algoritmos e redes')).toBeInTheDocument()
    expect(screen.queryByText('Algoritmos distribuídos')).not.toBeInTheDocument()
    expect(consultas[0].searchParams.get('origem')).toBe('elearning')

    fireEvent.change(screen.getByLabelText('Origem (opcional)'), {
      target: { value: 'comunidade' },
    })

    expect(await screen.findByText('Algoritmos distribuídos')).toBeInTheDocument()

    await waitFor(() => {
      expect(screen.queryByText('Algoritmos e redes')).not.toBeInTheDocument()
    })

    expect(consultas[1].searchParams.get('origem')).toBe('comunidade')

    fireEvent.click(screen.getByRole('button', { name: 'Remover origem' }))

    expect(await screen.findByText('Algoritmos e redes')).toBeInTheDocument()

    await waitFor(() => {
      expect(consultas).toHaveLength(3)
    })

    expect(consultas[2].searchParams.has('origem')).toBe(false)
    expect(screen.getByLabelText('Origem (opcional)')).toHaveValue('')
  })

  it('combina origem, categoria e unidade curricular', async () => {
    render(<PesquisaPage />)

    await screen.findByRole('option', { name: /Engenharia de Software/ })

    fireEvent.change(screen.getByLabelText('Unidade curricular (opcional)'), {
      target: { value: 'uc2' },
    })

    fireEvent.change(screen.getByLabelText('Categoria (opcional)'), {
      target: { value: 'exercicios' },
    })

    fireEvent.change(screen.getByLabelText('Origem (opcional)'), {
      target: { value: 'elearning' },
    })

    escreverPesquisa('algoritmos')

    expect(await screen.findByText('Algoritmos e redes')).toBeInTheDocument()
    expect(screen.queryByText('Algoritmos distribuídos')).not.toBeInTheDocument()

    expect(consultas[0].searchParams.get('uc_id')).toBe('uc2')
    expect(consultas[0].searchParams.get('categoria')).toBe('exercicios')
    expect(consultas[0].searchParams.get('origem')).toBe('elearning')

    fireEvent.click(screen.getByRole('button', { name: 'Remover origem' }))

    await waitFor(() => {
      expect(consultas).toHaveLength(2)
    })

    expect(consultas[1].searchParams.has('origem')).toBe(false)
    expect(consultas[1].searchParams.get('uc_id')).toBe('uc2')
    expect(consultas[1].searchParams.get('categoria')).toBe('exercicios')
  })
})

describe('PesquisaPage — US-038', () => {
  it('combina os quatro filtros e altera a ordenação sem os perder', async () => {
    render(<PesquisaPage />)

    await screen.findByRole('option', { name: /Engenharia de Software/ })
    await screen.findByRole('option', { name: '2026/2027' })

    fireEvent.change(screen.getByLabelText('Unidade curricular (opcional)'), {
      target: { value: 'uc2' },
    })
    fireEvent.change(screen.getByLabelText('Categoria (opcional)'), {
      target: { value: 'exercicios' },
    })
    fireEvent.change(screen.getByLabelText('Ano letivo (opcional)'), {
      target: { value: '2026/2027' },
    })
    fireEvent.change(screen.getByLabelText('Origem (opcional)'), {
      target: { value: 'elearning' },
    })

    escreverPesquisa('algoritmos')

    expect(await screen.findByText('Algoritmos e redes')).toBeInTheDocument()

    await waitFor(() => {
      expect(consultas).toHaveLength(1)
    })

    const primeira = consultas[0].searchParams
    expect(primeira.get('uc_id')).toBe('uc2')
    expect(primeira.get('categoria')).toBe('exercicios')
    expect(primeira.get('ano_letivo')).toBe('2026/2027')
    expect(primeira.get('origem')).toBe('elearning')
    expect(primeira.get('ordenacao')).toBe('data')

    fireEvent.change(screen.getByLabelText('Ordenar por'), {
      target: { value: 'relevancia' },
    })

    await waitFor(() => {
      expect(consultas).toHaveLength(2)
    })

    const segunda = consultas[1].searchParams
    expect(segunda.get('ordenacao')).toBe('relevancia')
    expect(segunda.get('uc_id')).toBe('uc2')
    expect(segunda.get('categoria')).toBe('exercicios')
    expect(segunda.get('ano_letivo')).toBe('2026/2027')
    expect(segunda.get('origem')).toBe('elearning')

    fireEvent.click(screen.getByRole('button', { name: 'Remover origem' }))

    await waitFor(() => {
      expect(consultas).toHaveLength(3)
    })

    const terceira = consultas[2].searchParams
    expect(terceira.has('origem')).toBe(false)
    expect(terceira.get('uc_id')).toBe('uc2')
    expect(terceira.get('categoria')).toBe('exercicios')
    expect(terceira.get('ano_letivo')).toBe('2026/2027')
    expect(terceira.get('ordenacao')).toBe('relevancia')
  })
})
