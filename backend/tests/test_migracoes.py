"""As migrações têm de formar uma só linha de histórico."""

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def test_migracoes_tem_uma_so_head() -> None:
    heads = ScriptDirectory.from_config(Config(str(ALEMBIC_INI))).get_heads()

    assert len(heads) == 1, (
        f"Há {len(heads)} heads de migração: {sorted(heads)}. "
        'Junta-as com `uv run alembic merge heads -m "..."`.'
    )
