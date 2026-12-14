"""Cria a tabela registo_auditoria (US-014).

Revision ID: 0009_create_registo_auditoria
Revises: 0008_create_utilizador
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_create_registo_auditoria"
down_revision: str | None = "0008_create_utilizador"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "registo_auditoria",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("responsavel_id", sa.Uuid(), nullable=False),
        sa.Column("operacao", sa.String(length=60), nullable=False),
        sa.Column("entidade", sa.String(length=40), nullable=False),
        sa.Column("entidade_id", sa.Uuid(), nullable=True),
        sa.Column("detalhes", sa.JSON(), nullable=False),
        sa.Column(
            "registado_em",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["responsavel_id"],
            ["utilizador.id"],
            name=op.f("fk_registo_auditoria_responsavel_id_utilizador"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_registo_auditoria")),
    )
    op.create_index(
        "ix_registo_auditoria_entidade",
        "registo_auditoria",
        ["entidade", "entidade_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_registo_auditoria_operacao"), "registo_auditoria", ["operacao"], unique=False
    )
    op.create_index(
        op.f("ix_registo_auditoria_registado_em"),
        "registo_auditoria",
        ["registado_em"],
        unique=False,
    )
    op.create_index(
        op.f("ix_registo_auditoria_responsavel_id"),
        "registo_auditoria",
        ["responsavel_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_registo_auditoria_responsavel_id"), table_name="registo_auditoria")
    op.drop_index(op.f("ix_registo_auditoria_registado_em"), table_name="registo_auditoria")
    op.drop_index(op.f("ix_registo_auditoria_operacao"), table_name="registo_auditoria")
    op.drop_index("ix_registo_auditoria_entidade", table_name="registo_auditoria")
    op.drop_table("registo_auditoria")
