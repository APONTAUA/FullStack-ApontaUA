import uuid
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from backend.app.modules.academic.models import CODIGO_MAX_LENGTH, NOME_MAX_LENGTH

Codigo = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=CODIGO_MAX_LENGTH)
]
Nome = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=NOME_MAX_LENGTH)
]


class CursoCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"codigo": "8295", "nome": "Engenharia Informática"}]},
    )

    codigo: Codigo
    nome: Nome


class CursoUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    codigo: Codigo | None = None
    nome: Nome | None = None


class CursoRead(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": "550e8400-e29b-41d4-a716-446655440010",
                    "codigo": "8295",
                    "nome": "Engenharia Informática",
                }
            ]
        },
    )

    id: uuid.UUID
    codigo: str
    nome: str


class UnidadeCurricularCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "codigo": "40337",
                    "nome": "Projeto em Engenharia Informática",
                    "curso_id": "550e8400-e29b-41d4-a716-446655440000",
                }
            ]
        },
    )

    codigo: Codigo
    nome: Nome
    curso_id: uuid.UUID


class UnidadeCurricularUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {"curso_id": "550e8400-e29b-41d4-a716-446655440001"}
            ]
        },
    )

    codigo: Codigo = None
    nome: Nome = None
    curso_id: uuid.UUID | None = Field(
        default=None,
        description="Associação legada; quando definida, deve identificar um curso existente.",
    )

    @field_validator("curso_id", mode="before", json_schema_input_type=uuid.UUID)
    @classmethod
    def curso_nao_pode_ser_removido(cls, value: uuid.UUID | None) -> uuid.UUID | None:
        if value is None:
            raise ValueError("A course unit must remain associated with a degree programme.")
        return value


class UnidadeCurricularRead(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": "550e8400-e29b-41d4-a716-446655440040",
                    "codigo": "40337",
                    "nome": "Projeto em Engenharia Informática",
                    "curso_id": "550e8400-e29b-41d4-a716-446655440000",
                }
            ]
        },
    )

    id: uuid.UUID
    codigo: str
    nome: str
    curso_id: uuid.UUID | None = Field(
        description=(
            "Pode ser null apenas para UCs legadas ainda não associadas; atribuir via PATCH."
        ),
    )

# US-018 — Gestão de anos letivos e semestres


class AnoLetivoCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"ano_inicio": 2026, "ano_fim": 2027}]},
    )

    ano_inicio: int
    ano_fim: int


class AnoLetivoUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ano_inicio: int | None = None
    ano_fim: int | None = None


class AnoLetivoRead(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": "550e8400-e29b-41d4-a716-446655440020",
                    "ano_inicio": 2026,
                    "ano_fim": 2027,
                }
            ]
        },
    )

    id: uuid.UUID
    ano_inicio: int
    ano_fim: int


class SemestreCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "numero": 1,
                    "ano_letivo_id": "550e8400-e29b-41d4-a716-446655440002",
                }
            ]
        },
    )

    numero: int
    ano_letivo_id: uuid.UUID


class SemestreUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    numero: int | None = None
    ano_letivo_id: uuid.UUID | None = None


class SemestreRead(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": "550e8400-e29b-41d4-a716-446655440021",
                    "numero": 1,
                    "ano_letivo_id": "550e8400-e29b-41d4-a716-446655440020",
                }
            ]
        },
    )

    id: uuid.UUID
    numero: int
    ano_letivo_id: uuid.UUID


class UnidadeCurricularPeriodoCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "unidade_curricular_id": "550e8400-e29b-41d4-a716-446655440040",
                    "semestre_id": "550e8400-e29b-41d4-a716-446655440021",
                }
            ]
        },
    )

    unidade_curricular_id: uuid.UUID
    semestre_id: uuid.UUID


class UnidadeCurricularPeriodoRead(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": "550e8400-e29b-41d4-a716-446655440041",
                    "unidade_curricular_id": "550e8400-e29b-41d4-a716-446655440040",
                    "semestre_id": "550e8400-e29b-41d4-a716-446655440021",
                }
            ]
        },
    )

    id: uuid.UUID
    unidade_curricular_id: uuid.UUID
    semestre_id: uuid.UUID


# US-018 — Detalhes do período académico de uma unidade curricular

class UnidadeCurricularPeriodoDetalheRead(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "id": "550e8400-e29b-41d4-a716-446655440041",
                    "unidade_curricular_id": "550e8400-e29b-41d4-a716-446655440040",
                    "semestre_id": "550e8400-e29b-41d4-a716-446655440021",
                    "numero_semestre": 1,
                    "ano_letivo_id": "550e8400-e29b-41d4-a716-446655440020",
                    "ano_inicio": 2026,
                    "ano_fim": 2027,
                }
            ]
        }
    )

    id: uuid.UUID
    unidade_curricular_id: uuid.UUID
    semestre_id: uuid.UUID
    numero_semestre: int
    ano_letivo_id: uuid.UUID
    ano_inicio: int
    ano_fim: int
