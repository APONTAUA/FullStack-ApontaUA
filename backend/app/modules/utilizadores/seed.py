"""Cria utilizadores iniciais.

python -m backend.app.modules.utilizadores.seed dev
    Cria os utilizadores simulados do painel de desenvolvimento (um por papel). Só corre com
    APP_ENV=development ou test, e pode ser repetido sem criar duplicados.

python -m backend.app.modules.utilizadores.seed admin "Nome Visível" [email]
    Cria o primeiro administrador num ambiente novo, onde ainda ninguém pode atribuir papéis.
"""

import argparse
import asyncio
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings
from backend.app.core.papeis import Papel
from backend.app.core.permissions import dev_roles_enabled

# O CLI corre num processo isolado, sem a aplicação que regista os restantes modelos. Utilizador
# tem uma FK para curso.id, por isso Curso tem de estar no metadata antes de criar utilizadores.
from backend.app.modules.academic import models as academic_models  # noqa: F401
from backend.app.modules.utilizadores.models import AtribuicaoPapel, Utilizador

# Os mesmos identificadores estão em frontend/src/services/api/client.ts (DEV_USERS).
UTILIZADORES_DEV: list[tuple[uuid.UUID, str, Papel]] = [
    (uuid.UUID("00000000-0000-4000-8000-000000000001"), "Ana Administradora", Papel.ADMINISTRADOR),
    (uuid.UUID("00000000-0000-4000-8000-000000000002"), "Rui Representante", Papel.REPRESENTANTE),
    (uuid.UUID("00000000-0000-4000-8000-000000000003"), "Marta Moderadora", Papel.MODERADOR),
    (uuid.UUID("00000000-0000-4000-8000-000000000004"), "Daniela Docente", Papel.DOCENTE),
    (uuid.UUID("00000000-0000-4000-8000-000000000005"), "Eduardo Estudante", Papel.ESTUDANTE),
]


async def criar_utilizadores_dev(session: AsyncSession) -> int:
    criados = 0
    for utilizador_id, nome, papel in UTILIZADORES_DEV:
        if await session.get(Utilizador, utilizador_id) is not None:
            continue
        session.add(Utilizador(id=utilizador_id, nome_visivel=nome))
        session.add(AtribuicaoPapel(utilizador_id=utilizador_id, papel=papel))
        criados += 1
    await session.commit()
    return criados


async def criar_administrador(session: AsyncSession, nome: str, email: str | None) -> Utilizador:
    utilizador = Utilizador(nome_visivel=nome, email=email)
    session.add(utilizador)
    await session.flush()
    session.add(AtribuicaoPapel(utilizador_id=utilizador.id, papel=Papel.ADMINISTRADOR))
    await session.commit()
    return utilizador


async def _main(args: argparse.Namespace) -> None:
    from backend.app.core.database import SessionFactory

    async with SessionFactory() as session:
        if args.comando == "dev":
            if not dev_roles_enabled(settings):
                raise SystemExit("Os utilizadores simulados só podem ser criados em development.")
            print(f"Utilizadores simulados criados: {await criar_utilizadores_dev(session)}")
        else:
            utilizador = await criar_administrador(session, args.nome, args.email)
            print(f"Administrador criado com o identificador {utilizador.id}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    comandos = parser.add_subparsers(dest="comando", required=True)
    comandos.add_parser("dev", help="cria os utilizadores simulados de desenvolvimento")
    admin = comandos.add_parser("admin", help="cria o primeiro administrador")
    admin.add_argument("nome")
    admin.add_argument("email", nargs="?")
    asyncio.run(_main(parser.parse_args()))


if __name__ == "__main__":
    main()
