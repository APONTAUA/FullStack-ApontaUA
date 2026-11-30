"""Cria as tabelas utilizador e atribuicao_papel (US-008).

Também junta as duas cabeças de migração que existiam em dev.

Revision ID: 0007_create_utilizador
Revises: 0006_link_material_ano_letivo, 9e2cfd989132
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_create_utilizador"
down_revision: str | Sequence[str] | None = ("0006_link_material_ano_letivo", "9e2cfd989132")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=20)


def upgrade() -> None:
    op.create_table(
        "utilizador",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("nome_visivel", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column(
            "categoria",
            _enum("categoria_utilizador", "estudante", "docente", "funcionario", "desconhecida"),
            nullable=False,
        ),
        sa.Column(
            "estado_verificacao",
            _enum("estado_verificacao", "nao_verificado", "verificado"),
            nullable=False,
        ),
        sa.Column("estado_conta", _enum("estado_conta", "ativa", "suspensa"), nullable=False),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_utilizador")),
    )
    op.create_table(
        "atribuicao_papel",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("utilizador_id", sa.Uuid(), nullable=False),
        sa.Column(
            "papel",
            _enum("papel", "estudante", "docente", "representante", "moderador", "administrador"),
            nullable=False,
        ),
        sa.Column(
            "atribuido_em",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["utilizador_id"],
            ["utilizador.id"],
            name=op.f("fk_atribuicao_papel_utilizador_id_utilizador"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_atribuicao_papel")),
        sa.UniqueConstraint(
            "utilizador_id", "papel", name="uq_atribuicao_papel_utilizador_id_papel"
        ),
    )
    op.create_index(
        op.f("ix_atribuicao_papel_utilizador_id"),
        "atribuicao_papel",
        ["utilizador_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_atribuicao_papel_utilizador_id"), table_name="atribuicao_papel")
    op.drop_table("atribuicao_papel")
    op.drop_table("utilizador")
