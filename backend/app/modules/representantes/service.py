"""Atribuição de representantes de curso (US-011)."""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.papeis import Papel
from backend.app.modules.academic.models import Curso, UnidadeCurricular
from backend.app.modules.auditoria import service as auditoria
from backend.app.modules.auditoria.models import Entidade, Operacao
from backend.app.modules.representantes.models import AmbitoRepresentante
from backend.app.modules.utilizadores.models import AtribuicaoPapel, EstadoConta, Utilizador


class UtilizadorNaoEncontrado(Exception):
    pass


class AlvoNaoEncontrado(Exception):
    pass


class ContaSuspensa(Exception):
    pass


class AmbitoJaAtribuido(Exception):
    pass


class AmbitoNaoEncontrado(Exception):
    pass


@dataclass(frozen=True)
class Representante:
    utilizador: Utilizador
    ambitos: list[AmbitoRepresentante]


async def listar(session: AsyncSession) -> list[Representante]:
    """Quem tem o papel de representante, com os cursos e UC pelas quais responde."""
    utilizadores = await session.scalars(
        select(Utilizador)
        .where(Utilizador.atribuicoes.any(AtribuicaoPapel.papel == Papel.REPRESENTANTE))
        .order_by(Utilizador.nome_visivel, Utilizador.id)
    )
    ambitos = await session.scalars(
        select(AmbitoRepresentante).order_by(AmbitoRepresentante.atribuido_em)
    )
    por_utilizador: dict[uuid.UUID, list[AmbitoRepresentante]] = {}
    for ambito in ambitos:
        por_utilizador.setdefault(ambito.utilizador_id, []).append(ambito)
    return [Representante(u, por_utilizador.get(u.id, [])) for u in utilizadores]


async def ambitos_de(session: AsyncSession, utilizador_id: uuid.UUID) -> list[AmbitoRepresentante]:
    """Os cursos e UC de um representante (US-012)."""
    ambitos = await session.scalars(
        select(AmbitoRepresentante)
        .where(AmbitoRepresentante.utilizador_id == utilizador_id)
        .order_by(AmbitoRepresentante.atribuido_em)
    )
    return list(ambitos)


def _registar(
    session: AsyncSession,
    operacao: Operacao,
    utilizador: Utilizador,
    responsavel_id: uuid.UUID,
    detalhes: dict[str, str],
) -> None:
    auditoria.registar(
        session,
        responsavel_id=responsavel_id,
        operacao=operacao,
        entidade=Entidade.UTILIZADOR,
        entidade_id=utilizador.id,
        detalhes={"utilizador": utilizador.nome_visivel, **detalhes},
    )


def _detalhes(ambito: AmbitoRepresentante) -> dict[str, str]:
    chave = "curso" if ambito.curso_id else "unidade_curricular"
    return {chave: ambito.descricao()}


async def atribuir(
    session: AsyncSession,
    utilizador_id: uuid.UUID,
    *,
    curso_id: uuid.UUID | None,
    unidade_curricular_id: uuid.UUID | None,
    responsavel_id: uuid.UUID,
) -> AmbitoRepresentante:
    """Critérios 1, 2 e 7: nomeia o representante para um curso ou UC.

    Quem ainda não é representante recebe o papel na mesma operação.
    """
    utilizador = await session.get(Utilizador, utilizador_id)
    if utilizador is None:
        raise UtilizadorNaoEncontrado
    if utilizador.estado_conta == EstadoConta.SUSPENSA:
        raise ContaSuspensa
    if curso_id is not None and await session.get(Curso, curso_id) is None:
        raise AlvoNaoEncontrado
    if (
        unidade_curricular_id is not None
        and await session.get(UnidadeCurricular, unidade_curricular_id) is None
    ):
        raise AlvoNaoEncontrado

    ambito = AmbitoRepresentante(
        utilizador_id=utilizador.id,
        curso_id=curso_id,
        unidade_curricular_id=unidade_curricular_id,
    )
    session.add(ambito)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise AmbitoJaAtribuido from None
    await session.refresh(ambito, ["curso", "unidade_curricular"])

    if Papel.REPRESENTANTE not in utilizador.papeis:
        session.add(AtribuicaoPapel(utilizador_id=utilizador.id, papel=Papel.REPRESENTANTE))
        _registar(
            session,
            Operacao.PAPEL_ATRIBUIDO,
            utilizador,
            responsavel_id,
            {"papel": Papel.REPRESENTANTE.value},
        )
    _registar(
        session, Operacao.REPRESENTANTE_ATRIBUIDO, utilizador, responsavel_id, _detalhes(ambito)
    )
    await session.commit()
    return ambito


async def remover(session: AsyncSession, ambito_id: uuid.UUID, responsavel_id: uuid.UUID) -> None:
    """Critérios 3 e 7. Sem âmbitos, deixa de ser representante (US-012, critério 6)."""
    ambito = await session.get(AmbitoRepresentante, ambito_id)
    if ambito is None:
        raise AmbitoNaoEncontrado
    utilizador = await session.get_one(Utilizador, ambito.utilizador_id)
    _registar(
        session, Operacao.REPRESENTANTE_REMOVIDO, utilizador, responsavel_id, _detalhes(ambito)
    )
    await session.delete(ambito)
    await session.flush()

    restantes = await session.scalar(
        select(AmbitoRepresentante.id).where(AmbitoRepresentante.utilizador_id == utilizador.id)
    )
    atribuicao = next((a for a in utilizador.atribuicoes if a.papel == Papel.REPRESENTANTE), None)
    if restantes is None and atribuicao is not None:
        await session.delete(atribuicao)
        _registar(
            session,
            Operacao.PAPEL_REVOGADO,
            utilizador,
            responsavel_id,
            {"papel": Papel.REPRESENTANTE.value},
        )
    await session.commit()


async def remover_todos(
    session: AsyncSession, utilizador: Utilizador, responsavel_id: uuid.UUID
) -> None:
    """Revogar o papel de representante retira também os âmbitos (sem commit)."""
    ambitos = await session.scalars(
        select(AmbitoRepresentante).where(AmbitoRepresentante.utilizador_id == utilizador.id)
    )
    for ambito in ambitos:
        _registar(
            session, Operacao.REPRESENTANTE_REMOVIDO, utilizador, responsavel_id, _detalhes(ambito)
        )
        await session.delete(ambito)
