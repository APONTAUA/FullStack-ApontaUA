import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.openapi import (
    ADMIN_RESPONSES,
    AUTH_RESPONSES,
    CONFLICT_RESPONSE,
    GESTOR_ACADEMICO_RESPONSES,
    NOT_FOUND_RESPONSE,
    unprocessable_response,
)
from backend.app.core.database import get_db_session
from backend.app.core.permissions import CurrentUser, Papel, require_roles
from backend.app.modules.academic import service
from backend.app.modules.academic.models import UnidadeCurricularPeriodo
from backend.app.modules.academic.schemas import (
    AnoLetivoCreate,
    AnoLetivoRead,
    AnoLetivoUpdate,
    CursoCreate,
    CursoRead,
    CursoUpdate,
    SemestreCreate,
    SemestreRead,
    SemestreUpdate,
    UnidadeCurricularCreate,
    UnidadeCurricularPeriodoCreate,
    UnidadeCurricularPeriodoDetalheRead,
    UnidadeCurricularPeriodoRead,
    UnidadeCurricularRead,
    UnidadeCurricularUpdate,
)
from backend.app.modules.representantes.ambito import GestorAcademico, exigir_curso, exigir_uc

router = APIRouter(prefix="/cursos", responses=AUTH_RESPONSES)
unidades_router = APIRouter(prefix="/unidades-curriculares", responses=AUTH_RESPONSES)
anos_letivos_router = APIRouter(prefix="/anos-letivos", responses=AUTH_RESPONSES)
semestres_router = APIRouter(prefix="/semestres", responses=AUTH_RESPONSES)


Session = Annotated[AsyncSession, Depends(get_db_session)]
# RN-035: só utilizadores com permissões adequadas gerem a estrutura académica. Cursos, anos
# letivos e semestres são só do administrador; as UCs também podem ser organizadas pelos
# representantes, dentro do seu âmbito (US-012, RN-025).
GestorEstrutura = Depends(require_roles(Papel.ADMINISTRADOR))

NOT_FOUND = HTTPException(
    status_code=status.HTTP_404_NOT_FOUND, detail="Degree programme not found."
)
DUPLICATE = HTTPException(
    status_code=status.HTTP_409_CONFLICT, detail="A degree programme with this code already exists."
)


@router.get("", response_model=list[CursoRead], summary="Lista os cursos")
async def listar(session: Session, _: CurrentUser) -> list[CursoRead]:
    return [CursoRead.model_validate(c) for c in await service.listar_cursos(session)]


@router.get(
    "/{curso_id}",
    response_model=CursoRead,
    summary="Mostra um curso",
    description="Requer utilizador autenticado. O identificador do curso é um UUID.",
    responses={404: NOT_FOUND_RESPONSE},
)
async def obter(curso_id: uuid.UUID, session: Session, _: CurrentUser) -> CursoRead:
    try:
        return CursoRead.model_validate(await service.obter_curso(session, curso_id))
    except service.CursoNaoEncontrado:
        raise NOT_FOUND from None


@router.post(
    "",
    response_model=CursoRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[GestorEstrutura],
    summary="Cria um curso",
    description="Requer papel administrador. Código e nome não podem estar vazios.",
    responses={**ADMIN_RESPONSES, 409: CONFLICT_RESPONSE},
)
async def criar(dados: CursoCreate, session: Session) -> CursoRead:
    try:
        return CursoRead.model_validate(await service.criar_curso(session, dados))
    except service.CodigoDuplicado:
        raise DUPLICATE from None


@router.patch(
    "/{curso_id}",
    response_model=CursoRead,
    dependencies=[GestorEstrutura],
    summary="Atualiza um curso",
    description="Requer papel administrador. Só os campos enviados são alterados.",
    responses={**ADMIN_RESPONSES, 404: NOT_FOUND_RESPONSE, 409: CONFLICT_RESPONSE},
)
async def atualizar(curso_id: uuid.UUID, dados: CursoUpdate, session: Session) -> CursoRead:
    try:
        return CursoRead.model_validate(await service.atualizar_curso(session, curso_id, dados))
    except service.CursoNaoEncontrado:
        raise NOT_FOUND from None
    except service.CodigoDuplicado:
        raise DUPLICATE from None


