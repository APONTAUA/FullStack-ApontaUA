"""Contribuições públicas de um utilizador (US-050)."""

import uuid
from datetime import datetime

from pydantic import BaseModel

from backend.app.modules.materials.models import CategoriaMaterial


class MaterialContribuido(BaseModel):
    id: uuid.UUID
    titulo: str
    categoria: CategoriaMaterial
    uc_id: uuid.UUID
    uc_codigo: str
    uc_nome: str
    topico_id: uuid.UUID
    topico_nome: str
    versao_atual: int
    publicado_em: datetime


class ContribuicoesRead(BaseModel):
    autor_id: uuid.UUID
    materiais_publicados: int
    materiais_elearning: int
    materiais: list[MaterialContribuido]
