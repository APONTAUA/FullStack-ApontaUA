"""Sugestões de alteração a materiais de outros utilizadores (US-045, EPIC-06)."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.db_base import Base
from backend.app.modules.materials.models import _enum

TITULO_MAX_LENGTH = 200
DESCRICAO_MAX_LENGTH = 4000


class EstadoSugestao(StrEnum):
    # A US-045 só cria sugestões pendentes; aceitar e rejeitar é da US-046 (RN-083).
    PENDENTE = "pendente"
    ACEITE = "aceite"
    REJEITADA = "rejeitada"


class Sugestao(Base):
    """Sugestão sobre um material publicado por outra pessoa (RN-081).

    Fica numa tabela própria e nunca altera o material (RN-082). Guarda quem a submeteu
    e quando (RN-092).
    """

    __tablename__ = "sugestao"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    # RESTRICT: o histórico das sugestões não se perde com o material (RN-086).
    material_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("material.id", ondelete="RESTRICT"), index=True
    )
    autor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("utilizador.id", ondelete="SET NULL"), nullable=True, index=True
    )
    titulo: Mapped[str] = mapped_column(String(TITULO_MAX_LENGTH))
    descricao: Mapped[str] = mapped_column(String(DESCRICAO_MAX_LENGTH))
    # Ficheiro de apoio opcional; os bytes ficam no MinIO, como os dos materiais.
    anexo_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("stored_file.id", ondelete="RESTRICT"), nullable=True, unique=True
    )
    estado: Mapped[EstadoSugestao] = mapped_column(
        _enum(EstadoSugestao, "estado_sugestao"), default=EstadoSugestao.PENDENTE
    )
    submetida_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    decidida_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
