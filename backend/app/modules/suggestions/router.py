"""Sugestões de alteração a materiais (US-045)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings
from backend.app.core.database import get_db_session
from backend.app.core.permissions import CurrentUserId
from backend.app.modules.materials import service as materials_service
from backend.app.modules.materials.router import ERROS, ERROS_ASSOCIACAO, Armazenamento
from backend.app.modules.materials.schemas import FicheiroRead
from backend.app.modules.storage.models import StoredFile
from backend.app.modules.suggestions import service
from backend.app.modules.suggestions.models import EstadoSugestao, Sugestao
from backend.app.modules.suggestions.schemas import (
    DecisaoSugestao,
    SugestaoCreate,
    SugestaoRead,
    SugestaoRecebidaRead,
)

router = APIRouter(prefix="/materiais")
recebidas_router = APIRouter(prefix="/sugestoes")

Session = Annotated[AsyncSession, Depends(get_db_session)]


class SugestaoForm(SugestaoCreate):
    """Formulário multipart: a descrição da sugestão e um ficheiro de apoio opcional."""

    anexo: Annotated[UploadFile | None, File(description="Ficheiro de apoio (opcional)")] = None


ERROS_SUGESTAO = {
    materials_service.MaterialNaoEncontrado: ERROS_ASSOCIACAO[
        materials_service.MaterialNaoEncontrado
    ],
    materials_service.MaterialRemovido: ERROS_ASSOCIACAO[materials_service.MaterialRemovido],
    service.SugestaoAoProprioMaterial: (
        status.HTTP_403_FORBIDDEN,
        "You cannot suggest changes to your own material.",
    ),
    service.MaterialSemAutor: (
        status.HTTP_409_CONFLICT,
        "This material has no author to review suggestions.",
    ),
    materials_service.FormatoNaoSuportado: ERROS[materials_service.FormatoNaoSuportado],
    materials_service.FicheiroVazio: ERROS[materials_service.FicheiroVazio],
    materials_service.FicheiroDemasiadoGrande: ERROS[materials_service.FicheiroDemasiadoGrande],
}

ERROS_DECISAO = {
    service.SugestaoNaoEncontrada: (status.HTTP_404_NOT_FOUND, "Suggestion not found."),
    service.NaoEAutorDoMaterial: (
        status.HTTP_403_FORBIDDEN,
        "Only the author of the material can decide on its suggestions.",
    ),
    service.SugestaoJaDecidida: (
        status.HTTP_409_CONFLICT,
        "This suggestion has already been decided.",
    ),
    service.MaterialFechadoADecisoes: (
        status.HTTP_409_CONFLICT,
        "This material no longer accepts decisions on suggestions.",
    ),
}


def _para_leitura(sugestao: Sugestao, anexo: StoredFile | None) -> SugestaoRead:
    return SugestaoRead(
        id=sugestao.id,
        material_id=sugestao.material_id,
        autor_id=sugestao.autor_id,
        titulo=sugestao.titulo,
        descricao=sugestao.descricao,
        estado=sugestao.estado,
        submetida_em=sugestao.submetida_em,
        decidida_em=sugestao.decidida_em,
        anexo=FicheiroRead(
            nome_original=anexo.original_name,
            tipo=anexo.mime_type,
            tamanho_bytes=anexo.size_bytes,
            sha256=anexo.checksum_sha256,
        )
        if anexo
        else None,
    )


@router.post(
    "/{material_id}/sugestoes",
    response_model=SugestaoRead,
    status_code=status.HTTP_201_CREATED,
    summary="Sugere uma alteração a um material de outro utilizador",
)
async def sugerir(
    material_id: uuid.UUID,
    formulario: Annotated[SugestaoForm, Form(media_type="multipart/form-data")],
    autor_id: CurrentUserId,
    session: Session,
    armazenamento: Armazenamento,
) -> SugestaoRead:
    try:
        submissao = await service.submeter_sugestao(
            session,
            armazenamento,
            material_id,
            SugestaoCreate.model_validate(formulario.model_dump(exclude={"anexo"})),
            autor_id,
            formulario.anexo,
            max_bytes=settings.max_upload_size_mb * 1024 * 1024,
        )
    except tuple(ERROS_SUGESTAO) as erro:
        codigo, mensagem = ERROS_SUGESTAO[type(erro)]
        raise HTTPException(status_code=codigo, detail=mensagem) from None

    return _para_leitura(submissao.sugestao, submissao.anexo)


@recebidas_router.get(
    "/recebidas",
    response_model=list[SugestaoRecebidaRead],
    summary="Lista as sugestões feitas aos materiais do utilizador autenticado",
)
async def listar_recebidas(
    autor_id: CurrentUserId,
    session: Session,
    estado: EstadoSugestao | None = None,
) -> list[SugestaoRecebidaRead]:
    recebidas = await service.listar_recebidas(session, autor_id, estado)
    return [
        SugestaoRecebidaRead(
            **_para_leitura(item.sugestao, item.anexo).model_dump(),
            material_titulo=item.material.titulo,
        )
        for item in recebidas
    ]


@recebidas_router.patch(
    "/{sugestao_id}/decisao",
    response_model=SugestaoRecebidaRead,
    summary="Aceita ou rejeita uma sugestão feita a um material do utilizador",
)
async def decidir(
    sugestao_id: uuid.UUID,
    dados: DecisaoSugestao,
    autor_id: CurrentUserId,
    session: Session,
) -> SugestaoRecebidaRead:
    try:
        decidida = await service.decidir_sugestao(
            session, sugestao_id, EstadoSugestao(dados.decisao), autor_id
        )
    except tuple(ERROS_DECISAO) as erro:
        codigo, mensagem = ERROS_DECISAO[type(erro)]
        raise HTTPException(status_code=codigo, detail=mensagem) from None

    return SugestaoRecebidaRead(
        **_para_leitura(decidida.sugestao, decidida.anexo).model_dump(),
        material_titulo=decidida.material.titulo,
    )
