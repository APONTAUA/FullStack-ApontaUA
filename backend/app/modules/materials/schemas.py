import re
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

from backend.app.modules.materials.models import (
    DESCRICAO_MAX_LENGTH,
    TITULO_MAX_LENGTH,
    CategoriaMaterial,
    EstadoMaterial,
    OrigemMaterial,
)

Titulo = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=TITULO_MAX_LENGTH)
]
Descricao = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=DESCRICAO_MAX_LENGTH)
]
ANO_LETIVO = re.compile(r"^(\d{4})/(\d{4})$")


class MaterialCreate(BaseModel):
    """Metadados enviados com o ficheiro (formulário multipart)."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "titulo": "Resumo de requisitos",
                    "descricao": "Capítulos 1 a 3",
                    "categoria": "apontamentos",
                    "uc_id": "550e8400-e29b-41d4-a716-446655440030",
                    "topico_id": "550e8400-e29b-41d4-a716-446655440031",
                    "ano_letivo": "2026/2027",
                }
            ]
        },
    )

    titulo: Titulo
    descricao: Descricao | None = None
    categoria: CategoriaMaterial
    uc_id: uuid.UUID
    topico_id: uuid.UUID
    ano_letivo: str | None = None

    @field_validator("descricao")
    @classmethod
    def descricao_vazia_fica_nula(cls, value: str | None) -> str | None:
        return value or None

    @field_validator("ano_letivo")
    @classmethod
    def ano_letivo_valido(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        match = ANO_LETIVO.match(value.strip())
        if not match or int(match.group(2)) != int(match.group(1)) + 1:
            raise ValueError("Use the format YYYY/YYYY with consecutive years, e.g. 2026/2027.")
        return match.group(0)


class AssociacaoUpdate(BaseModel):
    """Nova UC e novo tópico de um material (US-020). Os dois são obrigatórios."""

    model_config = ConfigDict(extra="forbid")

    uc_id: uuid.UUID
    topico_id: uuid.UUID


class FicheiroRead(BaseModel):
    nome_original: str
    tipo: str
    tamanho_bytes: int
    sha256: str


class VersaoRead(BaseModel):
    numero: int
    criada_em: datetime
    ficheiro: FicheiroRead


class MaterialRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    titulo: str
    descricao: str | None
    categoria: CategoriaMaterial
    origem: OrigemMaterial
    ano_letivo: str | None
    estado: EstadoMaterial
    uc_id: uuid.UUID
    topico_id: uuid.UUID
    autor_id: uuid.UUID | None
    publicado_em: datetime
    versao_atual: VersaoRead


class FicheiroResumoRead(BaseModel):
    nome_original: str
    tipo: str
    tamanho_bytes: int


class VersaoResumoRead(BaseModel):
    numero: int
    ficheiro: FicheiroResumoRead


class MaterialResumoRead(BaseModel):
    """Campos necessários para navegar pelos materiais de um tópico."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "id": "550e8400-e29b-41d4-a716-446655440032",
                    "titulo": "Resumo de requisitos",
                    "descricao": "Capítulos 1 a 3",
                    "categoria": "apontamentos",
                    "origem": "comunidade",
                    "ano_letivo": "2026/2027",
                    "uc_id": "550e8400-e29b-41d4-a716-446655440030",
                    "topico_id": "550e8400-e29b-41d4-a716-446655440031",
                    "publicado_em": "2026-11-20T10:00:00Z",
                    "versao_atual": {
                        "numero": 1,
                        "ficheiro": {
                            "nome_original": "resumo.pdf",
                            "tipo": "application/pdf",
                            "tamanho_bytes": 24576,
                        },
                    },
                }
            ]
        }
    )

    id: uuid.UUID
    titulo: str
    descricao: str | None
    categoria: CategoriaMaterial
    origem: OrigemMaterial
    ano_letivo: str | None
    uc_id: uuid.UUID
    topico_id: uuid.UUID
    publicado_em: datetime
    versao_atual: VersaoResumoRead


class MaterialSearchRead(BaseModel):
    """Dados de um material apresentado nos resultados da pesquisa (US-032)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    titulo: str
    descricao: str | None
    categoria: CategoriaMaterial
    origem: OrigemMaterial
    ano_letivo: str | None
    uc_id: uuid.UUID
    topico_id: uuid.UUID
    autor_id: uuid.UUID | None
    publicado_em: datetime
class DownloadRead(BaseModel):
    """URL temporário para descarregar o ficheiro original (US-030)."""

    url: str
    expira_em: datetime
    nome_original: str
    tipo: str
    tamanho_bytes: int
    sha256: str