@router.delete(
    "/{curso_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[GestorEstrutura],
    summary="Remove um curso sem associações",
    description="Requer papel administrador. Devolve conflito se o curso tiver UCs associadas.",
    responses={**ADMIN_RESPONSES, 404: NOT_FOUND_RESPONSE, 409: CONFLICT_RESPONSE},
)
async def remover(curso_id: uuid.UUID, session: Session) -> Response:
    try:
        await service.remover_curso(session, curso_id)
    except service.CursoNaoEncontrado:
        raise NOT_FOUND from None
    except service.CursoComAssociacoes:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The degree programme still has associated course units.",
        ) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{curso_id}/unidades-curriculares",
    response_model=list[UnidadeCurricularRead],
    summary="Lista as unidades curriculares de um curso",
    description=(
        "Lista apenas UCs associadas ao curso. `ano_letivo_id` filtra pelo ano académico; "
        "`semestre_id` restringe adicionalmente a um semestre. Ambos podem ser usados em conjunto."
    ),
    responses={
        404: NOT_FOUND_RESPONSE,
    },
)
async def listar_unidades_do_curso(
    curso_id: uuid.UUID,
    session: Session,
    _: CurrentUser,
    ano_letivo_id: Annotated[
        uuid.UUID | None,
        Query(description="Identificador do ano letivo a usar como filtro."),
    ] = None,
    semestre_id: Annotated[
        uuid.UUID | None,
        Query(description="Identificador do semestre; pode ser combinado com ano_letivo_id."),
    ] = None,
) -> list[UnidadeCurricularRead]:
    """US-021: navegação e filtros por ano letivo e semestre."""
    try:
        unidades = await service.listar_unidades_do_curso(
            session,
            curso_id,
            ano_letivo_id=ano_letivo_id,
            semestre_id=semestre_id,
        )
    except service.CursoNaoEncontrado:
        raise NOT_FOUND from None
    except service.AnoLetivoNaoEncontrado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Academic year not found.",
        ) from None
    except service.SemestreNaoEncontrado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Semester not found.",
        ) from None
    return [UnidadeCurricularRead.model_validate(uc) for uc in unidades]


# Endpoints de unidades curriculares (US-016, #95)

UC_NOT_FOUND = HTTPException(
    status_code=status.HTTP_404_NOT_FOUND,
    detail="Course unit not found.",
)
UC_DUPLICATE = HTTPException(
    status_code=status.HTTP_409_CONFLICT,
    detail="A course unit with this code already exists.",
)


@unidades_router.get(
    "",
    response_model=list[UnidadeCurricularRead],
    summary="Lista as unidades curriculares",
    description=(
        "Requer utilizador autenticado. Unidades legadas sem `curso_id` podem ser associadas "
        "por um administrador através de PATCH."
    ),
)
async def listar_unidades(
    session: Session,
    _: CurrentUser,
) -> list[UnidadeCurricularRead]:
    unidades = await service.listar_unidades_curriculares(session)
    return [UnidadeCurricularRead.model_validate(uc) for uc in unidades]


@unidades_router.get(
    "/{unidade_id}",
    response_model=UnidadeCurricularRead,
    summary="Mostra uma unidade curricular",
    description="Requer utilizador autenticado. A resposta inclui `curso_id`.",
    responses={404: NOT_FOUND_RESPONSE},
)
async def obter_unidade(
    unidade_id: uuid.UUID,
    session: Session,
    _: CurrentUser,
) -> UnidadeCurricularRead:
    try:
        unidade = await service.obter_unidade_curricular(session, unidade_id)
        return UnidadeCurricularRead.model_validate(unidade)
    except service.UnidadeCurricularNaoEncontrada:
        raise UC_NOT_FOUND from None


@unidades_router.post(
    "",
    response_model=UnidadeCurricularRead,
    status_code=status.HTTP_201_CREATED,
    summary="Cria uma unidade curricular",
    description=(
        "Requer papel administrador, ou representante do curso indicado. `curso_id` é "
        "obrigatório e deve identificar um curso existente. "
        "Código e nome devem ser únicos/não vazios."
    ),
    responses={**GESTOR_ACADEMICO_RESPONSES, 404: NOT_FOUND_RESPONSE, 409: CONFLICT_RESPONSE},
)
async def criar_unidade(
    dados: UnidadeCurricularCreate,
    session: Session,
    utilizador: GestorAcademico,
) -> UnidadeCurricularRead:
    await exigir_curso(session, utilizador, dados.curso_id)
    try:
        unidade = await service.criar_unidade_curricular(session, dados)
        return UnidadeCurricularRead.model_validate(unidade)
    except service.CodigoDuplicado:
        raise UC_DUPLICATE from None

    except service.CursoNaoEncontrado:
        raise NOT_FOUND from None


