import asyncio
import hashlib
import io
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol

from fastapi import UploadFile
from sqlalchemy import case, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.academic.models import AnoLetivo, UnidadeCurricular
from backend.app.modules.academic.topicos.models import Topico
from backend.app.modules.materials.formats import (
    MarkdownCodificacaoInvalida as MarkdownCodificacaoInvalida,
)
from backend.app.modules.materials.formats import nome_seguro, tipo_do_ficheiro, validar_conteudo
from backend.app.modules.materials.models import (
    CategoriaMaterial,
    EstadoMaterial,
    Material,
    OrigemMaterial,
    RegistoDescarga,
    VersaoMaterial,
)
from backend.app.modules.materials.schemas import AssociacaoUpdate, MaterialCreate, MaterialUpdate
from backend.app.modules.storage.models import StoredFile

logger = logging.getLogger(__name__)

CHUNK_SIZE = 1024 * 1024


class Armazenamento(Protocol):
    """Parte do ObjectStorage (MinIO) usada na publicação e no download."""

    async def upload(
        self, object_key: str, data: io.BytesIO, length: int, content_type: str, sha256: str | None
    ) -> None: ...

    async def delete(self, object_key: str) -> None: ...

    async def exists(self, object_key: str) -> bool: ...

    async def presigned_download(
        self,
        object_key: str,
        expires: timedelta,
        *,
        file_name: str | None = None,
        content_type: str | None = None,
    ) -> str: ...


class UnidadeCurricularNaoEncontrada(Exception):
    pass


class TopicoNaoEncontrado(Exception):
    pass


class TopicoForaDaUnidadeCurricular(Exception):
    pass


class AnoLetivoNaoEncontrado(Exception):
    pass


class FormatoNaoSuportado(Exception):
    pass


class FicheiroVazio(Exception):
    pass


class FicheiroDemasiadoGrande(Exception):
    pass


class MaterialNaoEncontrado(Exception):
    pass


class MaterialRemovido(Exception):
    pass


class FicheiroIndisponivel(Exception):
    pass


class SemPermissao(Exception):
    pass


class VersaoEmConflito(Exception):
    pass


@dataclass(frozen=True)
class Publicacao:
    material: Material
    versao: VersaoMaterial
    ficheiro: StoredFile
    uc_id: uuid.UUID


async def _validar_associacao(
    session: AsyncSession, uc_id: uuid.UUID, topico_id: uuid.UUID
) -> None:
    """A UC e o tópico existem e o tópico pertence a essa UC (RN-047, RN-036, US-020)."""
    if await session.get(UnidadeCurricular, uc_id) is None:
        raise UnidadeCurricularNaoEncontrada
    topico = await session.get(Topico, topico_id)
    if topico is None:
        raise TopicoNaoEncontrado
    if topico.uc_id != uc_id:
        raise TopicoForaDaUnidadeCurricular


async def _obter_ano_letivo_id(session: AsyncSession, ano_letivo: str | None) -> uuid.UUID | None:
    if ano_letivo is None:
        return None

    ano_inicio = int(ano_letivo.split("/")[0])
    ano_id = await session.scalar(
        select(AnoLetivo.id).where(
            AnoLetivo.ano_inicio == ano_inicio,
            AnoLetivo.ano_fim == ano_inicio + 1,
        )
    )

    if ano_id is None:
        raise AnoLetivoNaoEncontrado

    return ano_id


async def _ler_ficheiro(ficheiro: UploadFile, max_bytes: int) -> tuple[io.BytesIO, int, str]:
    """Lê o ficheiro por partes, sem passar do limite, e calcula o SHA-256 (RN-064)."""
    buffer = io.BytesIO()
    hasher = hashlib.sha256()
    tamanho = 0
    while chunk := await ficheiro.read(CHUNK_SIZE):
        tamanho += len(chunk)
        if tamanho > max_bytes:
            raise FicheiroDemasiadoGrande
        hasher.update(chunk)
        buffer.write(chunk)
    if tamanho == 0:
        raise FicheiroVazio
    buffer.seek(0)
    return buffer, tamanho, hasher.hexdigest()


