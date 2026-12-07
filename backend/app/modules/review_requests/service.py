"""Pedidos de revisão de materiais de outros utilizadores (US-044)."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.materials.models import EstadoMaterial, Material
from backend.app.modules.materials.service import MaterialNaoEncontrado, MaterialRemovido
from backend.app.modules.review_requests.models import PedidoRevisao
from backend.app.modules.review_requests.schemas import PedidoRevisaoCreate


class MaterialSemAutor(Exception):
    pass


class PedidoAoProprioMaterial(Exception):
    pass


async def pedir_revisao(
    session: AsyncSession,
    material_id: uuid.UUID,
    dados: PedidoRevisaoCreate,
    autor_id: uuid.UUID,
) -> PedidoRevisao:
    """Guarda o pedido sem tocar no material (critério 5)."""
    material = await session.get(Material, material_id)
    if material is None:
        raise MaterialNaoEncontrado
    if material.estado == EstadoMaterial.REMOVIDO:
        raise MaterialRemovido
    # Sem autor (conta apagada), ninguém pode considerar o pedido.
    if material.autor_id is None:
        raise MaterialSemAutor
    # Pedir revisão do próprio material não faz sentido: é o autor quem revê.
    if material.autor_id == autor_id:
        raise PedidoAoProprioMaterial

    pedido = PedidoRevisao(material_id=material.id, autor_id=autor_id, motivo=dados.motivo)
    session.add(pedido)
    await session.commit()
    await session.refresh(pedido)
    return pedido
