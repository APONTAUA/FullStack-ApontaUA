import hashlib
import json
import re
import zipfile
from pathlib import Path

import pytest

from backend.app.modules.materials.formats import (
    LIMITES_OOXML,
    TIPOS_POR_EXTENSAO,
    LimitesOOXML,
    validar_conteudo,
)
from backend.tests.apoio_formatos import _ooxml, formatos_validos, pdf_com_prefixo

FIXTURES = Path(__file__).parent / "fixtures" / "materials"
MANIFEST = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))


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
    from backend.app.modules.materials.formats import MarkdownCodificacaoInvalida

    with pytest.raises(MarkdownCodificacaoInvalida):
        validar_conteudo("notas.md", b"\xff\xfe\x00\x00", "text/markdown")


def test_aceita_markdown_utf8_com_acentos_e_bom() -> None:
    assert validar_conteudo("notas.md", "Introdução à cadeira".encode()) is True
    assert validar_conteudo("notas.md", b"\xef\xbb\xbf" + "Introdução".encode()) is True


def test_mensagem_especifica_para_markdown_nao_utf8() -> None:
    from backend.app.modules.materials.formats import MarkdownCodificacaoInvalida

    with pytest.raises(MarkdownCodificacaoInvalida):
        validar_conteudo("notas.md", "Introdução".encode("latin-1"))


@pytest.mark.parametrize(
    "sufixo",
    [b" \n", b"\x00\x00\n", b" metadados anexados\n"],
)
def test_pdf_valido_tolera_padding_apos_eof(sufixo: bytes) -> None:
    pdf = (FIXTURES / "sample.pdf").read_bytes()
    assert validar_conteudo("ficheiro.pdf", pdf + sufixo) is True


@pytest.mark.parametrize("prefixo", [b"\xef\xbb\xbf", b"comentario\n"])
def test_pdf_valido_com_bom_ou_bytes_antes_do_cabecalho(prefixo: bytes) -> None:
    pdf = (FIXTURES / "sample.pdf").read_bytes()
    assert validar_conteudo("ficheiro.pdf", pdf_com_prefixo(pdf, prefixo)) is True


@pytest.mark.parametrize("prefixo", [b"\xef\xbb\xbf", b"comentario\n"])
def test_pdf_valido_com_startxref_relativo_ao_cabecalho(prefixo: bytes) -> None:
    pdf = (FIXTURES / "sample.pdf").read_bytes()
    com_offsets_absolutos = pdf_com_prefixo(pdf, prefixo)
    # Alguns leitores aceitam preâmbulos mas os offsets continuam relativos a %PDF.
    marcador = re.search(rb"startxref\s+(\d+)", com_offsets_absolutos)
    assert marcador is not None
    deslocamento = len(prefixo)
    com_offsets_relativos = (
        com_offsets_absolutos[: marcador.start(1)]
        + str(int(marcador.group(1)) - deslocamento).encode()
        + com_offsets_absolutos[marcador.end(1) :]
    )
    assert validar_conteudo("ficheiro.pdf", com_offsets_relativos) is True


def test_pdf_com_cabecalho_na_janela_inicial_e_aceite() -> None:
    pdf = (FIXTURES / "sample.pdf").read_bytes()
    assert validar_conteudo("ficheiro.pdf", pdf_com_prefixo(pdf, b" " * 1000)) is True


def test_pdf_com_cabecalho_fora_da_janela_inicial_e_rejeitado() -> None:
    pdf = (FIXTURES / "sample.pdf").read_bytes()
    assert validar_conteudo("ficheiro.pdf", pdf_com_prefixo(pdf, b" " * 1024)) is False


def test_pdf_com_eof_incremental_e_padding_e_aceite() -> None:
    pdf = (FIXTURES / "sample.pdf").read_bytes()
    xref = re.search(rb"startxref\s+(\d+)", pdf)
    assert xref is not None
    incremental = pdf + b"\nstartxref\n" + xref.group(1) + b"\n%%EOF\n\x00padding"
    assert validar_conteudo("ficheiro.pdf", incremental) is True


@pytest.mark.parametrize(
    "conteudo",
    [
        (FIXTURES / "sample.pdf").read_bytes()[:-20],
        re.sub(rb"%%EOF\s*$", b"", (FIXTURES / "sample.pdf").read_bytes()),
        b"%PDF-1.7\n%%EOF",
        b"texto %PDF-1.7 startxref 20 %%EOF",
    ],
)
def test_rejeita_pdf_truncado_sem_eof_ou_apenas_com_assinaturas(conteudo: bytes) -> None:
    assert validar_conteudo("ficheiro.pdf", conteudo) is False


