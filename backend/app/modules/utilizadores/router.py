import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.openapi import unprocessable_response
from backend.app.core.database import get_db_session
from backend.app.core.permissions import CurrentUser, Papel, UtilizadorAutenticado, require_roles
from backend.app.modules.academic.models import Curso
from backend.app.modules.utilizadores import service
from backend.app.modules.utilizadores.models import EstadoConta, Utilizador
from backend.app.modules.utilizadores.schemas import (
    AtribuicaoPapelCreate,
    CursoResumoRead,
    EstadoContaUpdate,
    PerfilRead,
    PerfilUpdate,
    UtilizadorRead,
)

router = APIRouter(prefix="/utilizadores")

Session = Annotated[AsyncSession, Depends(get_db_session)]
# US-008, critério 5 (RN-028, RN-128): só administradores gerem papéis.
Administrador = Annotated[UtilizadorAutenticado, Depends(require_roles(Papel.ADMINISTRADOR))]

NOT_FOUND = HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")


@router.get("/me", response_model=UtilizadorRead, summary="Mostra o utilizador autenticado")
async def obter_eu(utilizador: CurrentUser, session: Session) -> UtilizadorRead:
    return UtilizadorRead.model_validate(await service.obter_utilizador(session, utilizador.id))


async def _perfil(session: AsyncSession, utilizador: Utilizador) -> PerfilRead:
    curso = await session.get(Curso, utilizador.curso_id) if utilizador.curso_id else None
    return PerfilRead(
        id=utilizador.id,
        nome_visivel=utilizador.nome_visivel,
        email=utilizador.email,
        categoria=utilizador.categoria,
        estado_verificacao=utilizador.estado_verificacao,
        papeis=utilizador.papeis,
        curso=CursoResumoRead.model_validate(curso) if curso else None,
        anos_experiencia_docente=utilizador.anos_experiencia_docente,
        pode_indicar_experiencia_docente=Papel.DOCENTE in utilizador.papeis,
    )


@router.get(
    "/me/perfil",
    response_model=PerfilRead,
    summary="Mostra o perfil do utilizador autenticado",
    description=(
        "US-010. O email, a categoria e o estado de verificação são institucionais e só se "
        "leem; o curso e os anos de experiência docente são declarados pelo próprio."
    ),
)
async def obter_perfil(utilizador: CurrentUser, session: Session) -> PerfilRead:
    return await _perfil(session, await service.obter_utilizador(session, utilizador.id))


@router.patch(
    "/me/perfil",
    response_model=PerfilRead,
    summary="Atualiza o perfil do utilizador autenticado",
    description=(
        "US-010. Só aceita `nome_visivel`, `curso_id` e `anos_experiencia_docente`; campos "
        "omitidos ficam iguais e os opcionais limpam-se com null. O identificador, o email, a "
        "categoria e o estado de verificação são recusados (422). Só quem tem o papel docente "
        "pode indicar anos de experiência docente."
    ),
    responses={
        422: unprocessable_response(
            "Os dados são inválidos, o curso não existe ou o campo não é editável.",
            "Degree programme not found.",
        )
    },
)
async def atualizar_perfil(
    dados: PerfilUpdate, utilizador: CurrentUser, session: Session
) -> PerfilRead:
    try:
        atualizado = await service.atualizar_perfil(session, utilizador.id, dados)
    except service.CursoNaoEncontrado:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Degree programme not found."
        ) from None
    except service.ExperienciaSoParaDocentes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Only users with the lecturer role can declare teaching experience.",
        ) from None
    return await _perfil(session, atualizado)


@router.get("", response_model=list[UtilizadorRead], summary="Lista os utilizadores")
async def listar(
    session: Session,
    _: Administrador,
    q: Annotated[str | None, Query(max_length=120, description="Parte do nome ou do email")] = None,
    papel: Papel | None = None,
    estado_conta: EstadoConta | None = None,
) -> list[UtilizadorRead]:
    utilizadores = await service.listar_utilizadores(
        session, pesquisa=q, papel=papel, estado_conta=estado_conta
    )
    return [UtilizadorRead.model_validate(u) for u in utilizadores]


@router.get("/{utilizador_id}", response_model=UtilizadorRead, summary="Mostra um utilizador")
async def obter(utilizador_id: uuid.UUID, session: Session, _: Administrador) -> UtilizadorRead:
    try:
        return UtilizadorRead.model_validate(await service.obter_utilizador(session, utilizador_id))
    except service.UtilizadorNaoEncontrado:
        raise NOT_FOUND from None


@router.post(
    "/{utilizador_id}/papeis",
    response_model=UtilizadorRead,
    status_code=status.HTTP_201_CREATED,
    summary="Atribui um papel a um utilizador",
)
async def atribuir_papel(
    utilizador_id: uuid.UUID,
    dados: AtribuicaoPapelCreate,
    session: Session,
    administrador: Administrador,
) -> UtilizadorRead:
    try:
        utilizador = await service.atribuir_papel(
            session, utilizador_id, dados.papel, administrador.id
        )
    except service.UtilizadorNaoEncontrado:
        raise NOT_FOUND from None
    except service.PapelJaAtribuido:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="The user already has this role."
        ) from None
    return UtilizadorRead.model_validate(utilizador)


@router.delete(
    "/{utilizador_id}/papeis/{papel}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoga um papel de um utilizador",
)
async def revogar_papel(
    utilizador_id: uuid.UUID,
    papel: Papel,
    session: Session,
    administrador: Administrador,
) -> Response:
    try:
        await service.revogar_papel(session, utilizador_id, papel, administrador.id)
    except service.UtilizadorNaoEncontrado:
        raise NOT_FOUND from None
    except service.PapelNaoAtribuido:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="The user does not have this role."
        ) from None
    except service.AutoRevogacaoAdministrador:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Administrators cannot revoke their own administrator role.",
        ) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch(
    "/{utilizador_id}/estado",
    response_model=UtilizadorRead,
    summary="Suspende ou reativa a conta de um utilizador",
)
async def alterar_estado(
    utilizador_id: uuid.UUID,
    dados: EstadoContaUpdate,
    session: Session,
    administrador: Administrador,
) -> UtilizadorRead:
    try:
        utilizador = await service.alterar_estado_conta(
            session, utilizador_id, dados.estado_conta, dados.motivo, administrador.id
        )
    except service.UtilizadorNaoEncontrado:
        raise NOT_FOUND from None
    except service.EstadoInalterado:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The account is already in this state.",
        ) from None
    except service.AutoSuspensao:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Administrators cannot suspend their own account.",
        ) from None
    return UtilizadorRead.model_validate(utilizador)
