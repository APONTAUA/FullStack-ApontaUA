"""Testes da US-012 — âmbito de atuação dos representantes de curso."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core.papeis import Papel
from backend.app.modules.academic.models import AnoLetivo, Curso, Semestre, UnidadeCurricular
from backend.app.modules.academic.topicos.models import Topico
from backend.app.modules.materials.models import (
    CategoriaMaterial,
    Material,
    OrigemMaterial,
)
from backend.tests.apoio import AUTOR, UTILIZADOR_POR_PAPEL, como

ADMIN = como("administrador")
REP = como("representante")
REP_ID = UTILIZADOR_POR_PAPEL[Papel.REPRESENTANTE]


@pytest.fixture
async def dados(session_factory: async_sessionmaker[AsyncSession]) -> dict[str, uuid.UUID]:
    """LEI com duas UC, MEI com uma, um tópico em cada UC e um semestre."""
    async with session_factory() as session:
        lei = Curso(codigo="LEI", nome="Engenharia Informática")
        mei = Curso(codigo="MEI", nome="Mestrado em Engenharia Informática")
        ano = AnoLetivo(ano_inicio=2026, ano_fim=2027)
        session.add_all([lei, mei, ano])
        await session.flush()
        pei = UnidadeCurricular(codigo="40337", nome="Projeto em EI", curso_id=lei.id)
        ies = UnidadeCurricular(codigo="40381", nome="Engenharia de Software", curso_id=lei.id)
        aa = UnidadeCurricular(codigo="40751", nome="Algoritmos Avançados", curso_id=mei.id)
        semestre = Semestre(numero=1, ano_letivo_id=ano.id)
        session.add_all([pei, ies, aa, semestre])
        await session.flush()
        t_pei = Topico(uc_id=pei.id, nome="Requisitos", ordem=0)
        t_aa = Topico(uc_id=aa.id, nome="Grafos", ordem=0)
        session.add_all([t_pei, t_aa])
        await session.commit()
        return {
            "lei": lei.id,
            "mei": mei.id,
            "pei": pei.id,
            "ies": ies.id,
            "aa": aa.id,
            "semestre": semestre.id,
            "t_pei": t_pei.id,
            "t_aa": t_aa.id,
        }


async def nomear(client: AsyncClient, **alvo: uuid.UUID) -> str:
    corpo = {"utilizador_id": str(REP_ID)} | {k: str(v) for k, v in alvo.items()}
    response = await client.post("/api/v1/representantes/ambitos", json=corpo, headers=ADMIN)
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def criar_topico(client: AsyncClient, uc_id: uuid.UUID, nome: str = "Novo tópico"):
    return await client.post(
        f"/api/v1/unidades-curriculares/{uc_id}/topicos", json={"nome": nome}, headers=REP
    )


# Critério 1: o representante do curso organiza as UC e os tópicos desse curso.
async def test_representante_do_curso_gere_os_topicos_das_suas_uc(
    client: AsyncClient, dados
) -> None:
    await nomear(client, curso_id=dados["lei"])

    criado = await criar_topico(client, dados["ies"], "Modelação")
    assert criado.status_code == 201, criado.text
    topico_id = criado.json()["id"]

    renomeado = await client.patch(
        f"/api/v1/topicos/{topico_id}", json={"nome": "Modelação UML"}, headers=REP
    )
    assert renomeado.status_code == 200, renomeado.text

    ordem = await client.put(
        f"/api/v1/unidades-curriculares/{dados['pei']}/topicos/ordem",
        json={"topico_ids": [str(dados["t_pei"])]},
        headers=REP,
    )
    assert ordem.status_code == 200, ordem.text

    removido = await client.delete(f"/api/v1/topicos/{topico_id}", headers=REP)
    assert removido.status_code == 204


async def test_representante_do_curso_cria_e_edita_uc_do_curso(client: AsyncClient, dados) -> None:
    await nomear(client, curso_id=dados["lei"])

    criada = await client.post(
        "/api/v1/unidades-curriculares",
        json={"codigo": "40999", "nome": "Nova UC", "curso_id": str(dados["lei"])},
        headers=REP,
    )
    assert criada.status_code == 201, criada.text

    editada = await client.patch(
        f"/api/v1/unidades-curriculares/{dados['pei']}",
        json={"nome": "Projeto em Engenharia Informática"},
        headers=REP,
    )
    assert editada.status_code == 200, editada.text

    removida = await client.delete(
        f"/api/v1/unidades-curriculares/{criada.json()['id']}", headers=REP
    )
    assert removida.status_code == 204


# Critério 1: o representante de uma UC responde só por essa UC.
async def test_representante_de_uma_uc_so_gere_essa_uc(client: AsyncClient, dados) -> None:
    await nomear(client, unidade_curricular_id=dados["aa"])

    assert (await criar_topico(client, dados["aa"])).status_code == 201
    assert (await criar_topico(client, dados["pei"])).status_code == 403
    # Responder por uma UC do MEI não dá o curso MEI: não cria lá novas UC.
    nova = await client.post(
        "/api/v1/unidades-curriculares",
        json={"codigo": "40998", "nome": "Outra UC", "curso_id": str(dados["mei"])},
        headers=REP,
    )
    assert nova.status_code == 403


# Critério 5: operações fora do âmbito são recusadas.
async def test_recusa_operacoes_fora_do_ambito(client: AsyncClient, dados) -> None:
    await nomear(client, curso_id=dados["lei"])

    respostas = [
        await criar_topico(client, dados["aa"]),
        await client.patch(f"/api/v1/topicos/{dados['t_aa']}", json={"nome": "X"}, headers=REP),
        await client.delete(f"/api/v1/topicos/{dados['t_aa']}", headers=REP),
        await client.put(
            f"/api/v1/unidades-curriculares/{dados['aa']}/topicos/ordem",
            json={"topico_ids": [str(dados["t_aa"])]},
            headers=REP,
        ),
        await client.post(
            "/api/v1/unidades-curriculares",
            json={"codigo": "40997", "nome": "UC do MEI", "curso_id": str(dados["mei"])},
            headers=REP,
        ),
        await client.patch(
            f"/api/v1/unidades-curriculares/{dados['aa']}", json={"nome": "X"}, headers=REP
        ),
        await client.delete(f"/api/v1/unidades-curriculares/{dados['aa']}", headers=REP),
    ]
    assert [r.status_code for r in respostas] == [403] * len(respostas)
    assert "outside your scope" in respostas[0].json()["detail"]


async def test_nao_move_uma_uc_para_um_curso_fora_do_ambito(client: AsyncClient, dados) -> None:
    await nomear(client, curso_id=dados["lei"])

    response = await client.patch(
        f"/api/v1/unidades-curriculares/{dados['pei']}",
        json={"curso_id": str(dados["mei"])},
        headers=REP,
    )

    assert response.status_code == 403
    assert "degree programme" in response.json()["detail"]


async def test_associacao_a_semestres_segue_o_ambito(client: AsyncClient, dados) -> None:
    await nomear(client, curso_id=dados["lei"])
    url = f"/api/v1/semestres/{dados['semestre']}/unidades-curriculares"

    def corpo(uc: str) -> dict[str, str]:
        return {"unidade_curricular_id": str(dados[uc]), "semestre_id": str(dados["semestre"])}

    associada = await client.post(url, json=corpo("pei"), headers=REP)
    assert associada.status_code == 201, associada.text
    assert (await client.post(url, json=corpo("aa"), headers=REP)).status_code == 403

    alheia = await client.post(url, json=corpo("aa"), headers=ADMIN)
    assert (
        await client.delete(f"/api/v1/semestres/associacoes/{alheia.json()['id']}", headers=REP)
    ).status_code == 403
    assert (
        await client.delete(f"/api/v1/semestres/associacoes/{associada.json()['id']}", headers=REP)
    ).status_code == 204


# Critério 4: sem controlo geral: cursos, anos letivos e semestres continuam do administrador.
async def test_representante_nao_gere_cursos_nem_periodos(client: AsyncClient, dados) -> None:
    await nomear(client, curso_id=dados["lei"])

    respostas = [
        await client.post("/api/v1/cursos", json={"codigo": "X", "nome": "Novo"}, headers=REP),
        await client.patch(f"/api/v1/cursos/{dados['lei']}", json={"nome": "X"}, headers=REP),
        await client.delete(f"/api/v1/cursos/{dados['lei']}", headers=REP),
        await client.post(
            "/api/v1/anos-letivos", json={"ano_inicio": 2027, "ano_fim": 2028}, headers=REP
        ),
        await client.post(
            "/api/v1/semestres",
            json={"numero": 2, "ano_letivo_id": str(uuid.uuid4())},
            headers=REP,
        ),
    ]
    assert [r.status_code for r in respostas] == [403] * len(respostas)


# Critério 3: não edita materiais publicados por outros membros da comunidade.
async def test_nao_edita_materiais_da_comunidade_de_outros(
    client: AsyncClient, dados, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    await nomear(client, curso_id=dados["lei"])
    async with session_factory() as session:
        material = Material(
            titulo="Resumo",
            categoria=CategoriaMaterial.APONTAMENTOS,
            origem=OrigemMaterial.COMUNIDADE,
            topico_id=dados["t_pei"],
            autor_id=AUTOR,
        )
        session.add(material)
        await session.commit()
        material_id = material.id

    metadados = await client.patch(
        f"/api/v1/materiais/{material_id}", json={"titulo": "Alterado"}, headers=REP
    )
    associacao = await client.patch(
        f"/api/v1/materiais/{material_id}/associacao",
        json={"uc_id": str(dados["pei"]), "topico_id": str(dados["t_pei"])},
        headers=REP,
    )

    assert metadados.status_code == 403
    assert associacao.status_code == 403


# Critério 6: retirar o âmbito ou o papel retira logo as permissões.
async def test_retirar_o_ambito_retira_as_permissoes(client: AsyncClient, dados) -> None:
    ambito_id = await nomear(client, curso_id=dados["lei"])
    assert (await criar_topico(client, dados["pei"], "Antes")).status_code == 201

    removido = await client.delete(f"/api/v1/representantes/ambitos/{ambito_id}", headers=ADMIN)
    assert removido.status_code == 204

    assert (await criar_topico(client, dados["pei"], "Depois")).status_code == 403


async def test_revogar_o_papel_retira_as_permissoes(client: AsyncClient, dados) -> None:
    await nomear(client, curso_id=dados["lei"])

    revogado = await client.delete(
        f"/api/v1/utilizadores/{REP_ID}/papeis/representante", headers=ADMIN
    )
    assert revogado.status_code == 204

    assert (await criar_topico(client, dados["pei"])).status_code == 403


async def test_uc_inexistente_continua_a_dar_404(client: AsyncClient, dados) -> None:
    await nomear(client, curso_id=dados["lei"])

    assert (await criar_topico(client, uuid.uuid4())).status_code == 404
    assert (
        await client.patch(f"/api/v1/topicos/{uuid.uuid4()}", json={"nome": "X"}, headers=REP)
    ).status_code == 404


async def test_administrador_continua_a_gerir_tudo(client: AsyncClient, dados) -> None:
    response = await client.post(
        f"/api/v1/unidades-curriculares/{dados['aa']}/topicos",
        json={"nome": "Programação dinâmica"},
        headers=ADMIN,
    )
    assert response.status_code == 201


@pytest.mark.parametrize("papel", ["estudante", "docente", "moderador"])
async def test_outros_papeis_nao_gerem_a_estrutura(client: AsyncClient, dados, papel: str) -> None:
    response = await client.post(
        f"/api/v1/unidades-curriculares/{dados['pei']}/topicos",
        json={"nome": "Tentativa"},
        headers=como(papel),
    )
    assert response.status_code == 403


# A interface usa os âmbitos do próprio utilizador para mostrar só as ações permitidas.
async def test_lista_os_proprios_ambitos(client: AsyncClient, dados) -> None:
    await nomear(client, curso_id=dados["lei"])
    await nomear(client, unidade_curricular_id=dados["aa"])

    response = await client.get("/api/v1/representantes/me", headers=REP)

    assert response.status_code == 200
    alvos = [
        (a["curso"] or {}).get("codigo") or a["unidade_curricular"]["codigo"]
        for a in response.json()
    ]
    assert alvos == ["LEI", "40751"]
    vazio = await client.get("/api/v1/representantes/me", headers=como("estudante"))
    assert vazio.json() == []
