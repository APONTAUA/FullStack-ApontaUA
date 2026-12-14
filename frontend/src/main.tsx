import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import '@fontsource-variable/ibm-plex-sans'
import { AUTH_MODE, iniciarSessao } from './services/auth/keycloak'

async function arrancar() {
  const root = createRoot(document.getElementById('root')!)
  if (AUTH_MODE === 'keycloak') {
    try {
      await iniciarSessao()
    } catch {
      root.render(
        <main className="app-shell">
          <h1>ApontaUA</h1>
          <p className="status status-error" role="alert">
            Não foi possível iniciar sessão. Recarrega a página para tentar novamente.
          </p>
        </main>,
      )
      return
    }
  }
  root.render(
    <StrictMode>
      <App />
    </StrictMode>,
  )
}

void arrancar()
