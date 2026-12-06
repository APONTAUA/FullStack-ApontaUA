"""Testes da US-030 — download de materiais."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from minio.error import S3Error
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.modules.materials.models import EstadoMaterial, Material
from backend.tests import test_materiais
from backend.tests.apoio import como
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


# Critérios 2 e 5 ficam para quando a autenticação estiver concluída: por agora o
# download não exige sessão.
async def test_descarrega_sem_autenticacao(
    client: AsyncClient, storage: FakeStorage, estrutura
) -> None:
    material = await publicado(client, estrutura)
    assert (await client.get(download_url(material["id"]))).status_code == 200
    desconhecido = {"X-Dev-User-Id": str(uuid.uuid4())}
    assert (await client.get(download_url(material["id"]), headers=desconhecido)).status_code == 200


async def test_material_inexistente_devolve_404(client: AsyncClient, storage: FakeStorage) -> None:
    response = await client.get(download_url(uuid.uuid4()), headers=headers())
    assert response.status_code == 404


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


# Critério 6: mensagem adequada quando o ficheiro não está disponível.
async def test_ficheiro_em_falta_no_armazenamento_devolve_404(
    client: AsyncClient, storage: FakeStorage, estrutura
) -> None:
    material = await publicado(client, estrutura)
    storage.uploads.clear()

    response = await client.get(download_url(material["id"]), headers=headers())

    assert response.status_code == 404
    assert response.json()["detail"] == "The file for this material is not available."


async def test_armazenamento_com_falha_devolve_503(
    client: AsyncClient, storage: FakeStorage, estrutura, monkeypatch
) -> None:
    material = await publicado(client, estrutura)

    async def falha(_object_key):
        raise S3Error("InternalError", "falha", "r", "h", "b", None)

    monkeypatch.setattr(storage, "exists", falha)
    response = await client.get(download_url(material["id"]), headers=headers())

    assert response.status_code == 503
