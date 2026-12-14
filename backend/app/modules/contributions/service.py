"""Contribuições públicas de um utilizador (US-050, RF-090)."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.academic.models import UnidadeCurricular
from backend.app.modules.academic.topicos.models import Topico
from backend.app.modules.contributions.schemas import ContribuicoesRead, MaterialContribuido
from backend.app.modules.materials.models import (
    EstadoMaterial,
    Material,
    OrigemMaterial,
    VersaoMaterial,
)


async def listar_contribuicoes(
    session: AsyncSession, autor_id: uuid.UUID, *, limit: int = 20, offset: int = 0
) -> ContribuicoesRead:
    """Materiais publicados pelo utilizador, do mais recente para o mais antigo.

    Só contam materiais publicados: os removidos não são contribuições públicas.
    A lista mostra os materiais da comunidade, paginada com `limit` e `offset`; os do
    eLearning entram só na contagem, como no mockup do perfil público.
    """
    publicados = (Material.autor_id == autor_id, Material.estado == EstadoMaterial.PUBLICADO)

    # Contagens numa query própria, para não dependerem das versões nem da paginação.
    contagens = dict(
        (
            await session.execute(
                select(Material.origem, func.count()).where(*publicados).group_by(Material.origem)
            )
        ).all()
    )

    # Versão atual só dos materiais deste autor, em vez de agrupar a tabela inteira.
    versao_atual = (
        select(VersaoMaterial.material_id, func.max(VersaoMaterial.numero).label("numero"))
        .join(Material, Material.id == VersaoMaterial.material_id)
        .where(*publicados)
        .group_by(VersaoMaterial.material_id)
        .subquery()
    )
    linhas = await session.execute(
        select(Material, Topico, UnidadeCurricular, versao_atual.c.numero)
        .join(Topico, Material.topico_id == Topico.id)
        .join(UnidadeCurricular, Topico.uc_id == UnidadeCurricular.id)
        .join(versao_atual, versao_atual.c.material_id == Material.id)
        .where(*publicados, Material.origem == OrigemMaterial.COMUNIDADE)
        .order_by(Material.publicado_em.desc(), Material.titulo)
        .limit(limit)
        .offset(offset)
    )

    comunidade: list[MaterialContribuido] = []
    for material, topico, uc, numero in linhas:
        comunidade.append(
            MaterialContribuido(
                id=material.id,
                titulo=material.titulo,
                categoria=material.categoria,
                uc_id=uc.id,
                uc_codigo=uc.codigo,
                uc_nome=uc.nome,
                topico_id=topico.id,
                topico_nome=topico.nome,
                versao_atual=numero,
                publicado_em=material.publicado_em,
            )
        )

    return ContribuicoesRead(
        autor_id=autor_id,
        materiais_publicados=contagens.get(OrigemMaterial.COMUNIDADE, 0),
        materiais_elearning=contagens.get(OrigemMaterial.ELEARNING, 0),
        materiais=comunidade,
    )