def test_jpeg_convencional_e_com_dados_posteriores_sao_aceites() -> None:
    jpeg = formatos_validos()[8][1]
    assert validar_conteudo("imagem.jpg", jpeg) is True
    assert validar_conteudo("imagem.jpeg", jpeg + b"\x00padding motion photo") is True


@pytest.mark.parametrize(
    "conteudo",
    [
        formatos_validos()[8][1][:-2],
        b"\xff\xd8" + b"dados\xff\xd9" + b"fim",
        b"\xff\xd8\xff\xd9",
    ],
)
def test_rejeita_jpeg_truncado_ou_com_eoi_nao_estrutural(conteudo: bytes) -> None:
    assert validar_conteudo("imagem.jpg", conteudo) is False


def test_rejeita_jpeg_com_extensao_de_outro_formato() -> None:
    assert validar_conteudo("imagem.png", formatos_validos()[8][1]) is False


def test_png_tolera_bytes_apos_iend_sem_alterar_validacao_dos_chunks() -> None:
    png = formatos_validos()[-1][1]
    assert validar_conteudo("imagem.png", png) is True
    assert validar_conteudo("imagem.png", png + b"\x00dados anexados") is True
    assert validar_conteudo("imagem.png", png[:-12]) is False
    assert validar_conteudo("imagem.png", png[:-12] + b"IEND" + b"\x00" * 4) is False


@pytest.mark.parametrize("extensao", sorted(MANIFEST))
def test_ficheiros_representativos_reais_correspondem_ao_manifesto(extensao: str) -> None:
    registo = MANIFEST[extensao]
    conteudo = (FIXTURES / registo["file"]).read_bytes()
    assert len(conteudo) == registo["size_bytes"]
    assert hashlib.sha256(conteudo).hexdigest() == registo["sha256"]
    assert (
        validar_conteudo(f"representativo{extensao}", conteudo, TIPOS_POR_EXTENSAO[extensao])
        is True
    )


def _zip_com_partes(partes: dict[str, bytes], *, compression: int = zipfile.ZIP_DEFLATED) -> bytes:
    from io import BytesIO

    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=compression) as archive:
        for name, data in partes.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def _partes_docx() -> dict[str, bytes]:
    import zipfile
    from io import BytesIO

    with zipfile.ZipFile(BytesIO(_ooxml(".docx"))) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def _docx_com_xml_principal(xml: bytes) -> bytes:
    partes = _partes_docx()
    partes["word/document.xml"] = xml
    return _zip_com_partes(partes)


def test_rejeita_bomba_zip_por_bytes_real_descomprimidos() -> None:
    bomb = _docx_com_xml_principal(
        b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        b"<w:body>" + b"A" * (512 * 1024) + b"</w:body></w:document>"
    )
    limites = LimitesOOXML(
        max_membros=10,
        max_membro_bytes=64 * 1024,
        max_total_bytes=128 * 1024,
        max_razao_compressao=1000,
        max_xml_bytes=32 * 1024,
    )
    assert validar_conteudo("bomba.docx", bomb, limites_ooxml=limites) is False


@pytest.mark.parametrize(
    "xml",
    [
        b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>',
        b'<!DOCTYPE a [<!ENTITY x "boom">]><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>&x;</w:body></w:document>',
        b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>',
    ],
)
def test_rejeita_xml_principal_malformado_ou_sem_body(xml: bytes) -> None:
    assert validar_conteudo("doc.docx", _docx_com_xml_principal(xml)) is False


def test_rejeita_ooxml_sem_parte_obrigatoria() -> None:
    partes = _partes_docx()
    del partes["word/document.xml"]
    assert validar_conteudo("doc.docx", _zip_com_partes(partes)) is False


def test_rejeita_relacao_principal_incompativel_com_extensao() -> None:
    partes = _partes_docx()
    partes["_rels/.rels"] = partes["_rels/.rels"].replace(
        b'Target="word/document.xml"', b'Target="xl/workbook.xml"'
    )
    assert validar_conteudo("doc.docx", _zip_com_partes(partes)) is False


def test_aceita_ooxml_strict_com_namespace_principal_compativel() -> None:
    partes = _partes_docx()
    partes["word/document.xml"] = partes["word/document.xml"].replace(
        b"http://schemas.openxmlformats.org/wordprocessingml/2006/main",
        b"http://purl.oclc.org/ooxml/wordprocessingml/main",
    )
    partes["_rels/.rels"] = partes["_rels/.rels"].replace(
        b"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument",
        b"http://purl.oclc.org/ooxml/officeDocument/relationships/officeDocument",
    )
    assert validar_conteudo("strict.docx", _zip_com_partes(partes)) is True


