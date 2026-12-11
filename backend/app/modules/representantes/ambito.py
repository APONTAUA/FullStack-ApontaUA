"""Âmbito de atuação dos representantes de curso (US-012, RF-025, RN-021, RN-024 a RN-026).

Um representante só gere a organização das unidades curriculares pelas quais responde: as que
lhe foram atribuídas diretamente e as dos cursos que lhe foram atribuídos. Os administradores
gerem tudo. Cursos, anos letivos e semestres continuam a ser só do administrador: o
representante organiza UCs e materiais, não assume o controlo geral da plataforma (RN-026).

A decisão lê sempre a tabela `ambito_representante`, por isso retirar um âmbito (ou o papel)
retira logo as permissões que ele dava (critério 6).

As futuras rotas de materiais do eLearning (US-025, US-026) devem usar `pode_gerir_uc` para
limitar o representante às UCs do seu âmbito (critério 2).
"""

import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, status
from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.permissions import Papel, UtilizadorAutenticado, require_roles
from backend.app.modules.academic.models import UnidadeCurricular
from backend.app.modules.academic.topicos.models import Topico
from backend.app.modules.representantes.models import AmbitoRepresentante

# Quem pode chegar às rotas de organização académica; o âmbito é verificado depois.
GestorAcademico = Annotated[
    UtilizadorAutenticado,
    Depends(require_roles(Papel.ADMINISTRADOR, Papel.REPRESENTANTE)),
]

FORA_DO_AMBITO = HTTPException(
    status_code=status.HTTP_403_FORBIDDEN,
    detail="This course unit is outside your scope as a course representative.",
)
CURSO_FORA_DO_AMBITO = HTTPException(
    status_code=status.HTTP_403_FORBIDDEN,
    detail="This degree programme is outside your scope as a course representative.",
)


async def pode_gerir_curso(
    session: AsyncSession, utilizador: UtilizadorAutenticado, curso_id: uuid.UUID
) -> bool:
    """Administrador, ou representante do próprio curso."""
    if utilizador.tem_papel(Papel.ADMINISTRADOR):
        return True
    return bool(
        await session.scalar(
            select(
                exists().where(
                    AmbitoRepresentante.utilizador_id == utilizador.id,
                    AmbitoRepresentante.curso_id == curso_id,
                )
            )
        )
    )


async def pode_gerir_uc(
    session: AsyncSession, utilizador: UtilizadorAutenticado, uc_id: uuid.UUID
) -> bool | None:
    """Administrador, ou representante da UC ou do curso a que ela pertence.

    Devolve `None` quando a UC não existe, para a rota responder 404 como até aqui.
    """
    if utilizador.tem_papel(Papel.ADMINISTRADOR):
        return True
    uc = await session.get(UnidadeCurricular, uc_id)
    if uc is None:
        return None
    condicao = AmbitoRepresentante.unidade_curricular_id == uc.id
    if uc.curso_id is not None:
        condicao = or_(condicao, AmbitoRepresentante.curso_id == uc.curso_id)
    return bool(
        await session.scalar(
            select(exists().where(AmbitoRepresentante.utilizador_id == utilizador.id, condicao))
        )
    )


async def exigir_curso(
    session: AsyncSession, utilizador: UtilizadorAutenticado, curso_id: uuid.UUID
) -> None:
    """Critério 5: recusa operações sobre um curso fora do âmbito."""
    if not await pode_gerir_curso(session, utilizador, curso_id):
        raise CURSO_FORA_DO_AMBITO


async def exigir_uc(
    session: AsyncSession, utilizador: UtilizadorAutenticado, uc_id: uuid.UUID
) -> None:
    """Critério 5: recusa operações sobre uma UC fora do âmbito (uma UC inexistente dá 404)."""
    if await pode_gerir_uc(session, utilizador, uc_id) is False:
        raise FORA_DO_AMBITO


async def exigir_topico(
    session: AsyncSession, utilizador: UtilizadorAutenticado, topico_id: uuid.UUID
) -> None:
    """O tópico herda o âmbito da UC a que pertence."""
    if utilizador.tem_papel(Papel.ADMINISTRADOR):
        return
    topico = await session.get(Topico, topico_id)
    if topico is not None:
        await exigir_uc(session, utilizador, topico.uc_id)
