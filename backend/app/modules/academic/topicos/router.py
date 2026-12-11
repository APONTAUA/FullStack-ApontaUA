import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.openapi import (
    AUTH_RESPONSES,
    CONFLICT_RESPONSE,
    GESTOR_ACADEMICO_RESPONSES,
    NOT_FOUND_RESPONSE,
    unprocessable_response,
)
from backend.app.core.database import get_db_session
from backend.app.core.permissions import CurrentUser
from backend.app.modules.academic.topicos import service
from backend.app.modules.academic.topicos.schemas import (
    TopicoCreate,
    TopicoOrdem,
    TopicoRead,
    TopicoUpdate,
)
from backend.app.modules.representantes.ambito import GestorAcademico, exigir_topico, exigir_uc

router = APIRouter(responses=AUTH_RESPONSES)

Session = Annotated[AsyncSession, Depends(get_db_session)]
# Critério 8 e RN-035: gerem os tópicos os administradores e, dentro do seu âmbito, os
# representantes da UC ou do curso a que ela pertence (US-012).

UC_NOT_FOUND = HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course unit not found.")
TOPIC_NOT_FOUND = HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found.")
DUPLICATE = HTTPException(
    status_code=status.HTTP_409_CONFLICT,
    detail="A topic with this name already exists in this course unit.",
)


@router.get(
    "/unidades-curriculares/{uc_id}/topicos",
    response_model=list[TopicoRead],
    summary="Lista os tópicos de uma unidade curricular",
    description=(
        "Requer utilizador autenticado. A ordem devolvida é a ordem académica definida para a UC."
    ),
    responses={404: NOT_FOUND_RESPONSE},
)
async def listar(uc_id: uuid.UUID, session: Session, _: CurrentUser) -> list[TopicoRead]:
    try:
        topicos = await service.listar_topicos(session, uc_id)
    except service.UnidadeCurricularNaoEncontrada:
        raise UC_NOT_FOUND from None
    return [TopicoRead.model_validate(t) for t in topicos]


@router.post(
    "/unidades-curriculares/{uc_id}/topicos",
    response_model=TopicoRead,
    status_code=status.HTTP_201_CREATED,
    summary="Cria um tópico numa unidade curricular",
    description=(
        "Requer papel administrador, ou representante da UC ou do seu curso. O nome é único "
        "dentro da unidade curricular."
    ),
    responses={**GESTOR_ACADEMICO_RESPONSES, 404: NOT_FOUND_RESPONSE, 409: CONFLICT_RESPONSE},
)
async def criar(
    uc_id: uuid.UUID, dados: TopicoCreate, session: Session, utilizador: GestorAcademico
) -> TopicoRead:
    await exigir_uc(session, utilizador, uc_id)
    try:
        return TopicoRead.model_validate(await service.criar_topico(session, uc_id, dados))
    except service.UnidadeCurricularNaoEncontrada:
        raise UC_NOT_FOUND from None
    except service.NomeDuplicado:
        raise DUPLICATE from None


@router.put(
    "/unidades-curriculares/{uc_id}/topicos/ordem",
    response_model=list[TopicoRead],
    summary="Reordena os tópicos de uma unidade curricular",
    description=(
        "Requer papel administrador, ou representante da UC ou do seu curso. A lista tem de "
        "conter todos os tópicos da UC exatamente uma vez."
    ),
    responses={
        **GESTOR_ACADEMICO_RESPONSES,
        404: NOT_FOUND_RESPONSE,
        422: unprocessable_response(
            "A lista tem de conter todos os tópicos da UC exatamente uma vez.",
            "The list must contain every topic of the course unit exactly once.",
        ),
    },
)
async def reordenar(
    uc_id: uuid.UUID, dados: TopicoOrdem, session: Session, utilizador: GestorAcademico
) -> list[TopicoRead]:
    await exigir_uc(session, utilizador, uc_id)
    try:
        topicos = await service.reordenar_topicos(session, uc_id, dados.topico_ids)
    except service.UnidadeCurricularNaoEncontrada:
        raise UC_NOT_FOUND from None
    except service.OrdemInvalida:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="The list must contain every topic of the course unit exactly once.",
        ) from None
    return [TopicoRead.model_validate(t) for t in topicos]


@router.get(
    "/topicos/{topico_id}",
    response_model=TopicoRead,
    summary="Mostra um tópico",
    responses={404: NOT_FOUND_RESPONSE},
)
async def obter(topico_id: uuid.UUID, session: Session, _: CurrentUser) -> TopicoRead:
    try:
        return TopicoRead.model_validate(await service.obter_topico(session, topico_id))
    except service.TopicoNaoEncontrado:
        raise TOPIC_NOT_FOUND from None


@router.patch(
    "/topicos/{topico_id}",
    response_model=TopicoRead,
    summary="Atualiza um tópico",
    description=(
        "Requer papel administrador, ou representante da UC do tópico ou do seu curso. A "
        "unidade curricular do tópico não pode ser alterada."
    ),
    responses={**GESTOR_ACADEMICO_RESPONSES, 404: NOT_FOUND_RESPONSE, 409: CONFLICT_RESPONSE},
)
async def atualizar(
    topico_id: uuid.UUID, dados: TopicoUpdate, session: Session, utilizador: GestorAcademico
) -> TopicoRead:
    await exigir_topico(session, utilizador, topico_id)
    try:
        return TopicoRead.model_validate(await service.atualizar_topico(session, topico_id, dados))
    except service.TopicoNaoEncontrado:
        raise TOPIC_NOT_FOUND from None
    except service.NomeDuplicado:
        raise DUPLICATE from None


@router.delete(
    "/topicos/{topico_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove um tópico sem notas de estudo",
    description=(
        "Requer papel administrador, ou representante da UC do tópico ou do seu curso. Tópicos "
        "com materiais associados não podem ser removidos."
    ),
    responses={**GESTOR_ACADEMICO_RESPONSES, 404: NOT_FOUND_RESPONSE, 409: CONFLICT_RESPONSE},
)
async def remover(topico_id: uuid.UUID, session: Session, utilizador: GestorAcademico) -> Response:
    await exigir_topico(session, utilizador, topico_id)
    try:
        await service.remover_topico(session, topico_id)
    except service.TopicoNaoEncontrado:
        raise TOPIC_NOT_FOUND from None
    except service.TopicoComNotas:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The topic still has associated study notes.",
        ) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
