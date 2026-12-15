"""Testes da US-045 — sugerir alterações a materiais de outros utilizadores."""

import io
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core.papeis import Papel
from backend.app.main import app
from backend.app.modules.academic.models import UnidadeCurricular
from backend.app.modules.academic.topicos.models import Topico
from backend.app.modules.materials.models import EstadoMaterial, Material, VersaoMaterial
from backend.app.modules.materials.router import get_armazenamento
from backend.tests.apoio import AUTOR, UTILIZADOR_POR_PAPEL
from backend.tests.apoio_formatos import pdf_valido

# Quem sugere: outra pessoa que não o autor do material.
OUTRO = UTILIZADOR_POR_PAPEL[Papel.DOCENTE]
PDF = pdf_valido()


def headers(utilizador: uuid.UUID = OUTRO) -> dict[str, str]:
    return {"X-Dev-User-Id": str(utilizador)}


def url(material_id: uuid.UUID | str) -> str:
    return f"/api/v1/materiais/{material_id}/sugestoes"


class FakeStorage:
    async def upload(self, object_key, data, length, content_type, sha256=None) -> None:
        data.read()

    async def delete(self, object_key) -> None:
        pass


@pytest.fixture(autouse=True)
def storage():
    app.dependency_overrides[get_armazenamento] = FakeStorage
    yield
    app.dependency_overrides.pop(get_armazenamento, None)