@unidades_router.patch(
    "/{unidade_id}",
    response_model=UnidadeCurricularRead,
    summary="Atualiza uma unidade curricular",
    description=(
        "Requer papel administrador, ou representante da UC ou do seu curso. Pode alterar a "
        "associação através de `curso_id` (o representante tem de responder também pelo curso "
        "de destino); o campo não pode ser definido como null."
    ),
    responses={**GESTOR_ACADEMICO_RESPONSES, 404: NOT_FOUND_RESPONSE, 409: CONFLICT_RESPONSE},
)
async def atualizar_unidade(
    unidade_id: uuid.UUID,
    dados: UnidadeCurricularUpdate,
    session: Session,
    utilizador: GestorAcademico,
) -> UnidadeCurricularRead:
    await exigir_uc(session, utilizador, unidade_id)
    if dados.curso_id is not None:
        await exigir_curso(session, utilizador, dados.curso_id)
    try:
        unidade = await service.atualizar_unidade_curricular(session, unidade_id, dados)
        return UnidadeCurricularRead.model_validate(unidade)
    except service.UnidadeCurricularNaoEncontrada:
        raise UC_NOT_FOUND from None
    except service.CodigoDuplicado:
        raise UC_DUPLICATE from None

    except service.CursoNaoEncontrado:
        raise NOT_FOUND from None


@unidades_router.delete(
    "/{unidade_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove uma unidade curricular sem associações",
    description=(
        "Requer papel administrador, ou representante da UC ou do seu curso. Devolve conflito "
        "se existirem tópicos, períodos ou representantes associados."
    ),
    responses={**GESTOR_ACADEMICO_RESPONSES, 404: NOT_FOUND_RESPONSE, 409: CONFLICT_RESPONSE},
)
async def remover_unidade(
    unidade_id: uuid.UUID,
    session: Session,
    utilizador: GestorAcademico,
) -> Response:
    await exigir_uc(session, utilizador, unidade_id)
    try:
        await service.remover_unidade_curricular(session, unidade_id)
    except service.UnidadeCurricularNaoEncontrada:
        raise UC_NOT_FOUND from None
    except service.UnidadeCurricularComAssociacoes:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The course unit still has academic associations.",
        ) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)

# US-018 — Endpoints de anos letivos


@anos_letivos_router.get(
    "",
    response_model=list[AnoLetivoRead],
    summary="Lista os anos letivos",
)
async def listar_anos_letivos(
    session: Session,
    _: CurrentUser,
) -> list[AnoLetivoRead]:
    anos = await service.listar_anos_letivos(session)
    return [AnoLetivoRead.model_validate(ano) for ano in anos]


@anos_letivos_router.get(
    "/{ano_id}",
    response_model=AnoLetivoRead,
    summary="Mostra um ano letivo",
    description="Requer utilizador autenticado. O intervalo deve representar anos consecutivos.",
    responses={404: NOT_FOUND_RESPONSE},
)
async def obter_ano_letivo(
    ano_id: uuid.UUID,
    session: Session,
    _: CurrentUser,
) -> AnoLetivoRead:
    try:
        ano = await service.obter_ano_letivo(session, ano_id)
        return AnoLetivoRead.model_validate(ano)
    except service.AnoLetivoNaoEncontrado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Academic year not found.",
        ) from None


@anos_letivos_router.post(
    "",
    response_model=AnoLetivoRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[GestorEstrutura],
    summary="Cria um ano letivo",
    description="Requer papel administrador. `ano_fim` tem de ser igual a `ano_inicio + 1`.",
    responses={
        **ADMIN_RESPONSES,
        409: CONFLICT_RESPONSE,
        422: unprocessable_response(
            "O intervalo tem de conter dois anos consecutivos.",
            "The academic year must contain consecutive years.",
        ),
    },
)
async def criar_ano_letivo(
    dados: AnoLetivoCreate,
    session: Session,
) -> AnoLetivoRead:
    try:
        ano = await service.criar_ano_letivo(session, dados)
        return AnoLetivoRead.model_validate(ano)
    except service.AnoLetivoInvalido:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="The academic year must contain consecutive years.",
        ) from None
    except service.AnoLetivoDuplicado:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Academic year already exists.",
        ) from None


