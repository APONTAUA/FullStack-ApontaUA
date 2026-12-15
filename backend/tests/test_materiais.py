"""Testes da US-022 — publicação de materiais pela comunidade."""

import hashlib
import io
import json
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core.config import settings
from backend.app.core.database import get_db_session
from backend.app.core.papeis import Papel
from backend.app.main import app
from backend.app.modules.academic.models import AnoLetivo, Curso, UnidadeCurricular
from backend.app.modules.academic.topicos.models import Topico
from backend.app.modules.materials import service
from backend.app.modules.materials.models import (
    EstadoMaterial,
    Material,
    OrigemMaterial,
    VersaoMaterial,
)
from backend.app.modules.materials.router import get_armazenamento
from backend.app.modules.representantes.models import AmbitoRepresentante
from backend.app.modules.storage.models import StoredFile
from backend.app.modules.utilizadores.models import AtribuicaoPapel
from backend.tests.apoio import AUTOR, UTILIZADOR_POR_PAPEL, como
from backend.tests.apoio_formatos import formatos_validos, pdf_com_prefixo, pdf_valido

URL = "/api/v1/materiais"
PDF = pdf_valido()
FIXTURES = Path(__file__).parent / "fixtures" / "materials"
MANIFEST = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))


def headers(papel: str = "estudante", autor: uuid.UUID | str | None = AUTOR) -> dict[str, str]:
    """Por omissão, o autor (estudante); com outro papel, o utilizador de teste desse papel."""
    if autor is None:
        return {}
    if papel != "estudante" and autor == AUTOR:
        return como(papel)
    return {"X-Dev-User-Id": str(autor)}


class FakeStorage:
    def __init__(self) -> None:
        self.uploads: dict[str, dict] = {}
        self.deleted: list[str] = []

    async def upload(self, object_key, data, length, content_type, sha256=None) -> None:
        self.uploads[object_key] = {
            "data": data.read(),
            "length": length,
            "content_type": content_type,
            "sha256": sha256,
        }

    async def delete(self, object_key) -> None:
        self.deleted.append(object_key)

    async def exists(self, object_key) -> bool:
        return object_key in self.uploads

    async def presigned_download(self, object_key, expires, *, file_name=None, content_type=None):
        self.presigned = {
            "key": object_key,
            "expires": expires,
            "nome": file_name,
            "tipo": content_type,
        }
        return f"https://ficheiros.example/{object_key}?assinatura=x"


@pytest.fixture
def storage() -> FakeStorage:
    fake = FakeStorage()
    app.dependency_overrides[get_armazenamento] = lambda: fake
    return fake


@pytest.fixture
async def estrutura(session_factory: async_sessionmaker[AsyncSession]) -> dict[str, uuid.UUID]:
    async with session_factory() as session:
        curso = Curso(codigo="LEI", nome="Engenharia Informática")
        session.add(curso)
        await session.flush()
        uc = UnidadeCurricular(codigo="40337", nome="PEI", curso_id=curso.id)
        outra = UnidadeCurricular(codigo="40338", nome="Outra")
        session.add_all([uc, outra])
        await session.flush()
        topico = Topico(uc_id=uc.id, nome="Requisitos", ordem=0)
        topico_outra = Topico(uc_id=outra.id, nome="Outro tópico", ordem=0)
        session.add_all([topico, topico_outra])
        await session.commit()
        return {
            "uc": uc.id,
            "topico": topico.id,
            "outra_uc": outra.id,
            "topico_outra": topico_outra.id,
            "curso": curso.id,
        }


def form(estrutura: dict[str, uuid.UUID], **extra: str) -> dict[str, str]:
    dados = {
        "titulo": "Resumo de requisitos",
        "categoria": "apontamentos",
        "uc_id": str(estrutura["uc"]),
        "topico_id": str(estrutura["topico"]),
    }
    dados.update(extra)
    return {k: v for k, v in dados.items() if v is not None}


def ficheiro(nome: str = "resumo.pdf", conteudo: bytes = PDF, tipo: str = "application/pdf"):
    return {"ficheiro": (nome, io.BytesIO(conteudo), tipo)}


async def publicar(client: AsyncClient, estrutura, *, h=None, files=None, **extra):
    return await client.post(
        URL,
        data=form(estrutura, **extra),
        files=files or ficheiro(),
        headers=headers() if h is None else h,
    )


async def importar_elearning(client: AsyncClient, estrutura, *, h=None, files=None, **extra):
    return await client.post(
        f"{URL}/importacao-elearning",
        data=form(estrutura, **extra),
        files=files or ficheiro(),
        headers=headers("representante") if h is None else h,
    )


async def atualizar(client: AsyncClient, material_id: str, dados: dict, *, h=None):
    return await client.patch(
        f"{URL}/{material_id}", json=dados, headers=headers() if h is None else h
    )


