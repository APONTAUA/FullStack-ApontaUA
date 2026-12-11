import uuid

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.papeis import Papel
from backend.app.modules.auditoria import service as auditoria
from backend.app.modules.auditoria.models import Entidade, Operacao
from backend.app.modules.representantes import service as representantes
from backend.app.modules.utilizadores.models import AtribuicaoPapel, EstadoConta, Utilizador


class UtilizadorNaoEncontrado(Exception):
    pass


class PapelJaAtribuido(Exception):
    pass


class PapelNaoAtribuido(Exception):
    pass


class AutoRevogacaoAdministrador(Exception):
    pass


class AutoSuspensao(Exception):
    pass


class EstadoInalterado(Exception):
    pass


def _escapar_like(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")


async def listar_utilizadores(
    session: AsyncSession,
    *,
    pesquisa: str | None = None,
    papel: Papel | None = None,
    estado_conta: EstadoConta | None = None,
) -> list[Utilizador]:
    """US-013, critérios 1 e 2: contas registadas, com pesquisa por nome ou email."""
    consulta = select(Utilizador)
    if pesquisa and pesquisa.strip():
        padrao = f"%{_escapar_like(pesquisa.strip())}%"
        consulta = consulta.where(
            or_(
                Utilizador.nome_visivel.ilike(padrao, escape="\\"),
                Utilizador.email.ilike(padrao, escape="\\"),
            )
        )
    if papel is not None:
        consulta = consulta.where(Utilizador.atribuicoes.any(AtribuicaoPapel.papel == papel))
    if estado_conta is not None:
        consulta = consulta.where(Utilizador.estado_conta == estado_conta)
    resultado = await session.scalars(consulta.order_by(Utilizador.nome_visivel, Utilizador.id))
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
    if papel == Papel.REPRESENTANTE:
        # US-011/US-012: sem o papel, os cursos e UC atribuídos deixam de fazer sentido.
        await representantes.remover_todos(session, utilizador, responsavel_id)
    await session.delete(atribuicao)
    _registar_papel(session, Operacao.PAPEL_REVOGADO, utilizador, papel, responsavel_id)
    await session.commit()
    await session.refresh(utilizador, ["atribuicoes"])
    return utilizador


async def alterar_estado_conta(
    session: AsyncSession,
    utilizador_id: uuid.UUID,
    estado: EstadoConta,
    motivo: str | None,
    responsavel_id: uuid.UUID,
) -> Utilizador:
    """US-013 e RF-082: suspender ou reativar uma conta, sem a apagar.

    A conta mantém o identificador, os papéis e as associações aos dados (critérios 4 a 6);
    só deixa de poder usar a plataforma enquanto estiver suspensa. Um administrador não se
    pode suspender a si próprio, para não ficar sem acesso.
    """
    utilizador = await obter_utilizador(session, utilizador_id)
    if utilizador.estado_conta == estado:
        raise EstadoInalterado
    if estado == EstadoConta.SUSPENSA and utilizador.id == responsavel_id:
        raise AutoSuspensao
    utilizador.estado_conta = estado
    detalhes: dict[str, str] = {"utilizador": utilizador.nome_visivel}
    if motivo:
        detalhes["motivo"] = motivo
    auditoria.registar(
        session,
        responsavel_id=responsavel_id,
        operacao=(
            Operacao.CONTA_SUSPENSA if estado == EstadoConta.SUSPENSA else Operacao.CONTA_REATIVADA
        ),
        entidade=Entidade.UTILIZADOR,
        entidade_id=utilizador.id,
        detalhes=detalhes,
    )
    await session.commit()
    return utilizador
