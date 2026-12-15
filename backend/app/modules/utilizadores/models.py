"""Utilizador e atribuição de papéis (US-008), segundo o modelo de domínio do MS3."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    SmallInteger,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.db_base import Base
from backend.app.core.papeis import Papel

NOME_MAX_LENGTH = 120
EMAIL_MAX_LENGTH = 254
ANOS_EXPERIENCIA_MAX = 60


class CategoriaUtilizador(StrEnum):
    """Categoria institucional; fica desconhecida enquanto não for indicada (RN-010, RN-019I)."""

    ESTUDANTE = "estudante"
    DOCENTE = "docente"
    FUNCIONARIO = "funcionario"
    DESCONHECIDA = "desconhecida"


class EstadoVerificacao(StrEnum):
    """Distingue a afiliação confirmada por fonte institucional da declarada (RN-007)."""

    NAO_VERIFICADO = "nao_verificado"
    VERIFICADO = "verificado"


class EstadoConta(StrEnum):
    ATIVA = "ativa"
    SUSPENSA = "suspensa"


def _enum(enum_cls: type[StrEnum], name: str) -> Enum:
    # Guardado como texto, com CHECK, para não depender de tipos ENUM do PostgreSQL.
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda cls: [member.value for member in cls],
    )


class Utilizador(Base):
    """Conta interna com identificador permanente (RN-014); o email não identifica (RN-019)."""

    __tablename__ = "utilizador"
    __table_args__ = (
        CheckConstraint(
            f"anos_experiencia_docente BETWEEN 0 AND {ANOS_EXPERIENCIA_MAX}",
            name="anos_experiencia_docente_valido",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    nome_visivel: Mapped[str] = mapped_column(String(NOME_MAX_LENGTH))
    email: Mapped[str | None] = mapped_column(String(EMAIL_MAX_LENGTH), nullable=True)
    categoria: Mapped[CategoriaUtilizador] = mapped_column(
        _enum(CategoriaUtilizador, "categoria_utilizador"),
        default=CategoriaUtilizador.DESCONHECIDA,
    )
    estado_verificacao: Mapped[EstadoVerificacao] = mapped_column(
        _enum(EstadoVerificacao, "estado_verificacao"),
        default=EstadoVerificacao.NAO_VERIFICADO,
    )
    estado_conta: Mapped[EstadoConta] = mapped_column(
        _enum(EstadoConta, "estado_conta"), default=EstadoConta.ATIVA
    )
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # US-010: dados opcionais e declarados pelo próprio, para personalizar o perfil (RGPD, base
    # a). Não são confirmados pela UA e não mexem na categoria nem na verificação (critério 7).
    curso_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("curso.id", ondelete="SET NULL"), nullable=True, index=True
    )
    anos_experiencia_docente: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)

    atribuicoes: Mapped[list["AtribuicaoPapel"]] = relationship(
        back_populates="utilizador",
        lazy="selectin",
        order_by="AtribuicaoPapel.atribuido_em",
    )

    @property
    def papeis(self) -> list[Papel]:
        return sorted({a.papel for a in self.atribuicoes}, key=list(Papel).index)


class AtribuicaoPapel(Base):
    """Um papel atribuído a um utilizador; um utilizador pode ter vários papéis."""

    __tablename__ = "atribuicao_papel"
    __table_args__ = (
        UniqueConstraint("utilizador_id", "papel", name="uq_atribuicao_papel_utilizador_id_papel"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    utilizador_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("utilizador.id", ondelete="RESTRICT"), index=True
    )
    papel: Mapped[Papel] = mapped_column(_enum(Papel, "papel"))
    atribuido_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    utilizador: Mapped[Utilizador] = relationship(back_populates="atribuicoes")
