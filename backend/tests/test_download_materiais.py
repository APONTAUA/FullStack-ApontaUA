"""Testes da US-030 — download de materiais."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from minio.error import S3Error
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core.papeis import Papel
from backend.app.modules.materials.models import (
    EstadoMaterial,
    Material,
    RegistoDescarga,
    VersaoMaterial,
)
from backend.app.modules.storage.models import StoredFile
from backend.app.modules.utilizadores.models import AtribuicaoPapel, EstadoConta, Utilizador
from backend.tests import test_materiais
from backend.tests.apoio import UTILIZADOR_POR_PAPEL, como
from backend.tests.test_materiais import PDF, FakeStorage, ficheiro, headers, publicar

# Reutiliza as fixtures da US-022 (UC, tópicos e armazenamento falso).
estrutura = test_materiais.estrutura
storage = test_materiais.storage


def download_url(material_id: str | uuid.UUID) -> str:
    return f"/api/v1/materiais/{material_id}/download"


async def publicado(client: AsyncClient, estrutura, **extra) -> dict:
    response = await publicar(client, estrutura, **extra)
    assert response.status_code == 201, response.text
    return response.json()


async def registos(session_factory: async_sessionmaker[AsyncSession]) -> list[RegistoDescarga]:
    async with session_factory() as session:
        return list(await session.scalars(select(RegistoDescarga)))


# Critérios 1, 3 e 4: link para o ficheiro original, com o nome e o hash originais.
async def test_descarrega_o_ficheiro_original(
    client: AsyncClient, storage: FakeStorage, estrutura
) -> None:
    material = await publicado(client, estrutura, files=ficheiro("Resumo de requisitos.pdf"))
    antes = datetime.now(UTC)

    response = await client.get(download_url(material["id"]), headers=headers())

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["url"].startswith("https://ficheiros.example/")
    assert body["nome_original"] == "Resumo de requisitos.pdf"
    assert body["tipo"] == "application/pdf"
    assert body["tamanho_bytes"] == len(PDF)
    assert body["sha256"] == hashlib.sha256(PDF).hexdigest()
    expira = datetime.fromisoformat(body["expira_em"])
    assert antes + timedelta(minutes=4) < expira <= datetime.now(UTC) + timedelta(minutes=5)

    # O link aponta para o objeto guardado na publicação, com o nome original.
    assert storage.presigned["key"] in storage.uploads
    assert storage.presigned["nome"] == "Resumo de requisitos.pdf"
    assert storage.presigned["tipo"] == "application/pdf"
    assert storage.presigned["expires"] == timedelta(minutes=5)


async def test_qualquer_utilizador_autenticado_descarrega(
    client: AsyncClient, storage: FakeStorage, estrutura
) -> None:
    material = await publicado(client, estrutura)
    for papel in ["estudante", "docente", "representante", "moderador", "administrador"]:
        response = await client.get(download_url(material["id"]), headers=como(papel))
        assert response.status_code == 200, papel


# Critérios 2 e 5: sem um utilizador válido não há link nem registo.
@pytest.mark.parametrize(
    "cabecalhos",
    [{}, {"X-Dev-User-Id": "nao-e-uuid"}, {"X-Dev-User-Id": str(uuid.uuid4())}],
    ids=["sem-autenticacao", "uuid-invalido", "utilizador-desconhecido"],
)
async def test_sem_autenticacao_devolve_401(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
    cabecalhos: dict[str, str],
) -> None:
    material = await publicado(client, estrutura)

    response = await client.get(download_url(material["id"]), headers=cabecalhos)

    assert response.status_code == 401
    assert "url" not in response.json()
    assert not hasattr(storage, "presigned")
    assert await registos(session_factory) == []


@pytest.mark.parametrize("motivo", ["conta_suspensa", "sem_papel"])
async def test_utilizador_sem_permissao_devolve_403(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
    motivo: str,
) -> None:
    material = await publicado(client, estrutura)
    utilizador = Utilizador(id=uuid.uuid4(), nome_visivel="Sem permissão")
    async with session_factory() as session:
        session.add(utilizador)
        if motivo == "conta_suspensa":
            utilizador.estado_conta = EstadoConta.SUSPENSA
            session.add(AtribuicaoPapel(utilizador_id=utilizador.id, papel=Papel.ESTUDANTE))
        await session.commit()

    response = await client.get(
        download_url(material["id"]), headers={"X-Dev-User-Id": str(utilizador.id)}
    )

    assert response.status_code == 403
    assert not hasattr(storage, "presigned")
    assert await registos(session_factory) == []


# Critérios 3 e 4: o link aponta para os bytes originais, que continuam no armazenamento.
async def test_descarga_preserva_o_ficheiro_original(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    material = await publicado(client, estrutura)

    for _ in range(2):
        response = await client.get(download_url(material["id"]), headers=headers())
        assert response.status_code == 200, response.text
        entregue = storage.uploads[storage.presigned["key"]]["data"]
        assert entregue == PDF
        assert hashlib.sha256(entregue).hexdigest() == response.json()["sha256"]

    assert storage.deleted == []
    assert len(storage.uploads) == 1
    async with session_factory() as session:
        guardado = await session.scalar(select(StoredFile))
    assert guardado.object_key == storage.presigned["key"]
    assert guardado.checksum_sha256 == hashlib.sha256(PDF).hexdigest()


# US-051: cada descarga entregue fica registada, com a versão atual e sem deduplicação.
async def test_descarga_com_sucesso_fica_registada(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    material = await publicado(client, estrutura)
    url = download_url(material["id"])
    assert (await client.get(url, headers=como("docente"))).status_code == 200

    [registo] = await registos(session_factory)
    assert registo.material_id == uuid.UUID(material["id"])
    assert registo.utilizador_id == UTILIZADOR_POR_PAPEL[Papel.DOCENTE]
    assert registo.versao == 1
    assert registo.descarregado_em is not None

    # Com uma versão nova, é essa que se descarrega e que fica registada.
    async with session_factory() as session:
        novo = StoredFile(
            object_key="materials/v2",
            original_name="resumo-v2.pdf",
            mime_type="application/pdf",
            size_bytes=len(PDF),
            checksum_sha256=hashlib.sha256(PDF).hexdigest(),
        )
        session.add(novo)
        await session.flush()
        session.add(
            VersaoMaterial(material_id=uuid.UUID(material["id"]), numero=2, ficheiro_id=novo.id)
        )
        await session.commit()
    storage.uploads["materials/v2"] = {"data": PDF}
    assert (await client.get(url, headers=como("docente"))).status_code == 200

    assert sorted(r.versao for r in await registos(session_factory)) == [1, 2]


async def test_material_inexistente_devolve_404(
    client: AsyncClient,
    storage: FakeStorage,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    response = await client.get(download_url(uuid.uuid4()), headers=headers())
    assert response.status_code == 404
    assert response.json()["detail"] == "Material not found."
    assert await registos(session_factory) == []


async def test_material_removido_nao_pode_ser_descarregado(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    material = await publicado(client, estrutura)
    async with session_factory() as session:
        await session.execute(
            update(Material)
            .where(Material.id == uuid.UUID(material["id"]))
            .values(estado=EstadoMaterial.REMOVIDO)
        )
        await session.commit()

    response = await client.get(download_url(material["id"]), headers=headers())
    assert response.status_code == 404
    assert await registos(session_factory) == []


# Critério 6: mensagem adequada quando o ficheiro não está disponível.
async def test_ficheiro_em_falta_no_armazenamento_devolve_404(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    material = await publicado(client, estrutura)
    storage.uploads.clear()

    response = await client.get(download_url(material["id"]), headers=headers())

    assert response.status_code == 404
    assert response.json()["detail"] == "The file for this material is not available."
    assert await registos(session_factory) == []


@pytest.mark.parametrize("operacao", ["exists", "presigned_download"])
async def test_armazenamento_com_falha_devolve_503(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch,
    operacao: str,
) -> None:
    material = await publicado(client, estrutura)

    async def falha(*_args, **_kwargs):
        raise S3Error("InternalError", "falha", "r", "h", "b", None)

    monkeypatch.setattr(storage, operacao, falha)
    response = await client.get(download_url(material["id"]), headers=headers())

    assert response.status_code == 503
    assert response.json()["detail"] == "File storage is temporarily unavailable."
    assert await registos(session_factory) == []
