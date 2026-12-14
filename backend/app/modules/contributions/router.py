"""Contribuições públicas de um utilizador (US-050)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db_session
from backend.app.core.permissions import Papel, require_roles
from backend.app.modules.contributions import service
from backend.app.modules.contributions.schemas import ContribuicoesRead

router = APIRouter(prefix="/utilizadores")

Session = Annotated[AsyncSession, Depends(get_db_session)]

# Área autenticada (RF-015): qualquer papel pode ver as contribuições públicas.
AUTENTICADO = Depends(require_roles(*Papel))


@router.get(
    "/{autor_id}/contribuicoes",
    response_model=ContribuicoesRead,
    dependencies=[AUTENTICADO],
    summary="Lista as contribuições públicas de um utilizador",
)
async def ver_contribuicoes(
    autor_id: uuid.UUID,
    session: Session,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ContribuicoesRead:
    return await service.listar_contribuicoes(session, autor_id, limit=limit, offset=offset)
