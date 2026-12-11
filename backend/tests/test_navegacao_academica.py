"""Testes da US-021 — navegação na estrutura académica."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.modules.academic.models import (
    AnoLetivo,
    Curso,
    Semestre,
    UnidadeCurricular,
    UnidadeCurricularPeriodo,
)
from backend.app.modules.materials.models import EstadoMaterial, Material
from backend.tests import test_materiais
from backend.tests.apoio import como
from backend.tests.test_materiais import FakeStorage, headers, publicar

# Reutiliza as fixtures da US-022 (UC, tópicos e armazenamento falso).
estrutura = test_materiais.estrutura
storage = test_materiais.storage

ESTUDANTE = como("estudante")


@pytest.fixture
async def cursos(session_factory: async_sessionmaker[AsyncSession]) -> dict[str, uuid.UUID]:
    """Dois cursos com UCs próprias e um semestre onde só algumas UCs são lecionadas."""
    async with session_factory() as session:
        lei = Curso(codigo="8295", nome="Licenciatura em Engenharia Informática")
        mei = Curso(codigo="8240", nome="Mestrado em Engenharia Informática")
        session.add_all([lei, mei])
        await session.flush()

        pei = UnidadeCurricular(
            codigo="40337", nome="Projeto em Engenharia Informática", curso_id=lei.id
        )
        ies = UnidadeCurricular(
            codigo="40384", nome="Introdução à Engenharia de Software", curso_id=lei.id
        )
        tqs = UnidadeCurricular(
            codigo="40533", nome="Testes e Qualidade de Software", curso_id=mei.id
        )
        segura = UnidadeCurricular(
            codigo="40600", nome="Segurança Informática", curso_id=lei.id
        )
        sem_curso = UnidadeCurricular(codigo="49999", nome="UC sem curso")
        ano = AnoLetivo(ano_inicio=2026, ano_fim=2027)
        outro_ano = AnoLetivo(ano_inicio=2027, ano_fim=2028)
        session.add_all([pei, ies, tqs, segura, sem_curso, ano, outro_ano])
        await session.flush()

        primeiro = Semestre(numero=1, ano_letivo_id=ano.id)
        segundo = Semestre(numero=2, ano_letivo_id=ano.id)
        outro_ano_semestre = Semestre(numero=1, ano_letivo_id=outro_ano.id)
        session.add_all([primeiro, segundo, outro_ano_semestre])
        await session.flush()

        session.add_all(
            [
                UnidadeCurricularPeriodo(unidade_curricular_id=pei.id, semestre_id=primeiro.id),
                UnidadeCurricularPeriodo(unidade_curricular_id=tqs.id, semestre_id=primeiro.id),
                UnidadeCurricularPeriodo(unidade_curricular_id=ies.id, semestre_id=segundo.id),
                UnidadeCurricularPeriodo(
                    unidade_curricular_id=segura.id,
                    semestre_id=outro_ano_semestre.id,
                ),
            ]
        )
        await session.commit()
        return {
            "lei": lei.id,
            "mei": mei.id,
            "pei": pei.id,
            "ies": ies.id,
            "tqs": tqs.id,
            "segura": segura.id,
            "ano": ano.id,
            "outro_ano": outro_ano.id,
            "primeiro": primeiro.id,
            "segundo": segundo.id,
            "outro_ano_semestre": outro_ano_semestre.id,
        }


def unidades_url(curso: uuid.UUID) -> str:
    return f"/api/v1/cursos/{curso}/unidades-curriculares"


# Critérios 2, 6 e 7: do curso para as suas UCs, sem UCs de outros cursos.
async def test_lista_as_ucs_do_curso(client: AsyncClient, cursos) -> None:
    response = await client.get(unidades_url(cursos["lei"]), headers=ESTUDANTE)

    assert response.status_code == 200, response.text
    assert [uc["id"] for uc in response.json()] == [
        str(cursos["ies"]),
        str(cursos["pei"]),
        str(cursos["segura"]),
    ]
    assert {uc["curso_id"] for uc in response.json()} == {str(cursos["lei"])}


# Critério 3: UCs por ano letivo e semestre.
async def test_filtra_as_ucs_por_semestre(client: AsyncClient, cursos) -> None:
    response = await client.get(
        unidades_url(cursos["lei"]),
        params={"semestre_id": str(cursos["primeiro"])},
        headers=ESTUDANTE,
    )

    assert response.status_code == 200, response.text
    # A TQS também é lecionada no 1.º semestre, mas pertence a outro curso.
    assert [uc["id"] for uc in response.json()] == [str(cursos["pei"])]


async def test_filtra_as_ucs_por_ano_letivo(client: AsyncClient, cursos) -> None:
    response = await client.get(
        unidades_url(cursos["lei"]),
        params={"ano_letivo_id": str(cursos["ano"])},
        headers=ESTUDANTE,
    )

    assert response.status_code == 200, response.text
    assert {uc["id"] for uc in response.json()} == {
        str(cursos["pei"]),
        str(cursos["ies"]),
    }


async def test_filtra_as_ucs_por_ano_letivo_e_semestre(client: AsyncClient, cursos) -> None:
    response = await client.get(
        unidades_url(cursos["lei"]),
        params={
            "ano_letivo_id": str(cursos["ano"]),
            "semestre_id": str(cursos["segundo"]),
        },
        headers=ESTUDANTE,
    )

    assert response.status_code == 200, response.text
    assert [uc["id"] for uc in response.json()] == [str(cursos["ies"])]


async def test_curso_sem_ucs_devolve_lista_vazia(
    client: AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    async with session_factory() as session:
        curso = Curso(codigo="9999", nome="Curso novo")
        session.add(curso)
        await session.commit()

    response = await client.get(unidades_url(curso.id), headers=ESTUDANTE)
    assert response.status_code == 200
    assert response.json() == []


async def test_curso_inexistente_devolve_404(client: AsyncClient) -> None:
    response = await client.get(unidades_url(uuid.uuid4()), headers=ESTUDANTE)
    assert response.status_code == 404


async def test_semestre_inexistente_devolve_404(client: AsyncClient, cursos) -> None:
    response = await client.get(
        unidades_url(cursos["lei"]), params={"semestre_id": str(uuid.uuid4())}, headers=ESTUDANTE
    )
    assert response.status_code == 404


async def test_ano_letivo_inexistente_devolve_404(client: AsyncClient, cursos) -> None:
    response = await client.get(
        unidades_url(cursos["lei"]),
        params={"ano_letivo_id": str(uuid.uuid4())},
        headers=ESTUDANTE,
    )
    assert response.status_code == 404


async def test_navegacao_exige_papel(client: AsyncClient, cursos) -> None:
    response = await client.get(unidades_url(cursos["lei"]))
    assert response.status_code == 401


# Critério 5: acesso às notas de estudo de cada tópico.
MATERIAIS_URL = "/api/v1/materiais"


async def test_lista_os_materiais_do_topico(
    client: AsyncClient, storage: FakeStorage, estrutura
) -> None:
    primeiro = await publicar(client, estrutura, titulo="Resumo A")
    segundo = await publicar(client, estrutura, titulo="Resumo B")
    assert primeiro.status_code == segundo.status_code == 201
    await publicar(
        client,
        estrutura,
        uc_id=str(estrutura["outra_uc"]),
        topico_id=str(estrutura["topico_outra"]),
    )

    response = await client.get(
        MATERIAIS_URL, params={"topico_id": str(estrutura["topico"])}, headers=headers()
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert {m["titulo"] for m in body} == {"Resumo A", "Resumo B"}
    assert {m["topico_id"] for m in body} == {str(estrutura["topico"])}
    assert {m["uc_id"] for m in body} == {str(estrutura["uc"])}
    assert body[0]["versao_atual"]["numero"] == 1
    assert "autor_id" not in body[0]
    assert "sha256" not in body[0]["versao_atual"]["ficheiro"]


async def test_lista_materiais_do_topico_exige_autenticacao(
    client: AsyncClient, estrutura
) -> None:
    response = await client.get(
        MATERIAIS_URL,
        params={"topico_id": str(estrutura["topico"])},
    )

    assert response.status_code == 401


# Critério 7: materiais removidos não aparecem.
async def test_nao_lista_materiais_removidos(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    removido = (await publicar(client, estrutura, titulo="Removido")).json()
    await publicar(client, estrutura, titulo="Visível")
    async with session_factory() as session:
        await session.execute(
            update(Material)
            .where(Material.id == uuid.UUID(removido["id"]))
            .values(estado=EstadoMaterial.REMOVIDO)
        )
        await session.commit()

    response = await client.get(
        MATERIAIS_URL, params={"topico_id": str(estrutura["topico"])}, headers=headers()
    )

    assert [m["titulo"] for m in response.json()] == ["Visível"]


async def test_topico_sem_materiais_devolve_lista_vazia(client: AsyncClient, estrutura) -> None:
    response = await client.get(
        MATERIAIS_URL, params={"topico_id": str(estrutura["topico"])}, headers=headers()
    )
    assert response.status_code == 200
    assert response.json() == []


async def test_materiais_de_topico_inexistente_devolve_404(client: AsyncClient) -> None:
    response = await client.get(
        MATERIAIS_URL, params={"topico_id": str(uuid.uuid4())}, headers=headers()
    )
    assert response.status_code == 404


async def test_listar_materiais_exige_topico(client: AsyncClient) -> None:
    response = await client.get(MATERIAIS_URL, headers=headers())
    assert response.status_code == 422
