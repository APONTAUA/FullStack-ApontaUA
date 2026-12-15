import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, StringConstraints

from backend.app.modules.review_requests.models import MOTIVO_MAX_LENGTH

Motivo = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MOTIVO_MAX_LENGTH)
]


class PedidoRevisaoCreate(BaseModel):
    """O que deve ser melhorado no material (critério 2)."""

    motivo: Motivo


class PedidoRevisaoRead(BaseModel):
    id: uuid.UUID
    material_id: uuid.UUID
    autor_id: uuid.UUID | None
    motivo: str
    submetido_em: datetime
