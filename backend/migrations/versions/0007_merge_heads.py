"""merge academic periods and course unit association

Revision ID: 0007_merge_heads
Revises: 0006_link_material_ano_letivo, 9e2cfd989132
Create Date: 2026-11-30 02:20:58.416398

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "0007_merge_heads"
down_revision: str | Sequence[str] | None = ("0006_link_material_ano_letivo", "9e2cfd989132")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
