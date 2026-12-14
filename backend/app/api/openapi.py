"""Esquemas e respostas comuns da documentação OpenAPI."""

from pydantic import BaseModel, ConfigDict


class ErrorResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"detail": "The requested resource was not found."}]}
    )

    detail: str


def error_response(description: str, example: str) -> dict:
    return {
        "model": ErrorResponse,
        "description": description,
        "content": {"application/json": {"example": {"detail": example}}},
    }


def unprocessable_response(description: str, example: str) -> dict:
    """Documenta erros de validação do pedido e regras de domínio que usam HTTP 422."""
    return {
        "description": description,
        "content": {
            "application/json": {
                "schema": {
                    "oneOf": [
                        {"$ref": "#/components/schemas/ErrorResponse"},
                        {"$ref": "#/components/schemas/HTTPValidationError"},
                    ]
                },
                "examples": {
                    "domain_rule": {
                        "summary": "Regra de domínio não satisfeita",
                        "value": {"detail": example},
                    },
                    "invalid_request": {
                        "summary": "Dados do pedido inválidos",
                        "value": {
                            "detail": [
                                {
                                    "loc": ["body", "campo"],
                                    "msg": "Field required",
                                    "type": "missing",
                                }
                            ]
                        },
                    },
                },
            }
        },
    }


AUTH_RESPONSES = {
    401: error_response(
        "Não existe utilizador autenticado válido para este ambiente.",
        "Authentication is not configured yet.",
    )
}

ADMIN_RESPONSES = {
    **AUTH_RESPONSES,
    403: error_response(
        "O utilizador autenticado não tem o papel de administrador necessário.",
        "You do not have permission to perform this action.",
    ),
}

# US-012: administradores, ou representantes dentro do seu âmbito.
GESTOR_ACADEMICO_RESPONSES = {
    **AUTH_RESPONSES,
    403: error_response(
        "O utilizador não é administrador nem representante desta UC ou do seu curso.",
        "This course unit is outside your scope as a course representative.",
    ),
}

NOT_FOUND_RESPONSE = error_response(
    "O recurso indicado não existe.", "The requested resource was not found."
)

CONFLICT_RESPONSE = error_response(
    "A operação viola uma restrição de unicidade ou integridade.",
    "The requested change conflicts with an existing academic association.",
)
