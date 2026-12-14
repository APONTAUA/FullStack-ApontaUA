"""Nomeação de representantes de curso (US-011, RF-086)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db_session
from backend.app.core.permissions import CurrentUser, Papel, UtilizadorAutenticado, require_roles
from backend.app.modules.representantes import service
from backend.app.modules.representantes.schemas import (
    AmbitoCreate,
    AmbitoRead,
    RepresentanteRead,
)

router = APIRouter(prefix="/representantes")

Session = Annotated[AsyncSession, Depends(get_db_session)]
# Critério 4: só administradores nomeiam ou removem representantes.
Administrador = Annotated[UtilizadorAutenticado, Depends(require_roles(Papel.ADMINISTRADOR))]


@router.get("", response_model=list[RepresentanteRead], summary="Lista os representantes")
async def listar(session: Session, _: Administrador) -> list[RepresentanteRead]:
    return [
        RepresentanteRead(
            utilizador_id=r.utilizador.id,
            nome_visivel=r.utilizador.nome_visivel,
            email=r.utilizador.email,
            ambitos=[AmbitoRead.model_validate(a) for a in r.ambitos],
        )
        for r in await service.listar(session)
    ]


@router.get(
    "/me",
    response_model=list[AmbitoRead],
    summary="Lista os cursos e UC pelos quais o utilizador autenticado responde",
    description=(
        "US-012: serve para a interface mostrar só as ações de gestão permitidas. Quem não é "
        "representante recebe uma lista vazia. O backend volta a verificar o âmbito em cada "
        "operação."
    ),
)
async def os_meus_ambitos(session: Session, utilizador: CurrentUser) -> list[AmbitoRead]:
    return [AmbitoRead.model_validate(a) for a in await service.ambitos_de(session, utilizador.id)]


@router.post(
    "/ambitos",
    response_model=AmbitoRead,
    status_code=status.HTTP_201_CREATED,
    summary="Nomeia um representante para um curso ou unidade curricular",
)
async def atribuir(dados: AmbitoCreate, session: Session, admin: Administrador) -> AmbitoRead:
    try:
        ambito = await service.atribuir(
            session,
            dados.utilizador_id,
            curso_id=dados.curso_id,
            unidade_curricular_id=dados.unidade_curricular_id,
            responsavel_id=admin.id,
        )
    except service.UtilizadorNaoEncontrado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.") from None
    except service.AlvoNaoEncontrado:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Degree programme or course unit not found."
        ) from None
    except service.ContaSuspensa:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A suspended account cannot be a representative."
        ) from None
    except service.AmbitoJaAtribuido:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "The user already represents this scope."
        ) from None
    return AmbitoRead.model_validate(ambito)


@router.delete(
    "/ambitos/{ambito_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Retira a um representante um curso ou unidade curricular",
)
async def remover(ambito_id: uuid.UUID, session: Session, admin: Administrador) -> Response:
    try:
        await service.remover(session, ambito_id, admin.id)
    except service.AmbitoNaoEncontrado:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assignment not found.") from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
