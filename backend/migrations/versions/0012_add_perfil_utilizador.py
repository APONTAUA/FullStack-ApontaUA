"""Acrescenta ao utilizador os dados opcionais do perfil (US-010).

Revision ID: 0012_add_perfil_utilizador
Revises: 0011_create_registo_descarga
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_add_perfil_utilizador"
down_revision: str | None = "0011_create_registo_descarga"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("utilizador", sa.Column("curso_id", sa.Uuid(), nullable=True))
    op.add_column(
        "utilizador", sa.Column("anos_experiencia_docente", sa.SmallInteger(), nullable=True)
    )
    op.create_foreign_key(
        op.f("fk_utilizador_curso_id_curso"),
        "utilizador",
        "curso",
        ["curso_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_utilizador_curso_id"), "utilizador", ["curso_id"], unique=False)
    op.create_check_constraint(
        op.f("ck_utilizador_anos_experiencia_docente_valido"),
        "utilizador",
        "anos_experiencia_docente BETWEEN 0 AND 60",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_utilizador_anos_experiencia_docente_valido"), "utilizador", type_="check"
    )
    op.drop_index(op.f("ix_utilizador_curso_id"), table_name="utilizador")
    op.drop_constraint(op.f("fk_utilizador_curso_id_curso"), "utilizador", type_="foreignkey")
    op.drop_column("utilizador", "anos_experiencia_docente")
    op.drop_column("utilizador", "curso_id")
