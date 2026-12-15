import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel


class ResponsavelRead(BaseModel):
    id: uuid.UUID
    nome_visivel: str


class RegistoAuditoriaRead(BaseModel):
    id: uuid.UUID
    operacao: str
    entidade: str
    entidade_id: uuid.UUID | None
    detalhes: dict[str, Any]
    registado_em: datetime
    responsavel: ResponsavelRead