async def _preparar_ficheiro(
    ficheiro: UploadFile, max_bytes: int
) -> tuple[str, str, io.BytesIO, int, str]:
    """Valida o nome, o formato e o conteúdo do ficheiro antes de o guardar (RN-064)."""
    nome = nome_seguro(ficheiro.filename)
    tipo = tipo_do_ficheiro(nome) if nome else None
    if tipo is None:
        raise FormatoNaoSuportado
    conteudo, tamanho, sha256 = await _ler_ficheiro(ficheiro, max_bytes)
    conteudo_valido = await asyncio.to_thread(
        validar_conteudo, nome, conteudo.getvalue(), ficheiro.content_type
    )
    if not conteudo_valido:
        raise FormatoNaoSuportado

    return nome, tipo, conteudo, tamanho, sha256


async def publicar_material(
    session: AsyncSession,
    armazenamento: Armazenamento,
    dados: MaterialCreate,
    autor_id: uuid.UUID,
    ficheiro: UploadFile,
    max_bytes: int,
) -> Publicacao:
    """Publica um material da comunidade, sem aprovação prévia (US-022, RN-023)."""
    await _validar_associacao(session, dados.uc_id, dados.topico_id)
    ano_letivo_id = await _obter_ano_letivo_id(session, dados.ano_letivo)

    nome, tipo, conteudo, tamanho, sha256 = await _preparar_ficheiro(ficheiro, max_bytes)

    material_id = uuid.uuid4()
    # A chave não usa o nome original, para não depender de caracteres escolhidos pelo utilizador.
    object_key = f"materials/{material_id}/v1/{uuid.uuid4().hex}"
    await armazenamento.upload(object_key, conteudo, tamanho, tipo, sha256)

    try:
        guardado = StoredFile(
            object_key=object_key,
            original_name=nome,
            mime_type=tipo,
            size_bytes=tamanho,
            checksum_sha256=sha256,
        )
        material = Material(
            id=material_id,
            titulo=dados.titulo,
            descricao=dados.descricao,
            categoria=dados.categoria,
            origem=OrigemMaterial.COMUNIDADE,  # Critério 6 (RN-054)
            ano_letivo=dados.ano_letivo,
            ano_letivo_id=ano_letivo_id,
            topico_id=dados.topico_id,
            autor_id=autor_id,  # Critério 4 (RN-048)
        )
        session.add_all([guardado, material])
        await session.flush()
        versao = VersaoMaterial(material_id=material.id, numero=1, ficheiro_id=guardado.id)
        session.add(versao)
        await session.commit()
    except BaseException:
        # Sem registo na base de dados, o ficheiro no MinIO ficaria órfão.
        await session.rollback()
        try:
            await armazenamento.delete(object_key)
        except Exception:
            logger.exception("Não foi possível apagar o objeto órfão %s", object_key)
        raise

    for objeto in (guardado, material, versao):
        await session.refresh(objeto)
    return Publicacao(material=material, versao=versao, ficheiro=guardado, uc_id=dados.uc_id)


async def _versao_atual(
    session: AsyncSession, material_id: uuid.UUID
) -> tuple[VersaoMaterial, StoredFile]:
    versao = await session.scalar(
        select(VersaoMaterial)
        .where(VersaoMaterial.material_id == material_id)
        .order_by(VersaoMaterial.numero.desc())
        .limit(1)
    )
    if versao is None:  # Não deve acontecer: a publicação cria sempre a versão 1.
        raise MaterialNaoEncontrado
    ficheiro = await session.get(StoredFile, versao.ficheiro_id)
    if ficheiro is None:
        raise MaterialNaoEncontrado
    return versao, ficheiro


