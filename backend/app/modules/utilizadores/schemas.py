import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from backend.app.core.papeis import Papel
from backend.app.modules.utilizadores.models import (
    ANOS_EXPERIENCIA_MAX,
    NOME_MAX_LENGTH,
    CategoriaUtilizador,
    EstadoConta,
    EstadoVerificacao,
)


class UtilizadorRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome_visivel: str
    email: str | None
    categoria: CategoriaUtilizador
    estado_verificacao: EstadoVerificacao
    estado_conta: EstadoConta
    criado_em: datetime
    papeis: list[Papel]


class AtribuicaoPapelCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    papel: Papel


MOTIVO_MAX_LENGTH = 500


class EstadoContaUpdate(BaseModel):
    """US-013: suspender ou reativar uma conta, com o motivo que fica na auditoria."""

    model_config = ConfigDict(extra="forbid")

    estado_conta: EstadoConta
    motivo: (
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, min_length=1, max_length=MOTIVO_MAX_LENGTH),
        ]
        | None
    ) = None


NomeVisivel = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=NOME_MAX_LENGTH)
]


class CursoResumoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    codigo: str
    nome: str


class PerfilRead(BaseModel):
    """US-010: o perfil do próprio utilizador.

    Os dados institucionais (email, categoria e estado de verificação) só se leem; o curso e os
    anos de experiência são declarados pelo próprio e não alteram a verificação (critério 7).
    """

    id: uuid.UUID
    nome_visivel: str
    email: str | None
    categoria: CategoriaUtilizador
    estado_verificacao: EstadoVerificacao
    papeis: list[Papel]
    curso: CursoResumoRead | None
    anos_experiencia_docente: int | None
    pode_indicar_experiencia_docente: bool


class PerfilUpdate(BaseModel):
    """Só os campos editáveis; o identificador e os dados institucionais são recusados (422)."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"nome_visivel": "Rita R.", "curso_id": None}]},
    )

    nome_visivel: NomeVisivel = Field(default=None)  # type: ignore[assignment]
    curso_id: uuid.UUID | None = None
    anos_experiencia_docente: int | None = Field(default=None, ge=0, le=ANOS_EXPERIENCIA_MAX)

    @model_validator(mode="after")
    def algum_campo(self) -> "PerfilUpdate":
        if not self.model_fields_set:
            raise ValueError("Indicate at least one profile field.")
        return self
