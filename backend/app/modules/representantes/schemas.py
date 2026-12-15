import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, model_validator


class AmbitoCreate(BaseModel):
    """Um curso ou uma UC: exatamente um dos dois (critério 2)."""

    model_config = ConfigDict(extra="forbid")

    utilizador_id: uuid.UUID
    curso_id: uuid.UUID | None = None
    unidade_curricular_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def um_so_alvo(self) -> "AmbitoCreate":
        if (self.curso_id is None) == (self.unidade_curricular_id is None):
            raise ValueError("Indicate either curso_id or unidade_curricular_id.")
        return self


class AlvoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    codigo: str
    nome: str


class AmbitoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    curso: AlvoRead | None
    unidade_curricular: AlvoRead | None
    atribuido_em: datetime


class RepresentanteRead(BaseModel):
    utilizador_id: uuid.UUID
    nome_visivel: str
    email: str | None
    ambitos: list[AmbitoRead]
