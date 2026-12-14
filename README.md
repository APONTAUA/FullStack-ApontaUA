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

- Consola de administração: http://localhost:8080/auth/admin (credenciais `KEYCLOAK_ADMIN` / `KEYCLOAK_ADMIN_PASSWORD` do `.env`).
- O realm `apontaua` é importado no arranque a partir de `keycloak/realm-apontaua.json`. Depois de alterar esse ficheiro, corre `docker compose up -d --force-recreate keycloak`.
- Utilizadores de teste (password `apontaua`, só para desenvolvimento): `ana` (administradora), `rui` (representante), `marta` (moderadora), `daniela` (docente), `eduardo` (estudante). Têm os mesmos ids que os utilizadores do seed `dev`.
- Para obter um token pelo terminal (só em desenvolvimento):

  ```bash
  curl -s -X POST http://localhost:8080/auth/realms/apontaua/protocol/openid-connect/token \
    -d grant_type=password -d client_id=apontaua-frontend -d username=eduardo -d password=apontaua
  ```
