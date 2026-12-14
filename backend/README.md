# Backend ApontaUA

API REST em FastAPI, organizada como monólito modular. Cada domínio deve manter
as suas rotas, modelos e regras de negócio no respetivo pacote dentro de
`backend/app/modules/`; `api/router.py` agrega as rotas públicas.

## Arranque local

1. Copiar `.env.example` para `.env` e ajustar os valores locais.
2. Sincronizar as versões bloqueadas: `uv sync --locked --group build`.
3. Iniciar PostgreSQL (por exemplo, `docker compose up -d db`).
4. Criar ou atualizar as tabelas: `uv run alembic upgrade head`.
5. Iniciar a API: `uvicorn backend.app.main:app --reload`.

Para iniciar a stack integrada com Docker Compose, incluindo frontend, API,
PostgreSQL e NGINX, consulte
[`docs/development/containerized-environment.md`](../docs/development/containerized-environment.md).

OpenAPI fica disponível em `/api/v1/docs`. Os endpoints de estado são
`/api/v1/health/live` e `/api/v1/health/ready`.

`uv.lock` fixa as dependências runtime e a ferramenta de build. Alterações aos
intervalos declarados em `pyproject.toml` exigem revisão e regeneração do lock
com `uv lock`; não editar `uv.lock` manualmente.

## Migrações

As tabelas são criadas com Alembic (`backend/migrations/`). O URL da base de dados
vem das mesmas variáveis de ambiente da API; `alembic.ini` não guarda credenciais.

- Aplicar migrações: `uv run alembic upgrade head`.
- Criar uma migração depois de alterar modelos: `uv run alembic revision --autogenerate -m "descricao"`,
  rever o ficheiro gerado e importar o módulo novo em `backend/migrations/env.py`.
- Confirmar que os modelos e as migrações coincidem: `uv run alembic check`.

## Testes

`uv run --group test pytest` corre os testes com SQLite em memória, sem precisar de PostgreSQL.

## Utilizadores, papéis e permissões

Os utilizadores ficam na tabela `utilizador` e os papéis em `atribuicao_papel` (US-008). Um
utilizador pode ter vários papéis; não existe papel de curador. Só administradores atribuem e
revogam papéis, através de `/api/v1/utilizadores` e `/api/v1/utilizadores/{id}/papeis`.

As permissões são verificadas no backend em cada pedido, com os papéis lidos da base de dados
(US-009), por isso uma alteração de papéis vale logo para o pedido seguinte. A lógica está em
`backend/app/core/permissions.py` (`get_current_user` e `require_roles`).

Enquanto a autenticação institucional (EPIC-01) não existe, o utilizador é indicado no cabeçalho
`X-Dev-User-Id` (o UUID interno). Isto só funciona com `APP_ENV` definido explicitamente como
`development` ou `test`; caso contrário, as rotas protegidas devolvem 401. Quando o login
existir, só `get_current_user` muda.

Utilizadores iniciais (depois de `alembic upgrade head`):

```bash
# Um utilizador simulado por papel, para o seletor do frontend (só em development)
uv run python -m backend.app.modules.utilizadores.seed dev

# Primeiro administrador num ambiente novo
uv run python -m backend.app.modules.utilizadores.seed admin "Nome Visível" email@ua.pt
```

O material guarda o autor em `autor_id`. A chave estrangeira `material.autor_id → utilizador.id`
fica para uma migração própria, depois de confirmar que os dados existentes têm autores válidos.

## Materiais

`POST /api/v1/materiais` recebe um formulário `multipart/form-data` com os metadados
(`titulo`, `categoria`, `uc_id`, `topico_id` e, opcionalmente, `descricao` e `ano_letivo`)
e o ficheiro em `ficheiro`. Aceita PDF, MD, DOC/DOCX, XLS/XLSX, PPT/PPTX, JPEG e PNG, até
`MAX_UPLOAD_SIZE_MB`. O ficheiro vai para o MinIO e a publicação cria o material e a sua
versão 1.

`POST /api/v1/materiais/importacao-elearning` usa os mesmos campos, validação de formato e
armazenamento para uma importação manual. Só administradores ou representantes com âmbito na
unidade curricular podem importar. O backend grava a origem como `elearning`; o material não é
registado como publicação da comunidade. Esta rota não sincroniza nem consulta diretamente o
serviço eLearning.

`PATCH /api/v1/materiais/{id}/associacao` muda a UC e o tópico de um material
(`{"uc_id": ..., "topico_id": ...}`), com as mesmas validações da publicação. Só o autor
ou um administrador o podem fazer; as versões e o ficheiro não mudam.

`PATCH /api/v1/materiais/{id}` atualiza parcialmente título, descrição, categoria e ano letivo.
Só o autor do material da comunidade pode usar esta operação. Campos omitidos mantêm-se;
descrição e ano letivo podem ser limpos com `null`. Autoria, origem, data de publicação,
associação académica, ficheiro e versões não são alterados. Para mudar a associação, use a rota
`/associacao`.

## Persistência e integrações

PostgreSQL é a fonte de verdade. Ficheiros originais são guardados no caminho
persistente definido por `FILE_STORAGE_PATH`; a base de dados deverá guardar
metadados e referências. As credenciais OIDC e SMTP são apenas pontos de
configuração: os parâmetros reais dependem da confirmação institucional.

O `compose.yaml` é um ambiente de desenvolvimento local. Substituir credenciais,
definir segredos fora do repositório e configurar TLS, volumes e backups antes
de qualquer implantação partilhada ou de produção.
