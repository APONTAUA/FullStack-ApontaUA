# Frontend ApontaUA

Aplicação React + TypeScript + Vite. Este scaffold contém apenas a estrutura e
uma página inicial mínima; autenticação, rotas, estado e funcionalidades ainda
não foram implementados.

## Estrutura

```text
src/
  app/                 composição da aplicação e providers
  features/            módulos funcionais descritos em features/README.md
  services/api/        configuração e cliente HTTP
  shared/              código reutilizado entre módulos
  styles/              estilos globais e tokens visuais
  assets/              imagens e outros recursos importados pelo código
main.tsx               ponto de entrada React
```

`public/` contém recursos servidos sem processamento pelo Vite. O frontend é
independente do microsite Docusaurus existente no repositório de documentação.

## Arranque

```bash
cp .env.example .env
npm ci
npm run dev
```

O `package-lock.json` deve acompanhar o `package.json`; `npm ci` instala as
versões nele fixadas. Requer Node.js 20.19+ ou 22.12+, de acordo com os
requisitos atuais do Vite.

## Docker Compose

O serviço `frontend` executa o servidor de desenvolvimento Vite dentro do
container. No ambiente integrado, o NGINX recebe o tráfego do browser e encaminha
os pedidos `/api/v1/` para a API. Consulte
[`docs/development/containerized-environment.md`](../docs/development/containerized-environment.md)
para iniciar a stack.

## Utilizador simulado em desenvolvimento

Enquanto a autenticação não existe, o modo de desenvolvimento mostra um seletor
"Utilizador simulado" e envia o utilizador escolhido no cabeçalho `X-Dev-User-Id`
(ver `src/services/api/client.ts`). Os papéis vêm do backend (`GET /api/v1/utilizadores/me`);
os utilizadores do seletor são criados com
`python -m backend.app.modules.utilizadores.seed dev`. O seletor e o cabeçalho não existem no
build de produção. Para usar a API fora do Docker, o pedido `/api/v1` tem de chegar ao
backend (por exemplo, através do NGINX do `compose.yaml`).
