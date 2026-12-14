"""Verifica se a especificação OpenAPI descreve o percurso académico publicado."""

from backend.app.main import app


def test_openapi_documenta_filtros_da_lista_de_unidades() -> None:
    operacao = app.openapi()["paths"][
        "/api/v1/cursos/{curso_id}/unidades-curriculares"
    ]["get"]
    parametros = {parametro["name"]: parametro for parametro in operacao["parameters"]}

    assert "ano_letivo_id" in parametros
    assert "semestre_id" in parametros
    assert "ano letivo" in parametros["ano_letivo_id"]["description"]
    assert "semestre" in parametros["semestre_id"]["description"]
    assert "401" in operacao["responses"]
    assert "404" in operacao["responses"]


def test_openapi_exige_curso_na_criacao_de_uc() -> None:
    especificacao = app.openapi()
    operacao = especificacao["paths"]["/api/v1/unidades-curriculares"]["post"]
    referencia = operacao["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    nome_schema = referencia.rsplit("/", maxsplit=1)[-1]
    schema = especificacao["components"]["schemas"][nome_schema]

    assert "curso_id" in schema["required"]
    assert schema["examples"][0]["curso_id"]
    assert "201" in operacao["responses"]
    assert "403" in operacao["responses"]
    assert "404" in operacao["responses"]


def test_openapi_patch_nao_anuncia_curso_nulo() -> None:
    schema = app.openapi()["components"]["schemas"]["UnidadeCurricularUpdate"]

    assert schema["properties"]["curso_id"]["type"] == "string"
    assert schema["properties"]["curso_id"]["format"] == "uuid"


def test_openapi_explica_resumo_de_materiais_por_topico() -> None:
    especificacao = app.openapi()
    operacao = especificacao["paths"]["/api/v1/materiais"]["get"]
    referencia = operacao["responses"]["200"]["content"]["application/json"]["schema"][
        "items"
    ]["$ref"]
    nome_schema = referencia.rsplit("/", maxsplit=1)[-1]
    schema = especificacao["components"]["schemas"][nome_schema]

    assert nome_schema == "MaterialResumoRead"
    assert "sha256" not in schema["properties"]
    assert "autor_id" not in schema["properties"]
    assert schema["examples"][0]["topico_id"]
    assert "401" in operacao["responses"]


def test_openapi_inclui_exemplos_do_percurso_academico() -> None:
    schemas = app.openapi()["components"]["schemas"]

    assert schemas["UnidadeCurricularRead"]["examples"][0]["curso_id"]
    assert schemas["UnidadeCurricularPeriodoDetalheRead"]["examples"][0]["ano_letivo_id"]
    assert schemas["TopicoRead"]["examples"][0]["uc_id"]


def test_openapi_distingue_erro_de_regra_de_dominio_de_erro_de_pedido() -> None:
    especificacao = app.openapi()
    resposta = especificacao["paths"]["/api/v1/semestres"]["post"]["responses"]["422"]
    content = resposta["content"]["application/json"]

    assert "consecutivos" in resposta["description"] or "semestre" in resposta["description"]
    assert {item["$ref"] for item in content["schema"]["oneOf"]} == {
        "#/components/schemas/ErrorResponse",
        "#/components/schemas/HTTPValidationError",
    }
    assert {"domain_rule", "invalid_request"} <= set(content["examples"])


def test_openapi_documenta_regra_de_associacao_material_topico_uc() -> None:
    operacao = app.openapi()["paths"]["/api/v1/materiais"]["post"]
    resposta = operacao["responses"]["422"]

    assert "tópico" in resposta["description"]
    assert "topic" in resposta["content"]["application/json"]["examples"]["domain_rule"][
        "value"
    ]["detail"]


def test_openapi_documenta_patch_de_metadados_sem_campos_protegidos() -> None:
    especificacao = app.openapi()
    operacao = especificacao["paths"]["/api/v1/materiais/{material_id}"]["patch"]
    referencia = operacao["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    schema = especificacao["components"]["schemas"][referencia.rsplit("/", maxsplit=1)[-1]]

    assert schema["additionalProperties"] is False
    assert set(schema["properties"]) == {"titulo", "descricao", "categoria", "ano_letivo"}
    assert schema["properties"]["titulo"]["type"] == "string"
    assert schema["properties"]["categoria"]["$ref"].endswith("CategoriaMaterial")
    assert "403" in operacao["responses"]
    assert "409" in operacao["responses"]
    assert "422" in operacao["responses"]
    assert "Autoria" in operacao["description"]
