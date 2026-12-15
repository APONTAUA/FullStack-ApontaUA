"""Quem pode sugerir alterações a um material (RN-081, RN-083)."""

import uuid

from backend.app.modules.materials.models import EstadoMaterial, Material


def pode_sugerir(material: Material, utilizador_id: uuid.UUID) -> bool:
    """Material publicado, com autor que possa decidir, e de outra pessoa.

    É a mesma regra que o `submeter_sugestao` aplica; a navegação usa-a para mostrar o botão.
    """
    return (
        material.estado == EstadoMaterial.PUBLICADO
        and material.autor_id is not None
        and material.autor_id != utilizador_id
    )
