import { useEffect, useRef, useState } from 'react'

import { AuditoriaPage } from '../features/auditoria/AuditoriaPage'
import { CursosAdminPage } from '../features/academic-structure/CursosAdminPage'
import { NavegacaoPage, type DestinoNavegacao } from '../features/academic-structure/NavegacaoPage'
import { CadeirasCarrossel } from '../features/home/CadeirasCarrossel'
import { InicioPage, type Area } from '../features/home/InicioPage'
import { TopicosAdminPage } from '../features/academic-structure/TopicosAdminPage'
import { ContribuicoesPage } from '../features/contributions/ContribuicoesPage'
import { PerfilPage } from '../features/perfil/PerfilPage'
import { PesquisaPage } from '../features/search/PesquisaPage'
import { SugestoesRecebidasPage } from '../features/suggestions/SugestoesRecebidasPage'
import { getUtilizadorAtual, type Papel } from '../features/utilizadores/api'
import { RepresentantesAdminPage } from '../features/representantes/RepresentantesAdminPage'
import { UtilizadoresAdminPage } from '../features/utilizadores/UtilizadoresAdminPage'
import { DEV_USERS, getDevUserId, setDevUserId } from '../services/api/client'
import type { Origem } from '../shared/Origem'

type Secao = 'inicio' | 'professores' | 'comunidade' | 'pesquisar' | 'cursos' | 'topicos' | 'utilizadores' | 'contribuicoes' | 'sugestoes' | 'auditoria' | 'representantes' | 'perfil'

type Sessao = { id: string | null; papeis: Papel[] }

// As secções do dia a dia de um estudante ficam à frente; as de gestão ficam num grupo à parte.
const SECOES: { id: Secao; label: string; gestao?: boolean; soAdministrador?: boolean }[] = [
  { id: 'inicio', label: 'Início' },
  { id: 'professores', label: 'Professores' },
  { id: 'comunidade', label: 'Comunidade' },
  { id: 'pesquisar', label: 'Pesquisar' },
  { id: 'contribuicoes', label: 'Contribuições' },
  { id: 'sugestoes', label: 'Sugestões' },
  { id: 'perfil', label: 'Perfil' },
  { id: 'cursos', label: 'Cursos', gestao: true },
  { id: 'topicos', label: 'Tópicos', gestao: true },
  { id: 'utilizadores', label: 'Utilizadores', gestao: true, soAdministrador: true },
  { id: 'representantes', label: 'Representantes', gestao: true, soAdministrador: true },
  { id: 'auditoria', label: 'Auditoria', gestao: true, soAdministrador: true },
]

// As duas páginas de materiais usam a mesma navegação, cada uma com a sua origem.
const PAGINAS_MATERIAIS: Record<Area, { origem: Origem; titulo: string; descricao: string }> = {
  professores: {
    origem: 'elearning',
    titulo: 'Materiais dos professores',
    descricao: 'Material oficial das cadeiras, importado do eLearning pelos representantes de curso.',
  },
  comunidade: {
    origem: 'comunidade',
    titulo: 'Materiais da comunidade',
    descricao: 'Notas partilhadas por estudantes. Escolhe um tópico para publicares as tuas.',
  },
}

