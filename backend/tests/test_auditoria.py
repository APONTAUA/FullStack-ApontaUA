"""Testes da US-014 — auditoria das operações administrativas."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core.papeis import Papel
from backend.app.modules.auditoria.models import RegistoAuditoria
from backend.app.modules.utilizadores.models import AtribuicaoPapel, Utilizador
from backend.tests.apoio import UTILIZADOR_POR_PAPEL, como

URL = "/api/v1/auditoria"
ADMIN = como("administrador")
ADMIN_ID = UTILIZADOR_POR_PAPEL[Papel.ADMINISTRADOR]


@pytest.fixture
async def novo(session_factory: async_sessionmaker[AsyncSession]) -> uuid.UUID:
    async with session_factory() as session:
        utilizador = Utilizador(nome_visivel="Nova Utilizadora")
        session.add(utilizador)
        await session.commit()
        return utilizador.id


async def atribuir(client: AsyncClient, utilizador_id: uuid.UUID, papel: str) -> None:
    response = await client.post(
        f"/api/v1/utilizadores/{utilizador_id}/papeis", json={"papel": papel}, headers=ADMIN
    )
    assert response.status_code == 201, response.text


async def revogar(client: AsyncClient, utilizador_id: uuid.UUID, papel: str) -> None:
    response = await client.delete(
        f"/api/v1/utilizadores/{utilizador_id}/papeis/{papel}", headers=ADMIN
    )
    assert response.status_code == 204, response.text


async def registos(client: AsyncClient, **params) -> list[dict]:
    response = await client.get(URL, params=params, headers=ADMIN)
    assert response.status_code == 200, response.text
    return response.json()


# Critérios 1 a 5: atribuir e revogar papéis fica registado, com responsável, operação,
# data e utilizador afetado.
async def test_regista_atribuicao_e_revogacao_de_papeis(
    client: AsyncClient, novo: uuid.UUID
) -> None:
    await atribuir(client, novo, "moderador")
    await revogar(client, novo, "moderador")

    revogacao, atribuicao = await registos(client)

    assert atribuicao["operacao"] == "papel_atribuido"
    assert revogacao["operacao"] == "papel_revogado"
    for registo in (atribuicao, revogacao):
        assert registo["responsavel"] == {
            "id": str(ADMIN_ID),
            "nome_visivel": "Teste administrador",
        }
        assert registo["entidade"] == "utilizador"
        assert registo["entidade_id"] == str(novo)
        assert registo["detalhes"] == {"papel": "moderador", "utilizador": "Nova Utilizadora"}
        assert registo["registado_em"]


async def test_operacao_recusada_nao_fica_registada(client: AsyncClient, novo: uuid.UUID) -> None:
    await atribuir(client, novo, "estudante")
    repetido = await client.post(
        f"/api/v1/utilizadores/{novo}/papeis", json={"papel": "estudante"}, headers=ADMIN
    )
    sem_permissao = await client.post(
        f"/api/v1/utilizadores/{novo}/papeis", json={"papel": "docente"}, headers=como("moderador")
    )

    assert repetido.status_code == 409
    assert sem_permissao.status_code == 403
    assert len(await registos(client)) == 1


async def test_filtra_por_operacao_e_por_utilizador_afetado(
    client: AsyncClient, novo: uuid.UUID
) -> None:
    outro = UTILIZADOR_POR_PAPEL[Papel.DOCENTE]
    await atribuir(client, novo, "estudante")
    await atribuir(client, outro, "representante")
    await revogar(client, novo, "estudante")

    revogados = await registos(client, operacao="papel_revogado")
    do_novo = await registos(client, entidade="utilizador", entidade_id=str(novo))
    do_admin = await registos(client, responsavel_id=str(ADMIN_ID))

    assert [r["entidade_id"] for r in revogados] == [str(novo)]
    assert [r["operacao"] for r in do_novo] == ["papel_revogado", "papel_atribuido"]
    assert len(do_admin) == 3


async def test_pagina_os_registos(client: AsyncClient, novo: uuid.UUID) -> None:
    for papel in ["estudante", "docente", "moderador"]:
        await atribuir(client, novo, papel)

    primeira = await registos(client, limit=2)
    segunda = await registos(client, limit=2, offset=2)

    assert [r["detalhes"]["papel"] for r in primeira] == ["moderador", "docente"]
    assert [r["detalhes"]["papel"] for r in segunda] == ["estudante"]


@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 101}, {"offset": -1}, {"operacao": "inventada"}],
)
async def test_rejeita_filtros_invalidos(client: AsyncClient, params: dict) -> None:
    response = await client.get(URL, params=params, headers=ADMIN)
    assert response.status_code == 422


# Critério 7: só administradores consultam os registos.
@pytest.mark.parametrize("papel", ["estudante", "docente", "representante", "moderador"])
async def test_so_administradores_consultam(client: AsyncClient, papel: str) -> None:
    response = await client.get(URL, headers=como(papel))
    assert response.status_code == 403


async def test_sem_autenticacao_devolve_401(client: AsyncClient) -> None:
    assert (await client.get(URL)).status_code == 401


# Critério 8: os registos não desaparecem com a gestão normal das contas.
async def test_responsavel_com_registos_nao_pode_ser_apagado(
    client: AsyncClient,
    novo: uuid.UUID,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    await atribuir(client, novo, "estudante")

    async with session_factory() as session:
        await session.execute(
            delete(AtribuicaoPapel).where(AtribuicaoPapel.utilizador_id == ADMIN_ID)
        )
        with pytest.raises(IntegrityError):
            await session.execute(delete(Utilizador).where(Utilizador.id == ADMIN_ID))
        await session.rollback()

    async with session_factory() as session:
        total = await session.scalar(select(func.count()).select_from(RegistoAuditoria))
    assert total == 1


async def test_nao_ha_rotas_para_alterar_registos(client: AsyncClient) -> None:
    for metodo in ["POST", "PUT", "PATCH", "DELETE"]:
        response = await client.request(metodo, URL, headers=ADMIN)
        assert response.status_code == 405, metodo
