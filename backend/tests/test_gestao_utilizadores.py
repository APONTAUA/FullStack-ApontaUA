"""Testes da US-013 — gestão administrativa de utilizadores."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core.papeis import Papel
from backend.app.modules.utilizadores.models import AtribuicaoPapel, EstadoConta, Utilizador
from backend.tests.apoio import UTILIZADOR_POR_PAPEL, como

URL = "/api/v1/utilizadores"
ADMIN = como("administrador")
ADMIN_ID = UTILIZADOR_POR_PAPEL[Papel.ADMINISTRADOR]


@pytest.fixture
async def joana(session_factory: async_sessionmaker[AsyncSession]) -> uuid.UUID:
    async with session_factory() as session:
        utilizador = Utilizador(nome_visivel="Joana Silva", email="joana_s@ua.pt")
        session.add(utilizador)
        await session.flush()
        session.add(AtribuicaoPapel(utilizador_id=utilizador.id, papel=Papel.DOCENTE))
        await session.commit()
        return utilizador.id


def estado_url(utilizador_id: uuid.UUID) -> str:
    return f"{URL}/{utilizador_id}/estado"


async def alterar_estado(
    client: AsyncClient, utilizador_id: uuid.UUID, estado: str, motivo: str | None = None
):
    corpo = {"estado_conta": estado} | ({"motivo": motivo} if motivo else {})
    return await client.patch(estado_url(utilizador_id), json=corpo, headers=ADMIN)


async def nomes(client: AsyncClient, **params) -> list[str]:
    response = await client.get(URL, params=params, headers=ADMIN)
    assert response.status_code == 200, response.text
    return [u["nome_visivel"] for u in response.json()]


# --- Critérios 1 e 2: consultar as contas ---------------------------------------------------


async def test_pesquisa_por_nome_ou_email(client: AsyncClient, joana: uuid.UUID) -> None:
    assert await nomes(client, q="joana") == ["Joana Silva"]
    assert await nomes(client, q="JOANA_S@") == ["Joana Silva"]
    assert await nomes(client, q="ninguém") == []


async def test_pesquisa_trata_carateres_especiais_como_texto(
    client: AsyncClient, joana: uuid.UUID
) -> None:
    # "_" e "%" são carateres especiais do LIKE: aqui têm de valer como texto.
    assert await nomes(client, q="jo_na") == []
    assert await nomes(client, q="%") == []


async def test_filtra_por_papel_e_estado(client: AsyncClient, joana: uuid.UUID) -> None:
    assert await nomes(client, papel="docente") == ["Joana Silva", "Teste docente"]

    await alterar_estado(client, joana, "suspensa")

    assert await nomes(client, estado_conta="suspensa") == ["Joana Silva"]
    assert "Joana Silva" not in await nomes(client, estado_conta="ativa")


# --- Suspender e reativar (RF-082) ----------------------------------------------------------


async def test_suspende_e_reativa_uma_conta(client: AsyncClient, joana: uuid.UUID) -> None:
    suspensa = await alterar_estado(client, joana, "suspensa", "Partilha de material indevido")
    pedido_da_joana = await client.get(f"{URL}/me", headers={"X-Dev-User-Id": str(joana)})
    reativada = await alterar_estado(client, joana, "ativa")

    assert suspensa.status_code == 200, suspensa.text
    assert suspensa.json()["estado_conta"] == EstadoConta.SUSPENSA
    assert pedido_da_joana.status_code == 403
    assert reativada.json()["estado_conta"] == EstadoConta.ATIVA


# Critérios 4 a 6: a conta continua a mesma, com o mesmo identificador e os mesmos papéis.
async def test_suspender_preserva_identificador_e_papeis(
    client: AsyncClient, joana: uuid.UUID
) -> None:
    await alterar_estado(client, joana, "suspensa")
    await alterar_estado(client, joana, "ativa")

    body = (await client.get(f"{URL}/{joana}", headers=ADMIN)).json()
    assert body["id"] == str(joana)
    assert body["papeis"] == ["docente"]
    assert (await nomes(client, q="joana")) == ["Joana Silva"]


async def test_fica_registado_na_auditoria(client: AsyncClient, joana: uuid.UUID) -> None:
    await alterar_estado(client, joana, "suspensa", "  Spam  ")
    await alterar_estado(client, joana, "ativa")

    response = await client.get(
        "/api/v1/auditoria", params={"entidade_id": str(joana)}, headers=ADMIN
    )
    reativacao, suspensao = response.json()

    assert suspensao["operacao"] == "conta_suspensa"
    assert suspensao["detalhes"] == {"utilizador": "Joana Silva", "motivo": "Spam"}
    assert suspensao["responsavel"]["id"] == str(ADMIN_ID)
    assert reativacao["operacao"] == "conta_reativada"
    assert reativacao["detalhes"] == {"utilizador": "Joana Silva"}


async def test_estado_igual_devolve_409(client: AsyncClient, joana: uuid.UUID) -> None:
    response = await alterar_estado(client, joana, "ativa")
    assert response.status_code == 409
    assert response.json()["detail"] == "The account is already in this state."


async def test_administrador_nao_se_suspende(client: AsyncClient) -> None:
    response = await alterar_estado(client, ADMIN_ID, "suspensa")

    assert response.status_code == 409
    assert response.json()["detail"] == "Administrators cannot suspend their own account."


async def test_utilizador_inexistente_devolve_404(client: AsyncClient) -> None:
    assert (await alterar_estado(client, uuid.uuid4(), "suspensa")).status_code == 404


@pytest.mark.parametrize(
    "corpo",
    [
        {"estado_conta": "apagada"},
        {"estado_conta": "suspensa", "motivo": ""},
        {"estado_conta": "suspensa", "motivo": "x" * 501},
        {"estado_conta": "suspensa", "id": str(uuid.uuid4())},
    ],
)
async def test_rejeita_pedidos_invalidos(
    client: AsyncClient, joana: uuid.UUID, corpo: dict
) -> None:
    response = await client.patch(estado_url(joana), json=corpo, headers=ADMIN)
    assert response.status_code == 422


# --- Critérios 3 e 7: só administradores ----------------------------------------------------


@pytest.mark.parametrize("papel", ["estudante", "docente", "representante", "moderador"])
async def test_so_administradores_gerem_contas(
    client: AsyncClient, joana: uuid.UUID, papel: str
) -> None:
    listar = await client.get(URL, params={"q": "joana"}, headers=como(papel))
    suspender = await client.patch(
        estado_url(joana), json={"estado_conta": "suspensa"}, headers=como(papel)
    )

    assert listar.status_code == 403
    assert suspender.status_code == 403


# Critérios 5 e 6: não há rotas para criar nem para apagar contas.
async def test_nao_ha_rotas_para_criar_ou_apagar_contas(
    client: AsyncClient, joana: uuid.UUID
) -> None:
    criar = await client.post(URL, json={"nome_visivel": "Cópia"}, headers=ADMIN)
    apagar = await client.delete(f"{URL}/{joana}", headers=ADMIN)

    assert criar.status_code == 405
    assert apagar.status_code == 405
