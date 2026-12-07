"""Registo das operações administrativas (US-014, RF-088, RN-129 a RN-132)."""

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.db_base import Base

OPERACAO_MAX_LENGTH = 60
ENTIDADE_MAX_LENGTH = 40


class Operacao(StrEnum):
    """Operações registadas. Guardadas como texto, sem CHECK, para novas operações não
    precisarem de migração."""

    PAPEL_ATRIBUIDO = "papel_atribuido"
    PAPEL_REVOGADO = "papel_revogado"
    CONTA_SUSPENSA = "conta_suspensa"
    CONTA_REATIVADA = "conta_reativada"
    REPRESENTANTE_ATRIBUIDO = "representante_atribuido"
    REPRESENTANTE_REMOVIDO = "representante_removido"


class Entidade(StrEnum):
    UTILIZADOR = "utilizador"


class RegistoAuditoria(Base):
    """Uma operação administrativa: quem, o quê, sobre quê e quando (critérios 1 a 4).

    Não há operação que apague registos, e a chave para o responsável é RESTRICT: a conta
    não pode ser apagada enquanto houver registos dela (critério 8, RN-131).
    """

    __tablename__ = "registo_auditoria"
    __table_args__ = (Index("ix_registo_auditoria_entidade", "entidade", "entidade_id"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    responsavel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("utilizador.id", ondelete="RESTRICT"), index=True
    )
    operacao: Mapped[str] = mapped_column(String(OPERACAO_MAX_LENGTH), index=True)
    entidade: Mapped[str] = mapped_column(String(ENTIDADE_MAX_LENGTH))
    entidade_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    # Fotografia do contexto no momento (por exemplo, o nome do utilizador afetado), para
    # que o histórico continue legível mesmo que os dados mudem depois (RN-132).
    detalhes: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # Hora da aplicação, com microssegundos: o now() do PostgreSQL é o início da transação,
    # e dois registos da mesma transação ficariam empatados na ordenação.
    registado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        index=True,
    )
