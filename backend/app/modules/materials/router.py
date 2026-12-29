import logging
import uuid
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from minio.error import MinioException
from sqlalchemy.ext.asyncio import AsyncSession
from urllib3.exceptions import HTTPError

from backend.app.api.openapi import (
    AUTH_RESPONSES,
    NOT_FOUND_RESPONSE,
    error_response,
    unprocessable_response,
)
from backend.app.core.config import settings
from backend.app.core.database import get_db_session
from backend.app.core.permissions import (
    CurrentUser,
    CurrentUserId,
    Papel,
    UtilizadorAutenticado,
    require_roles,
)
from backend.app.modules.materials import service
from backend.app.modules.materials.formats import TIPOS_POR_EXTENSAO
from backend.app.modules.materials.models import (
    RESUMO_MAX_LENGTH,
    CategoriaMaterial,
    OrigemMaterial,
)
from backend.app.modules.materials.schemas import (
    AssociacaoUpdate,
    DownloadRead,
    FicheiroRead,
    FicheiroResumoRead,
    MaterialCreate,
    MaterialRead,
    MaterialResumoRead,
    MaterialSearchRead,
    MaterialUpdate,
    VersaoRead,
    VersaoResumoRead,
)
from backend.app.modules.storage.service import ObjectStorage
from backend.app.modules.suggestions.regras import pode_sugerir

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/materiais", responses=AUTH_RESPONSES)

Session = Annotated[AsyncSession, Depends(get_db_session)]

# Critério 1: utilizadores com permissão de publicar. Enquanto não há gestão de papéis (EPIC-02),
# todos os papéis podem publicar; não há papel de curador nem aprovação prévia (RN-023, US-008).
PODE_PUBLICAR = Depends(require_roles(*Papel))


def get_armazenamento() -> service.Armazenamento:
    try:
        return ObjectStorage()
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="File storage is not configured.",
        ) from None


Armazenamento = Annotated[service.Armazenamento, Depends(get_armazenamento)]


class PublicacaoForm(MaterialCreate):
    """Formulário multipart: os metadados do material e o ficheiro original."""

    ficheiro: Annotated[UploadFile, File(description="Ficheiro original do material")]


FORMATOS = ", ".join(sorted(ext.lstrip(".") for ext in TIPOS_POR_EXTENSAO))
ERROS = {
    service.UnidadeCurricularNaoEncontrada: (status.HTTP_404_NOT_FOUND, "Course unit not found."),
    service.TopicoNaoEncontrado: (status.HTTP_404_NOT_FOUND, "Topic not found."),
    service.AnoLetivoNaoEncontrado: (
        status.HTTP_404_NOT_FOUND,
        "Academic year not found.",
    ),
    service.TopicoForaDaUnidadeCurricular: (
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "The topic does not belong to the selected course unit.",
    ),
    service.FormatoNaoSuportado: (
        status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        f"Unsupported file format. Accepted formats: {FORMATOS}.",
    ),
    service.MarkdownCodificacaoInvalida: (
        status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        "The Markdown file must use UTF-8 encoding.",
    ),
    service.FicheiroVazio: (status.HTTP_422_UNPROCESSABLE_CONTENT, "The file is empty."),
    service.FicheiroDemasiadoGrande: (
        status.HTTP_413_CONTENT_TOO_LARGE,
        f"The file exceeds the maximum size of {settings.max_upload_size_mb} MB.",
    ),
}


