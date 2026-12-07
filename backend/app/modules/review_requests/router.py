"""Pedidos de revisão de materiais (US-044)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db_session
from backend.app.core.permissions import CurrentUserId
from backend.app.modules.materials import service as materials_service
from backend.app.modules.materials.router import ERROS_ASSOCIACAO
from backend.app.modules.review_requests import service
from backend.app.modules.review_requests.schemas import PedidoRevisaoCreate, PedidoRevisaoRead

router = APIRouter(prefix="/materiais")

Session = Annotated[AsyncSession, Depends(get_db_session)]

ERROS_PEDIDO = {
    materials_service.MaterialNaoEncontrado: ERROS_ASSOCIACAO[
        materials_service.MaterialNaoEncontrado
    ],
    materials_service.MaterialRemovido: ERROS_ASSOCIACAO[materials_service.MaterialRemovido],
    service.MaterialSemAutor: (
        status.HTTP_409_CONFLICT,
        "This material has no author to review the request.",
    ),
    service.PedidoAoProprioMaterial: (
        status.HTTP_403_FORBIDDEN,
        "You cannot request a review of your own material.",
    ),
}


@router.post(
    "/{material_id}/pedidos-revisao",
    response_model=PedidoRevisaoRead,
    status_code=status.HTTP_201_CREATED,
    summary="Pede ao autor a revisão de um material",
)
async def pedir_revisao(
    material_id: uuid.UUID,
    dados: PedidoRevisaoCreate,
    autor_id: CurrentUserId,
    session: Session,
) -> PedidoRevisaoRead:
    try:
        pedido = await service.pedir_revisao(session, material_id, dados, autor_id)
    except tuple(ERROS_PEDIDO) as erro:
        codigo, mensagem = ERROS_PEDIDO[type(erro)]
        raise HTTPException(status_code=codigo, detail=mensagem) from None
    return PedidoRevisaoRead.model_validate(pedido, from_attributes=True)
