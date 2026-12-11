"""Pedidos de revisão de materiais (US-044, EPIC-06)."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.db_base import Base

MOTIVO_MAX_LENGTH = 4000


class PedidoRevisao(Base):
    """Pedido para o autor rever um material, com o que deve ser melhorado (RF-047).

    Fica numa tabela própria e nunca altera o material (critério 5). Guarda quem o
    submeteu e quando (critério 3).
    """

    __tablename__ = "pedido_revisao"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    # RESTRICT: o pedido é preservado (critério 4) e não se perde com o material.
    material_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("material.id", ondelete="RESTRICT"), index=True
    )
    autor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("utilizador.id", ondelete="SET NULL"), nullable=True, index=True
    )
    motivo: Mapped[str] = mapped_column(String(MOTIVO_MAX_LENGTH))
    submetido_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
