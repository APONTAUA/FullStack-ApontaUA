"""Submissão de sugestões sobre materiais de outros utilizadores (US-045)."""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import UploadFile
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.materials.formats import nome_seguro, tipo_do_ficheiro
from backend.app.modules.materials.models import EstadoMaterial, Material
from backend.app.modules.materials.service import (
    Armazenamento,
    FormatoNaoSuportado,
    MaterialNaoEncontrado,
    MaterialRemovido,
    _ler_ficheiro,
)
from backend.app.modules.storage.models import StoredFile
from backend.app.modules.suggestions.models import EstadoSugestao, Sugestao
from backend.app.modules.suggestions.schemas import SugestaoCreate

logger = logging.getLogger(__name__)


class SugestaoAoProprioMaterial(Exception):
    pass


class MaterialSemAutor(Exception):
    pass


class SugestaoNaoEncontrada(Exception):
    pass


class NaoEAutorDoMaterial(Exception):
    pass


class SugestaoJaDecidida(Exception):
    pass


class MaterialFechadoADecisoes(Exception):
    pass


@dataclass(frozen=True)
class Submissao:
    sugestao: Sugestao
    anexo: StoredFile | None


@dataclass(frozen=True)
class SugestaoRecebida:
    sugestao: Sugestao
    material: Material
    anexo: StoredFile | None


async def submeter_sugestao(
    session: AsyncSession,
    armazenamento: Armazenamento,
    material_id: uuid.UUID,
    dados: SugestaoCreate,
    autor_id: uuid.UUID,
    anexo: UploadFile | None,
    max_bytes: int,
) -> Submissao:
    """Guarda a sugestão como pendente, sem tocar no material (RN-082)."""
    material = await session.get(Material, material_id)
    if material is None:
        raise MaterialNaoEncontrado
    if material.estado == EstadoMaterial.REMOVIDO:
        raise MaterialRemovido
    # Sem autor (conta apagada), ninguém pode decidir a sugestão (RN-083).
    if material.autor_id is None:
        raise MaterialSemAutor
    # RN-081: só se sugere em materiais de outras pessoas.
    if material.autor_id == autor_id:
        raise SugestaoAoProprioMaterial

    sugestao_id = uuid.uuid4()
    guardado: StoredFile | None = None
    object_key: str | None = None

    # Um campo de ficheiro vazio no formulário chega sem nome: conta como sem anexo.
    if anexo is not None and anexo.filename:
        nome = nome_seguro(anexo.filename)
        tipo = tipo_do_ficheiro(nome) if nome else None
        if tipo is None:
            raise FormatoNaoSuportado
        conteudo, tamanho, sha256 = await _ler_ficheiro(anexo, max_bytes)
        object_key = f"suggestions/{sugestao_id}/{uuid.uuid4().hex}"
        await armazenamento.upload(object_key, conteudo, tamanho, tipo, sha256)
        guardado = StoredFile(
            object_key=object_key,
            original_name=nome,
            mime_type=tipo,
            size_bytes=tamanho,
            checksum_sha256=sha256,
        )

    try:
        if guardado is not None:
            session.add(guardado)
            await session.flush()
        sugestao = Sugestao(
            id=sugestao_id,
            material_id=material.id,
            autor_id=autor_id,  # RN-092
            titulo=dados.titulo,
            descricao=dados.descricao,
            anexo_id=guardado.id if guardado else None,
        )
        session.add(sugestao)
        await session.commit()
    except BaseException:
        # Tal como na publicação: sem registo na base de dados, o anexo ficaria órfão.
        await session.rollback()
        if object_key is not None:
            try:
                await armazenamento.delete(object_key)
            except Exception:
                logger.exception("Não foi possível apagar o objeto órfão %s", object_key)
        raise

    await session.refresh(sugestao)
    return Submissao(sugestao=sugestao, anexo=guardado)


async def listar_recebidas(
    session: AsyncSession,
    autor_id: uuid.UUID,
    estado: EstadoSugestao | None = None,
) -> list[SugestaoRecebida]:
    """US-046, critério 1: as sugestões feitas aos materiais do autor, das mais recentes primeiro.

    As já decididas continuam na lista: o histórico é preservado (RN-086).
    """
    consulta = (
        select(Sugestao, Material, StoredFile)
        .join(Material, Material.id == Sugestao.material_id)
        .outerjoin(StoredFile, StoredFile.id == Sugestao.anexo_id)
        .where(Material.autor_id == autor_id)
        .order_by(Sugestao.submetida_em.desc(), Sugestao.id)
    )
    if estado is not None:
        consulta = consulta.where(Sugestao.estado == estado)
    linhas = await session.execute(consulta)
    return [SugestaoRecebida(*linha) for linha in linhas.all()]


async def decidir_sugestao(
    session: AsyncSession,
    sugestao_id: uuid.UUID,
    decisao: EstadoSugestao,
    autor_id: uuid.UUID,
) -> SugestaoRecebida:
    """US-046: aceitar ou rejeitar uma sugestão pendente.

    Só o autor do material decide (RN-083) e a decisão não altera o material (RN-082, RN-085).
    """
    sugestao = await session.get(Sugestao, sugestao_id)
    if sugestao is None:
        raise SugestaoNaoEncontrada
    material = await session.get(Material, sugestao.material_id)
    if material is None or material.autor_id != autor_id:
        raise NaoEAutorDoMaterial
    if material.estado != EstadoMaterial.PUBLICADO:
        raise MaterialFechadoADecisoes

    # RN-086: a condição vai na própria escrita, para duas decisões em simultâneo não passarem.
    resultado = await session.execute(
        update(Sugestao)
        .where(Sugestao.id == sugestao_id, Sugestao.estado == EstadoSugestao.PENDENTE)
        .values(estado=decisao, decidida_em=datetime.now(UTC))
    )
    if resultado.rowcount == 0:
        raise SugestaoJaDecidida
    await session.commit()
    await session.refresh(sugestao)

    anexo = await session.get(StoredFile, sugestao.anexo_id) if sugestao.anexo_id else None
    return SugestaoRecebida(sugestao=sugestao, material=material, anexo=anexo)
