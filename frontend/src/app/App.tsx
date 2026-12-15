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

type Secao = 'navegar' | 'pesquisar' | 'cursos' | 'topicos' | 'utilizadores' | 'contribuicoes' | 'sugestoes' | 'auditoria' | 'representantes' | 'perfil'

type Sessao = { id: string | null; papeis: Papel[] }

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
  const [sessao, setSessao] = useState<Sessao>({ id: null, papeis: [] })
  const [secao, setSecao] = useState<Secao>('navegar')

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
  const canImportElearning = sessao.papeis.some((papel) =>
    ['administrador', 'representante'].includes(papel),
  )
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
      </header>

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
      {secaoAtual === 'navegar' && (
        <NavegacaoPage
          key={devUserId}
          canImportElearning={canImportElearning}
          canManage={canManage}
        />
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
  )
}
