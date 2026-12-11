"""Âmbito dos representantes de curso (US-011, RF-086, RN-024, RN-027)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.db_base import Base
from backend.app.modules.academic.models import Curso, UnidadeCurricular


class AmbitoRepresentante(Base):
    """Um curso ou uma unidade curricular pela qual um representante responde.

    Cada linha aponta para um curso ou para uma UC, nunca para os dois (critério 2). As
    chaves são RESTRICT: um curso ou UC com representantes não pode ser apagado sem antes
    retirar a associação (critério 6).
    """

    __tablename__ = "ambito_representante"
    __table_args__ = (
        CheckConstraint(
            "(curso_id IS NULL) <> (unidade_curricular_id IS NULL)",
            name="curso_ou_unidade_curricular",
        ),
        UniqueConstraint(
            "utilizador_id", "curso_id", name="uq_ambito_representante_utilizador_curso"
        ),
        UniqueConstraint(
            "utilizador_id",
            "unidade_curricular_id",
            name="uq_ambito_representante_utilizador_unidade_curricular",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    utilizador_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("utilizador.id", ondelete="RESTRICT"), index=True
    )
    curso_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("curso.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    unidade_curricular_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("unidade_curricular.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    atribuido_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), server_default=func.now()
    )

    curso: Mapped[Curso | None] = relationship(lazy="selectin")
    unidade_curricular: Mapped[UnidadeCurricular | None] = relationship(lazy="selectin")

    def descricao(self) -> str:
        alvo = self.curso or self.unidade_curricular
        return f"{alvo.codigo} — {alvo.nome}" if alvo else str(self.id)
