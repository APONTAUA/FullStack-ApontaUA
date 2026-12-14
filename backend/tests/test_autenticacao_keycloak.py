"""Autenticação com tokens do Keycloak (EPIC-10: US-074 e US-076).

Os tokens são assinados com uma chave RSA gerada no teste, por isso não é preciso o Keycloak.
"""

import time
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core import tokens
from backend.app.core.config import settings
from backend.app.core.papeis import Papel
from backend.app.modules.utilizadores.models import AtribuicaoPapel, EstadoConta, Utilizador
from backend.tests.apoio import UTILIZADOR_POR_PAPEL, como
from backend.tests.test_sugestoes import RECEBIDAS

CHAVE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OUTRA_CHAVE = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def emitir(
    sub, *, chave=CHAVE, iss=None, aud=None, expira_em=300, nome="Pessoa Teste", email=None
) -> str:
    agora = int(time.time())
    dados = {
        "sub": str(sub),
        "iss": iss or settings.keycloak_issuer,
        "aud": aud or settings.keycloak_client_id,
        "iat": agora,
        "exp": agora + expira_em,
        "name": nome,
    }
    if email is not None:
        dados["email"] = email
    return jwt.encode(dados, chave, algorithm="RS256")


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def modo_keycloak(monkeypatch):
    monkeypatch.setattr(settings, "auth_mode", "keycloak")
    monkeypatch.setattr(tokens, "_chave_de_assinatura", lambda _token: CHAVE.public_key())


async def test_token_valido_identifica_o_utilizador(client: AsyncClient, modo_keycloak) -> None:
    estudante = UTILIZADOR_POR_PAPEL[Papel.ESTUDANTE]
    response = await client.get(RECEBIDAS, headers=bearer(emitir(estudante)))
    assert response.status_code == 200, response.text


@pytest.mark.parametrize(
    "cabecalhos",
    [
        {},
        {"Authorization": "Basic abc"},
        {"Authorization": "Bearer nao-e-um-token"},
        bearer(emitir(uuid.uuid4(), chave=OUTRA_CHAVE)),
        bearer(emitir(uuid.uuid4(), expira_em=-10)),
        bearer(emitir(uuid.uuid4(), iss="http://outro/realms/x")),
        bearer(emitir(uuid.uuid4(), aud="outra-app")),
    ],
    ids=[
        "sem-token",
        "nao-bearer",
        "mal-formado",
        "assinatura-errada",
        "expirado",
        "issuer-errado",
        "audience-errada",
    ],
)
async def test_token_invalido_devolve_401(
    client: AsyncClient, modo_keycloak, cabecalhos: dict[str, str]
) -> None:
    response = await client.get(RECEBIDAS, headers=cabecalhos)
    assert response.status_code == 401


async def test_x_dev_user_id_e_ignorado_em_modo_keycloak(
    client: AsyncClient, modo_keycloak
) -> None:
    response = await client.get(RECEBIDAS, headers=como("estudante"))
    assert response.status_code == 401


async def test_primeiro_login_cria_o_utilizador_como_estudante(
    client: AsyncClient,
    modo_keycloak,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    novo = uuid.uuid4()
    token = emitir(novo, nome="Nova Pessoa", email="nova.pessoa@ua.pt")

    for _ in range(2):
        response = await client.get(RECEBIDAS, headers=bearer(token))
        assert response.status_code == 200, response.text

    async with session_factory() as session:
        utilizador = await session.get(Utilizador, novo)
        papeis = list(
            await session.scalars(
                select(AtribuicaoPapel.papel).where(AtribuicaoPapel.utilizador_id == novo)
            )
        )
    assert utilizador is not None
    assert utilizador.nome_visivel == "Nova Pessoa"
    assert utilizador.email == "nova.pessoa@ua.pt"
    assert papeis == [Papel.ESTUDANTE]


async def test_conta_suspensa_devolve_403(
    client: AsyncClient,
    modo_keycloak,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    suspenso = uuid.uuid4()
    async with session_factory() as session:
        session.add(
            Utilizador(id=suspenso, nome_visivel="Suspenso", estado_conta=EstadoConta.SUSPENSA)
        )
        session.add(AtribuicaoPapel(utilizador_id=suspenso, papel=Papel.ESTUDANTE))
        await session.commit()

    response = await client.get(RECEBIDAS, headers=bearer(emitir(suspenso)))
    assert response.status_code == 403


async def test_modo_dev_continua_a_aceitar_o_utilizador_simulado(client: AsyncClient) -> None:
    response = await client.get(RECEBIDAS, headers=como("estudante"))
    assert response.status_code == 200
