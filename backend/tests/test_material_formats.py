import pytest

from backend.app.modules.materials.formats import TIPOS_POR_EXTENSAO, validar_conteudo
from backend.tests.apoio_formatos import formatos_validos


@pytest.mark.parametrize(("nome", "conteudo", "mime"), formatos_validos())
def test_aceita_estruturas_representativas_de_todos_os_formatos(nome, conteudo, mime) -> None:
    assert validar_conteudo(nome, conteudo, mime) is True


@pytest.mark.parametrize("extensao", sorted(TIPOS_POR_EXTENSAO))
def test_rejeita_conteudo_truncado_ou_aleatorio(extensao: str) -> None:
    conteudo = "texto\x00inválido".encode() if extensao == ".md" else b"conteudo sem estrutura"
    assert validar_conteudo(f"ficheiro{extensao}", conteudo, "application/octet-stream") is False


def test_rejeita_mime_incompativel_com_extensao() -> None:
    nome, conteudo, _mime = formatos_validos()[0]
    assert validar_conteudo(nome, conteudo, "image/png") is False


@pytest.mark.parametrize(
    ("nome", "conteudo"),
    [
        ("foto.png", formatos_validos()[8][1]),  # JPEG apresentado como PNG.
        ("documento.docx", formatos_validos()[5][1]),  # XLSX apresentado como DOCX.
        ("folha.xlsx", formatos_validos()[3][1]),  # DOCX apresentado como XLSX.
        ("ficheiro.pdf", b"%PDF-1.7\nsem marcador EOF"),
        ("imagem.jpg", b"\xff\xd8\xff\xd9"),
    ],
)
def test_rejeita_conteudo_de_outro_formato_ou_incompleto(nome: str, conteudo: bytes) -> None:
    assert validar_conteudo(nome, conteudo, "application/octet-stream") is False


def test_rejeita_png_com_crc_invalido() -> None:
    _nome, png, mime = formatos_validos()[-1]
    corrompido = png[:-5] + bytes([png[-5] ^ 0x01]) + png[-4:]
    assert validar_conteudo("imagem.png", corrompido, mime) is False


def test_rejeita_markdown_binario() -> None:
    assert validar_conteudo("notas.md", b"\xff\xfe\x00\x00", "text/markdown") is False
