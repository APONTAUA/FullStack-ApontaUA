"""Identificação do utilizador e verificação de permissões (US-009).

Os papéis vêm da base de dados (`atribuicao_papel`) e são lidos em cada pedido, por isso uma
alteração de papéis vale logo para a decisão seguinte (US-009, critério 6). A autenticação, a
verificação institucional e a autorização são conceitos separados (critério 8): saber quem é o
utilizador não lhe dá permissões, e a reputação nunca entra nesta decisão (critério 7).

A autenticação institucional (EPIC-01) ainda não existe. Até lá, o utilizador é indicado no
cabeçalho `X-Dev-User-Id`, apenas quando `APP_ENV` está definido explicitamente como
`development` ou `test`. Se `APP_ENV` faltar ou tiver outro valor, todos os pedidos são
recusados, para que um deploy mal configurado não deixe as rotas protegidas abertas.

Quando o login existir, basta que `get_current_user` obtenha o identificador interno a partir da
sessão; as rotas continuam a usar as mesmas dependências.
"""

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings, settings
from backend.app.core.database import get_db_session
from backend.app.core.papeis import Papel
from backend.app.modules.utilizadores.models import EstadoConta, Utilizador

__all__ = [
    "CurrentUser",
    "CurrentUserId",
    "DEV_USER_HEADER",
    "Papel",
    "UtilizadorAutenticado",
    "dev_roles_enabled",
    "get_current_user",
    "require_roles",
]

DEV_USER_HEADER = "X-Dev-User-Id"


@dataclass(frozen=True)
class UtilizadorAutenticado:
    id: uuid.UUID
    papeis: frozenset[Papel]

    def tem_papel(self, *papeis: Papel) -> bool:
        return not self.papeis.isdisjoint(papeis)


def dev_roles_enabled(current: Settings) -> bool:
    """O utilizador simulado só vale com APP_ENV explícito e de desenvolvimento ou teste."""
    return "app_env" in current.model_fields_set and current.app_env in {"development", "test"}


def _nao_autenticado(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


async def get_current_user(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    x_dev_user_id: Annotated[
        str | None,
        Header(
            alias=DEV_USER_HEADER,
            description=(
                "UUID do utilizador de teste/desenvolvimento. Só é aceite com APP_ENV=development "
                "ou test; não é autenticação institucional."
            ),
        ),
    ] = None,
) -> UtilizadorAutenticado:
    if not dev_roles_enabled(settings):
        raise _nao_autenticado("Authentication is not configured yet.")
    if x_dev_user_id is None:
        raise _nao_autenticado(f"Missing {DEV_USER_HEADER} header (development only).")
    try:
        utilizador_id = uuid.UUID(x_dev_user_id.strip())
    except ValueError:
        raise _nao_autenticado(f"Invalid UUID in {DEV_USER_HEADER} header.") from None

    utilizador = await session.get(Utilizador, utilizador_id)
    if utilizador is None:
        raise _nao_autenticado("Unknown user.")
    if utilizador.estado_conta == EstadoConta.SUSPENSA:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="The account is suspended."
        )
    return UtilizadorAutenticado(id=utilizador.id, papeis=frozenset(utilizador.papeis))


CurrentUser = Annotated[UtilizadorAutenticado, Depends(get_current_user)]


async def get_current_user_id(utilizador: CurrentUser) -> uuid.UUID:
    """Identificador interno permanente do utilizador autenticado (RN-014, US-007)."""
    return utilizador.id


CurrentUserId = Annotated[uuid.UUID, Depends(get_current_user_id)]


def require_roles(*allowed: Papel) -> Callable[..., Awaitable[UtilizadorAutenticado]]:
    """Só deixa passar quem tem pelo menos um dos papéis indicados (US-009, critérios 1 a 4)."""

    async def dependency(utilizador: CurrentUser) -> UtilizadorAutenticado:
        if not utilizador.tem_papel(*allowed):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )
        return utilizador

    return dependency