@router.post(
    "",
    response_model=MaterialRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[PODE_PUBLICAR],
    summary="Publica um material da comunidade",
    description=(
        "Requer utilizador autenticado. Envia metadados e ficheiro em multipart/form-data. "
        "A UC e o tópico têm de existir e o tópico tem de pertencer à UC. O ano letivo, se "
        "indicado, "
        "tem de existir; formatos e tamanho são validados."
    ),
    responses={
        404: NOT_FOUND_RESPONSE,
        413: error_response(
            "O ficheiro excede o limite configurado.",
            "The file exceeds the maximum size.",
        ),
        415: error_response(
            "O formato não é aceite ou a extensão, o conteúdo e o MIME são incompatíveis.",
            "Unsupported or mismatched file format.",
        ),
        422: unprocessable_response(
            "Os metadados são inválidos, o ficheiro está vazio ou o tópico não pertence à UC.",
            "The topic does not belong to the selected course unit.",
        ),
    },
)
async def publicar(
    formulario: Annotated[PublicacaoForm, Form(media_type="multipart/form-data")],
    autor_id: CurrentUserId,
    session: Session,
    armazenamento: Armazenamento,
) -> MaterialRead:
    try:
        publicacao = await service.publicar_material(
            session,
            armazenamento,
            MaterialCreate.model_validate(formulario.model_dump(exclude={"ficheiro"})),
            autor_id,
            formulario.ficheiro,
            max_bytes=settings.max_upload_size_mb * 1024 * 1024,
        )
    except tuple(ERROS) as erro:
        codigo, mensagem = ERROS[type(erro)]
        raise HTTPException(status_code=codigo, detail=mensagem) from None

    return _para_leitura(publicacao)


def _para_leitura(publicacao: service.Publicacao) -> MaterialRead:
    material, versao, guardado = publicacao.material, publicacao.versao, publicacao.ficheiro
    return MaterialRead(
        id=material.id,
        titulo=material.titulo,
        descricao=material.descricao,
        categoria=material.categoria,
        origem=material.origem,
        ano_letivo=material.ano_letivo,
        estado=material.estado,
        uc_id=publicacao.uc_id,
        topico_id=material.topico_id,
        autor_id=material.autor_id,
        publicado_em=material.publicado_em,
        versao_atual=VersaoRead(
            numero=versao.numero,
            criada_em=versao.criada_em,
            ficheiro=FicheiroRead(
                nome_original=guardado.original_name,
                tipo=guardado.mime_type,
                tamanho_bytes=guardado.size_bytes,
                sha256=guardado.checksum_sha256,
            ),
        ),
    )


ERROS_ASSOCIACAO = {
    service.MaterialNaoEncontrado: (status.HTTP_404_NOT_FOUND, "Material not found."),
    service.MaterialRemovido: (status.HTTP_409_CONFLICT, "The material has been removed."),
    service.SemPermissao: (
        status.HTTP_403_FORBIDDEN,
        "Only the author or an administrator can change this material.",
    ),
    service.UnidadeCurricularNaoEncontrada: ERROS[service.UnidadeCurricularNaoEncontrada],
    service.TopicoNaoEncontrado: ERROS[service.TopicoNaoEncontrado],
    service.TopicoForaDaUnidadeCurricular: ERROS[service.TopicoForaDaUnidadeCurricular],
}


@router.patch(
    "/{material_id}",
    response_model=MaterialRead,
    summary="Atualiza os metadados de um material da comunidade",
    description=(
        "O autor pode alterar parcialmente título, descrição, categoria e ano letivo. "
        "Campos omitidos permanecem iguais; descrição e ano letivo podem ser limpos com null. "
        "Autoria, origem, data de publicação, ficheiro, versões e associação académica não são "
        "editáveis nesta operação. Para mover um material, use /associacao."
    ),
    responses={
        403: error_response(
            "Só o autor pode editar os metadados.", "Only the author can edit metadata."
        ),
        404: NOT_FOUND_RESPONSE,
        409: error_response("O material foi removido.", "The material has been removed."),
        422: unprocessable_response(
            "Os metadados são inválidos ou o ano letivo não existe.",
            "The metadata or academic year is invalid.",
        ),
    },
)
async def atualizar_metadados(
    material_id: uuid.UUID,
    dados: MaterialUpdate,
    utilizador: CurrentUser,
    session: Session,
) -> MaterialRead:
    try:
        publicacao = await service.atualizar_metadados(
            session, material_id, dados, utilizador.id
        )
    except service.SemPermissao:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the author can edit metadata.",
        ) from None
    except tuple(ERROS_ASSOCIACAO) as erro:
        codigo, mensagem = ERROS_ASSOCIACAO[type(erro)]
        raise HTTPException(status_code=codigo, detail=mensagem) from None
    except service.AnoLetivoNaoEncontrado:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Academic year not found.",
        ) from None
    return _para_leitura(publicacao)


