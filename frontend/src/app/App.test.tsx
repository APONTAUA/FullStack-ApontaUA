import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { App } from './App'

describe('App', () => {
  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
    window.history.replaceState(null, '', '/')
  })

  it('cada página tem o seu endereço e o botão voltar funciona', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('[]', { status: 200 })))
    window.history.replaceState(null, '', '/#/professores')

    render(<App />)
    expect(screen.getByRole('button', { name: 'Professores' })).toHaveAttribute('aria-current', 'page')

    fireEvent.click(screen.getByRole('button', { name: 'Comunidade' }))
    expect(window.location.hash).toBe('#/comunidade')

    act(() => {
      window.history.replaceState(null, '', '/#/pesquisar')
      window.dispatchEvent(new HashChangeEvent('hashchange'))
    })
    const menu = screen.getByRole('navigation', { name: 'Secções' })
    expect(within(menu).getByRole('button', { name: 'Pesquisar' })).toHaveAttribute('aria-current', 'page')
    await screen.findAllByRole('heading')
  })

  it('o link «Saltar para o conteúdo» não muda de página', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('[]', { status: 200 })))
    window.history.replaceState(null, '', '/#/comunidade')

    render(<App />)
    expect(screen.getByRole('link', { name: 'Saltar para o conteúdo' })).toHaveAttribute('href', '#conteudo')

    act(() => {
      window.history.pushState(null, '', '/#conteudo')
      window.dispatchEvent(new HashChangeEvent('hashchange'))
    })
    const menu = screen.getByRole('navigation', { name: 'Secções' })
    expect(within(menu).getByRole('button', { name: 'Comunidade' })).toHaveAttribute('aria-current', 'page')
    expect(screen.getByRole('main')).toHaveAttribute('id', 'conteudo')
    await screen.findAllByRole('heading')
  })

  it('abre a página Perfil a partir do menu', async () => {
    // Os pedidos ficam pendentes: aqui só interessa a navegação, não os dados do perfil.
    vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>(() => {})))

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Perfil' }))

    expect(window.location.hash).toBe('#/perfil')
    expect(screen.getByRole('button', { name: 'Perfil' })).toHaveAttribute('aria-current', 'page')
  })

  it('a página inicial explica onde ficam os materiais dos professores e os da comunidade', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('[]', { status: 200 })))

    render(<App />)

    expect(screen.getByRole('heading', { name: 'ApontaUA' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Materiais dos professores' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Materiais da comunidade' })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Abrir materiais da comunidade' }))

    expect(screen.getByRole('button', { name: 'Comunidade' })).toHaveAttribute('aria-current', 'page')
    expect(screen.getByRole('heading', { name: 'Materiais da comunidade' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Cursos' })).toBeInTheDocument()
    expect(await screen.findByText('Ainda não há cursos registados.')).toBeInTheDocument()
  })

  it('a página Professores tem a navegação própria', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('[]', { status: 200 })))

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Professores' }))

    expect(screen.getByRole('heading', { name: 'Materiais dos professores' })).toBeInTheDocument()
    expect(await screen.findByText('Ainda não há cursos registados.')).toBeInTheDocument()
  })

  it('muda entre as secções Cursos e Tópicos', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('[]', { status: 200 })))

    render(<App />)
    const topicos = screen.getByRole('button', { name: 'Tópicos' })
    fireEvent.click(topicos)

    expect(topicos).toHaveAttribute('aria-current', 'page')
    expect(screen.getByRole('button', { name: 'Cursos' })).not.toHaveAttribute('aria-current')
    expect(screen.getByRole('heading', { name: 'Tópicos' })).toBeInTheDocument()
    expect(await screen.findByText('Ainda não há unidades curriculares registadas.')).toBeInTheDocument()
  })

  it('mostra a secção Utilizadores só a administradores', async () => {
    let papeis = ['administrador']
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) =>
        String(input).endsWith('/utilizadores/me')
          ? new Response(JSON.stringify({ id: 'u1', papeis }), { status: 200 })
          : new Response('[]', { status: 200 }),
      ),
    )

    render(<App />)
    expect(await screen.findByRole('button', { name: 'Utilizadores' })).toBeInTheDocument()

    cleanup()
    papeis = ['estudante']
    render(<App />)
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledWith(expect.stringMatching(/utilizadores\/me$/), expect.anything()))
    expect(screen.queryByRole('button', { name: 'Utilizadores' })).not.toBeInTheDocument()
  })

  it('abre a secção Contribuições', () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('[]', { status: 200 })))

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Contribuições' }))

    expect(screen.getByRole('heading', { name: 'Contribuições' })).toBeInTheDocument()
    expect(screen.getByLabelText('Identificador do utilizador')).toBeInTheDocument()
  })

  it('abre na página Comunidade a cadeira escolhida no carrossel', async () => {
    const LEI = { id: 'c1', codigo: 'LEI', nome: 'Licenciatura em Engenharia Informática' }
    const AED = { id: 'uc1', codigo: 'AED', nome: 'Algoritmos e Estruturas de Dados', curso_id: 'c1' }
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const caminho = new URL(String(input), 'http://localhost').pathname
        if (caminho.endsWith('/cursos')) return new Response(JSON.stringify([LEI]), { status: 200 })
        if (caminho.endsWith('/unidades-curriculares')) return new Response(JSON.stringify([AED]), { status: 200 })
        return new Response('[]', { status: 200 })
      }),
    )

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Comunidade' }))
    const carrossel = await screen.findByRole('region', { name: 'Cadeiras' })
    fireEvent.click(within(carrossel).getByRole('button', { name: /Algoritmos e Estruturas de Dados/ }))

    expect(await screen.findByRole('heading', { name: 'Tópicos de Algoritmos e Estruturas de Dados' })).toBeInTheDocument()
    expect(within(screen.getByRole('navigation', { name: 'Percurso' })).getByText('Licenciatura em Engenharia Informática')).toBeInTheDocument()
  })
})
