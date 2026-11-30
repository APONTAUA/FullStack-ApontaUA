"""Papéis internos da aplicação (TipoPapel no modelo de domínio).

Os papéis são geridos pelo ApontaUA e não pelo fornecedor de identidade (RN-019J). Não existe
papel de curador com aprovação prévia de materiais (RN-022, US-008 critério 8).
"""

from enum import StrEnum


class Papel(StrEnum):
    ESTUDANTE = "estudante"
    DOCENTE = "docente"
    REPRESENTANTE = "representante"
    MODERADOR = "moderador"
    ADMINISTRADOR = "administrador"