async def alterar_associacao(
    session: AsyncSession,
    material_id: uuid.UUID,
    dados: AssociacaoUpdate,
    utilizador_id: uuid.UUID,
    *,
    e_administrador: bool,
) -> Publicacao:
    """Muda a UC e o tópico de um material, mantendo as associações válidas (US-020, critério 6).

    Só o autor ou um administrador podem mudar a associação. As versões e o ficheiro não mudam.
    """
    material = await session.get(Material, material_id)
    if material is None:
        raise MaterialNaoEncontrado
    if material.estado == EstadoMaterial.REMOVIDO:
        raise MaterialRemovido
    if not e_administrador and material.autor_id != utilizador_id:
        raise SemPermissao

    await _validar_associacao(session, dados.uc_id, dados.topico_id)
    material.topico_id = dados.topico_id
    await session.commit()
    await session.refresh(material)

    versao, ficheiro = await _versao_atual(session, material.id)
    return Publicacao(material=material, versao=versao, ficheiro=ficheiro, uc_id=dados.uc_id)


async def pesquisar_materiais(
    session: AsyncSession,
    pesquisa: str,
    *,
    uc_id: uuid.UUID | None = None,
    categoria: CategoriaMaterial | None = None,
    origem: OrigemMaterial | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[tuple[Material, uuid.UUID]]:
    """Pesquisa materiais publicados por título ou descrição (US-032)."""

    palavras = pesquisa.split()
    if not palavras:
        return []

    condicoes = []
    for palavra in palavras:
        termo = palavra.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
        padrao = f"%{termo}%"
        condicoes.append(
            Material.titulo.ilike(padrao, escape="\\")
            | Material.descricao.ilike(padrao, escape="\\")
        )

    if uc_id is not None:
        condicoes.append(Topico.uc_id == uc_id)

    if categoria is not None:
        condicoes.append(Material.categoria == categoria)

    if origem is not None:
        condicoes.append(Material.origem == origem)

    consulta = (
        select(Material, Topico.uc_id)
        .join(Topico, Material.topico_id == Topico.id)
        .where(Material.estado == EstadoMaterial.PUBLICADO, *condicoes)
        .order_by(Material.publicado_em.desc(), Material.id.desc())
        .limit(limit)
        .offset(offset)
    )

    resultado = await session.execute(consulta)
    return [(material, uc_id) for material, uc_id in resultado.all()]


async def obter_material(session: AsyncSession, material_id: uuid.UUID) -> Publicacao:
    """Obtém os detalhes de um material publicado."""
    material = await session.get(Material, material_id)

    if material is None or material.estado != EstadoMaterial.PUBLICADO:
        raise MaterialNaoEncontrado

    topico = await session.get(Topico, material.topico_id)
    if topico is None:
        raise MaterialNaoEncontrado

    versao, ficheiro = await _versao_atual(session, material.id)

    return Publicacao(
        material=material,
        versao=versao,
        ficheiro=ficheiro,
        uc_id=topico.uc_id,
    )


async def listar_materiais_relacionados(
    session: AsyncSession,
    material_id: uuid.UUID,
    *,
    limit: int = 10,
) -> list[tuple[Material, uuid.UUID]]:
    """Identifica materiais relacionados da mesma UC (US-039)."""
    principal = await obter_material(session, material_id)

    consulta = (
        select(Material, Topico.uc_id)
        .join(Topico, Material.topico_id == Topico.id)
        .where(
            Topico.uc_id == principal.uc_id,
            Material.estado == EstadoMaterial.PUBLICADO,
            Material.id != material_id,
        )
        .order_by(
            case(
                (Material.categoria == principal.material.categoria, 0),
                else_=1,
            ),
            Material.publicado_em.desc(),
            Material.id.desc(),
        )
        .limit(limit)
    )

    resultado = await session.execute(consulta)
    return [(material, uc_id) for material, uc_id in resultado.all()]


async def atualizar_metadados(
    session: AsyncSession,
    material_id: uuid.UUID,
    dados: MaterialUpdate,
    utilizador_id: uuid.UUID,
) -> Publicacao:
    """Atualiza só os metadados editáveis do material do próprio autor (US-023).

    O ficheiro, as versões, autoria, origem, publicação e associações académicas permanecem
    intactos. Alterações ao ficheiro e às associações usam os respetivos fluxos próprios.
    """
    material = await session.get(Material, material_id)
    if material is None:
        raise MaterialNaoEncontrado
    if material.estado == EstadoMaterial.REMOVIDO:
        raise MaterialRemovido
    if material.origem != OrigemMaterial.COMUNIDADE or material.autor_id != utilizador_id:
        raise SemPermissao

    campos = dados.model_fields_set
    ano_letivo_id = None
    if "ano_letivo" in campos:
        ano_letivo_id = await _obter_ano_letivo_id(session, dados.ano_letivo)

    if "titulo" in campos:
        material.titulo = dados.titulo
    if "descricao" in campos:
        material.descricao = dados.descricao
    if "categoria" in campos:
        material.categoria = dados.categoria
    if "ano_letivo" in campos:
        material.ano_letivo = dados.ano_letivo
        material.ano_letivo_id = ano_letivo_id

    await session.commit()
    await session.refresh(material)
    versao, ficheiro = await _versao_atual(session, material.id)
    topico = await session.get(Topico, material.topico_id)
    if topico is None:
        raise MaterialNaoEncontrado
    return Publicacao(material=material, versao=versao, ficheiro=ficheiro, uc_id=topico.uc_id)


def pode_editar_metadados(material: Material, utilizador_id: uuid.UUID) -> bool:
    """A edição de metadados só é permitida ao autor de materiais comunitários publicados."""
    return (
        material.estado == EstadoMaterial.PUBLICADO
        and material.origem == OrigemMaterial.COMUNIDADE
        and material.autor_id == utilizador_id
    )


def pode_gerir_material(material: Material, utilizador_id: uuid.UUID | None) -> bool:
    """O autor gere o seu material, seja qual for a origem (US-031, critério 8)."""
    return utilizador_id is not None and material.autor_id == utilizador_id


async def remover_material(
    session: AsyncSession, material_id: uuid.UUID, utilizador_id: uuid.UUID
) -> None:
    """US-031: o autor remove o seu próprio material (RN-052).

    A remoção é lógica: o material, as versões e os ficheiros ficam guardados, com o autor e
    a data da remoção (RN-053). Deixa de aparecer na navegação, na pesquisa e nas descargas.
    """
    material = await session.get(Material, material_id)
    if material is None:
        raise MaterialNaoEncontrado
    if material.estado == EstadoMaterial.REMOVIDO:
        raise MaterialRemovido
    if not pode_gerir_material(material, utilizador_id):
        raise SemPermissao

    material.estado = EstadoMaterial.REMOVIDO
    material.removido_em = datetime.now(UTC)
    await session.commit()


async def criar_versao(
    session: AsyncSession,
    armazenamento: Armazenamento,
    material_id: uuid.UUID,
    utilizador_id: uuid.UUID,
    ficheiro: UploadFile,
    resumo_alteracao: str | None,
    max_bytes: int,
) -> Publicacao:
    """US-031: o autor publica uma nova versão do seu material, de qualquer origem (RN-051).

    As versões anteriores são preservadas (RN-044) e a origem não muda (RN-054).
    """
    material = await session.get(Material, material_id)
    if material is None:
        raise MaterialNaoEncontrado
    if material.estado == EstadoMaterial.REMOVIDO:
        raise MaterialRemovido
    if not pode_gerir_material(material, utilizador_id):
        raise SemPermissao

    nome, tipo, conteudo, tamanho, sha256 = await _preparar_ficheiro(ficheiro, max_bytes)

    versao_anterior, _ = await _versao_atual(session, material_id)
    numero = versao_anterior.numero + 1
    object_key = f"materials/{material_id}/v{numero}/{uuid.uuid4().hex}"
    await armazenamento.upload(object_key, conteudo, tamanho, tipo, sha256)

    try:
        guardado = StoredFile(
            object_key=object_key,
            original_name=nome,
            mime_type=tipo,
            size_bytes=tamanho,
            checksum_sha256=sha256,
        )
        session.add(guardado)
        await session.flush()
        versao = VersaoMaterial(
            material_id=material_id,
            numero=numero,
            resumo_alteracao=resumo_alteracao,
            ficheiro_id=guardado.id,
        )
        session.add(versao)
        await session.commit()
    except BaseException as erro:
        # Sem registo na base de dados, o ficheiro no MinIO ficaria órfão.
        await session.rollback()
        try:
            await armazenamento.delete(object_key)
        except Exception:
            logger.exception("Não foi possível apagar o objeto órfão %s", object_key)
        if isinstance(erro, IntegrityError) and _e_conflito_de_versao(erro):
            raise VersaoEmConflito from erro
        raise

    return await obter_material(session, material_id)


def _e_conflito_de_versao(erro: IntegrityError) -> bool:
    """O PostgreSQL indica o nome da restrição; o SQLite (testes) indica as colunas."""
    mensagem = str(erro.orig)
    return (
        "uq_versao_material_material_id_numero" in mensagem
        or "versao_material.material_id, versao_material.numero" in mensagem
    )


async def listar_materiais_do_topico(
    session: AsyncSession, topico_id: uuid.UUID
) -> list[Publicacao]:
    """Materiais publicados de um tópico, do mais recente para o mais antigo (US-021, critério 5).

    Os materiais removidos não aparecem na navegação (critério 7).
    """
    topico = await session.get(Topico, topico_id)
    if topico is None:
        raise TopicoNaoEncontrado

    materiais = await session.scalars(
        select(Material)
        .where(Material.topico_id == topico_id, Material.estado == EstadoMaterial.PUBLICADO)
        .order_by(Material.publicado_em.desc(), Material.titulo)
    )
    publicacoes = []
    for material in materiais:
        versao, ficheiro = await _versao_atual(session, material.id)
        publicacoes.append(
            Publicacao(material=material, versao=versao, ficheiro=ficheiro, uc_id=topico.uc_id)
        )
    return publicacoes


# US-030 — download de materiais

VALIDADE_DOWNLOAD = timedelta(minutes=5)


@dataclass(frozen=True)
class Download:
    url: str
    expira_em: datetime
    ficheiro: StoredFile


async def preparar_download(
    session: AsyncSession,
    armazenamento: Armazenamento,
    material_id: uuid.UUID,
    utilizador_id: uuid.UUID,
) -> Download:
    """URL temporário para o ficheiro original da versão atual (US-030).

    Só materiais publicados podem ser descarregados; o ficheiro é entregue tal como foi
    enviado, com o nome original (critérios 3 e 4). A descarga só fica registada quando o
    link é entregue; o ficheiro segue depois diretamente do armazenamento para o utilizador.
    """
    material = await session.get(Material, material_id)
    if material is None or material.estado != EstadoMaterial.PUBLICADO:
        raise MaterialNaoEncontrado
    versao, ficheiro = await _versao_atual(session, material.id)
    # Critério 6: avisar quando o ficheiro já não está no armazenamento.
    if not await armazenamento.exists(ficheiro.object_key):
        logger.warning(
            "Ficheiro em falta no armazenamento: material %s, objeto %s",
            material.id,
            ficheiro.object_key,
        )
        raise FicheiroIndisponivel
    expira_em = datetime.now(UTC) + VALIDADE_DOWNLOAD
    url = await armazenamento.presigned_download(
        ficheiro.object_key,
        VALIDADE_DOWNLOAD,
        file_name=ficheiro.original_name,
        content_type=ficheiro.mime_type,
    )
    session.add(
        RegistoDescarga(material_id=material.id, versao=versao.numero, utilizador_id=utilizador_id)
    )
    await session.commit()
    return Download(url=url, expira_em=expira_em, ficheiro=ficheiro)
