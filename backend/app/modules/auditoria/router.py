"""Consulta dos registos de auditoria (US-014, RF-089)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db_session
from backend.app.core.permissions import Papel, require_roles
from backend.app.modules.auditoria import service
from backend.app.modules.auditoria.models import Entidade, Operacao
from backend.app.modules.auditoria.schemas import RegistoAuditoriaRead, ResponsavelRead

router = APIRouter(prefix="/auditoria")

Session = Annotated[AsyncSession, Depends(get_db_session)]


@router.get(
    "",
    response_model=list[RegistoAuditoriaRead],
    # Critérios 6 e 7: só administradores consultam os registos.
    dependencies=[Depends(require_roles(Papel.ADMINISTRADOR))],
    summary="Lista as operações administrativas registadas",
)
async def listar(
    session: Session,
    operacao: Operacao | None = None,
    entidade: Entidade | None = None,
    entidade_id: uuid.UUID | None = None,
    responsavel_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[RegistoAuditoriaRead]:
    filtros = service.Filtros(
        operacao=operacao,
        entidade=entidade,
        entidade_id=entidade_id,
        responsavel_id=responsavel_id,
    )
    registos = await service.listar(session, filtros, limit=limit, offset=offset)
    return [
        RegistoAuditoriaRead(
            id=registo.id,
            operacao=registo.operacao,
            entidade=registo.entidade,
            entidade_id=registo.entidade_id,
            detalhes=registo.detalhes,
            registado_em=registo.registado_em,
            responsavel=ResponsavelRead(id=registo.responsavel_id, nome_visivel=nome),
        )
        for registo, nome in registos
    ]
