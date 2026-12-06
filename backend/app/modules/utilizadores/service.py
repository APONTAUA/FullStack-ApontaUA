import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.papeis import Papel
from backend.app.modules.auditoria import service as auditoria
from backend.app.modules.auditoria.models import Entidade, Operacao
from backend.app.modules.utilizadores.models import AtribuicaoPapel, Utilizador


class UtilizadorNaoEncontrado(Exception):
    pass


class PapelJaAtribuido(Exception):
    pass


class PapelNaoAtribuido(Exception):
    pass


class AutoRevogacaoAdministrador(Exception):
    pass


async def listar_utilizadores(session: AsyncSession) -> list[Utilizador]:
    resultado = await session.scalars(
        select(Utilizador).order_by(Utilizador.nome_visivel, Utilizador.id)
    )
    return list(resultado)


async def obter_utilizador(session: AsyncSession, utilizador_id: uuid.UUID) -> Utilizador:
    utilizador = await session.get(Utilizador, utilizador_id)
    if utilizador is None:
        raise UtilizadorNaoEncontrado
    return utilizador


def _registar_papel(
    session: AsyncSession,
    operacao: Operacao,
    utilizador: Utilizador,
    papel: Papel,
    responsavel_id: uuid.UUID,
) -> None:
    """US-014, critério 5: as alterações de papéis ficam no registo de auditoria."""
    auditoria.registar(
        session,
        responsavel_id=responsavel_id,
        operacao=operacao,
        entidade=Entidade.UTILIZADOR,
        entidade_id=utilizador.id,
        detalhes={"papel": papel.value, "utilizador": utilizador.nome_visivel},
    )


async def atribuir_papel(
    session: AsyncSession,
    utilizador_id: uuid.UUID,
    papel: Papel,
    responsavel_id: uuid.UUID,
) -> Utilizador:
    """US-008, critério 2: o administrador atribui um papel a um utilizador."""
    utilizador = await obter_utilizador(session, utilizador_id)
    if papel in utilizador.papeis:
        raise PapelJaAtribuido
    session.add(AtribuicaoPapel(utilizador_id=utilizador.id, papel=papel))
    _registar_papel(session, Operacao.PAPEL_ATRIBUIDO, utilizador, papel, responsavel_id)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise PapelJaAtribuido from None
    await session.refresh(utilizador, ["atribuicoes"])
    return utilizador


async def revogar_papel(
    session: AsyncSession,
    utilizador_id: uuid.UUID,
    papel: Papel,
    responsavel_id: uuid.UUID,
) -> Utilizador:
    """US-008, critério 4: o administrador revoga um papel.

    Um administrador não pode retirar a si próprio o papel de administrador, para que a
    plataforma não fique sem quem possa gerir papéis.
    """
    utilizador = await obter_utilizador(session, utilizador_id)
    atribuicao = next((a for a in utilizador.atribuicoes if a.papel == papel), None)
    if atribuicao is None:
        raise PapelNaoAtribuido
    if papel == Papel.ADMINISTRADOR and utilizador.id == responsavel_id:
        raise AutoRevogacaoAdministrador
    await session.delete(atribuicao)
    _registar_papel(session, Operacao.PAPEL_REVOGADO, utilizador, papel, responsavel_id)
    await session.commit()
    await session.refresh(utilizador, ["atribuicoes"])
    return utilizador
