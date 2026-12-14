"""Testes de permissões e validação das unidades curriculares (US-016, #97)."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import Column, ForeignKey, Table, Uuid, insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from backend.app.core.db_base import Base
from backend.tests.apoio import como

URL = "/api/v1/unidades-curriculares"
CURSOS_URL = "/api/v1/cursos"

ESTUDANTE = como("estudante")


async def test_estudante_nao_pode_criar_unidade_curricular(client: AsyncClient) -> None:
    response = await client.post(
        URL,
        json={
            "codigo": "TEST-001",
            "nome": "Unidade Curricular de Teste",
            "curso_id": str(uuid.uuid4()),
        },
        headers=ESTUDANTE,
    )

    assert response.status_code == 403


@pytest.mark.parametrize("method", ["patch", "delete"])
async def test_estudante_nao_pode_alterar_unidade_curricular(
    client: AsyncClient, method: str
) -> None:
    unidade_id = "00000000-0000-0000-0000-000000000001"

    if method == "patch":
        response = await client.patch(
            f"{URL}/{unidade_id}",
            json={"nome": "Nome Alterado"},
            headers=ESTUDANTE,
        )
    else:
        response = await client.delete(
            f"{URL}/{unidade_id}",
            headers=ESTUDANTE,
        )

    assert response.status_code == 403


@pytest.mark.parametrize("method", ["get", "post", "patch", "delete"])
async def test_sem_papel_devolve_401(client: AsyncClient, method: str) -> None:
    unidade_id = "00000000-0000-0000-0000-000000000001"

    if method == "post":
        response = await client.post(
            URL,
            json={"codigo": "TEST-001", "nome": "Unidade de Teste"},
        )
    elif method == "patch":
        response = await client.patch(
            f"{URL}/{unidade_id}",
            json={"nome": "Nome Alterado"},
        )
    elif method == "delete":
        response = await client.delete(f"{URL}/{unidade_id}")
    else:
        response = await client.get(URL)

    assert response.status_code == 401


ADMIN = como("administrador")


async def criar_unidade(client: AsyncClient, codigo: str, nome: str) -> dict:
    curso = await client.post(
        CURSOS_URL,
        json={"codigo": f"CURSO-{codigo}", "nome": "Curso de Teste"},
        headers=ADMIN,
    )
    assert curso.status_code == 201, curso.text
    unidade = await client.post(
        URL,
        json={"codigo": codigo, "nome": nome, "curso_id": curso.json()["id"]},
        headers=ADMIN,
    )
    assert unidade.status_code == 201, unidade.text
    return unidade.json()


@pytest.mark.parametrize(
    "payload",
    [
        {"codigo": "", "nome": "Matemática"},
        {"codigo": "MAT", "nome": "   "},
        {"codigo": "MAT", "nome": "Matemática"},
        {"nome": "Matemática"},
        {"codigo": "MAT"},
        {"codigo": "MAT", "nome": "Matemática", "extra": "invalido"},
    ],
)
async def test_rejeita_dados_invalidos_na_criacao(client: AsyncClient, payload: dict) -> None:
    response = await client.post(URL, json=payload, headers=ADMIN)

    assert response.status_code == 422


@pytest.mark.parametrize("campo", ["codigo", "nome"])
async def test_rejeita_null_na_atualizacao(client: AsyncClient, campo: str) -> None:
    unidade = await criar_unidade(client, "TEST-NULL", "Unidade de Teste")
    unidade_id = unidade["id"]

    response = await client.patch(
        f"{URL}/{unidade_id}",
        json={campo: None},
        headers=ADMIN,
    )

    assert response.status_code == 422


async def test_rejeita_codigo_duplicado_na_criacao(client: AsyncClient) -> None:
    await criar_unidade(client, "UC-DUP-001", "Unidade Original")
    curso = await client.post(
        CURSOS_URL,
        json={"codigo": "CURSO-DUP-2", "nome": "Outro Curso"},
        headers=ADMIN,
    )
    assert curso.status_code == 201, curso.text

    segunda = await client.post(
        URL,
        json={
            "codigo": "UC-DUP-001",
            "nome": "Outra Unidade",
            "curso_id": curso.json()["id"],
        },
        headers=ADMIN,
    )

    assert segunda.status_code == 409


async def test_rejeita_codigo_duplicado_na_atualizacao(client: AsyncClient) -> None:
    await criar_unidade(client, "UC-001", "Primeira Unidade")
    segunda = await criar_unidade(client, "UC-002", "Segunda Unidade")
    unidade_id = segunda["id"]

    response = await client.patch(
        f"{URL}/{unidade_id}",
        json={"codigo": "UC-001"},
        headers=ADMIN,
    )

    assert response.status_code == 409


@pytest.mark.parametrize("method", ["get", "patch", "delete"])
async def test_unidade_curricular_inexistente_devolve_404(client: AsyncClient, method: str) -> None:
    unidade_id = "00000000-0000-0000-0000-000000000001"
    url = f"{URL}/{unidade_id}"

    if method == "patch":
        response = await client.patch(
            url,
            json={"nome": "Nome Atualizado"},
            headers=ADMIN,
        )
    elif method == "delete":
        response = await client.delete(url, headers=ADMIN)
    else:
        response = await client.get(url, headers=ADMIN)

    assert response.status_code == 404


async def test_nao_remove_unidade_curricular_com_associacoes(
    client: AsyncClient,
    engine: AsyncEngine,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Simula uma associação académica protegida por uma chave estrangeira.
    ligacao = Table(
        "test_uc_associacao",
        Base.metadata,
        Column(
            "unidade_id",
            Uuid,
            ForeignKey("unidade_curricular.id", ondelete="RESTRICT"),
        ),
        extend_existing=True,
    )

    try:
        async with engine.begin() as connection:
            await connection.run_sync(ligacao.create)

        unidade = await criar_unidade(client, "UC-ASSOC-001", "Unidade com Associação")
        unidade_id = unidade["id"]

        async with session_factory() as session:
            await session.execute(insert(ligacao).values(unidade_id=uuid.UUID(unidade_id)))
            await session.commit()

        response = await client.delete(
            f"{URL}/{unidade_id}",
            headers=ADMIN,
        )

        assert response.status_code == 409
        assert (await client.get(f"{URL}/{unidade_id}", headers=ADMIN)).status_code == 200
    finally:
        Base.metadata.remove(ligacao)