def test_rejeita_membro_com_crc_invalido() -> None:
    pacote = bytearray(_ooxml(".docx"))
    indice = pacote.find(b"PK\x01\x02")
    assert indice >= 0
    pacote[indice + 16] ^= 0x01  # CRC no diretório central.
    assert validar_conteudo("doc.docx", bytes(pacote)) is False


def test_rejeita_zip_truncado() -> None:
    assert validar_conteudo("doc.docx", _ooxml(".docx")[:-12]) is False


def test_rejeita_entradas_duplicadas_incluindo_variacao_de_caixa() -> None:
    partes = _partes_docx()
    partes["WORD/DOCUMENT.XML"] = partes["word/document.xml"]
    assert validar_conteudo("doc.docx", _zip_com_partes(partes)) is False


@pytest.mark.parametrize("nome", ["../escape.xml", "/absolute.xml", "folder\\escape.xml"])
def test_rejeita_caminhos_de_membros_invalidos(nome: str) -> None:
    partes = _partes_docx()
    partes[nome] = b"x"
    assert validar_conteudo("doc.docx", _zip_com_partes(partes)) is False


@pytest.mark.parametrize("membro", ["[Content_Types].xml", "_rels/.rels"])
def test_rejeita_xml_obrigatorio_malformado(membro: str) -> None:
    partes = _partes_docx()
    partes[membro] = b"<broken"
    assert validar_conteudo("doc.docx", _zip_com_partes(partes)) is False


def test_rejeita_membro_com_flag_de_encriptacao() -> None:
    pacote = bytearray(_ooxml(".docx"))
    central = pacote.find(b"PK\x01\x02")
    local = pacote.find(b"PK\x03\x04")
    pacote[central + 8] |= 0x01
    pacote[local + 6] |= 0x01
    assert validar_conteudo("doc.docx", bytes(pacote)) is False


def test_rejeita_metodo_de_compressao_nao_suportado() -> None:
    pacote = bytearray(_ooxml(".docx"))
    central = pacote.find(b"PK\x01\x02")
    local = pacote.find(b"PK\x03\x04")
    pacote[central + 10 : central + 12] = (12).to_bytes(2, "little")
    pacote[local + 8 : local + 10] = (12).to_bytes(2, "little")
    assert validar_conteudo("doc.docx", bytes(pacote)) is False


@pytest.mark.parametrize(
    "limites",
    [
        LimitesOOXML(max_membros=2),
        LimitesOOXML(max_membro_bytes=16),
        LimitesOOXML(max_total_bytes=64),
        LimitesOOXML(max_razao_compressao=1),
    ],
)
def test_aplica_limites_de_membros_total_e_razao(limites: LimitesOOXML) -> None:
    assert validar_conteudo("doc.docx", _ooxml(".docx"), limites_ooxml=limites) is False


def test_pacote_legitimo_proximo_dos_limites_configurados_e_aceite() -> None:
    pacote = _ooxml(".docx")
    with zipfile.ZipFile(__import__("io").BytesIO(pacote)) as archive:
        membros = archive.infolist()
        limite = LimitesOOXML(
            max_membros=len(membros),
            max_membro_bytes=max(item.file_size for item in membros),
            max_total_bytes=sum(item.file_size for item in membros),
            max_razao_compressao=1000,
            max_xml_bytes=max(item.file_size for item in membros),
        )
    assert validar_conteudo("doc.docx", pacote, limites_ooxml=limite) is True


@pytest.mark.parametrize(
    ("fixture", "extensao"),
    [("sample.doc", ".xls"), ("sample.xls", ".ppt"), ("sample.ppt", ".doc")],
)
def test_distancia_os_formatos_office_binarios(fixture: str, extensao: str) -> None:
    assert validar_conteudo(f"ficheiro{extensao}", (FIXTURES / fixture).read_bytes()) is False


def test_aceita_extensao_maiuscula_e_mime_generico() -> None:
    pdf = (FIXTURES / "sample.pdf").read_bytes()
    assert validar_conteudo("TEXTO.PDF", pdf, "application/octet-stream") is True


def test_rejeita_pdf_com_xref_ou_png_com_conteudo_corrompido() -> None:
    pdf = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF"
    assert validar_conteudo("falso.pdf", pdf) is False
    png = bytearray((FIXTURES / "sample.png").read_bytes())
    png[-8] ^= 0x01
    assert validar_conteudo("falso.png", bytes(png)) is False


def test_limites_padrao_sao_explicitos_e_compativeis_com_upload() -> None:
    assert LIMITES_OOXML.max_membros == 4096
    assert LIMITES_OOXML.max_membro_bytes == 32 * 1024 * 1024
    assert LIMITES_OOXML.max_total_bytes == 128 * 1024 * 1024
