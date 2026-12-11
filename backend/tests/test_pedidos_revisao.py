"""Testes da US-044 — pedir a revisão de um material."""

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
from backend.app.modules.review_requests.models import PedidoRevisao
from backend.tests.apoio import AUTOR, UTILIZADOR_POR_PAPEL
from backend.tests.apoio_formatos import pdf_valido

# Quem pede a revisão: outra pessoa que não o autor do material.
OUTRO = UTILIZADOR_POR_PAPEL[Papel.DOCENTE]
PDF = pdf_valido()
DADOS = {"motivo": "O exemplo do capítulo 2 tem um erro no cálculo."}


def headers(utilizador: uuid.UUID = OUTRO) -> dict[str, str]:
    return {"X-Dev-User-Id": str(utilizador)}


def url(material_id: uuid.UUID | str) -> str:
    return f"/api/v1/materiais/{material_id}/pedidos-revisao"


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


# Critérios 1 a 4: o pedido fica guardado, com o motivo, quem o fez, o material e a data.
async def test_pede_revisao(client: AsyncClient, material, session_factory) -> None:
    response = await client.post(url(material), json=DADOS, headers=headers())

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["material_id"] == str(material)
    assert body["autor_id"] == str(OUTRO)
    assert body["motivo"] == DADOS["motivo"]
    assert body["submetido_em"]

    async with session_factory() as session:
        guardado = await session.get(PedidoRevisao, uuid.UUID(body["id"]))
    assert guardado is not None


# Critério 5: pedir revisão não altera o material nem cria versões.
async def test_nao_altera_o_material(client: AsyncClient, material, session_factory) -> None:
    await client.post(url(material), json=DADOS, headers=headers())

    async with session_factory() as session:
        guardado = await session.get(Material, material)
        versoes = await session.scalar(
            select(func.count()).where(VersaoMaterial.material_id == material)
        )
    assert guardado.titulo == "Resumo de requisitos"
    assert versoes == 1


async def test_recusa_pedido_ao_proprio_material(client: AsyncClient, material) -> None:
    response = await client.post(url(material), json=DADOS, headers=headers(AUTOR))
    assert response.status_code == 403


async def test_material_inexistente_devolve_404(client: AsyncClient) -> None:
    response = await client.post(url(uuid.uuid4()), json=DADOS, headers=headers())
    assert response.status_code == 404


@pytest.mark.parametrize(
    "campos",
    [{"estado": EstadoMaterial.REMOVIDO}, {"autor_id": None}],
    ids=["removido", "sem-autor"],
)
async def test_material_indisponivel_devolve_409(
    client: AsyncClient, material, session_factory, campos: dict
) -> None:
    async with session_factory() as session:
        guardado = await session.get(Material, material)
        for campo, valor in campos.items():
            setattr(guardado, campo, valor)
        await session.commit()

    response = await client.post(url(material), json=DADOS, headers=headers())
    assert response.status_code == 409


async def test_motivo_vazio_devolve_422(client: AsyncClient, material) -> None:
    response = await client.post(url(material), json={"motivo": "   "}, headers=headers())
    assert response.status_code == 422


async def test_sem_autenticacao_devolve_401(client: AsyncClient, material) -> None:
    response = await client.post(url(material), json=DADOS)
    assert response.status_code == 401