function secaoDoEndereco(): Secao {
  const id = window.location.hash.replace(/^#\/?/, '')
  return SECOES.some((item) => item.id === id) ? (id as Secao) : 'inicio'
}

function Hero() {
  return (
    <section className="hero" aria-labelledby="hero-titulo">
      <h2 id="hero-titulo">
        Os apontamentos do DETI, <mark>num só sítio.</mark>
      </h2>
      <p className="hero-lead">Material dos professores e notas dos colegas, organizados por cadeira.</p>
    </section>
  )
}

function BotaoSecao({ item, atual, onClick }: { item: { id: Secao; label: string }; atual: boolean; onClick: () => void }) {
  return (
    <li>
      <button type="button" className="button" aria-current={atual ? 'page' : undefined} onClick={onClick}>
        {item.label}
      </button>
    </li>
  )
}

export function App() {
  const [devUserId, setDevUser] = useState(getDevUserId())
  const [sessao, setSessao] = useState<Sessao>({ id: null, papeis: [] })
  const [secao, setSecaoEstado] = useState<Secao>(secaoDoEndereco)

  // Cada página tem o seu endereço (#/professores, #/comunidade, …): dá para partilhar o link
  // e o botão «voltar» do browser funciona.
  useEffect(() => {
    // Fragmentos que não são rotas (p.ex. #conteudo, do «Saltar para o conteúdo») são âncoras
    // dentro da página atual e não podem mudar de secção.
    const aoMudar = () => {
      const hash = window.location.hash
      const id = hash.replace(/^#\/?/, '')
      if (hash === '' || hash.startsWith('#/') || SECOES.some((item) => item.id === id)) setSecaoEstado(secaoDoEndereco())
    }
    window.addEventListener('hashchange', aoMudar)
    return () => window.removeEventListener('hashchange', aoMudar)
  }, [])

  function setSecao(proxima: Secao) {
    setSecaoEstado(proxima)
    const hash = proxima === 'inicio' ? '' : `#/${proxima}`
    if (window.location.hash !== hash) window.history.pushState(null, '', hash || window.location.pathname)
  }
  const menuGestao = useRef<HTMLDetailsElement>(null)
  // Curso/UC escolhido num carrossel; o contador obriga a página de materiais a abrir de novo nesse ponto.
  const [destino, setDestino] = useState<{ pedido: number; valor: DestinoNavegacao } | null>(null)

  // US-009: as permissões mostradas na interface vêm dos papéis guardados no servidor.
  // O backend volta a verificar tudo; a interface só esconde o que o utilizador não pode usar.
  useEffect(() => {
    let active = true
    getUtilizadorAtual()
      .then((utilizador) => {
        if (active) setSessao({ id: utilizador.id, papeis: utilizador.papeis ?? [] })
      })
      .catch(() => {
        if (active) setSessao({ id: null, papeis: [] })
      })
    return () => {
      active = false
    }
  }, [devUserId])

  const canManage = sessao.papeis.includes('administrador')
  const secoes = SECOES.filter((item) => !item.soAdministrador || canManage)
  const secaoAtual = secoes.some((item) => item.id === secao) ? secao : 'inicio'

  function abrirNaNavegacao(valor: DestinoNavegacao) {
    setDestino((atual) => ({ pedido: (atual?.pedido ?? 0) + 1, valor }))
  }

  function changeUser(next: string) {
    setDevUserId(next)
    setDevUser(next)
  }

  const principais = secoes.filter((item) => !item.gestao)
  const gestao = secoes.filter((item) => item.gestao)
  const gestaoAtual = gestao.find((item) => item.id === secaoAtual)

  return (
    <div className="app">
      <a className="skip-link" href="#conteudo">
        Saltar para o conteúdo
      </a>
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <span className="brand-mark" aria-hidden="true">
              A
            </span>
            <div>
              <p className="app-eyebrow">Universidade de Aveiro · DETI</p>
              <h1>ApontaUA</h1>
            </div>
          </div>

          <nav aria-label="Secções" className="section-nav">
            <ul>
              {principais.map((item) => (
                <BotaoSecao key={item.id} item={item} atual={secaoAtual === item.id} onClick={() => setSecao(item.id)} />
              ))}
            </ul>
            {gestao.length > 0 && (
              <details ref={menuGestao} className="section-nav-gestao">
                <summary aria-current={gestaoAtual ? 'page' : undefined}>
                  {gestaoAtual ? `Gestão · ${gestaoAtual.label}` : 'Gestão'}
                </summary>
                <ul aria-label="Gestão">
                  {gestao.map((item) => (
                    <BotaoSecao
                      key={item.id}
                      item={item}
                      atual={secaoAtual === item.id}
                      onClick={() => {
                        setSecao(item.id)
                        menuGestao.current?.removeAttribute('open')
                      }}
                    />
                  ))}
                </ul>
              </details>
            )}
          </nav>
        </div>
      </header>

      <main id="conteudo" className="app-shell" tabIndex={-1}>
        {import.meta.env.DEV && (
          <aside className="dev-panel" aria-label="Opções de desenvolvimento">
            <label htmlFor="dev-user">Utilizador simulado (só em desenvolvimento)</label>
            <select id="dev-user" value={devUserId} onChange={(event) => changeUser(event.target.value)}>
              {DEV_USERS.map((option) => (
                <option key={option.id} value={option.id}>
                  {option.nome}
                </option>
              ))}
            </select>
          </aside>
        )}

        {secaoAtual === 'inicio' && <Hero />}
        {secaoAtual === 'inicio' && <InicioPage onAbrir={(area) => setSecao(area)} />}

        {/* A key obriga a recarregar os dados quando muda o utilizador ou os seus papéis. */}
        {(secaoAtual === 'professores' || secaoAtual === 'comunidade') && (
          <>
            <NavegacaoPage
              key={`${devUserId}-${secaoAtual}-${destino?.pedido ?? 0}`}
              inicial={destino?.valor}
              {...PAGINAS_MATERIAIS[secaoAtual]}
            />
            <CadeirasCarrossel
              key={`${devUserId}-carrossel`}
              area={secaoAtual}
              onAbrirUc={(uc, curso) => abrirNaNavegacao({ curso, uc })}
            />
          </>
        )}
        {secaoAtual === 'pesquisar' && <PesquisaPage key={devUserId} />}
        {secaoAtual === 'cursos' && <CursosAdminPage key={`${devUserId}-${canManage}`} canManage={canManage} />}
        {secaoAtual === 'topicos' && <TopicosAdminPage key={`${devUserId}-${canManage}`} canManage={canManage} />}
        {secaoAtual === 'contribuicoes' && <ContribuicoesPage key={devUserId} />}
        {secaoAtual === 'sugestoes' && <SugestoesRecebidasPage key={devUserId} />}
        {secaoAtual === 'perfil' && <PerfilPage key={devUserId} />}
        {secaoAtual === 'representantes' && <RepresentantesAdminPage key={devUserId} />}
        {secaoAtual === 'auditoria' && <AuditoriaPage key={devUserId} />}
        {secaoAtual === 'utilizadores' && <UtilizadoresAdminPage key={devUserId} utilizadorAtualId={sessao.id} />}
      </main>

      <footer className="app-footer">
        <p>
          <strong>ApontaUA</strong> · Notas de estudo partilhadas pela comunidade do DETI da Universidade de Aveiro
        </p>
      </footer>
    </div>
  )
}
