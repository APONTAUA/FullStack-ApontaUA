"""Testes da US-008 (atribuição de papéis) e da US-009 (aplicação das permissões)."""

import os
import subprocess
import sys
import textwrap
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core.papeis import Papel
from backend.app.modules.utilizadores import seed
from backend.app.modules.utilizadores.models import (
    AtribuicaoPapel,
    CategoriaUtilizador,
    EstadoConta,
    EstadoVerificacao,
    Utilizador,
)
from backend.tests.apoio import UTILIZADOR_POR_PAPEL, como

URL = "/api/v1/utilizadores"
ADMIN = como("administrador")
ADMIN_ID = UTILIZADOR_POR_PAPEL[Papel.ADMINISTRADOR]


@pytest.fixture
async def novo(session_factory: async_sessionmaker[AsyncSession]) -> uuid.UUID:
    """Utilizador acabado de entrar: ainda sem papéis."""
    async with session_factory() as session:
        utilizador = Utilizador(nome_visivel="Nova Utilizadora", email="nova@ua.pt")
        session.add(utilizador)
        await session.commit()
        return utilizador.id


def papeis_url(utilizador_id: uuid.UUID, papel: str | None = None) -> str:
    base = f"{URL}/{utilizador_id}/papeis"
    return base if papel is None else f"{base}/{papel}"


async def atribuir(client: AsyncClient, utilizador_id: uuid.UUID, papel: str):
    return await client.post(papeis_url(utilizador_id), json={"papel": papel}, headers=ADMIN)


# --- US-008 -------------------------------------------------------------------------------


async def test_lista_utilizadores_com_papeis(client: AsyncClient, novo: uuid.UUID) -> None:
    response = await client.get(URL, headers=ADMIN)

    assert response.status_code == 200, response.text
    por_id = {u["id"]: u for u in response.json()}
    assert por_id[str(novo)]["papeis"] == []
    assert por_id[str(ADMIN_ID)]["papeis"] == ["administrador"]


async def test_utilizador_novo_comeca_sem_papeis_nem_verificacao(
    client: AsyncClient, novo: uuid.UUID
) -> None:
    # Critério 7 e RN-019I: entrar não dá papéis nem verifica a categoria institucional.
    body = (await client.get(f"{URL}/{novo}", headers=ADMIN)).json()
    assert body["papeis"] == []
    assert body["categoria"] == CategoriaUtilizador.DESCONHECIDA
    assert body["estado_verificacao"] == EstadoVerificacao.NAO_VERIFICADO
    assert body["estado_conta"] == EstadoConta.ATIVA


# Critérios 1 e 2: vários papéis por utilizador, atribuídos pelo administrador.
async def test_administrador_atribui_varios_papeis(client: AsyncClient, novo: uuid.UUID) -> None:
    primeiro = await atribuir(client, novo, "estudante")
    segundo = await atribuir(client, novo, "representante")

    assert primeiro.status_code == segundo.status_code == 201
    assert segundo.json()["papeis"] == ["estudante", "representante"]


async def test_papel_repetido_devolve_409(client: AsyncClient, novo: uuid.UUID) -> None:
    await atribuir(client, novo, "estudante")
    assert (await atribuir(client, novo, "estudante")).status_code == 409


# Critério 8: não existe papel de curador.
@pytest.mark.parametrize(
    "payload", [{"papel": "curador"}, {"papel": ""}, {}, {"papel": "estudante", "x": 1}]
)
async def test_rejeita_papel_invalido(client: AsyncClient, novo: uuid.UUID, payload: dict) -> None:
    response = await client.post(papeis_url(novo), json=payload, headers=ADMIN)
    assert response.status_code == 422


# Critérios 3 e 4: modificar a atribuição revogando um papel e atribuindo outro.
async def test_administrador_modifica_e_revoga_papeis(client: AsyncClient, novo: uuid.UUID) -> None:
    await atribuir(client, novo, "estudante")
    await atribuir(client, novo, "moderador")

    response = await client.delete(papeis_url(novo, "moderador"), headers=ADMIN)

    assert response.status_code == 204
    body = (await client.get(f"{URL}/{novo}", headers=ADMIN)).json()
    assert body["papeis"] == ["estudante"]


async def test_revogar_papel_que_nao_tem_devolve_404(client: AsyncClient, novo: uuid.UUID) -> None:
    response = await client.delete(papeis_url(novo, "moderador"), headers=ADMIN)
    assert response.status_code == 404


async def test_utilizador_inexistente_devolve_404(client: AsyncClient) -> None:
    desconhecido = uuid.uuid4()
    assert (await client.get(f"{URL}/{desconhecido}", headers=ADMIN)).status_code == 404
    assert (await atribuir(client, desconhecido, "estudante")).status_code == 404
    assert (
        await client.delete(papeis_url(desconhecido, "estudante"), headers=ADMIN)
    ).status_code == 404


async def test_administrador_nao_revoga_o_proprio_papel_de_administrador(
    client: AsyncClient,
) -> None:
    response = await client.delete(papeis_url(ADMIN_ID, "administrador"), headers=ADMIN)
    assert response.status_code == 409


async def test_administrador_pode_revogar_outro_administrador(
    client: AsyncClient, novo: uuid.UUID
) -> None:
    await atribuir(client, novo, "administrador")
    assert (
        await client.delete(papeis_url(novo, "administrador"), headers=ADMIN)
    ).status_code == 204


