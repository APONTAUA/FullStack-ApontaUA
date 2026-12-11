"""Testes da API de associações entre unidades curriculares e cursos (US-017, #104)."""

import uuid

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.modules.academic.models import UnidadeCurricular
from backend.tests.apoio import como

CURSOS_URL = "/api/v1/cursos"
UNIDADES_URL = "/api/v1/unidades-curriculares"
ADMIN = como("administrador")


async def test_criar_e_consultar_unidade_com_curso(client: AsyncClient) -> None:
    curso = await client.post(
        CURSOS_URL,
        json={"codigo": "LEI-104", "nome": "Engenharia Informática"},
        headers=ADMIN,
    )
    assert curso.status_code == 201, curso.text
    curso_id = curso.json()["id"]

    unidade = await client.post(
        UNIDADES_URL,
        json={
            "codigo": "CD-104",
            "nome": "Computação Distribuída",
            "curso_id": curso_id,
        },
        headers=ADMIN,
    )
    assert unidade.status_code == 201, unidade.text
    assert unidade.json()["curso_id"] == curso_id

    unidade_id = unidade.json()["id"]

    consulta = await client.get(
        f"{UNIDADES_URL}/{unidade_id}",
        headers=ADMIN,
    )
    assert consulta.status_code == 200
    assert consulta.json()["curso_id"] == curso_id

    listagem = await client.get(UNIDADES_URL, headers=ADMIN)
    assert listagem.status_code == 200
    assert any(
        item["id"] == unidade_id and item["curso_id"] == curso_id for item in listagem.json()
    )


async def test_atualizar_e_remover_associacao(client: AsyncClient) -> None:
    curso_a = await client.post(
        CURSOS_URL,
        json={"codigo": "LEI-105", "nome": "Engenharia Informática"},
        headers=ADMIN,
    )
    assert curso_a.status_code == 201, curso_a.text
    curso_b = await client.post(
        CURSOS_URL,
        json={"codigo": "LEI-106", "nome": "Engenharia de Computadores"},
        headers=ADMIN,
    )
    assert curso_b.status_code == 201, curso_b.text

    unidade = await client.post(
        UNIDADES_URL,
        json={
            "codigo": "UC-105",
            "nome": "Unidade de Teste",
            "curso_id": curso_a.json()["id"],
        },
        headers=ADMIN,
    )
    assert unidade.status_code == 201, unidade.text
    unidade_id = unidade.json()["id"]
    assert unidade.json()["curso_id"] == curso_a.json()["id"]

    associar = await client.patch(
        f"{UNIDADES_URL}/{unidade_id}",
        json={"curso_id": curso_b.json()["id"]},
        headers=ADMIN,
    )
    assert associar.status_code == 200, associar.text
    assert associar.json()["curso_id"] == curso_b.json()["id"]

    remover = await client.patch(
        f"{UNIDADES_URL}/{unidade_id}",
        json={"curso_id": None},
        headers=ADMIN,
    )
    assert remover.status_code == 422

    consulta = await client.get(f"{UNIDADES_URL}/{unidade_id}", headers=ADMIN)
    assert consulta.json()["curso_id"] == curso_b.json()["id"]


async def test_criar_com_curso_inexistente_devolve_404(client: AsyncClient) -> None:
    response = await client.post(
        UNIDADES_URL,
        json={
            "codigo": "UC-INVALIDA",
            "nome": "Unidade Inválida",
            "curso_id": str(uuid.uuid4()),
        },
        headers=ADMIN,
    )
    assert response.status_code == 404


async def test_uc_legada_sem_curso_pode_ser_lida_e_corrigida(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        legada = UnidadeCurricular(codigo="UC-LEGADA", nome="Unidade antiga")
        session.add(legada)
        await session.commit()
        legada_id = legada.id

    consulta = await client.get(f"{UNIDADES_URL}/{legada_id}", headers=ADMIN)
    assert consulta.status_code == 200, consulta.text
    assert consulta.json()["curso_id"] is None

    curso = await client.post(
        CURSOS_URL,
        json={"codigo": "LEI-LEGADA", "nome": "Curso de destino"},
        headers=ADMIN,
    )
    assert curso.status_code == 201, curso.text
    reparacao = await client.patch(
        f"{UNIDADES_URL}/{legada_id}",
        json={"curso_id": curso.json()["id"]},
        headers=ADMIN,
    )

    assert reparacao.status_code == 200, reparacao.text
    assert reparacao.json()["curso_id"] == curso.json()["id"]


async def test_atualizar_com_curso_inexistente_devolve_404(client: AsyncClient) -> None:
    curso = await client.post(
        CURSOS_URL,
        json={"codigo": "LEI-107", "nome": "Engenharia Informática"},
        headers=ADMIN,
    )
    assert curso.status_code == 201, curso.text
    unidade = await client.post(
        UNIDADES_URL,
        json={
            "codigo": "UC-106",
            "nome": "Unidade de Teste",
            "curso_id": curso.json()["id"],
        },
        headers=ADMIN,
    )
    assert unidade.status_code == 201, unidade.text

    response = await client.patch(
        f"{UNIDADES_URL}/{unidade.json()['id']}",
        json={"curso_id": str(uuid.uuid4())},
        headers=ADMIN,
    )
    assert response.status_code == 404


async def test_alterar_associacao_entre_dois_cursos(
    client: AsyncClient,
) -> None:
    curso_a = await client.post(
        CURSOS_URL,
        json={"codigo": "LEI-A", "nome": "Engenharia Informática"},
        headers=ADMIN,
    )
    assert curso_a.status_code == 201, curso_a.text

    curso_b = await client.post(
        CURSOS_URL,
        json={"codigo": "LEI-B", "nome": "Engenharia de Computadores"},
        headers=ADMIN,
    )
    assert curso_b.status_code == 201, curso_b.text

    unidade = await client.post(
        UNIDADES_URL,
        json={
            "codigo": "CD-MOVE",
            "nome": "Computação Distribuída",
            "curso_id": curso_a.json()["id"],
        },
        headers=ADMIN,
    )
    assert unidade.status_code == 201, unidade.text
    unidade_id = unidade.json()["id"]

    atualizacao = await client.patch(
        f"{UNIDADES_URL}/{unidade_id}",
        json={"curso_id": curso_b.json()["id"]},
        headers=ADMIN,
    )

    assert atualizacao.status_code == 200, atualizacao.text
    assert atualizacao.json()["curso_id"] == curso_b.json()["id"]
    assert atualizacao.json()["codigo"] == "CD-MOVE"
    assert atualizacao.json()["nome"] == "Computação Distribuída"

    consulta = await client.get(
        f"{UNIDADES_URL}/{unidade_id}",
        headers=ADMIN,
    )

    assert consulta.status_code == 200
    assert consulta.json()["curso_id"] == curso_b.json()["id"]
    assert consulta.json()["nome"] == "Computação Distribuída"
