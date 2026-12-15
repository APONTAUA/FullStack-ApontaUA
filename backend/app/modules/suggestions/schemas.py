import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from backend.app.modules.materials.schemas import FicheiroRead
from backend.app.modules.suggestions.models import (
    DESCRICAO_MAX_LENGTH,
    TITULO_MAX_LENGTH,
    EstadoSugestao,
)

Titulo = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=TITULO_MAX_LENGTH)
]
Descricao = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=DESCRICAO_MAX_LENGTH)
]


class SugestaoCreate(BaseModel):
    """O que quem sugere descreve: a alteração ou melhoria proposta (critério 3)."""

    titulo: Titulo
    descricao: Descricao


class SugestaoRead(BaseModel):
    id: uuid.UUID
    material_id: uuid.UUID
    autor_id: uuid.UUID | None
    titulo: str
    descricao: str
    estado: EstadoSugestao
    submetida_em: datetime
    decidida_em: datetime | None = None
    anexo: FicheiroRead | None


class SugestaoRecebidaRead(SugestaoRead):
    """Uma sugestão vista pelo autor do material (US-046)."""

    material_titulo: str


class DecisaoSugestao(BaseModel):
    """A decisão do autor sobre uma sugestão (US-046, RN-083)."""

    model_config = ConfigDict(extra="forbid")

    decisao: Literal["aceite", "rejeitada"]
