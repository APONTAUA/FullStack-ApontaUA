"""Testes da US-011 — nomeação de representantes de curso."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core.papeis import Papel
from backend.app.modules.academic.models import Curso, UnidadeCurricular
from backend.app.modules.utilizadores.models import EstadoConta, Utilizador
from backend.tests.apoio import UTILIZADOR_POR_PAPEL, como

URL = "/api/v1/representantes"
ADMIN = como("administrador")
ADMIN_ID = UTILIZADOR_POR_PAPEL[Papel.ADMINISTRADOR]


@pytest.fixture
async def dados(session_factory: async_sessionmaker[AsyncSession]) -> dict[str, uuid.UUID]:
    async with session_factory() as session:
        curso = Curso(codigo="LEI", nome="Engenharia Informática")
        outro = Curso(codigo="MEI", nome="Mestrado em Engenharia Informática")
        session.add_all([curso, outro])
        await session.flush()
        uc = UnidadeCurricular(codigo="PEI", nome="Projeto em Engenharia", curso_id=curso.id)
        rita = Utilizador(nome_visivel="Rita Rocha", email="rita@ua.pt")
        session.add_all([uc, rita])
        await session.commit()
        return {"curso": curso.id, "outro": outro.id, "uc": uc.id, "rita": rita.id}


async def nomear(client: AsyncClient, utilizador_id: uuid.UUID, headers=ADMIN, **alvo):
    corpo = {"utilizador_id": str(utilizador_id)} | {k: str(v) for k, v in alvo.items()}
    return await client.post(f"{URL}/ambitos", json=corpo, headers=headers)


async def papeis(client: AsyncClient, utilizador_id: uuid.UUID) -> list[str]:
    response = await client.get(f"/api/v1/utilizadores/{utilizador_id}", headers=ADMIN)
    return response.json()["papeis"]


async def representantes(client: AsyncClient) -> dict[str, dict]:
    response = await client.get(URL, headers=ADMIN)
    assert response.status_code == 200, response.text
    return {r["nome_visivel"]: r for r in response.json()}


async def auditoria(client: AsyncClient, utilizador_id: uuid.UUID) -> list[dict]:
    response = await client.get(
        "/api/v1/auditoria", params={"entidade_id": str(utilizador_id)}, headers=ADMIN
    )
    return list(reversed(response.json()))


# Critérios 1, 2 e 6: nomear dá o papel e guarda o curso ou a UC.
async def test_nomeia_representante_de_um_curso(client: AsyncClient, dados) -> None:
    response = await nomear(client, dados["rita"], curso_id=dados["curso"])

    assert response.status_code == 201, response.text
    ambito = response.json()
    assert ambito["curso"]["codigo"] == "LEI"
    assert ambito["unidade_curricular"] is None
    assert await papeis(client, dados["rita"]) == ["representante"]
    rita = (await representantes(client))["Rita Rocha"]
    assert [a["curso"]["codigo"] for a in rita["ambitos"]] == ["LEI"]


async def test_representante_de_varios_cursos_e_ucs(client: AsyncClient, dados) -> None:
    await nomear(client, dados["rita"], curso_id=dados["curso"])
    await nomear(client, dados["rita"], curso_id=dados["outro"])
    await nomear(client, dados["rita"], unidade_curricular_id=dados["uc"])

    ambitos = (await representantes(client))["Rita Rocha"]["ambitos"]
    alvos = [(a["curso"] or a["unidade_curricular"])["codigo"] for a in ambitos]
    assert alvos == ["LEI", "MEI", "PEI"]
    assert await papeis(client, dados["rita"]) == ["representante"]


async def test_lista_representantes_ainda_sem_ambito(client: AsyncClient) -> None:
    # O utilizador de teste já tem o papel, mas nenhum curso ou UC atribuído.
    teste = (await representantes(client))["Teste representante"]
    assert teste["ambitos"] == []


async def test_mesmo_ambito_duas_vezes_devolve_409(client: AsyncClient, dados) -> None:
    await nomear(client, dados["rita"], curso_id=dados["curso"])
    repetido = await nomear(client, dados["rita"], curso_id=dados["curso"])

    assert repetido.status_code == 409
    assert len((await representantes(client))["Rita Rocha"]["ambitos"]) == 1


@pytest.mark.parametrize("alvo", ["nenhum", "os dois"])
async def test_exige_curso_ou_uc(client: AsyncClient, dados, alvo: str) -> None:
    extra = (
        {}
        if alvo == "nenhum"
        else {"curso_id": dados["curso"], "unidade_curricular_id": dados["uc"]}
    )
    assert (await nomear(client, dados["rita"], **extra)).status_code == 422


async def test_alvos_inexistentes_devolvem_404(client: AsyncClient, dados) -> None:
    assert (await nomear(client, uuid.uuid4(), curso_id=dados["curso"])).status_code == 404
    assert (await nomear(client, dados["rita"], curso_id=uuid.uuid4())).status_code == 404
    sem_uc = await nomear(client, dados["rita"], unidade_curricular_id=uuid.uuid4())
    assert sem_uc.status_code == 404
    assert await papeis(client, dados["rita"]) == []


async def test_conta_suspensa_nao_pode_ser_nomeada(
    client: AsyncClient, dados, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    async with session_factory() as session:
        rita = await session.get_one(Utilizador, dados["rita"])
        rita.estado_conta = EstadoConta.SUSPENSA
        await session.commit()

    assert (await nomear(client, dados["rita"], curso_id=dados["curso"])).status_code == 409
    assert await papeis(client, dados["rita"]) == []


# Critério 3 e US-012 critério 6: sem âmbitos, deixa de ser representante.
async def test_remover_o_ultimo_ambito_retira_o_papel(client: AsyncClient, dados) -> None:
    lei = (await nomear(client, dados["rita"], curso_id=dados["curso"])).json()
    pei = (await nomear(client, dados["rita"], unidade_curricular_id=dados["uc"])).json()

    assert (await client.delete(f"{URL}/ambitos/{lei['id']}", headers=ADMIN)).status_code == 204
    assert await papeis(client, dados["rita"]) == ["representante"]

    assert (await client.delete(f"{URL}/ambitos/{pei['id']}", headers=ADMIN)).status_code == 204
    assert await papeis(client, dados["rita"]) == []
    assert "Rita Rocha" not in await representantes(client)


async def test_remover_ambito_inexistente_devolve_404(client: AsyncClient) -> None:
    assert (await client.delete(f"{URL}/ambitos/{uuid.uuid4()}", headers=ADMIN)).status_code == 404


async def test_revogar_o_papel_retira_os_ambitos(client: AsyncClient, dados) -> None:
    await nomear(client, dados["rita"], curso_id=dados["curso"])

    response = await client.delete(
        f"/api/v1/utilizadores/{dados['rita']}/papeis/representante", headers=ADMIN
    )
    assert response.status_code == 204

    # Volta a ser nomeada: começa sem o curso antigo.
    await nomear(client, dados["rita"], curso_id=dados["outro"])
    ambitos = (await representantes(client))["Rita Rocha"]["ambitos"]
    assert [a["curso"]["codigo"] for a in ambitos] == ["MEI"]


# Critério 7: nomeações e remoções ficam na auditoria.
async def test_regista_nomeacao_e_remocao(client: AsyncClient, dados) -> None:
    lei = (await nomear(client, dados["rita"], curso_id=dados["curso"])).json()
    await client.delete(f"{URL}/ambitos/{lei['id']}", headers=ADMIN)

    registos = await auditoria(client, dados["rita"])

    assert [(r["operacao"], r["detalhes"]) for r in registos] == [
        ("papel_atribuido", {"utilizador": "Rita Rocha", "papel": "representante"}),
        (
            "representante_atribuido",
            {"utilizador": "Rita Rocha", "curso": "LEI — Engenharia Informática"},
        ),
        (
            "representante_removido",
            {"utilizador": "Rita Rocha", "curso": "LEI — Engenharia Informática"},
        ),
        ("papel_revogado", {"utilizador": "Rita Rocha", "papel": "representante"}),
    ]
    assert {r["responsavel"]["id"] for r in registos} == {str(ADMIN_ID)}


# Critério 6: a associação mantém-se; o curso não pode ser apagado com representantes.
async def test_curso_com_representante_nao_pode_ser_apagado(client: AsyncClient, dados) -> None:
    await nomear(client, dados["rita"], curso_id=dados["outro"])

    response = await client.delete(f"/api/v1/cursos/{dados['outro']}", headers=ADMIN)

    assert response.status_code == 409


# Critério 4: só administradores.
@pytest.mark.parametrize("papel", ["estudante", "docente", "representante", "moderador"])
async def test_so_administradores_nomeiam(client: AsyncClient, dados, papel: str) -> None:
    nomeacao = await nomear(client, dados["rita"], headers=como(papel), curso_id=dados["curso"])
    lista = await client.get(URL, headers=como(papel))

    assert nomeacao.status_code == 403
    assert lista.status_code == 403
    assert await papeis(client, dados["rita"]) == []


async def test_so_administradores_removem(client: AsyncClient, dados) -> None:
    lei = (await nomear(client, dados["rita"], curso_id=dados["curso"])).json()

    response = await client.delete(f"{URL}/ambitos/{lei['id']}", headers=como("representante"))

    assert response.status_code == 403
    assert len((await representantes(client))["Rita Rocha"]["ambitos"]) == 1