@pytest.fixture
async def material(
    client: AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> uuid.UUID:
    """Um material publicado pelo AUTOR."""
    async with session_factory() as session:
        uc = UnidadeCurricular(codigo="40337", nome="PEI")
        session.add(uc)
        await session.flush()
        topico = Topico(uc_id=uc.id, nome="Requisitos", ordem=0)
        session.add(topico)
        await session.commit()
        uc_id, topico_id = uc.id, topico.id

    response = await client.post(
        "/api/v1/materiais",
        data={
            "titulo": "Resumo de requisitos",
            "categoria": "apontamentos",
            "uc_id": str(uc_id),
            "topico_id": str(topico_id),
        },
        files={"ficheiro": ("resumo.pdf", io.BytesIO(PDF), "application/pdf")},
        headers=headers(AUTOR),
    )
    assert response.status_code == 201, response.text
    return uuid.UUID(response.json()["id"])


DADOS = {"titulo": "Corrigir a definição", "descricao": "A definição de RNF está incompleta."}


# Critérios 1, 2, 3 e 5: a sugestão fica associada ao material, a quem a fez e à data.
async def test_submete_sugestao(client: AsyncClient, material) -> None:
    response = await client.post(url(material), data=DADOS, headers=headers())

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["material_id"] == str(material)
    assert body["autor_id"] == str(OUTRO)
    assert body["titulo"] == DADOS["titulo"]
    assert body["descricao"] == DADOS["descricao"]
    assert body["estado"] == "pendente"
    assert body["submetida_em"]
    assert body["anexo"] is None


# Critério 4: ficheiro de apoio opcional.
async def test_submete_sugestao_com_anexo(client: AsyncClient, material) -> None:
    response = await client.post(
        url(material),
        data=DADOS,
        files={"anexo": ("proposta.pdf", io.BytesIO(PDF), "application/pdf")},
        headers=headers(),
    )

    assert response.status_code == 201, response.text
    anexo = response.json()["anexo"]
    assert anexo["nome_original"] == "proposta.pdf"
    assert anexo["tipo"] == "application/pdf"


# Critérios 6 e 7: submeter não altera o material nem cria versões.
async def test_nao_altera_o_material(client: AsyncClient, material, session_factory) -> None:
    await client.post(url(material), data=DADOS, headers=headers())

    async with session_factory() as session:
        guardado = await session.get(Material, material)
        versoes = await session.scalar(
            select(func.count()).where(VersaoMaterial.material_id == material)
        )
    assert guardado.titulo == "Resumo de requisitos"
    assert versoes == 1


async def test_recusa_sugestao_ao_proprio_material(client: AsyncClient, material) -> None:
    response = await client.post(url(material), data=DADOS, headers=headers(AUTOR))
    assert response.status_code == 403


async def test_material_inexistente_devolve_404(client: AsyncClient) -> None:
    response = await client.post(url(uuid.uuid4()), data=DADOS, headers=headers())
    assert response.status_code == 404


async def test_material_removido_devolve_409(
    client: AsyncClient, material, session_factory
) -> None:
    async with session_factory() as session:
        guardado = await session.get(Material, material)
        guardado.estado = EstadoMaterial.REMOVIDO
        await session.commit()

    response = await client.post(url(material), data=DADOS, headers=headers())
    assert response.status_code == 409


async def test_material_sem_autor_devolve_409(
    client: AsyncClient, material, session_factory
) -> None:
    async with session_factory() as session:
        guardado = await session.get(Material, material)
        guardado.autor_id = None
        await session.commit()

    response = await client.post(url(material), data=DADOS, headers=headers())
    assert response.status_code == 409


async def test_anexo_com_formato_invalido_devolve_415(client: AsyncClient, material) -> None:
    response = await client.post(
        url(material),
        data=DADOS,
        files={"anexo": ("script.exe", io.BytesIO(b"MZ"), "application/octet-stream")},
        headers=headers(),
    )
    assert response.status_code == 415


@pytest.mark.parametrize("campo", ["titulo", "descricao"])
async def test_campos_vazios_devolvem_422(client: AsyncClient, material, campo: str) -> None:
    response = await client.post(url(material), data={**DADOS, campo: "   "}, headers=headers())
    assert response.status_code == 422


async def test_sem_autenticacao_devolve_401(client: AsyncClient, material) -> None:
    response = await client.post(url(material), data=DADOS)
    assert response.status_code == 401


async def pode_sugerir_na_lista(
    client: AsyncClient, session_factory, material: uuid.UUID, utilizador: uuid.UUID
) -> bool:
    async with session_factory() as session:
        topico_id = (await session.get(Material, material)).topico_id
    response = await client.get(
        "/api/v1/materiais", params={"topico_id": str(topico_id)}, headers=headers(utilizador)
    )
    assert response.status_code == 200, response.text
    [item] = response.json()
    return item["pode_sugerir"]


# A navegação mostra o botão só a quem pode sugerir (pedido da revisão do #147).
async def test_lista_indica_quem_pode_sugerir(
    client: AsyncClient, material, session_factory
) -> None:
    assert await pode_sugerir_na_lista(client, session_factory, material, OUTRO) is True
    assert await pode_sugerir_na_lista(client, session_factory, material, AUTOR) is False


async def test_lista_sem_autor_nao_permite_sugerir(
    client: AsyncClient, material, session_factory
) -> None:
    async with session_factory() as session:
        guardado = await session.get(Material, material)
        guardado.autor_id = None
        await session.commit()

    assert await pode_sugerir_na_lista(client, session_factory, material, OUTRO) is False
    async with session_factory() as session:
        topico_id = (await session.get(Material, material)).topico_id
    resposta = await client.get(
        "/api/v1/materiais", params={"topico_id": str(topico_id)}, headers=headers(OUTRO)
    )
    assert resposta.status_code == 200
    assert resposta.json()[0]["pode_editar_metadados"] is False


RECEBIDAS = "/api/v1/sugestoes/recebidas"


# US-046, critério 1: o autor vê as sugestões feitas aos seus materiais.
async def test_autor_ve_as_sugestoes_recebidas(client: AsyncClient, material) -> None:
    for _ in range(2):
        resposta = await client.post(url(material), data=DADOS, headers=headers())
        assert resposta.status_code == 201, resposta.text

    response = await client.get(RECEBIDAS, headers=headers(AUTOR))

    assert response.status_code == 200, response.text
    recebidas = response.json()
    assert len(recebidas) == 2
    for item in recebidas:
        assert item["material_titulo"] == "Resumo de requisitos"
        assert item["estado"] == "pendente"
        assert item["decidida_em"] is None


async def test_nao_ve_sugestoes_de_materiais_de_outros(client: AsyncClient, material) -> None:
    resposta = await client.post(url(material), data=DADOS, headers=headers())
    assert resposta.status_code == 201, resposta.text

    response = await client.get(RECEBIDAS, headers=headers(OUTRO))

    assert response.status_code == 200, response.text
    assert response.json() == []


async def test_filtra_as_recebidas_pelo_estado(client: AsyncClient, material) -> None:
    resposta = await client.post(url(material), data=DADOS, headers=headers())
    assert resposta.status_code == 201, resposta.text

    pendentes = await client.get(RECEBIDAS, params={"estado": "pendente"}, headers=headers(AUTOR))
    aceites = await client.get(RECEBIDAS, params={"estado": "aceite"}, headers=headers(AUTOR))

    assert len(pendentes.json()) == 1
    assert aceites.json() == []


async def test_recebidas_sem_autenticacao_devolve_401(client: AsyncClient) -> None:
    response = await client.get(RECEBIDAS)

    assert response.status_code == 401


async def criar_sugestao(client: AsyncClient, material) -> str:
    resposta = await client.post(url(material), data=DADOS, headers=headers())
    assert resposta.status_code == 201, resposta.text
    return resposta.json()["id"]


def decisao_url(sugestao_id: str) -> str:
    return f"/api/v1/sugestoes/{sugestao_id}/decisao"


async def material_inalterado(session_factory, material) -> None:
    async with session_factory() as session:
        guardado = await session.get(Material, material)
        versoes = await session.scalar(
            select(func.count()).where(VersaoMaterial.material_id == material)
        )
    assert guardado.titulo == "Resumo de requisitos"
    assert versoes == 1


# US-046 (RN-083, RN-082, RN-085): o autor aceita e o material fica como estava.
async def test_autor_aceita_a_sugestao(client: AsyncClient, material, session_factory) -> None:
    sugestao_id = await criar_sugestao(client, material)

    response = await client.patch(
        decisao_url(sugestao_id), json={"decisao": "aceite"}, headers=headers(AUTOR)
    )

    assert response.status_code == 200, response.text
    assert response.json()["estado"] == "aceite"
    assert response.json()["decidida_em"] is not None
    await material_inalterado(session_factory, material)


async def test_autor_rejeita_a_sugestao(client: AsyncClient, material, session_factory) -> None:
    sugestao_id = await criar_sugestao(client, material)

    response = await client.patch(
        decisao_url(sugestao_id), json={"decisao": "rejeitada"}, headers=headers(AUTOR)
    )

    assert response.status_code == 200, response.text
    assert response.json()["estado"] == "rejeitada"
    assert response.json()["decidida_em"] is not None
    await material_inalterado(session_factory, material)


async def test_so_o_autor_decide(client: AsyncClient, material) -> None:
    sugestao_id = await criar_sugestao(client, material)

    response = await client.patch(
        decisao_url(sugestao_id), json={"decisao": "aceite"}, headers=headers(OUTRO)
    )

    assert response.status_code == 403


# RN-086: uma sugestão já decidida não volta a ser decidida.
async def test_sugestao_ja_decidida_devolve_409(client: AsyncClient, material) -> None:
    sugestao_id = await criar_sugestao(client, material)
    primeira = await client.patch(
        decisao_url(sugestao_id), json={"decisao": "aceite"}, headers=headers(AUTOR)
    )
    assert primeira.status_code == 200, primeira.text

    response = await client.patch(
        decisao_url(sugestao_id), json={"decisao": "rejeitada"}, headers=headers(AUTOR)
    )

    assert response.status_code == 409


async def test_material_removido_nao_aceita_decisoes(
    client: AsyncClient, material, session_factory
) -> None:
    sugestao_id = await criar_sugestao(client, material)
    async with session_factory() as session:
        guardado = await session.get(Material, material)
        guardado.estado = EstadoMaterial.REMOVIDO
        await session.commit()

    response = await client.patch(
        decisao_url(sugestao_id), json={"decisao": "aceite"}, headers=headers(AUTOR)
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "This material no longer accepts decisions on suggestions."
    # Continua pendente e na lista, por causa do histórico.
    recebidas = await client.get(RECEBIDAS, headers=headers(AUTOR))
    assert [(item["id"], item["estado"], item["decidida_em"]) for item in recebidas.json()] == [
        (sugestao_id, "pendente", None)
    ]


async def test_sugestao_inexistente_devolve_404(client: AsyncClient) -> None:
    response = await client.patch(
        decisao_url(str(uuid.uuid4())), json={"decisao": "aceite"}, headers=headers(AUTOR)
    )

    assert response.status_code == 404


async def test_decisao_invalida_devolve_422(client: AsyncClient, material) -> None:
    sugestao_id = await criar_sugestao(client, material)

    response = await client.patch(
        decisao_url(sugestao_id), json={"decisao": "pendente"}, headers=headers(AUTOR)
    )

    assert response.status_code == 422


async def test_decidida_continua_nas_recebidas(client: AsyncClient, material) -> None:
    sugestao_id = await criar_sugestao(client, material)
    decisao = await client.patch(
        decisao_url(sugestao_id), json={"decisao": "aceite"}, headers=headers(AUTOR)
    )
    assert decisao.status_code == 200, decisao.text

    response = await client.get(RECEBIDAS, headers=headers(AUTOR))

    assert response.status_code == 200, response.text
    assert [(item["id"], item["estado"]) for item in response.json()] == [(sugestao_id, "aceite")]


async def test_decidir_sem_autenticacao_devolve_401(client: AsyncClient) -> None:
    response = await client.patch(decisao_url(str(uuid.uuid4())), json={"decisao": "aceite"})

    assert response.status_code == 401
