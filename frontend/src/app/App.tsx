import { useEffect, useState } from 'react'

import { AuditoriaPage } from '../features/auditoria/AuditoriaPage'
import { CursosAdminPage } from '../features/academic-structure/CursosAdminPage'
import { NavegacaoPage } from '../features/academic-structure/NavegacaoPage'
import { TopicosAdminPage } from '../features/academic-structure/TopicosAdminPage'
import { ContribuicoesPage } from '../features/contributions/ContribuicoesPage'
import { PerfilPage } from '../features/perfil/PerfilPage'
import { PesquisaPage } from '../features/search/PesquisaPage'
import { SugestoesRecebidasPage } from '../features/suggestions/SugestoesRecebidasPage'
import { getUtilizadorAtual, type Papel } from '../features/utilizadores/api'
import { RepresentantesAdminPage } from '../features/representantes/RepresentantesAdminPage'
import { UtilizadoresAdminPage } from '../features/utilizadores/UtilizadoresAdminPage'
import { DEV_USERS, getDevUserId, setDevUserId } from '../services/api/client'
import { AUTH_MODE, terminarSessao, utilizadorAtual } from '../services/auth/keycloak'

type Secao = 'navegar' | 'pesquisar' | 'cursos' | 'topicos' | 'utilizadores' | 'contribuicoes' | 'sugestoes' | 'auditoria' | 'representantes' | 'perfil'

type Sessao = { id: string | null; nome: string | null; papeis: Papel[] }

const SECOES: { id: Secao; label: string; soAdministrador?: boolean }[] = [
  { id: 'navegar', label: 'Navegar' },
  { id: 'pesquisar', label: 'Pesquisar' },
  { id: 'cursos', label: 'Cursos' },
  { id: 'topicos', label: 'Tópicos' },
  { id: 'contribuicoes', label: 'Contribuições' },
  { id: 'sugestoes', label: 'Sugestões recebidas' },
  { id: 'perfil', label: 'Perfil' },
  { id: 'utilizadores', label: 'Utilizadores', soAdministrador: true },
  { id: 'representantes', label: 'Representantes', soAdministrador: true },
  { id: 'auditoria', label: 'Auditoria', soAdministrador: true },
]

export function App() {
  const [devUserId, setDevUser] = useState(getDevUserId())
  // US-075: com Keycloak, a sessão já foi iniciada em main.tsx antes de a App ser desenhada.
  const autenticado = AUTH_MODE === 'keycloak' ? utilizadorAtual() : null
  const userId = autenticado?.id ?? devUserId
  const [sessao, setSessao] = useState<Sessao>({ id: null, nome: null, papeis: [] })
  const [secao, setSecao] = useState<Secao>('navegar')

  // US-009: as permissões mostradas na interface vêm dos papéis guardados no servidor.
  // O backend volta a verificar tudo; a interface só esconde o que o utilizador não pode usar.
  useEffect(() => {
    let active = true
    getUtilizadorAtual()
      .then((utilizador) => {
        if (active) setSessao({ id: utilizador.id, nome: utilizador.nome_visivel, papeis: utilizador.papeis ?? [] })
      })
      .catch(() => {
        if (active) setSessao({ id: null, nome: null, papeis: [] })
      })
    return () => {
      active = false
    }
  }, [userId])

  const canManage = sessao.papeis.includes('administrador')
  const secoes = SECOES.filter((item) => !item.soAdministrador || canManage)
  const secaoAtual = secoes.some((item) => item.id === secao) ? secao : 'navegar'

  function changeUser(next: string) {
    setDevUserId(next)
    setDevUser(next)
  }

  return (
    <main className="app-shell">
      <header className="app-header">
        <p className="app-eyebrow">Universidade de Aveiro</p>
        <h1>ApontaUA</h1>
        {autenticado && (
          <div className="session-bar">
            <span>{sessao.nome ?? autenticado.nome}</span>
            <button type="button" className="button" onClick={() => void terminarSessao()}>
              Sair
            </button>
          </div>
        )}
      </header>

      {!autenticado && import.meta.env.DEV && (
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

      <nav aria-label="Secções" className="section-nav">
        <ul>
          {secoes.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                className="button"
                aria-current={secaoAtual === item.id ? 'page' : undefined}
                onClick={() => setSecao(item.id)}
              >
                {item.label}
              </button>
            </li>
          ))}
        </ul>
      </nav>

      {/* A key obriga a recarregar os dados quando muda o utilizador ou os seus papéis. */}
      {secaoAtual === 'navegar' && <NavegacaoPage key={userId} />}
      {secaoAtual === 'pesquisar' && <PesquisaPage key={userId} />}
      {secaoAtual === 'cursos' && <CursosAdminPage key={`${userId}-${canManage}`} canManage={canManage} />}
      {secaoAtual === 'topicos' && <TopicosAdminPage key={`${userId}-${canManage}`} canManage={canManage} />}
      {secaoAtual === 'contribuicoes' && <ContribuicoesPage key={userId} />}
      {secaoAtual === 'sugestoes' && <SugestoesRecebidasPage key={userId} />}
      {secaoAtual === 'perfil' && <PerfilPage key={userId} />}
      {secaoAtual === 'representantes' && <RepresentantesAdminPage key={userId} />}
      {secaoAtual === 'auditoria' && <AuditoriaPage key={userId} />}
      {secaoAtual === 'utilizadores' && <UtilizadoresAdminPage key={userId} utilizadorAtualId={sessao.id} />}
    </main>
  )
}
