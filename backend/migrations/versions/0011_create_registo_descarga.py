"""Cria a tabela registo_descarga (US-030, para a US-051).

Revision ID: 0011_create_registo_descarga
Revises: 0010_create_pedido_revisao
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_create_registo_descarga"
down_revision: str | None = "0010_create_pedido_revisao"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "registo_descarga",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("material_id", sa.Uuid(), nullable=False),
        sa.Column("versao", sa.Integer(), nullable=False),
        sa.Column("utilizador_id", sa.Uuid(), nullable=True),
        sa.Column(
            "descarregado_em",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["material_id"],
            ["material.id"],
            name=op.f("fk_registo_descarga_material_id_material"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["utilizador_id"],
            ["utilizador.id"],
            name=op.f("fk_registo_descarga_utilizador_id_utilizador"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_registo_descarga")),
    )
    for coluna in ["material_id", "utilizador_id"]:
        op.create_index(
            op.f(f"ix_registo_descarga_{coluna}"), "registo_descarga", [coluna], unique=False
        )


def downgrade() -> None:
    for coluna in ["utilizador_id", "material_id"]:
        op.drop_index(op.f(f"ix_registo_descarga_{coluna}"), table_name="registo_descarga")
    op.drop_table("registo_descarga")
