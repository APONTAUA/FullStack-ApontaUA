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
from backend.app.modules.suggestions import service
from backend.app.modules.suggestions.schemas import SugestaoCreate, SugestaoRead

router = APIRouter(prefix="/materiais")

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

    sugestao, anexo = submissao.sugestao, submissao.anexo
    return SugestaoRead(
        id=sugestao.id,
        material_id=sugestao.material_id,
        autor_id=sugestao.autor_id,
        titulo=sugestao.titulo,
        descricao=sugestao.descricao,
        estado=sugestao.estado,
        submetida_em=sugestao.submetida_em,
        anexo=FicheiroRead(
            nome_original=anexo.original_name,
            tipo=anexo.mime_type,
            tamanho_bytes=anexo.size_bytes,
            sha256=anexo.checksum_sha256,
        )
        if anexo
        else None,
    )