@router.delete(
    "/{material_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove um material do próprio autor",
    description=(
        "US-031: o autor remove a sua publicação (RN-052). A remoção é lógica: o material, as "
        "versões e os ficheiros ficam guardados, com o autor e a data da remoção (RN-053), mas "
        "deixam de aparecer na navegação, na pesquisa e nas descargas."
    ),
    responses={
        403: error_response(
            "Só o autor pode remover o material.", "Only the author can remove this material."
        ),
        404: NOT_FOUND_RESPONSE,
        409: error_response(
            "O material já foi removido.", "The material has already been removed."
        ),
    },
)
async def remover_material(
    material_id: uuid.UUID,
    utilizador: CurrentUser,
    session: Session,
) -> Response:
    try:
        await service.remover_material(session, material_id, utilizador.id)
    except service.MaterialNaoEncontrado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Material not found."
        ) from None
    except service.MaterialRemovido:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The material has already been removed.",
        ) from None
    except service.SemPermissao:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the author can remove this material.",
        ) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{material_id}/versoes",
    response_model=MaterialRead,
    status_code=status.HTTP_201_CREATED,
    summary="Publica uma nova versão de um material do próprio autor",
    description=(
        "US-031: o autor envia um novo ficheiro em multipart/form-data, com um resumo opcional "
        "da alteração. As versões anteriores são preservadas e a origem e os metadados do "
        "material não mudam. Formatos e tamanho são validados como na publicação."
    ),
    responses={
        403: error_response(
            "Só o autor pode publicar uma nova versão.",
            "Only the author can add a new version of this material.",
        ),
        404: NOT_FOUND_RESPONSE,
        409: error_response(
            "O material foi removido ou foi criada outra versão em simultâneo.",
            "The material has been removed.",
        ),
        413: error_response(
            "O ficheiro excede o limite configurado.",
            "The file exceeds the maximum size.",
        ),
        415: error_response(
            "O formato não é aceite ou a extensão, o conteúdo e o MIME são incompatíveis.",
            "Unsupported or mismatched file format.",
        ),
        422: unprocessable_response(
            "O resumo é demasiado longo ou o ficheiro está vazio.",
            "The file is empty.",
        ),
        503: error_response(
            "O armazenamento de ficheiros não está disponível.",
            "File storage is temporarily unavailable.",
        ),
    },
)
async def criar_versao(
    material_id: uuid.UUID,
    ficheiro: Annotated[UploadFile, File(description="Ficheiro da nova versão")],
    utilizador: CurrentUser,
    session: Session,
    armazenamento: Armazenamento,
    resumo_alteracao: Annotated[str | None, Form(max_length=RESUMO_MAX_LENGTH)] = None,
) -> MaterialRead:
    try:
        publicacao = await service.criar_versao(
            session,
            armazenamento,
            material_id,
            utilizador.id,
            ficheiro,
            resumo_alteracao,
            max_bytes=settings.max_upload_size_mb * 1024 * 1024,
        )
    except service.MaterialNaoEncontrado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Material not found."
        ) from None
    except service.MaterialRemovido:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="The material has been removed."
        ) from None
    except service.SemPermissao:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the author can add a new version of this material.",
        ) from None
    except service.VersaoEmConflito:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another version was added at the same time. Please try again.",
        ) from None
    except tuple(ERROS) as erro:
        codigo, mensagem = ERROS[type(erro)]
        raise HTTPException(status_code=codigo, detail=mensagem) from None
    except (MinioException, HTTPError):
        logger.exception("Falha ao guardar uma nova versão do material %s", material_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="File storage is temporarily unavailable.",
        ) from None
    return _para_leitura(publicacao)