# Critérios 1, 4, 5 e 6: publicar, identificar o autor, registar a data e a origem comunidade.
async def test_publica_material(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        session.add(AnoLetivo(ano_inicio=2026, ano_fim=2027))
        await session.commit()

    antes = datetime.now(UTC) - timedelta(seconds=5)
    response = await publicar(
        client,
        estrutura,
        descricao="  Capítulos 1 a 3  ",
        ano_letivo="2026/2027",
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["titulo"] == "Resumo de requisitos"
    assert body["descricao"] == "Capítulos 1 a 3"
    assert body["categoria"] == "apontamentos"
    assert body["origem"] == "comunidade"
    assert body["estado"] == "publicado"  # Critério 7: sem aprovação prévia
    assert body["ano_letivo"] == "2026/2027"
    assert body["uc_id"] == str(estrutura["uc"])
    assert body["topico_id"] == str(estrutura["topico"])
    assert body["autor_id"] == str(AUTOR)
    assert datetime.fromisoformat(body["publicado_em"]).replace(tzinfo=UTC) >= antes

    versao = body["versao_atual"]
    assert versao["numero"] == 1
    assert versao["ficheiro"] == {
        "nome_original": "resumo.pdf",
        "tipo": "application/pdf",
        "tamanho_bytes": len(PDF),
        "sha256": hashlib.sha256(PDF).hexdigest(),
    }

    [(key, upload)] = storage.uploads.items()
    assert key.startswith(f"materials/{body['id']}/v1/")
    assert upload["data"] == PDF
    assert upload["sha256"] == hashlib.sha256(PDF).hexdigest()

    async with session_factory() as session:
        material = await session.get(Material, uuid.UUID(body["id"]))
        assert material is not None
        [versao_db] = (await session.scalars(select(VersaoMaterial))).all()
        guardado = await session.get(StoredFile, versao_db.ficheiro_id)
        assert guardado.object_key == key
        assert versao_db.material_id == material.id


async def test_importa_material_elearning_no_ambito_do_representante(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    representante_id = UTILIZADOR_POR_PAPEL[Papel.REPRESENTANTE]
    async with session_factory() as session:
        session.add(
            AmbitoRepresentante(
                utilizador_id=representante_id,
                unidade_curricular_id=estrutura["uc"],
            )
        )
        await session.commit()

    response = await importar_elearning(client, estrutura)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["origem"] == "elearning"
    assert body["autor_id"] == str(representante_id)
    assert body["uc_id"] == str(estrutura["uc"])
    assert body["topico_id"] == str(estrutura["topico"])
    assert body["estado"] == "publicado"
    assert body["versao_atual"]["ficheiro"]["sha256"] == hashlib.sha256(PDF).hexdigest()
    [(object_key, upload)] = storage.uploads.items()
    assert object_key.startswith(f"materials/{body['id']}/v1/")
    assert upload["data"] == PDF

    async with session_factory() as session:
        material = await session.get(Material, uuid.UUID(body["id"]))
        assert material is not None
        assert material.origem == OrigemMaterial.ELEARNING
        assert material.autor_id == representante_id


async def test_representante_de_curso_pode_importar_para_uc_do_curso(
    client: AsyncClient, storage: FakeStorage, estrutura, session_factory
) -> None:
    representante_id = UTILIZADOR_POR_PAPEL[Papel.REPRESENTANTE]
    async with session_factory() as session:
        session.add(
            AmbitoRepresentante(
                utilizador_id=representante_id,
                curso_id=estrutura["curso"],
            )
        )
        await session.commit()

    response = await importar_elearning(client, estrutura)

    assert response.status_code == 201, response.text


@pytest.mark.parametrize(
    ("ficheiro_teste", "codigo"),
    [
        (ficheiro("notas.txt", PDF, "text/plain"), 415),
        (ficheiro(conteudo=b""), 422),
    ],
)
async def test_importacao_elearning_rejeita_ficheiro_invalido_ou_vazio(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
    ficheiro_teste,
    codigo: int,
) -> None:
    representante_id = UTILIZADOR_POR_PAPEL[Papel.REPRESENTANTE]
    async with session_factory() as session:
        session.add(
            AmbitoRepresentante(
                utilizador_id=representante_id,
                unidade_curricular_id=estrutura["uc"],
            )
        )
        await session.commit()
    response = await importar_elearning(
        client, estrutura, h=headers("representante"), files=ficheiro_teste
    )
    assert response.status_code == codigo
    assert storage.uploads == {}


async def test_importacao_elearning_rejeita_ficheiro_demasiado_grande(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    representante_id = UTILIZADOR_POR_PAPEL[Papel.REPRESENTANTE]
    async with session_factory() as session:
        session.add(
            AmbitoRepresentante(
                utilizador_id=representante_id,
                unidade_curricular_id=estrutura["uc"],
            )
        )
        await session.commit()
    monkeypatch.setattr(settings, "max_upload_size_mb", 1)

    response = await importar_elearning(
        client, estrutura, files=ficheiro(conteudo=b"x" * (1024 * 1024 + 1))
    )

    assert response.status_code == 413
    assert storage.uploads == {}


async def test_representante_so_move_material_elearning_com_ambito_atual_e_destino(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    representante_id = UTILIZADOR_POR_PAPEL[Papel.REPRESENTANTE]
    async with session_factory() as session:
        session.add(
            AmbitoRepresentante(
                utilizador_id=representante_id,
                unidade_curricular_id=estrutura["uc"],
            )
        )
        await session.commit()
    imported = await importar_elearning(client, estrutura)
    assert imported.status_code == 201, imported.text

    response = await client.patch(
        associacao_url(imported.json()),
        json={
            "uc_id": str(estrutura["outra_uc"]),
            "topico_id": str(estrutura["topico_outra"]),
        },
        headers=headers("representante"),
    )

    assert response.status_code == 403
    async with session_factory() as session:
        material = await session.get(Material, uuid.UUID(imported.json()["id"]))
        assert material.topico_id == estrutura["topico"]


async def test_representante_precisa_de_ambito_na_uc_atual(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    representante_id = UTILIZADOR_POR_PAPEL[Papel.REPRESENTANTE]
    async with session_factory() as session:
        session.add(
            AmbitoRepresentante(
                utilizador_id=representante_id,
                unidade_curricular_id=estrutura["uc"],
            )
        )
        await session.commit()
    imported = await importar_elearning(client, estrutura)
    assert imported.status_code == 201, imported.text
    async with session_factory() as session:
        ambito_atual = await session.scalar(
            select(AmbitoRepresentante).where(
                AmbitoRepresentante.utilizador_id == representante_id,
                AmbitoRepresentante.unidade_curricular_id == estrutura["uc"],
            )
        )
        await session.delete(ambito_atual)
        session.add(
            AmbitoRepresentante(
                utilizador_id=representante_id,
                unidade_curricular_id=estrutura["outra_uc"],
            )
        )
        await session.commit()

    response = await client.patch(
        associacao_url(imported.json()),
        json={
            "uc_id": str(estrutura["outra_uc"]),
            "topico_id": str(estrutura["topico_outra"]),
        },
        headers=headers("representante"),
    )

    assert response.status_code == 403


async def test_representante_com_ambito_em_ambas_as_ucs_pode_mover_material_elearning(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    representante_id = UTILIZADOR_POR_PAPEL[Papel.REPRESENTANTE]
    async with session_factory() as session:
        session.add_all(
            [
                AmbitoRepresentante(
                    utilizador_id=representante_id,
                    unidade_curricular_id=estrutura["uc"],
                ),
                AmbitoRepresentante(
                    utilizador_id=representante_id,
                    unidade_curricular_id=estrutura["outra_uc"],
                ),
            ]
        )
        await session.commit()
    imported = await importar_elearning(client, estrutura)
    assert imported.status_code == 201, imported.text

    response = await client.patch(
        associacao_url(imported.json()),
        json={
            "uc_id": str(estrutura["outra_uc"]),
            "topico_id": str(estrutura["topico_outra"]),
        },
        headers=headers("representante"),
    )

    assert response.status_code == 200, response.text
    assert response.json()["uc_id"] == str(estrutura["outra_uc"])


async def test_administrador_pode_mover_material_elearning_sem_ambitos(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    representante_id = UTILIZADOR_POR_PAPEL[Papel.REPRESENTANTE]
    async with session_factory() as session:
        session.add(
            AmbitoRepresentante(
                utilizador_id=representante_id,
                unidade_curricular_id=estrutura["uc"],
            )
        )
        await session.commit()
    imported = await importar_elearning(client, estrutura)
    assert imported.status_code == 201, imported.text

    response = await client.patch(
        associacao_url(imported.json()),
        json={
            "uc_id": str(estrutura["outra_uc"]),
            "topico_id": str(estrutura["topico_outra"]),
        },
        headers=headers("administrador"),
    )

    assert response.status_code == 200, response.text
    assert response.json()["uc_id"] == str(estrutura["outra_uc"])


async def test_importador_sem_papel_atual_nao_move_material_elearning(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    representante_id = UTILIZADOR_POR_PAPEL[Papel.REPRESENTANTE]
    async with session_factory() as session:
        session.add(
            AmbitoRepresentante(
                utilizador_id=representante_id,
                unidade_curricular_id=estrutura["uc"],
            )
        )
        await session.commit()
    imported = await importar_elearning(client, estrutura)
    assert imported.status_code == 201, imported.text
    async with session_factory() as session:
        atrib = await session.scalar(
            select(AtribuicaoPapel).where(
                AtribuicaoPapel.utilizador_id == representante_id,
                AtribuicaoPapel.papel == Papel.REPRESENTANTE,
            )
        )
        await session.delete(atrib)
        await session.commit()

    response = await client.patch(
        associacao_url(imported.json()),
        json={"uc_id": str(estrutura["uc"]), "topico_id": str(estrutura["topico"])},
        headers=headers(autor=representante_id),
    )

    assert response.status_code == 403


async def test_administrador_pode_importar_elearning_sem_ambito(
    client: AsyncClient, storage: FakeStorage, estrutura
) -> None:
    response = await importar_elearning(
        client, estrutura, h=headers("administrador")
    )

    assert response.status_code == 201, response.text
    assert response.json()["origem"] == "elearning"


@pytest.mark.parametrize("papel", ["estudante", "docente", "moderador"])
async def test_importacao_elearning_recusa_papeis_sem_permissao(
    client: AsyncClient, storage: FakeStorage, estrutura, papel: str
) -> None:
    response = await importar_elearning(client, estrutura, h=headers(papel))

    assert response.status_code == 403
    assert storage.uploads == {}


async def test_representante_nao_importa_fora_do_ambito(
    client: AsyncClient, storage: FakeStorage, estrutura
) -> None:
    response = await importar_elearning(client, estrutura)

    assert response.status_code == 403
    assert storage.uploads == {}


async def test_importacao_elearning_requer_autenticacao(
    client: AsyncClient, storage: FakeStorage, estrutura
) -> None:
    response = await importar_elearning(client, estrutura, h={})

    assert response.status_code == 401
    assert storage.uploads == {}


async def test_importacao_elearning_nao_aceita_topico_de_outra_uc(
    client: AsyncClient, storage: FakeStorage, estrutura, session_factory
) -> None:
    representante_id = UTILIZADOR_POR_PAPEL[Papel.REPRESENTANTE]
    async with session_factory() as session:
        session.add(
            AmbitoRepresentante(
                utilizador_id=representante_id,
                unidade_curricular_id=estrutura["uc"],
            )
        )
        await session.commit()

    response = await importar_elearning(
        client, estrutura, topico_id=str(estrutura["topico_outra"])
    )

    assert response.status_code == 422
    assert storage.uploads == {}


async def test_importacao_elearning_rejeita_titulo_invalido(
    client: AsyncClient, storage: FakeStorage, estrutura, session_factory
) -> None:
    representante_id = UTILIZADOR_POR_PAPEL[Papel.REPRESENTANTE]
    async with session_factory() as session:
        session.add(
            AmbitoRepresentante(
                utilizador_id=representante_id,
                unidade_curricular_id=estrutura["uc"],
            )
        )
        await session.commit()

    response = await importar_elearning(client, estrutura, titulo="   ")

    assert response.status_code == 422
    assert storage.uploads == {}


@pytest.mark.parametrize(
    "papel", ["estudante", "docente", "representante", "moderador", "administrador"]
)
async def test_utilizadores_autenticados_podem_publicar(
    client: AsyncClient, storage: FakeStorage, estrutura, papel: str
) -> None:
    response = await publicar(client, estrutura, h=headers(papel))
    assert response.status_code == 201


# Critérios 2 e 3: UC e tópico existentes, e o tópico pertence à UC.
async def test_uc_inexistente(client: AsyncClient, storage: FakeStorage, estrutura) -> None:
    response = await publicar(client, estrutura, uc_id=str(uuid.uuid4()))
    assert response.status_code == 404
    assert storage.uploads == {}


async def test_topico_inexistente(client: AsyncClient, storage: FakeStorage, estrutura) -> None:
    response = await publicar(client, estrutura, topico_id=str(uuid.uuid4()))
    assert response.status_code == 404


async def test_topico_de_outra_uc(client: AsyncClient, storage: FakeStorage, estrutura) -> None:
    response = await publicar(client, estrutura, topico_id=str(estrutura["topico_outra"]))
    assert response.status_code == 422
    assert "does not belong" in response.json()["detail"]
    assert storage.uploads == {}


# Critério 8: informação obrigatória em falta ou inválida.
@pytest.mark.parametrize(
    "extra",
    [
        {"titulo": None},
        {"titulo": "   "},
        {"categoria": "receita"},
        {"categoria": None},
        {"uc_id": "nao-e-uuid"},
        {"topico_id": None},
        {"ano_letivo": "2026/2028"},
        {"ano_letivo": "26/27"},
        {"campo_extra": "x"},
    ],
)
async def test_rejeita_metadados_invalidos(
    client: AsyncClient, storage: FakeStorage, estrutura, extra: dict
) -> None:
    response = await publicar(client, estrutura, **extra)
    assert response.status_code == 422
    assert storage.uploads == {}


async def test_rejeita_publicacao_sem_ficheiro(
    client: AsyncClient, storage: FakeStorage, estrutura
) -> None:
    response = await client.post(URL, data=form(estrutura), headers=headers())
    assert response.status_code == 422


async def test_rejeita_formato_nao_suportado(
    client: AsyncClient, storage: FakeStorage, estrutura
) -> None:
    response = await publicar(
        client, estrutura, files=ficheiro("programa.exe", b"MZ", "application/pdf")
    )
    assert response.status_code == 415
    assert "pdf" in response.json()["detail"]
    assert storage.uploads == {}


@pytest.mark.parametrize(("nome", "conteudo", "tipo"), formatos_validos())
async def test_publica_todos_os_formatos_e_preserva_os_bytes(
    client: AsyncClient, storage: FakeStorage, estrutura, nome: str, conteudo: bytes, tipo: str
) -> None:
    response = await publicar(
        client,
        estrutura,
        files=ficheiro(
            nome.upper() if nome == "exemplo.pdf" else nome,
            conteudo,
            "application/octet-stream",
        ),
    )

    assert response.status_code == 201, response.text
    ficheiro_resposta = response.json()["versao_atual"]["ficheiro"]
    assert ficheiro_resposta["tipo"] == tipo
    assert ficheiro_resposta["tamanho_bytes"] == len(conteudo)
    assert ficheiro_resposta["sha256"] == hashlib.sha256(conteudo).hexdigest()
    [guardado] = storage.uploads.values()
    assert guardado["data"] == conteudo
    assert guardado["length"] == len(conteudo)
    assert guardado["sha256"] == hashlib.sha256(conteudo).hexdigest()


@pytest.mark.parametrize("extensao", sorted(MANIFEST))
async def test_publica_ficheiros_representativos_com_metadata_e_bytes_originais(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    extensao: str,
) -> None:
    registo = MANIFEST[extensao]
    conteudo = (FIXTURES / registo["file"]).read_bytes()
    response = await publicar(
        client,
        estrutura,
        files=ficheiro(registo["file"], conteudo, "application/octet-stream"),
    )

    assert response.status_code == 201, response.text
    ficheiro_resposta = response.json()["versao_atual"]["ficheiro"]
    assert ficheiro_resposta["tamanho_bytes"] == registo["size_bytes"]
    assert ficheiro_resposta["sha256"] == registo["sha256"]
    [guardado] = storage.uploads.values()
    assert guardado["data"] == conteudo
    assert hashlib.sha256(guardado["data"]).hexdigest() == registo["sha256"]


async def test_publica_e_preserva_pdf_jpeg_e_png_com_bytes_adicionais(
    client: AsyncClient, storage: FakeStorage, estrutura
) -> None:
    pdf = (FIXTURES / "sample.pdf").read_bytes()
    jpeg = (FIXTURES / "sample.jpg").read_bytes()
    png = (FIXTURES / "sample.png").read_bytes()
    casos = [
        ("capa.pdf", pdf_com_prefixo(pdf, b"\xef\xbb\xbf"), "application/pdf"),
        ("anotacoes.pdf", pdf + b"\x00padding e texto apos EOF", "application/pdf"),
        ("motion.jpeg", jpeg + b"\x00dados anexados de Motion Photo", "image/jpeg"),
        ("figura.png", png + b"\x00dados posteriores ao IEND", "image/png"),
    ]
    for nome, original, mime in casos:
        response = await publicar(client, estrutura, files=ficheiro(nome, original, mime))
        assert response.status_code == 201, response.text
        guardado = next(iter(storage.uploads.values()))
        assert guardado["data"] == original
        assert guardado["length"] == len(original)
        assert guardado["sha256"] == hashlib.sha256(original).hexdigest()
        dados = response.json()["versao_atual"]["ficheiro"]
        assert dados["tamanho_bytes"] == len(original)
        assert dados["sha256"] == hashlib.sha256(original).hexdigest()
        storage.uploads.clear()


async def test_rejeita_extensao_e_mime_incompativeis(
    client: AsyncClient, storage: FakeStorage, estrutura
) -> None:
    _nome, jpeg, _mime = formatos_validos()[8]
    response = await publicar(
        client,
        estrutura,
        files=ficheiro("imagem.pdf", jpeg, "application/pdf"),
    )

    assert response.status_code == 415


async def test_validacao_de_conteudo_corre_fora_do_event_loop(
    client: AsyncClient, storage: FakeStorage, estrutura, monkeypatch: pytest.MonkeyPatch
) -> None:
    thread_ids: list[int] = []
    thread_do_teste = threading.get_ident()

    def validar(*_args) -> bool:
        thread_ids.append(threading.get_ident())
        return False

    monkeypatch.setattr(service, "validar_conteudo", validar)
    response = await publicar(client, estrutura)

    assert response.status_code == 415
    assert len(thread_ids) == 1
    assert thread_ids[0] != thread_do_teste


async def test_markdown_nao_utf8_tem_mensagem_especifica(
    client: AsyncClient, storage: FakeStorage, estrutura
) -> None:
    response = await publicar(
        client,
        estrutura,
        files=ficheiro("notas.md", "apontamentos com acento: é".encode("latin-1"), "text/markdown"),
    )
    assert response.status_code == 415
    assert response.json()["detail"] == "The Markdown file must use UTF-8 encoding."
    assert storage.uploads == {}


async def test_rejeita_mime_cliente_incompativel_com_conteudo(
    client: AsyncClient, storage: FakeStorage, estrutura
) -> None:
    response = await publicar(
        client,
        estrutura,
        files=ficheiro("resumo.pdf", PDF, "image/png"),
    )

    assert response.status_code == 415
    assert storage.uploads == {}


async def test_rejeita_ficheiro_vazio(client: AsyncClient, storage: FakeStorage, estrutura) -> None:
    response = await publicar(client, estrutura, files=ficheiro(conteudo=b""))
    assert response.status_code == 422


async def test_ficheiro_ooxml_corrompido_nao_cria_registos_ou_objetos(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    conteudo = (FIXTURES / "sample.docx").read_bytes()[:-24]
    response = await publicar(
        client,
        estrutura,
        files=ficheiro("malformado.docx", conteudo, "application/octet-stream"),
    )

    assert response.status_code == 415
    assert storage.uploads == {}
    async with session_factory() as session:
        assert await session.scalar(select(func.count()).select_from(Material)) == 0
        assert await session.scalar(select(func.count()).select_from(VersaoMaterial)) == 0
        assert await session.scalar(select(func.count()).select_from(StoredFile)) == 0


async def test_rejeita_ficheiro_grande(
    client: AsyncClient, storage: FakeStorage, estrutura, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "max_upload_size_mb", 1)
    grande = b"x" * (1024 * 1024 + 1)
    response = await publicar(client, estrutura, files=ficheiro(conteudo=grande))
    assert response.status_code == 413
    assert storage.uploads == {}


async def test_nome_do_ficheiro_sem_pastas(
    client: AsyncClient, storage: FakeStorage, estrutura
) -> None:
    response = await publicar(client, estrutura, files=ficheiro("../../segredos/resumo.pdf"))
    assert response.status_code == 201
    assert response.json()["versao_atual"]["ficheiro"]["nome_original"] == "resumo.pdf"
    [key] = storage.uploads
    assert "segredos" not in key and ".." not in key


# Sem registo na base de dados, o ficheiro enviado para o MinIO é apagado.
async def test_apaga_ficheiro_se_a_base_de_dados_falhar(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async def sessao_que_falha():
        async with session_factory() as session:

            async def commit_falhado() -> None:
                raise RuntimeError("falha simulada")

            session.commit = commit_falhado  # type: ignore[method-assign]
            yield session

    app.dependency_overrides[get_db_session] = sessao_que_falha
    response = await publicar(client, estrutura)
    assert response.status_code == 500

    [key] = storage.uploads
    assert storage.deleted == [key]
    async with session_factory() as session:
        assert await session.scalar(select(func.count()).select_from(Material)) == 0


async def test_armazenamento_nao_configurado_devolve_503(client: AsyncClient, estrutura) -> None:
    response = await publicar(client, estrutura)
    assert response.status_code == 503


# Autor provisório: só com X-Dev-User-Id válido.
@pytest.mark.parametrize("autor", [None, "nao-e-uuid"])
async def test_autor_obrigatorio(
    client: AsyncClient, storage: FakeStorage, estrutura, autor
) -> None:
    response = await publicar(client, estrutura, h=headers(autor=autor))
    assert response.status_code == 401


async def test_utilizador_desconhecido_devolve_401(
    client: AsyncClient, storage: FakeStorage, estrutura
) -> None:
    response = await publicar(client, estrutura, h=headers(autor=uuid.uuid4()))
    assert response.status_code == 401


# US-019, critério 7: um tópico com materiais não pode ser apagado.
async def test_topico_com_materiais_nao_pode_ser_apagado(
    client: AsyncClient, storage: FakeStorage, estrutura
) -> None:
    assert (await publicar(client, estrutura)).status_code == 201
    response = await client.delete(
        f"/api/v1/topicos/{estrutura['topico']}", headers=headers("administrador")
    )
    assert response.status_code == 409


# US-018 — Não publicar materiais associados a anos letivos inexistentes.
async def test_rejeita_material_com_ano_letivo_inexistente(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    response = await publicar(
        client,
        estrutura,
        ano_letivo="2098/2099",
    )

    assert response.status_code == 404, response.text
    assert response.json()["detail"] == "Academic year not found."

    # O ficheiro não deve ser enviado para o armazenamento.
    assert storage.uploads == {}

    # O material não deve ser guardado na base de dados.
    async with session_factory() as session:
        total = await session.scalar(select(func.count()).select_from(Material))
        assert total == 0


# --- US-020 — associação académica das notas de estudo ---


@pytest.fixture
async def material(client: AsyncClient, storage: FakeStorage, estrutura) -> dict:
    response = await publicar(client, estrutura)
    assert response.status_code == 201
    return response.json()


@pytest.fixture
async def outro_topico(session_factory: async_sessionmaker[AsyncSession], estrutura) -> uuid.UUID:
    async with session_factory() as session:
        topico = Topico(uc_id=estrutura["uc"], nome="Arquitetura", ordem=1)
        session.add(topico)
        await session.commit()
        return topico.id


def associacao_url(material: dict) -> str:
    return f"{URL}/{material['id']}/associacao"


# Critérios 5 e 6: a nota herda a UC do tópico e a associação continua válida após a alteração.
async def test_autor_muda_o_topico(
    client: AsyncClient, material: dict, estrutura, outro_topico: uuid.UUID
) -> None:
    response = await client.patch(
        associacao_url(material),
        json={"uc_id": str(estrutura["uc"]), "topico_id": str(outro_topico)},
        headers=headers(),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["topico_id"] == str(outro_topico)
    assert body["uc_id"] == str(estrutura["uc"])
    assert body["versao_atual"] == material["versao_atual"]
    assert body["autor_id"] == material["autor_id"]


async def test_muda_para_topico_de_outra_uc(client: AsyncClient, material: dict, estrutura) -> None:
    response = await client.patch(
        associacao_url(material),
        json={"uc_id": str(estrutura["outra_uc"]), "topico_id": str(estrutura["topico_outra"])},
        headers=headers(),
    )
    assert response.status_code == 200
    assert response.json()["uc_id"] == str(estrutura["outra_uc"])


# Critérios 3, 4 e 7: recusar ligações inválidas e manter a associação anterior.
@pytest.mark.parametrize(
    ("campo", "codigo"),
    [("uc_inexistente", 404), ("topico_inexistente", 404), ("topico_de_outra_uc", 422)],
)
async def test_recusa_associacao_invalida(
    client: AsyncClient,
    material: dict,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
    campo: str,
    codigo: int,
) -> None:
    dados = {
        "uc_inexistente": {"uc_id": str(uuid.uuid4()), "topico_id": str(estrutura["topico"])},
        "topico_inexistente": {"uc_id": str(estrutura["uc"]), "topico_id": str(uuid.uuid4())},
        "topico_de_outra_uc": {
            "uc_id": str(estrutura["uc"]),
            "topico_id": str(estrutura["topico_outra"]),
        },
    }[campo]
    response = await client.patch(associacao_url(material), json=dados, headers=headers())
    assert response.status_code == codigo

    async with session_factory() as session:
        guardado = await session.get(Material, uuid.UUID(material["id"]))
        assert guardado.topico_id == estrutura["topico"]


@pytest.mark.parametrize(
    "dados", [{}, {"uc_id": "x", "topico_id": "y"}, {"topico_id": None}, {"extra": 1}]
)
async def test_recusa_dados_incompletos(client: AsyncClient, material: dict, dados: dict) -> None:
    response = await client.patch(associacao_url(material), json=dados, headers=headers())
    assert response.status_code == 422


async def test_material_inexistente(client: AsyncClient, estrutura) -> None:
    response = await client.patch(
        f"{URL}/{uuid.uuid4()}/associacao",
        json={"uc_id": str(estrutura["uc"]), "topico_id": str(estrutura["topico"])},
        headers=headers(),
    )
    assert response.status_code == 404


async def test_outro_utilizador_nao_pode_mudar(
    client: AsyncClient, material: dict, estrutura, outro_topico: uuid.UUID
) -> None:
    response = await client.patch(
        associacao_url(material),
        json={"uc_id": str(estrutura["uc"]), "topico_id": str(outro_topico)},
        headers=headers("docente"),
    )
    assert response.status_code == 403


async def test_administrador_pode_mudar(
    client: AsyncClient, material: dict, estrutura, outro_topico: uuid.UUID
) -> None:
    response = await client.patch(
        associacao_url(material),
        json={"uc_id": str(estrutura["uc"]), "topico_id": str(outro_topico)},
        headers=headers("administrador"),
    )
    assert response.status_code == 200


async def test_material_removido_nao_muda(
    client: AsyncClient,
    material: dict,
    estrutura,
    outro_topico: uuid.UUID,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    from backend.app.modules.materials.models import EstadoMaterial

    async with session_factory() as session:
        guardado = await session.get(Material, uuid.UUID(material["id"]))
        guardado.estado = EstadoMaterial.REMOVIDO
        await session.commit()
    response = await client.patch(
        associacao_url(material),
        json={"uc_id": str(estrutura["uc"]), "topico_id": str(outro_topico)},
        headers=headers(),
    )
    assert response.status_code == 409


async def test_associacao_sem_autor_devolve_401(
    client: AsyncClient, material: dict, estrutura
) -> None:
    response = await client.patch(
        associacao_url(material),
        json={"uc_id": str(estrutura["uc"]), "topico_id": str(estrutura["topico"])},
        headers=headers(autor=None),
    )
    assert response.status_code == 401


# --- US-032 — Pesquisa de materiais por palavras-chave ---


async def test_pesquisa_por_titulo_e_descricao(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
) -> None:
    primeiro = await publicar(
        client,
        estrutura,
        titulo="Algoritmos Distribuidos",
        descricao="Resumo de arquitetura",
    )
    segundo = await publicar(
        client,
        estrutura,
        titulo="Redes",
        descricao="Algoritmos de consenso",
    )

    assert primeiro.status_code == 201
    assert segundo.status_code == 201

    response = await client.get(
        f"{URL}/pesquisa",
        params={"q": "ALGORITMOS"},
        headers=headers(),
    )

    assert response.status_code == 200, response.text

    resultados = response.json()
    ids_encontrados = {item["id"] for item in resultados}

    assert ids_encontrados == {
        primeiro.json()["id"],
        segundo.json()["id"],
    }
    assert all(item["uc_id"] == str(estrutura["uc"]) for item in resultados)


@pytest.mark.parametrize(
    "termo",
    [
        "algoritmos arquitetura",
        "distribuidos algoritmos",
        "ARQUITETURA ALGORITMOS",
    ],
)
async def test_pesquisa_com_varias_palavras(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    termo: str,
) -> None:
    primeiro = await publicar(
        client,
        estrutura,
        titulo="Algoritmos Distribuidos",
        descricao="Resumo de arquitetura",
    )
    segundo = await publicar(
        client,
        estrutura,
        titulo="Redes de Computadores",
        descricao="Arquitetura de redes",
    )

    assert primeiro.status_code == 201
    assert segundo.status_code == 201

    resposta = await client.get(
        f"{URL}/pesquisa",
        params={"q": termo},
        headers=headers(),
    )

    assert resposta.status_code == 200, resposta.text
    assert [item["id"] for item in resposta.json()] == [primeiro.json()["id"]]


async def test_pesquisa_com_paginacao(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
) -> None:
    ids = set()

    for numero in range(3):
        resposta = await publicar(
            client,
            estrutura,
            titulo=f"Material de paginacao {numero}",
        )
        assert resposta.status_code == 201
        ids.add(resposta.json()["id"])

    primeira = await client.get(
        f"{URL}/pesquisa",
        params={"q": "paginacao", "limit": 2, "offset": 0},
        headers=headers(),
    )
    segunda = await client.get(
        f"{URL}/pesquisa",
        params={"q": "paginacao", "limit": 2, "offset": 2},
        headers=headers(),
    )

    assert primeira.status_code == 200, primeira.text
    assert segunda.status_code == 200, segunda.text

    ids_primeira = {item["id"] for item in primeira.json()}
    ids_segunda = {item["id"] for item in segunda.json()}

    assert len(ids_primeira) == 2
    assert len(ids_segunda) == 1
    assert ids_primeira.isdisjoint(ids_segunda)
    assert ids_primeira | ids_segunda == ids


@pytest.mark.parametrize(
    "parametros",
    [
        {"q": "material", "limit": 0},
        {"q": "material", "limit": 101},
        {"q": "material", "limit": -1},
        {"q": "material", "offset": -1},
    ],
)
async def test_pesquisa_rejeita_paginacao_invalida(
    client: AsyncClient,
    parametros: dict,
) -> None:
    resposta = await client.get(
        f"{URL}/pesquisa",
        params=parametros,
        headers=headers(),
    )
    assert resposta.status_code == 422


async def test_pesquisa_exclui_materiais_removidos(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    response = await publicar(
        client,
        estrutura,
        titulo="Resumo de Matemática",
    )
    assert response.status_code == 201

    material_id = uuid.UUID(response.json()["id"])

    async with session_factory() as session:
        material = await session.get(Material, material_id)
        assert material is not None

        material.estado = EstadoMaterial.REMOVIDO
        await session.commit()

    pesquisa = await client.get(
        f"{URL}/pesquisa",
        params={"q": "Matemática"},
        headers=headers(),
    )

    assert pesquisa.status_code == 200
    assert pesquisa.json() == []


async def test_pesquisa_sem_resultados(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
) -> None:
    response = await publicar(
        client,
        estrutura,
        titulo="Apontamentos de Redes",
        descricao="Protocolos de comunicação",
    )
    assert response.status_code == 201

    pesquisa = await client.get(
        f"{URL}/pesquisa",
        params={"q": "Matemática"},
        headers=headers(),
    )

    assert pesquisa.status_code == 200, pesquisa.text
    assert pesquisa.json() == []


@pytest.mark.parametrize(
    "cabecalhos",
    [
        {},
        {"X-Dev-Role": "estudante"},
        {"X-Dev-User-Id": str(uuid.uuid4())},
    ],
)
async def test_pesquisa_exige_autenticacao(
    client: AsyncClient,
    cabecalhos: dict[str, str],
) -> None:
    response = await client.get(
        f"{URL}/pesquisa",
        params={"q": "algoritmos"},
        headers=cabecalhos,
    )

    assert response.status_code == 401


async def test_consultar_detalhes_material_publicado(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
) -> None:
    publicacao = await publicar(
        client,
        estrutura,
        titulo="Apontamentos de Sistemas Distribuídos",
        descricao="Resumo sobre comunicação entre processos",
    )
    assert publicacao.status_code == 201

    material_id = publicacao.json()["id"]

    resposta = await client.get(
        f"{URL}/{material_id}",
        headers=headers(),
    )

    assert resposta.status_code == 200, resposta.text

    detalhes = resposta.json()
    assert detalhes["id"] == material_id
    assert detalhes["titulo"] == "Apontamentos de Sistemas Distribuídos"
    assert detalhes["descricao"] == "Resumo sobre comunicação entre processos"
    assert detalhes["uc_id"] == str(estrutura["uc"])
    assert detalhes["versao_atual"]["numero"] == 1


async def test_consultar_material_removido_devolve_404(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    publicacao = await publicar(client, estrutura, titulo="Material removido")
    assert publicacao.status_code == 201

    material_id = uuid.UUID(publicacao.json()["id"])

    async with session_factory() as session:
        material = await session.get(Material, material_id)
        assert material is not None
        material.estado = EstadoMaterial.REMOVIDO
        await session.commit()

    resposta = await client.get(
        f"{URL}/{material_id}",
        headers=headers(),
    )

    assert resposta.status_code == 404
    assert resposta.json()["detail"] == "Material not found."



# --- US-039 — Descoberta de materiais relacionados ---


async def test_relacionados_prioriza_categoria_e_exclui_irrelevantes(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    principal = await publicar(
        client, estrutura, titulo="Material principal", categoria="apontamentos"
    )
    outra_categoria = await publicar(
        client, estrutura, titulo="Exercícios relacionados", categoria="exercicios"
    )
    mesma_categoria = await publicar(
        client, estrutura, titulo="Outros apontamentos", categoria="apontamentos"
    )
    outra_uc = await publicar(
        client,
        estrutura,
        titulo="Apontamentos de outra UC",
        categoria="apontamentos",
        uc_id=str(estrutura["outra_uc"]),
        topico_id=str(estrutura["topico_outra"]),
    )
    removido = await publicar(
        client, estrutura, titulo="Material removido", categoria="apontamentos"
    )

    for resposta in (principal, outra_categoria, mesma_categoria, outra_uc, removido):
        assert resposta.status_code == 201, resposta.text

    async with session_factory() as session:
        material = await session.get(Material, uuid.UUID(removido.json()["id"]))
        assert material is not None
        material.estado = EstadoMaterial.REMOVIDO
        await session.commit()

    resposta = await client.get(
        f'{URL}/{principal.json()["id"]}/relacionados',
        headers=headers(),
    )

    assert resposta.status_code == 200, resposta.text
    resultados = resposta.json()

    assert [item["id"] for item in resultados] == [
        mesma_categoria.json()["id"],
        outra_categoria.json()["id"],
    ]
    assert all(item["uc_id"] == str(estrutura["uc"]) for item in resultados)
    assert resultados[0]["categoria"] == "apontamentos"
    assert resultados[1]["categoria"] == "exercicios"



async def test_relacionados_material_inexistente_devolve_404(
    client: AsyncClient,
) -> None:
    resposta = await client.get(
        f"{URL}/{uuid.uuid4()}/relacionados",
        headers=headers(),
    )

    assert resposta.status_code == 404
    assert resposta.json()["detail"] == "Material not found."


async def test_relacionados_material_removido_devolve_404(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    publicacao = await publicar(client, estrutura)
    assert publicacao.status_code == 201

    material_id = uuid.UUID(publicacao.json()["id"])

    async with session_factory() as session:
        material = await session.get(Material, material_id)
        assert material is not None
        material.estado = EstadoMaterial.REMOVIDO
        await session.commit()

    resposta = await client.get(
        f"{URL}/{material_id}/relacionados",
        headers=headers(),
    )

    assert resposta.status_code == 404
    assert resposta.json()["detail"] == "Material not found."


# --- US-034 — Filtrar pesquisa por unidade curricular ---


async def test_pesquisa_filtrada_por_unidade_curricular(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
) -> None:
    primeiro = await publicar(
        client,
        estrutura,
        titulo="Algoritmos distribuidos",
    )

    segundo = await publicar(
        client,
        estrutura,
        titulo="Algoritmos e redes",
        uc_id=str(estrutura["outra_uc"]),
        topico_id=str(estrutura["topico_outra"]),
    )

    terceiro = await publicar(
        client,
        estrutura,
        titulo="Sistemas operativos",
        uc_id=str(estrutura["outra_uc"]),
        topico_id=str(estrutura["topico_outra"]),
    )

    assert all(resposta.status_code == 201 for resposta in (primeiro, segundo, terceiro))

    url = f"{URL}/pesquisa"

    sem_filtro = await client.get(
        url,
        params={"q": "algoritmos"},
        headers=headers(),
    )
    assert sem_filtro.status_code == 200
    assert {item["id"] for item in sem_filtro.json()} == {
        primeiro.json()["id"],
        segundo.json()["id"],
    }

    com_filtro = await client.get(
        url,
        params={
            "q": "algoritmos",
            "uc_id": str(estrutura["outra_uc"]),
        },
        headers=headers(),
    )
    assert com_filtro.status_code == 200, com_filtro.text
    assert [item["id"] for item in com_filtro.json()] == [segundo.json()["id"]]

    filtro_removido = await client.get(
        url,
        params={"q": "algoritmos"},
        headers=headers(),
    )
    assert filtro_removido.status_code == 200
    assert {item["id"] for item in filtro_removido.json()} == {
        primeiro.json()["id"],
        segundo.json()["id"],
    }


async def test_pesquisa_rejeita_uc_id_invalido(
    client: AsyncClient,
) -> None:
    resposta = await client.get(
        f"{URL}/pesquisa",
        params={"q": "algoritmos", "uc_id": "invalido"},
        headers=headers(),
    )

    assert resposta.status_code == 422


async def test_pesquisa_com_uc_inexistente(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
) -> None:
    publicado = await publicar(
        client,
        estrutura,
        titulo="Algoritmos distribuidos",
    )
    assert publicado.status_code == 201

    resposta = await client.get(
        f"{URL}/pesquisa",
        params={"q": "algoritmos", "uc_id": str(uuid.uuid4())},
        headers=headers(),
    )

    assert resposta.status_code == 200, resposta.text
    assert resposta.json() == []



# --- US-035 — Filtrar pesquisa por categoria ---


@pytest.mark.parametrize(
    "categoria",
    ["apontamentos", "apresentacao", "exercicios", "exame", "solucoes"],
)
async def test_pesquisa_filtra_categoria_e_permite_remover_filtro(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    categoria: str,
) -> None:
    outra_categoria = "exame" if categoria == "exercicios" else "exercicios"

    primeiro = await publicar(
        client, estrutura, titulo="Algoritmos primeiro", categoria=categoria
    )
    segundo = await publicar(
        client, estrutura, titulo="Algoritmos segundo", categoria=outra_categoria
    )
    assert primeiro.status_code == 201, primeiro.text
    assert segundo.status_code == 201, segundo.text

    url = f"{URL}/pesquisa"

    filtrada = await client.get(
        url, params={"q": "algoritmos", "categoria": categoria}, headers=headers()
    )
    assert filtrada.status_code == 200, filtrada.text
    assert [item["id"] for item in filtrada.json()] == [primeiro.json()["id"]]

    sem_filtro = await client.get(
        url, params={"q": "algoritmos"}, headers=headers()
    )
    assert sem_filtro.status_code == 200
    assert {item["id"] for item in sem_filtro.json()} == {
        primeiro.json()["id"],
        segundo.json()["id"],
    }


async def test_pesquisa_combina_categoria_e_unidade_curricular(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
) -> None:
    primeiro = await publicar(
        client, estrutura, titulo="Algoritmos A", categoria="apontamentos"
    )
    segundo = await publicar(
        client,
        estrutura,
        titulo="Algoritmos B",
        categoria="apontamentos",
        uc_id=str(estrutura["outra_uc"]),
        topico_id=str(estrutura["topico_outra"]),
    )
    terceiro = await publicar(
        client,
        estrutura,
        titulo="Algoritmos C",
        categoria="exercicios",
        uc_id=str(estrutura["outra_uc"]),
        topico_id=str(estrutura["topico_outra"]),
    )
    assert all(r.status_code == 201 for r in (primeiro, segundo, terceiro))

    url = f"{URL}/pesquisa"

    resposta = await client.get(
        url,
        params={
            "q": "algoritmos",
            "uc_id": str(estrutura["outra_uc"]),
            "categoria": "apontamentos",
        },
        headers=headers(),
    )
    assert resposta.status_code == 200, resposta.text
    assert [item["id"] for item in resposta.json()] == [segundo.json()["id"]]

    sem_resultados = await client.get(
        url,
        params={
            "q": "algoritmos",
            "uc_id": str(estrutura["uc"]),
            "categoria": "exercicios",
        },
        headers=headers(),
    )
    assert sem_resultados.status_code == 200
    assert sem_resultados.json() == []


async def test_pesquisa_rejeita_categoria_invalida(client: AsyncClient) -> None:
    resposta = await client.get(
        f"{URL}/pesquisa",
        params={"q": "algoritmos", "categoria": "categoria_invalida"},
        headers=headers(),
    )
    assert resposta.status_code == 422



# --- US-037 — Filtrar pesquisa por origem do material ---


async def test_pesquisa_filtra_origem_e_combina_criterios(
    client: AsyncClient,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    comunidade = await publicar(
        client, estrutura, titulo="Algoritmos comunidade",
        categoria="apontamentos",
    )
    elearning = await publicar(
        client, estrutura, titulo="Algoritmos eLearning",
        categoria="apontamentos",
    )
    exercicios = await publicar(
        client, estrutura, titulo="Algoritmos exercícios",
        categoria="exercicios",
    )
    outra_uc = await publicar(
        client, estrutura, titulo="Algoritmos outra UC",
        categoria="apontamentos",
        uc_id=str(estrutura["outra_uc"]),
        topico_id=str(estrutura["topico_outra"]),
    )

    publicados = (comunidade, elearning, exercicios, outra_uc)
    assert all(r.status_code == 201 for r in publicados)

    async with session_factory() as session:
        for resposta in (elearning, exercicios, outra_uc):
            material = await session.get(
                Material, uuid.UUID(resposta.json()["id"])
            )
            assert material is not None
            material.origem = OrigemMaterial.ELEARNING
        await session.commit()

    url = f"{URL}/pesquisa"

    comunidade_resultado = await client.get(
        url, params={"q": "algoritmos", "origem": "comunidade"},
        headers=headers(),
    )
    assert comunidade_resultado.status_code == 200
    assert [m["id"] for m in comunidade_resultado.json()] == [
        comunidade.json()["id"]
    ]

    elearning_resultado = await client.get(
        url, params={"q": "algoritmos", "origem": "elearning"},
        headers=headers(),
    )
    assert elearning_resultado.status_code == 200
    assert {m["id"] for m in elearning_resultado.json()} == {
        elearning.json()["id"],
        exercicios.json()["id"],
        outra_uc.json()["id"],
    }
    assert all(
        m["origem"] == "elearning"
        for m in elearning_resultado.json()
    )

    combinado = await client.get(
        url,
        params={
            "q": "algoritmos",
            "uc_id": str(estrutura["uc"]),
            "categoria": "apontamentos",
            "origem": "elearning",
        },
        headers=headers(),
    )
    assert combinado.status_code == 200
    assert [m["id"] for m in combinado.json()] == [
        elearning.json()["id"]
    ]

    sem_origem = await client.get(
        url,
        params={
            "q": "algoritmos",
            "uc_id": str(estrutura["uc"]),
            "categoria": "apontamentos",
        },
        headers=headers(),
    )
    assert sem_origem.status_code == 200
    assert {m["id"] for m in sem_origem.json()} == {
        comunidade.json()["id"],
        elearning.json()["id"],
    }


async def test_pesquisa_rejeita_origem_invalida(
    client: AsyncClient,
) -> None:
    resposta = await client.get(
        f"{URL}/pesquisa",
        params={"q": "algoritmos", "origem": "invalida"},
        headers=headers(),
    )
    assert resposta.status_code == 422


async def test_atualiza_metadados_sem_alterar_ficheiro_versao_ou_associacoes(
    client: AsyncClient,
    material: dict,
    storage: FakeStorage,
    estrutura,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        session.add(AnoLetivo(ano_inicio=2026, ano_fim=2027))
        await session.commit()
    antes = dict(material)
    uploads_antes = dict(storage.uploads)

    response = await atualizar(
        client,
        material["id"],
        {
            "titulo": "Resumo revisto",
            "descricao": "Conteúdo corrigido",
            "categoria": "exercicios",
            "ano_letivo": "2026/2027",
        },
    )

    assert response.status_code == 200, response.text
    atual = response.json()
    assert (atual["titulo"], atual["descricao"], atual["categoria"]) == (
        "Resumo revisto",
        "Conteúdo corrigido",
        "exercicios",
    )
    campos_protegidos = (
        "id",
        "origem",
        "estado",
        "uc_id",
        "topico_id",
        "autor_id",
        "publicado_em",
        "versao_atual",
    )
    for campo in campos_protegidos:
        assert atual[campo] == antes[campo]
    assert storage.uploads == uploads_antes

    async with session_factory() as session:
        guardado = await session.get(Material, uuid.UUID(material["id"]))
        assert guardado.ano_letivo_id is not None
        versoes = (await session.scalars(select(VersaoMaterial))).all()
        assert len(versoes) == 1


async def test_patch_parcial_preserva_campos_omitidos(client: AsyncClient, material: dict) -> None:
    response = await atualizar(client, material["id"], {"titulo": "Só título novo"})
    assert response.status_code == 200
    assert response.json()["titulo"] == "Só título novo"
    assert response.json()["descricao"] == material["descricao"]
    assert response.json()["categoria"] == material["categoria"]
    assert response.json()["ano_letivo"] == material["ano_letivo"]


async def test_patch_limpa_descricao_e_ano_letivo_com_null(
    client: AsyncClient, material: dict, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    response = await atualizar(client, material["id"], {"descricao": None, "ano_letivo": None})
    assert response.status_code == 200
    assert response.json()["descricao"] is None
    assert response.json()["ano_letivo"] is None
    async with session_factory() as session:
        guardado = await session.get(Material, uuid.UUID(material["id"]))
        assert guardado.ano_letivo_id is None


@pytest.mark.parametrize(
    "dados",
    [
        {},
        {"titulo": None},
        {"titulo": "  "},
        {"categoria": None},
        {"categoria": "receita"},
        {"ano_letivo": "2026/2028"},
        {"ano_letivo": "2030/2031"},
        {"autor_id": str(AUTOR)},
        {"origem": "elearning"},
        {"publicado_em": "2026-01-01T00:00:00Z"},
        {"uc_id": str(uuid.uuid4())},
        {"topico_id": str(uuid.uuid4())},
    ],
)
async def test_rejeita_patch_vazio_invalido_ou_de_campos_protegidos(
    client: AsyncClient, material: dict, dados: dict
) -> None:
    response = await atualizar(client, material["id"], dados)
    assert response.status_code == 422


async def test_nao_autor_nao_pode_editar_metadados(client: AsyncClient, material: dict) -> None:
    response = await atualizar(client, material["id"], {"titulo": "Alterado"}, h=headers("docente"))
    assert response.status_code == 403
    assert response.json()["detail"] == "Only the author can edit metadata."
    response_admin = await atualizar(
        client, material["id"], {"titulo": "Alterado"}, h=headers("administrador")
    )
    assert response_admin.status_code == 403


async def test_patch_material_removido_inexistente_e_sem_sessao(
    client: AsyncClient,
    material: dict,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        guardado = await session.get(Material, uuid.UUID(material["id"]))
        guardado.estado = EstadoMaterial.REMOVIDO
        await session.commit()
    response = await atualizar(client, material["id"], {"titulo": "Alterado"})
    assert response.status_code == 409
    response = await atualizar(client, str(uuid.uuid4()), {"titulo": "Alterado"})
    assert response.status_code == 404
    response = await atualizar(
        client, material["id"], {"titulo": "Alterado"}, h=headers(autor=None)
    )
    assert response.status_code == 401


async def test_resumo_indica_edicao_sem_expor_autor_id(
    client: AsyncClient, storage: FakeStorage, material: dict, estrutura
) -> None:
    response = await client.get(f"{URL}?topico_id={estrutura['topico']}", headers=headers())
    assert response.status_code == 200
    body = response.json()[0]
    assert body["pode_editar_metadados"] is True
    assert body["pode_sugerir"] is False
    assert "autor_id" not in body
    outro = await client.get(f"{URL}?topico_id={estrutura['topico']}", headers=headers("docente"))
    assert outro.json()[0]["pode_editar_metadados"] is False
    assert outro.json()[0]["pode_sugerir"] is True


async def test_material_elearning_nao_pode_ser_editado_por_metadados(
    client: AsyncClient,
    material: dict,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        guardado = await session.get(Material, uuid.UUID(material["id"]))
        guardado.origem = OrigemMaterial.ELEARNING
        await session.commit()

    update = await atualizar(client, material["id"], {"titulo": "Alterado"})
    assert update.status_code == 403

    outro = await client.get(f"{URL}?topico_id={material['topico_id']}", headers=headers("docente"))
    assert outro.status_code == 200
    resumo = outro.json()[0]
    assert resumo["pode_editar_metadados"] is False
    # US-045 aplica-se a materiais publicados de outro autor, independentemente da origem.
    assert resumo["pode_sugerir"] is True
