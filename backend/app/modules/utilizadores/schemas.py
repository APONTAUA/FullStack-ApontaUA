import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from backend.app.core.papeis import Papel
from backend.app.modules.utilizadores.models import (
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