@router.patch(
    "/{material_id}/associacao",
    response_model=MaterialRead,
    summary="Muda a unidade curricular e o tópico de um material",
    description=(
        "O autor ou um administrador pode alterar a associação. O tópico tem de pertencer à UC "
        "indicada; "
        "o ficheiro e as versões existentes não são alterados."
    ),
    responses={
        403: error_response(
            "Apenas o autor ou administrador pode alterar a associação.",
            "Only the author or an administrator can change this material.",
        ),
        404: NOT_FOUND_RESPONSE,
        409: error_response("O material foi removido.", "The material has been removed."),
        422: unprocessable_response(
            "O tópico tem de pertencer à unidade curricular indicada.",
            "The topic does not belong to the selected course unit.",
        ),
    },
)
async def alterar_associacao(
    material_id: uuid.UUID,
    dados: AssociacaoUpdate,
    utilizador: CurrentUser,
    session: Session,
) -> MaterialRead:
    try:
        publicacao = await service.alterar_associacao(
            session,
            material_id,
            dados,
            utilizador.id,
            e_administrador=utilizador.tem_papel(Papel.ADMINISTRADOR),
        )
    except tuple(ERROS_ASSOCIACAO) as erro:
        codigo, mensagem = ERROS_ASSOCIACAO[type(erro)]
        raise HTTPException(status_code=codigo, detail=mensagem) from None
    return _para_leitura(publicacao)


@router.get(
    "/pesquisa",
    response_model=list[MaterialSearchRead],
    dependencies=[Depends(require_roles(*Papel))],
    summary="Pesquisa materiais por palavras-chave",
)
async def pesquisar(
    q: Annotated[str, Query(min_length=1, max_length=200)],
    session: Session,
    uc_id: uuid.UUID | None = None,
    categoria: CategoriaMaterial | None = None,
    origem: OrigemMaterial | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[MaterialSearchRead]:
    resultados = await service.pesquisar_materiais(
        session, q, uc_id=uc_id, categoria=categoria,
        origem=origem, limit=limit, offset=offset
    )

    return [
        MaterialSearchRead(
            id=material.id,
            titulo=material.titulo,
            descricao=material.descricao,
            categoria=material.categoria,
            origem=material.origem,
            ano_letivo=material.ano_letivo,
            uc_id=uc_id,
            topico_id=material.topico_id,
            autor_id=material.autor_id,
            publicado_em=material.publicado_em,
        )
        for material, uc_id in resultados
    ]


@router.get(
    "/{material_id}/relacionados",
    response_model=list[MaterialSearchRead],
    dependencies=[Depends(require_roles(*Papel))],
    summary="Lista materiais relacionados com um material",
)
async def listar_relacionados(
    material_id: uuid.UUID,
    session: Session,
) -> list[MaterialSearchRead]:
    try:
        resultados = await service.listar_materiais_relacionados(
            session, material_id
        )
    except service.MaterialNaoEncontrado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Material not found.",
        ) from None

    return [
        MaterialSearchRead(
            id=material.id,
            titulo=material.titulo,
            descricao=material.descricao,
            categoria=material.categoria,
            origem=material.origem,
            ano_letivo=material.ano_letivo,
            uc_id=uc_id,
            topico_id=material.topico_id,
            autor_id=material.autor_id,
            publicado_em=material.publicado_em,
        )
        for material, uc_id in resultados
    ]