@anos_letivos_router.patch(
    "/{ano_id}",
    response_model=AnoLetivoRead,
    dependencies=[GestorEstrutura],
    summary="Atualiza um ano letivo",
    description=(
        "Requer papel administrador. O intervalo tem de continuar a conter anos consecutivos."
    ),
    responses={
        **ADMIN_RESPONSES,
        404: NOT_FOUND_RESPONSE,
        409: CONFLICT_RESPONSE,
        422: unprocessable_response(
            "O intervalo tem de conter dois anos consecutivos.",
            "The academic year must contain consecutive years.",
        ),
    },
)
async def atualizar_ano_letivo(
    ano_id: uuid.UUID,
    dados: AnoLetivoUpdate,
    session: Session,
) -> AnoLetivoRead:
    try:
        ano = await service.atualizar_ano_letivo(
            session,
            ano_id,
            dados,
        )
        return AnoLetivoRead.model_validate(ano)
    except service.AnoLetivoNaoEncontrado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Academic year not found.",
        ) from None
    except service.AnoLetivoInvalido:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="The academic year must contain consecutive years.",
        ) from None
    except service.AnoLetivoDuplicado:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Academic year already exists.",
        ) from None


# US-018 — Endpoints de semestres


@semestres_router.get(
    "/{semestre_id}",
    response_model=SemestreRead,
    summary="Mostra um semestre",
    description="Requer utilizador autenticado. O número do semestre é 1 ou 2.",
    responses={404: NOT_FOUND_RESPONSE},
)
async def obter_semestre(
    semestre_id: uuid.UUID,
    session: Session,
    _: CurrentUser,
) -> SemestreRead:
    try:
        semestre = await service.obter_semestre(session, semestre_id)
        return SemestreRead.model_validate(semestre)
    except service.SemestreNaoEncontrado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Semester not found.",
        ) from None


@semestres_router.post(
    "",
    response_model=SemestreRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[GestorEstrutura],
    summary="Cria um semestre",
    description=(
        "Requer papel administrador. O semestre tem de pertencer a um ano letivo existente."
    ),
    responses={
        **ADMIN_RESPONSES,
        404: NOT_FOUND_RESPONSE,
        409: CONFLICT_RESPONSE,
        422: unprocessable_response(
            "O número do semestre tem de ser 1 ou 2.",
            "Semester number must be 1 or 2.",
        ),
    },
)
async def criar_semestre(
    dados: SemestreCreate,
    session: Session,
) -> SemestreRead:
    try:
        semestre = await service.criar_semestre(session, dados)
        return SemestreRead.model_validate(semestre)
    except service.AnoLetivoNaoEncontrado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Academic year not found.",
        ) from None
    except service.SemestreInvalido:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Semester number must be 1 or 2.",
        ) from None
    except service.SemestreDuplicado:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Semester already exists.",
        ) from None


@semestres_router.patch(
    "/{semestre_id}",
    response_model=SemestreRead,
    dependencies=[GestorEstrutura],
    summary="Atualiza um semestre",
    description=(
        "Requer papel administrador. O número tem de ser 1 ou 2 e o ano letivo tem de existir."
    ),
    responses={
        **ADMIN_RESPONSES,
        404: NOT_FOUND_RESPONSE,
        409: CONFLICT_RESPONSE,
        422: unprocessable_response(
            "O número do semestre tem de ser 1 ou 2.",
            "Semester number must be 1 or 2.",
        ),
    },
)
async def atualizar_semestre(
    semestre_id: uuid.UUID,
    dados: SemestreUpdate,
    session: Session,
) -> SemestreRead:
    try:
        semestre = await service.atualizar_semestre(
            session,
            semestre_id,
            dados,
        )
        return SemestreRead.model_validate(semestre)
    except service.SemestreNaoEncontrado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Semester not found.",
        ) from None
    except service.AnoLetivoNaoEncontrado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Academic year not found.",
        ) from None
    except service.SemestreInvalido:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Semester number must be 1 or 2.",
        ) from None
    except service.SemestreDuplicado:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Semester already exists.",
        ) from None


@anos_letivos_router.get(
    "/{ano_id}/semestres",
    response_model=list[SemestreRead],
    summary="Lista os semestres de um ano letivo",
    responses={404: NOT_FOUND_RESPONSE},
)
async def listar_semestres_ano_letivo(
    ano_id: uuid.UUID,
    session: Session,
    _: CurrentUser,
) -> list[SemestreRead]:
    """Lista os semestres registados num ano letivo existente."""
    try:
        semestres = await service.listar_semestres(session, ano_id)
        return [SemestreRead.model_validate(s) for s in semestres]
    except service.AnoLetivoNaoEncontrado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Academic year not found.",
        ) from None

# US-018 — Associações de unidades curriculares a semestres


