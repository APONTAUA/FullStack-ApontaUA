import Keycloak from 'keycloak-js'

/*
 * US-075: login com Keycloak. O modo é escolhido pelo AUTH_MODE do .env (ver compose.yaml).
 * Em 'dev' (por defeito) nada disto é usado e mantém-se o utilizador simulado.
 */
export const AUTH_MODE: 'dev' | 'keycloak' = import.meta.env.VITE_AUTH_MODE === 'keycloak' ? 'keycloak' : 'dev'

let instancia: Keycloak | undefined

function keycloak(): Keycloak {
  instancia ??= new Keycloak({
    url: import.meta.env.VITE_KEYCLOAK_URL || `${window.location.origin}/auth`,
    realm: import.meta.env.VITE_KEYCLOAK_REALM || 'apontaua',
    clientId: import.meta.env.VITE_KEYCLOAK_CLIENT_ID || 'apontaua-frontend',
  })
  return instancia
}

/** Redireciona para o login do Keycloak se ainda não houver sessão. Chamar uma única vez. */
export async function iniciarSessao(): Promise<void> {
  await keycloak().init({ onLoad: 'login-required', pkceMethod: 'S256', checkLoginIframe: false })
}

/** Access token válido por pelo menos 30 segundos; se não for possível renovar, volta ao login. */
export async function obterToken(): Promise<string> {
  const kc = keycloak()
  try {
    await kc.updateToken(30)
  } catch (error) {
    await kc.login()
    throw error
  }
  return kc.token!
}

export function utilizadorAtual(): { id: string; nome: string } {
  const { subject, tokenParsed } = keycloak()
  return { id: subject ?? '', nome: tokenParsed?.name || tokenParsed?.preferred_username || '' }
}

export async function terminarSessao(): Promise<void> {
  await keycloak().logout({ redirectUri: `${window.location.origin}/` })
}