# Critério 5 (RN-028): só administradores gerem papéis.
@pytest.mark.parametrize("papel", ["estudante", "docente", "representante", "moderador"])
async def test_so_administradores_gerem_papeis(
    client: AsyncClient, novo: uuid.UUID, papel: str
) -> None:
    h = como(papel)
    assert (await client.get(URL, headers=h)).status_code == 403
    assert (await client.get(f"{URL}/{novo}", headers=h)).status_code == 403
    assert (
        await client.post(papeis_url(novo), json={"papel": "administrador"}, headers=h)
    ).status_code == 403
    assert (
        await client.delete(papeis_url(ADMIN_ID, "administrador"), headers=h)
    ).status_code == 403


async def test_qualquer_utilizador_ve_o_proprio_perfil(client: AsyncClient) -> None:
    response = await client.get(f"{URL}/me", headers=como("estudante"))

    assert response.status_code == 200
    assert response.json()["id"] == str(UTILIZADOR_POR_PAPEL[Papel.ESTUDANTE])
    assert response.json()["papeis"] == ["estudante"]


# --- US-009 -------------------------------------------------------------------------------


# Critério 6: a alteração de papéis vale logo para a decisão seguinte.
async def test_permissoes_mudam_com_os_papeis(client: AsyncClient, novo: uuid.UUID) -> None:
    h = {"X-Dev-User-Id": str(novo)}
    curso = {"codigo": "8295", "nome": "Engenharia Informática"}

    assert (await client.post("/api/v1/cursos", json=curso, headers=h)).status_code == 403

    await atribuir(client, novo, "administrador")
    assert (await client.post("/api/v1/cursos", json=curso, headers=h)).status_code == 201

    await client.delete(papeis_url(novo, "administrador"), headers=ADMIN)
    curso["codigo"] = "8296"
    assert (await client.post("/api/v1/cursos", json=curso, headers=h)).status_code == 403


# Critérios 2 e 3: um utilizador sem papéis está autenticado, mas não pode publicar.
async def test_utilizador_sem_papeis_pode_ler_mas_nao_alterar(
    client: AsyncClient, novo: uuid.UUID
) -> None:
    h = {"X-Dev-User-Id": str(novo)}
    assert (await client.get("/api/v1/cursos", headers=h)).status_code == 200
    assert (
        await client.post("/api/v1/cursos", json={"codigo": "1", "nome": "A"}, headers=h)
    ).status_code == 403


@pytest.mark.parametrize("valor", [None, "nao-e-uuid", str(uuid.uuid4())])
async def test_sem_utilizador_valido_devolve_401(client: AsyncClient, valor: str | None) -> None:
    h = {} if valor is None else {"X-Dev-User-Id": valor}
    assert (await client.get("/api/v1/cursos", headers=h)).status_code == 401


async def test_cabecalho_de_papel_ja_nao_da_permissoes(client: AsyncClient) -> None:
    # O papel deixa de vir do cliente: só conta o que está na base de dados (critério 4).
    response = await client.get(URL, headers={"X-Dev-Role": "administrador"})
    assert response.status_code == 401


async def test_conta_suspensa_e_recusada(
    client: AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    async with session_factory() as session:
        admin = await session.get(Utilizador, ADMIN_ID)
        admin.estado_conta = EstadoConta.SUSPENSA
        await session.commit()

    assert (await client.get(URL, headers=ADMIN)).status_code == 403


# --- Utilizadores iniciais ----------------------------------------------------------------


async def test_seed_dev_cria_um_utilizador_por_papel_sem_duplicar(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        assert await seed.criar_utilizadores_dev(session) == len(Papel)
        assert await seed.criar_utilizadores_dev(session) == 0
        papeis = await session.scalars(
            select(AtribuicaoPapel.papel).where(
                AtribuicaoPapel.utilizador_id.in_([u for u, _, _ in seed.UTILIZADORES_DEV])
            )
        )
        assert sorted(papeis) == sorted(Papel)


async def test_seed_cria_primeiro_administrador(
    client: AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    async with session_factory() as session:
        admin = await seed.criar_administrador(session, "Primeira Admin", "admin@ua.pt")

    response = await client.get(URL, headers={"X-Dev-User-Id": str(admin.id)})
    assert response.status_code == 200


def test_seed_cli_regista_modelos_num_processo_isolado() -> None:
    # Regressão: num processo novo só o módulo do seed está importado. Sem registar Curso, a FK
    # utilizador.curso_id falhava com NoReferencedTableError antes de criar os utilizadores.
    script = textwrap.dedent(
        """
        import argparse
        import asyncio

        from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
        from sqlalchemy.pool import StaticPool

        from backend.app.core import database
        from backend.app.modules.utilizadores import seed
        from backend.app.core.db_base import Base

        async def correr():
            engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            database.SessionFactory = async_sessionmaker(engine, expire_on_commit=False)
            await seed._main(argparse.Namespace(comando="dev"))
            await engine.dispose()

        asyncio.run(correr())
        """
    )
    env = {**os.environ, "APP_ENV": "test", "DB_PASSWORD": "test-only"}
    resultado = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, env=env, check=False
    )
    assert resultado.returncode == 0, resultado.stderr
    assert f"Utilizadores simulados criados: {len(Papel)}" in resultado.stdout
