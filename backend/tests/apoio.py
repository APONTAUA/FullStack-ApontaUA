"""Utilizadores de teste: um por papel, criados em cada base de dados de teste (conftest)."""

import uuid

from backend.app.core.papeis import Papel

UTILIZADOR_POR_PAPEL: dict[Papel, uuid.UUID] = {
    papel: uuid.UUID(f"00000000-0000-4000-8000-{indice:012d}")
    for indice, papel in enumerate(Papel, start=101)
}
# Autor dos materiais nos testes da US-022 (estudante).
AUTOR = uuid.UUID("11111111-1111-4111-8111-111111111111")


def como(papel: str | Papel) -> dict[str, str]:
    """Cabeçalho de um utilizador de teste que tem exatamente este papel."""
    return {"X-Dev-User-Id": str(UTILIZADOR_POR_PAPEL[Papel(papel)])}
