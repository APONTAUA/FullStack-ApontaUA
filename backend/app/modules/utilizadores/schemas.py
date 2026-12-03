import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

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
