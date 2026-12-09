"""Testes da US-010 — gestão do perfil do próprio utilizador."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core.papeis import Papel
from backend.app.modules.academic.models import Curso
from backend.app.modules.utilizadores.models import EstadoVerificacao, Utilizador
from backend.tests.apoio import UTILIZADOR_POR_PAPEL, como

URL = "/api/v1/utilizadores/me/perfil"
ESTUDANTE = como("estudante")
DOCENTE = como("docente")
ESTUDANTE_ID = UTILIZADOR_POR_PAPEL[Papel.ESTUDANTE]


@pytest.fixture
async def curso(session_factory: async_sessionmaker[AsyncSession]) -> uuid.UUID:
    async with session_factory() as session:
        lei = Curso(codigo="LEI", nome="Engenharia Informática")
        session.add(lei)
        await session.commit()
        return lei.id


async def atualizar(client: AsyncClient, dados: dict, headers=ESTUDANTE):
    return await client.patch(URL, json=dados, headers=headers)


# Critério 1: cada utilizador vê o próprio perfil.
async def test_mostra_o_proprio_perfil(client: AsyncClient) -> None:
    response = await client.get(URL, headers=ESTUDANTE)

    assert response.status_code == 200
    perfil = response.json()
    assert perfil["id"] == str(ESTUDANTE_ID)
    assert perfil["papeis"] == ["estudante"]
    assert perfil["curso"] is None
    assert perfil["anos_experiencia_docente"] is None
    assert perfil["pode_indicar_experiencia_docente"] is False


async def test_sem_autenticacao_devolve_401(client: AsyncClient) -> None:
    assert (await client.get(URL)).status_code == 401
    assert (await client.patch(URL, json={"nome_visivel": "X Y"})).status_code == 401


# Critérios 2 e 6: muda os campos editáveis, na mesma conta interna.
async def test_atualiza_nome_e_curso_na_mesma_conta(
    client: AsyncClient, curso, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    response = await atualizar(client, {"nome_visivel": "  Rita R.  ", "curso_id": str(curso)})

    assert response.status_code == 200, response.text
    perfil = response.json()
    assert perfil["id"] == str(ESTUDANTE_ID)
    assert perfil["nome_visivel"] == "Rita R."
    assert perfil["curso"] == {"id": str(curso), "codigo": "LEI", "nome": "Engenharia Informática"}

    async with session_factory() as session:
        guardado = await session.get(Utilizador, ESTUDANTE_ID)
    assert guardado.nome_visivel == "Rita R."
    assert guardado.curso_id == curso


async def test_campos_omitidos_ficam_iguais_e_opcionais_limpam_com_null(
    client: AsyncClient, curso
) -> None:
    await atualizar(client, {"nome_visivel": "Rita R.", "curso_id": str(curso)})

    so_nome = await atualizar(client, {"nome_visivel": "Rita Rocha"})
    assert so_nome.json()["curso"]["codigo"] == "LEI"

    limpo = await atualizar(client, {"curso_id": None})
    assert limpo.status_code == 200
    assert limpo.json()["curso"] is None
    assert limpo.json()["nome_visivel"] == "Rita Rocha"


# Critério 3: os dados são validados.
@pytest.mark.parametrize(
    "dados",
    [
        {},
        {"nome_visivel": None},
        {"nome_visivel": " "},
        {"nome_visivel": "x" * 121},
        {"curso_id": "nao-e-uuid"},
        {"anos_experiencia_docente": -1},
        {"anos_experiencia_docente": 61},
    ],
)
async def test_rejeita_dados_invalidos(client: AsyncClient, dados: dict) -> None:
    assert (await atualizar(client, dados, headers=DOCENTE)).status_code == 422


async def test_curso_inexistente_devolve_422(client: AsyncClient) -> None:
    response = await atualizar(client, {"curso_id": str(uuid.uuid4())})

    assert response.status_code == 422
    assert response.json()["detail"] == "Degree programme not found."


# Critérios 4 e 5: o identificador e os dados institucionais não se mudam por aqui.
@pytest.mark.parametrize(
    "campo, valor",
    [
        ("id", str(uuid.uuid4())),
        ("email", "outro@ua.pt"),
        ("categoria", "docente"),
        ("estado_verificacao", "verificado"),
        ("estado_conta", "ativa"),
        ("papeis", ["administrador"]),
    ],
)
async def test_rejeita_campos_protegidos(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    campo: str,
    valor,
) -> None:
    response = await atualizar(client, {"nome_visivel": "Rita R.", campo: valor})

    assert response.status_code == 422
    async with session_factory() as session:
        guardado = await session.get(Utilizador, ESTUDANTE_ID)
    assert guardado.nome_visivel != "Rita R."
    assert guardado.estado_verificacao == EstadoVerificacao.NAO_VERIFICADO
    assert guardado.papeis == [Papel.ESTUDANTE]


# Critério 7: o que é declarado não passa a verificado.
async def test_declarar_curso_nao_verifica_a_conta(client: AsyncClient, curso) -> None:
    antes = (await client.get(URL, headers=ESTUDANTE)).json()

    depois = (await atualizar(client, {"curso_id": str(curso)})).json()

    assert depois["estado_verificacao"] == antes["estado_verificacao"] == "nao_verificado"
    assert depois["categoria"] == antes["categoria"]


async def test_so_docentes_indicam_experiencia_docente(client: AsyncClient) -> None:
    estudante = await atualizar(client, {"anos_experiencia_docente": 3})
    assert estudante.status_code == 422
    assert "lecturer" in estudante.json()["detail"]

    docente = await atualizar(client, {"anos_experiencia_docente": 12}, headers=DOCENTE)
    assert docente.status_code == 200, docente.text
    assert docente.json()["anos_experiencia_docente"] == 12
    assert docente.json()["pode_indicar_experiencia_docente"] is True

    limpo = await atualizar(client, {"anos_experiencia_docente": None}, headers=DOCENTE)
    assert limpo.json()["anos_experiencia_docente"] is None


async def test_cada_um_so_muda_o_seu_perfil(client: AsyncClient) -> None:
    await atualizar(client, {"nome_visivel": "Pseudónimo"})

    docente = (await client.get(URL, headers=DOCENTE)).json()

    assert docente["nome_visivel"] != "Pseudónimo"
