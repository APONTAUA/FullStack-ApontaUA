"""Validação dos tokens emitidos pelo Keycloak (EPIC-10, US-074)."""

import asyncio
from functools import lru_cache
from typing import Any

import jwt
from jwt import PyJWKClient

from backend.app.core.config import settings


class TokenInvalido(Exception):
    """O token não foi emitido pelo nosso Keycloak, expirou ou foi alterado."""


@lru_cache
def _cliente_jwks() -> PyJWKClient:
    # Vai buscar as chaves públicas do realm uma vez e guarda-as em cache.
    return PyJWKClient(settings.keycloak_jwks_url, cache_keys=True)


def _chave_de_assinatura(token: str) -> Any:
    # O cabeçalho do token diz qual das chaves do realm o assinou (campo "kid").
    return _cliente_jwks().get_signing_key_from_jwt(token).key


def _validar(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(
            token,
            _chave_de_assinatura(token),
            algorithms=["RS256"],
            audience=settings.keycloak_client_id,
            issuer=settings.keycloak_issuer,
            options={"require": ["exp", "iss", "sub"]},
        )
    except jwt.PyJWTError as erro:
        raise TokenInvalido(str(erro)) from erro


async def validar_token(token: str) -> dict[str, Any]:
    """Devolve o conteúdo do token se for válido; caso contrário levanta TokenInvalido."""
    # O PyJWKClient faz pedidos HTTP bloqueantes, por isso corre numa thread à parte.
    return await asyncio.to_thread(_validar, token)
