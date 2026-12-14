# FullStack-ApontaUA

Repositório da aplicação ApontaUA.

## Componentes

- `frontend/`: SPA React + TypeScript + Vite.
- `backend/`: API FastAPI organizada como monólito modular.
- `docs/ms3/legal/`: inventários e análise documental da MS3.

O microsite Docusaurus mantido no repositório de documentação é um projeto
separado e não faz parte desta aplicação.

O processo de branches e pull requests está descrito em
[docs/development/branching.md](docs/development/branching.md).

## Ambiente integrado com Docker

O Docker Compose inicia o frontend React/Vite, a API FastAPI, PostgreSQL e o
NGINX. Consulte o [guia do ambiente containerizado](docs/development/containerized-environment.md)
para pré-requisitos, portas, health checks e comandos.

Para executar os componentes diretamente na máquina, consulte
[frontend/README.md](frontend/README.md) e [backend/README.md](backend/README.md).

## Autenticação (Keycloak)

O Keycloak corre no Docker Compose e é servido pelo nginx em http://localhost:8080/auth.

| Variável | O que é | Desenvolvimento | Produção |
| --- | --- | --- | --- |
| `AUTH_MODE` | Como a API identifica o utilizador | `dev` (por defeito; cabeçalho `X-Dev-User-Id`) | `keycloak` (obrigatório) |
| `KEYCLOAK_ISSUER` | Emissor esperado nos tokens (`iss`) | `http://localhost:8080/auth/realms/apontaua` | `https://<domínio>/auth/realms/apontaua` |
| `KEYCLOAK_JWKS_URL` | Onde a API obtém as chaves públicas do realm | `http://keycloak:8080/auth/realms/apontaua/protocol/openid-connect/certs` | O mesmo caminho, no endereço interno do Keycloak na rede do deployment |
| `KEYCLOAK_CLIENT_ID` | Audiência esperada nos tokens (`aud`) | `apontaua-frontend` | `apontaua-frontend` |

> **Produção:** é obrigatório definir `AUTH_MODE=keycloak`. O modo `dev` só é aceite com `APP_ENV=development` ou `test`; fora disso, todas as rotas protegidas respondem `401`.

- Consola de administração: http://localhost:8080/auth/admin (credenciais `KEYCLOAK_ADMIN` / `KEYCLOAK_ADMIN_PASSWORD` do `.env`).
- O realm `apontaua` é importado no arranque a partir de `keycloak/realm-apontaua.json`. Depois de alterar esse ficheiro, corre `docker compose up -d --force-recreate keycloak`.
- Utilizadores de teste (password `apontaua`, só para desenvolvimento): `ana` (administradora), `rui` (representante), `marta` (moderadora), `daniela` (docente), `eduardo` (estudante). Têm os mesmos ids que os utilizadores do seed `dev`.
- Para confirmar que o realm foi importado, este URL tem de responder com `200`:

  ```bash
  curl -i http://localhost:8080/auth/realms/apontaua/.well-known/openid-configuration
  ```

- O login testa-se no browser, com `AUTH_MODE=keycloak` (disponível a partir da US-075). O cliente `apontaua-frontend` só aceita Authorization Code com PKCE; o password grant está desativado (RFC 9700).

### Ligar o login com Keycloak

O interruptor `AUTH_MODE` no `.env` controla o backend e o frontend ao mesmo tempo:

- `AUTH_MODE=dev` (por defeito): utilizador simulado, com o seletor «Utilizador simulado» e o cabeçalho `X-Dev-User-Id`.
- `AUTH_MODE=keycloak`: login real no Keycloak; a API só aceita `Authorization: Bearer <token>`.

Depois de mudar o valor, corre `docker compose up -d frontend api`.