@semestres_router.get(
    "/{semestre_id}/unidades-curriculares",
    response_model=list[UnidadeCurricularPeriodoRead],
    summary="Lista as unidades curriculares de um semestre",
    responses={404: NOT_FOUND_RESPONSE},
)
async def listar_unidades_semestre(
    semestre_id: uuid.UUID,
    session: Session,
    _: CurrentUser,
) -> list[UnidadeCurricularPeriodoRead]:
    """Lista associações de UC ao semestre indicado."""
    try:
        associacoes = await service.listar_unidades_por_semestre(
            session, semestre_id
        )
        return [
            UnidadeCurricularPeriodoRead.model_validate(a)
            for a in associacoes
        ]
    except service.SemestreNaoEncontrado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Semester not found.",
        ) from None


@semestres_router.post(
    "/{semestre_id}/unidades-curriculares",
    response_model=UnidadeCurricularPeriodoRead,
    status_code=status.HTTP_201_CREATED,
    summary="Associa uma unidade curricular a um semestre",
    description=(
        "Requer papel administrador, ou representante da UC ou do seu curso. A associação não "
        "pode ser duplicada."
    ),
    responses={
        **GESTOR_ACADEMICO_RESPONSES,
        404: NOT_FOUND_RESPONSE,
        409: CONFLICT_RESPONSE,
        422: unprocessable_response(
            "O ID do semestre no corpo tem de corresponder ao ID da rota.",
            "Semester ID does not match the URL.",
        ),
    },
)
async def associar_unidade_semestre(
    semestre_id: uuid.UUID,
    dados: UnidadeCurricularPeriodoCreate,
    session: Session,
    utilizador: GestorAcademico,
) -> UnidadeCurricularPeriodoRead:
    """Cria uma associação entre UC e semestre."""
    if dados.semestre_id != semestre_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Semester ID does not match the URL.",
        )
    await exigir_uc(session, utilizador, dados.unidade_curricular_id)

    try:
        associacao = await service.associar_unidade_periodo(
            session, dados
        )
        return UnidadeCurricularPeriodoRead.model_validate(associacao)
    except service.SemestreNaoEncontrado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Semester not found.",
        ) from None
    except service.UnidadeCurricularNaoEncontrada:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course unit not found.",
        ) from None
    except service.AssociacaoPeriodoDuplicada:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Course unit is already associated with this semester.",
        ) from None


@semestres_router.delete(
    "/associacoes/{associacao_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove uma associação académica",
    description=(
        "Requer papel administrador, ou representante da UC ou do seu curso. A associação "
        "deixa de aparecer na navegação académica."
    ),
    responses={**GESTOR_ACADEMICO_RESPONSES, 404: NOT_FOUND_RESPONSE},
)
async def remover_unidade_semestre(
    associacao_id: uuid.UUID,
    session: Session,
    utilizador: GestorAcademico,
) -> Response:
    associacao = await session.get(UnidadeCurricularPeriodo, associacao_id)
    if associacao is not None:
        await exigir_uc(session, utilizador, associacao.unidade_curricular_id)
    try:
        await service.remover_associacao_periodo(session, associacao_id)
    except service.AssociacaoPeriodoNaoEncontrada:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Academic association not found.",
        ) from None

    return Response(status_code=status.HTTP_204_NO_CONTENT)


# US-018 — Consulta dos períodos académicos de uma unidade curricular


@unidades_router.get(
    "/{unidade_id}/periodos",
    response_model=list[UnidadeCurricularPeriodoDetalheRead],
    summary="Lista os períodos académicos de uma unidade curricular",
    responses={404: NOT_FOUND_RESPONSE},
)
async def listar_periodos_unidade(
    unidade_id: uuid.UUID,
    session: Session,
    _: CurrentUser,
) -> list[UnidadeCurricularPeriodoDetalheRead]:
    """Devolve o semestre e o ano letivo de cada associação da UC."""
    try:
        periodos = await service.listar_periodos_unidade_curricular(
            session, unidade_id
        )
    except service.UnidadeCurricularNaoEncontrada:
        raise UC_NOT_FOUND from None

    return [
        UnidadeCurricularPeriodoDetalheRead(
            id=associacao.id,
            unidade_curricular_id=associacao.unidade_curricular_id,
            semestre_id=semestre.id,
            numero_semestre=semestre.numero,
            ano_letivo_id=ano.id,
            ano_inicio=ano.ano_inicio,
            ano_fim=ano.ano_fim,
        )
        for associacao, semestre, ano in periodos
    ]