@router.get(
    "/{material_id}",
    response_model=MaterialRead,
    dependencies=[Depends(require_roles(*Papel))],
    summary="Consulta os detalhes de um material publicado",
)
async def consultar_material(
    material_id: uuid.UUID,
    session: Session,
) -> MaterialRead:
    try:
        publicacao = await service.obter_material(session, material_id)
    except service.MaterialNaoEncontrado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Material not found.",
        ) from None

    return _para_leitura(publicacao)


@router.get(
    "",
    response_model=list[MaterialResumoRead],
    summary="Lista os materiais publicados de um tópico",
    description=(
        "Devolve apenas metadados de navegação e informação resumida da versão atual. "
        "Não devolve conteúdo binário, checksum nem URL de download."
    ),
    responses={404: NOT_FOUND_RESPONSE},
)
async def listar_por_topico(
    topico_id: Annotated[
        uuid.UUID,
        Query(description="Tópico cujos materiais publicados serão listados."),
    ],
    session: Session,
    utilizador: CurrentUser,
) -> list[MaterialResumoRead]:
    """US-021: acesso às notas de estudo de um tópico a partir da navegação académica."""
    try:
        publicacoes = await service.listar_materiais_do_topico(session, topico_id)
    except service.TopicoNaoEncontrado:
        codigo, mensagem = ERROS[service.TopicoNaoEncontrado]
        raise HTTPException(status_code=codigo, detail=mensagem) from None
    return [_para_resumo(publicacao, utilizador.id) for publicacao in publicacoes]


def _para_resumo(publicacao: service.Publicacao, utilizador_id: uuid.UUID) -> MaterialResumoRead:
    material, versao, ficheiro = publicacao.material, publicacao.versao, publicacao.ficheiro
    return MaterialResumoRead(
        id=material.id,
        titulo=material.titulo,
        descricao=material.descricao,
        categoria=material.categoria,
        origem=material.origem,
        ano_letivo=material.ano_letivo,
        uc_id=publicacao.uc_id,
        topico_id=material.topico_id,
        publicado_em=material.publicado_em,
        versao_atual=VersaoResumoRead(
            numero=versao.numero,
            ficheiro=FicheiroResumoRead(
                nome_original=ficheiro.original_name,
                tipo=ficheiro.mime_type,
                tamanho_bytes=ficheiro.size_bytes,
            ),
        ),
        pode_sugerir=pode_sugerir(material, utilizador_id),
        pode_editar_metadados=service.pode_editar_metadados(material, utilizador_id),
        pode_gerir=service.pode_gerir_material(material, utilizador_id),
    )


@router.get(
    "/{material_id}/download",
    response_model=DownloadRead,
    summary="Obtém um link temporário para descarregar o ficheiro original",
)
async def descarregar(
    material_id: uuid.UUID,
    utilizador: Annotated[UtilizadorAutenticado, Depends(require_roles(*Papel))],
    session: Session,
    armazenamento: Armazenamento,
) -> DownloadRead:
    """US-030: descarrega o ficheiro original de um material publicado.

    Exige um utilizador autenticado com um papel na plataforma (critérios 2 e 5).
    """
    try:
        download = await service.preparar_download(
            session, armazenamento, material_id, utilizador.id
        )
    except service.MaterialNaoEncontrado:
        codigo, mensagem = ERROS_ASSOCIACAO[service.MaterialNaoEncontrado]
        raise HTTPException(status_code=codigo, detail=mensagem) from None
    except service.FicheiroIndisponivel:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The file for this material is not available.",
        ) from None
    except (MinioException, HTTPError, OSError):
        # Critério 6: o armazenamento falhou; o utilizador recebe uma mensagem clara.
        logger.exception("Falha ao preparar o download do material %s", material_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="File storage is temporarily unavailable.",
        ) from None
    ficheiro = download.ficheiro
    return DownloadRead(
        url=download.url,
        expira_em=download.expira_em,
        nome_original=ficheiro.original_name,
        tipo=ficheiro.mime_type,
        tamanho_bytes=ficheiro.size_bytes,
        sha256=ficheiro.checksum_sha256,
    )
