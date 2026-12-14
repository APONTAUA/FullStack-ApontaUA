import os

# Tem de ser definido antes de importar a aplicação, que lê a configuração ao arrancar.
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("DB_PASSWORD", "test-only")
os.environ.setdefault("FILE_STORAGE_PATH", "./var/test-files")

from collections.abc import AsyncIterator  # noqa: E402

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import event  # noqa: E402
from sqlalchemy.ext.asyncio import (  # noqa: E402
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool  # noqa: E402

from backend.app.core.database import get_db_session  # noqa: E402
from backend.app.core.db_base import Base  # noqa: E402
from backend.app.core.papeis import Papel  # noqa: E402
from backend.app.main import app  # noqa: E402
from backend.app.modules.utilizadores.models import AtribuicaoPapel, Utilizador  # noqa: E402
from backend.tests.apoio import AUTOR, UTILIZADOR_POR_PAPEL  # noqa: E402


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    test_engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(test_engine.sync_engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _record) -> None:  # type: ignore[no-untyped-def]
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield test_engine
    await test_engine.dispose()


@pytest.fixture
async def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    factory = async_sessionmaker(engine, expire_on_commit=False)
    # US-009: os papéis vêm da base de dados, por isso cada teste começa com um utilizador
    # por papel e com o autor dos materiais (estudante).
    async with factory() as session:
        utilizadores = [*UTILIZADOR_POR_PAPEL.items(), (Papel.ESTUDANTE, AUTOR)]
        for papel, utilizador_id in ((p, i) for p, i in utilizadores):
            session.add(Utilizador(id=utilizador_id, nome_visivel=f"Teste {papel.value}"))
            session.add(AtribuicaoPapel(utilizador_id=utilizador_id, papel=papel))
        await session.commit()
    return factory


@pytest.fixture
async def client(session_factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncClient]:
    async def override_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://localhost") as http_client:
            yield http_client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def _auth_mode_dev(monkeypatch):
    """Os testes correm em AUTH_MODE=dev, seja qual for o .env local (EPIC-10)."""
    from backend.app.core.config import settings

    monkeypatch.setattr(settings, "auth_mode", "dev")
