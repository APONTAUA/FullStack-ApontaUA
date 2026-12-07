"""Cria a tabela ambito_representante (US-011).

Revision ID: 0010_create_ambito_representante
Revises: 0009_create_registo_auditoria
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_create_ambito_representante"
down_revision: str | None = "0009_create_registo_auditoria"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ambito_representante",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("utilizador_id", sa.Uuid(), nullable=False),
        sa.Column("curso_id", sa.Uuid(), nullable=True),
        sa.Column("unidade_curricular_id", sa.Uuid(), nullable=True),
        sa.Column(
            "atribuido_em",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(curso_id IS NULL) <> (unidade_curricular_id IS NULL)",
            name=op.f("ck_ambito_representante_curso_ou_unidade_curricular"),
        ),
        sa.ForeignKeyConstraint(
            ["curso_id"],
            ["curso.id"],
            name=op.f("fk_ambito_representante_curso_id_curso"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["unidade_curricular_id"],
            ["unidade_curricular.id"],
            name=op.f("fk_ambito_representante_unidade_curricular_id_unidade_curricular"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["utilizador_id"],
            ["utilizador.id"],
            name=op.f("fk_ambito_representante_utilizador_id_utilizador"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ambito_representante")),
        sa.UniqueConstraint(
            "utilizador_id", "curso_id", name="uq_ambito_representante_utilizador_curso"
        ),
        sa.UniqueConstraint(
            "utilizador_id",
            "unidade_curricular_id",
            name="uq_ambito_representante_utilizador_unidade_curricular",
        ),
    )
    for coluna in ["utilizador_id", "curso_id", "unidade_curricular_id"]:
        op.create_index(
            op.f(f"ix_ambito_representante_{coluna}"),
            "ambito_representante",
            [coluna],
            unique=False,
        )


def downgrade() -> None:
    for coluna in ["unidade_curricular_id", "curso_id", "utilizador_id"]:
        op.drop_index(op.f(f"ix_ambito_representante_{coluna}"), table_name="ambito_representante")
    op.drop_table("ambito_representante")
