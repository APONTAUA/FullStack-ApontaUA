"""Testes da US-050 — ver as contribuições públicas de um utilizador."""

import io
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core.papeis import Papel
from backend.app.main import app
from backend.app.modules.academic.models import UnidadeCurricular
from backend.app.modules.academic.topicos.models import Topico
from backend.app.modules.materials.models import EstadoMaterial, Material, OrigemMaterial
from backend.app.modules.materials.router import get_armazenamento
from backend.tests.apoio import AUTOR, UTILIZADOR_POR_PAPEL

# Outro utilizador que também publica e vê as contribuições do AUTOR.
OUTRO = UTILIZADOR_POR_PAPEL[Papel.DOCENTE]
PDF = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"


def url(autor: uuid.UUID | str) -> str:
    return f"/api/v1/utilizadores/{autor}/contribuicoes"


def headers(autor: uuid.UUID = AUTOR) -> dict[str, str]:
    return {"X-Dev-User-Id": str(autor)}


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
async def estrutura(session_factory: async_sessionmaker[AsyncSession]) -> dict[str, uuid.UUID]:
    async with session_factory() as session:
        uc = UnidadeCurricular(codigo="40337", nome="PEI")
        session.add(uc)
        await session.flush()
        topico = Topico(uc_id=uc.id, nome="Requisitos", ordem=0)
        session.add(topico)
        await session.commit()
        return {"uc": uc.id, "topico": topico.id}


async def publicar(client: AsyncClient, estrutura, titulo: str, autor=AUTOR) -> uuid.UUID:
    response = await client.post(
        "/api/v1/materiais",
        data={
            "titulo": titulo,
            "categoria": "apontamentos",
            "uc_id": str(estrutura["uc"]),
            "topico_id": str(estrutura["topico"]),
        },
        files={
            "ficheiro": (
                f"{titulo}.pdf",
                io.BytesIO(
                    b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n% "
                    + titulo.encode()
                    + b"\n%%EOF\n"
                ),
                "application/pdf",
            )
        },
        headers=headers(autor),
    )
    assert response.status_code == 201, response.text
    return uuid.UUID(response.json()["id"])


async def alterar(session_factory, material_id: uuid.UUID, **campos) -> None:
    async with session_factory() as session:
        material = await session.get(Material, material_id)
        for campo, valor in campos.items():
            setattr(material, campo, valor)
        await session.commit()


# Critérios 1, 2 e 4: as contribuições de um perfil, com os materiais publicados e o autor certo.
async def test_lista_materiais_publicados_do_autor(
    client: AsyncClient, estrutura, session_factory
) -> None:
    antigo = await publicar(client, estrutura, "Resumo antigo")
    recente = await publicar(client, estrutura, "Resumo recente")
    await publicar(client, estrutura, "Material de outra pessoa", autor=OUTRO)
    agora = datetime.now(UTC)
    await alterar(session_factory, antigo, publicado_em=agora - timedelta(days=2))
    await alterar(session_factory, recente, publicado_em=agora - timedelta(days=1))

    # Visto por outro utilizador: as contribuições são públicas.
    response = await client.get(url(AUTOR), headers=headers(OUTRO))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["autor_id"] == str(AUTOR)
    assert body["materiais_publicados"] == 2
    assert [m["titulo"] for m in body["materiais"]] == ["Resumo recente", "Resumo antigo"]
    primeiro = body["materiais"][0]
    assert primeiro["uc_nome"] == "PEI"
    assert primeiro["uc_codigo"] == "40337"
    assert primeiro["topico_nome"] == "Requisitos"
    assert primeiro["versao_atual"] == 1
    assert primeiro["categoria"] == "apontamentos"


# Critério 5: os materiais removidos não são contribuições públicas.
async def test_removidos_nao_aparecem(client: AsyncClient, estrutura, session_factory) -> None:
    material = await publicar(client, estrutura, "Vai ser removido")
    await alterar(session_factory, material, estado=EstadoMaterial.REMOVIDO)

    body = (await client.get(url(AUTOR), headers=headers())).json()

    assert body["materiais"] == []
    assert body["materiais_publicados"] == 0


# Critério 3: outro indicador de participação, os materiais do eLearning organizados.
async def test_elearning_conta_mas_nao_entra_na_lista(
    client: AsyncClient, estrutura, session_factory
) -> None:
    material = await publicar(client, estrutura, "Slides do eLearning")
    await alterar(session_factory, material, origem=OrigemMaterial.ELEARNING)

    body = (await client.get(url(AUTOR), headers=headers())).json()

    assert body["materiais_elearning"] == 1
    assert body["materiais_publicados"] == 0
    assert body["materiais"] == []


async def test_utilizador_sem_contribuicoes(client: AsyncClient) -> None:
    response = await client.get(url(uuid.uuid4()), headers=headers())

    assert response.status_code == 200
    assert response.json()["materiais"] == []


async def test_sem_papel_devolve_401(client: AsyncClient) -> None:
    response = await client.get(url(AUTOR))
    assert response.status_code == 401


async def test_id_invalido_devolve_422(client: AsyncClient) -> None:
    response = await client.get(url("abc"), headers=headers())
    assert response.status_code == 422


# Paginação: a lista vem por páginas, mas os totais contam todos os materiais.
async def test_pagina_os_materiais(client: AsyncClient, estrutura) -> None:
    for letra in ("A", "B", "C"):
        await publicar(client, estrutura, f"Material {letra}")

    primeira = (await client.get(url(AUTOR), params={"limit": 2}, headers=headers())).json()
    segunda = (
        await client.get(url(AUTOR), params={"limit": 2, "offset": 2}, headers=headers())
    ).json()

    assert len(primeira["materiais"]) == 2
    assert len(segunda["materiais"]) == 1
    assert primeira["materiais_publicados"] == 3
    ids_primeira = {m["id"] for m in primeira["materiais"]}
    ids_segunda = {m["id"] for m in segunda["materiais"]}
    assert ids_primeira.isdisjoint(ids_segunda)


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"offset": -1}])
async def test_recusa_paginacao_invalida(client: AsyncClient, params: dict) -> None:
    response = await client.get(url(AUTOR), params=params, headers=headers())
    assert response.status_code == 422
