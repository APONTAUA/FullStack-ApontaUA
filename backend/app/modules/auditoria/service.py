"""Registo e consulta das operações administrativas (US-014)."""

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.auditoria.models import Entidade, Operacao, RegistoAuditoria
from backend.app.modules.utilizadores.models import Utilizador


def registar(
    session: AsyncSession,
    *,
    responsavel_id: uuid.UUID,
    operacao: Operacao,
    entidade: Entidade,
    entidade_id: uuid.UUID | None = None,
    detalhes: dict[str, Any] | None = None,
) -> RegistoAuditoria:
    """Junta o registo à transação da operação, sem fazer commit.

    Quem chama faz o commit: a operação e o registo ficam guardados juntos, ou nenhum dos dois.
    """
    registo = RegistoAuditoria(
        responsavel_id=responsavel_id,
        operacao=operacao.value,
        entidade=entidade.value,
        entidade_id=entidade_id,
        detalhes=detalhes or {},
    )
    session.add(registo)
    return registo


@dataclass(frozen=True)
class Filtros:
    operacao: Operacao | None = None
    entidade: Entidade | None = None
    entidade_id: uuid.UUID | None = None
    responsavel_id: uuid.UUID | None = None


async def listar(
    session: AsyncSession, filtros: Filtros, *, limit: int, offset: int
) -> list[tuple[RegistoAuditoria, str]]:
    """Registos do mais recente para o mais antigo, com o nome do responsável (critério 6)."""
    consulta = select(RegistoAuditoria, Utilizador.nome_visivel).join(
        Utilizador, RegistoAuditoria.responsavel_id == Utilizador.id
    )
    if filtros.operacao is not None:
        consulta = consulta.where(RegistoAuditoria.operacao == filtros.operacao.value)
    if filtros.entidade is not None:
        consulta = consulta.where(RegistoAuditoria.entidade == filtros.entidade.value)
    if filtros.entidade_id is not None:
        consulta = consulta.where(RegistoAuditoria.entidade_id == filtros.entidade_id)
    if filtros.responsavel_id is not None:
        consulta = consulta.where(RegistoAuditoria.responsavel_id == filtros.responsavel_id)

    resultado = await session.execute(
        consulta.order_by(RegistoAuditoria.registado_em.desc(), RegistoAuditoria.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [(registo, nome) for registo, nome in resultado.all()]
