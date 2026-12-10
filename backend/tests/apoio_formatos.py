"""Ficheiros pequenos e estruturais usados nos testes da US-024."""

from __future__ import annotations

import re
import struct
import zipfile
import zlib
from io import BytesIO

from backend.app.modules.materials.formats import TIPOS_POR_EXTENSAO

_FREE = 0xFFFFFFFF
_END = 0xFFFFFFFE
_FAT = 0xFFFFFFFD


def _ole_legacy(streams: dict[str, bytes]) -> bytes:
    """Cria uma amostra CFB pequena com os nomes e os cabeçalhos de cada Office antigo."""
    nomes = sorted(streams, key=str.casefold)
    mini_stream = bytearray()
    mini_fat = [_FREE] * 128
    mini_ids: dict[str, int] = {}
    for index, nome in enumerate(nomes):
        dados = streams[nome]
        if len(dados) > 64:
            raise ValueError("As amostras CFB usam streams de, no máximo, 64 bytes")
        mini_ids[nome] = index
        mini_stream.extend(dados.ljust(64, b"\x00"))
        mini_fat[index] = _END

    diretorio = bytearray(512)
    entradas: dict[str, int] = {}

    def entrada(indice: int, nome: str, tipo: int, inicio: int, tamanho: int) -> bytearray:
        item = bytearray(128)
        nome_bytes = (nome + "\x00").encode("utf-16le")
        item[: len(nome_bytes)] = nome_bytes
        struct.pack_into("<H", item, 64, len(nome_bytes))
        item[66] = tipo
        item[67] = 1
        struct.pack_into("<III", item, 68, _FREE, _FREE, _FREE)
        struct.pack_into("<I", item, 116, inicio)
        struct.pack_into("<Q", item, 120, tamanho)
        diretorio[indice * 128 : (indice + 1) * 128] = item
        return item

    entrada(0, "Root Entry", 5, 2, len(mini_stream))
    for indice, nome in enumerate(nomes, start=1):
        entradas[nome] = indice
        entrada(indice, nome, 2, mini_ids[nome], len(streams[nome]))

    def montar_arvore(ids: list[int]) -> int:
        if not ids:
            return _FREE
        meio = len(ids) // 2
        atual = ids[meio]
        esquerda = montar_arvore(ids[:meio])
        direita = montar_arvore(ids[meio + 1 :])
        inicio = atual * 128
        struct.pack_into("<I", diretorio, inicio + 68, esquerda)
        struct.pack_into("<I", diretorio, inicio + 72, direita)
        return atual

    nomes_ordenados = sorted(nomes, key=str.casefold)
    filho = montar_arvore([entradas[nome] for nome in nomes_ordenados])
    struct.pack_into("<I", diretorio, 76, filho)

    fat = [_FREE] * 128
    fat[0] = _END  # setor de diretório
    fat[1] = _FAT  # a própria FAT
    fat[2] = _END  # mini-stream do Root Entry
    fat[3] = _END  # mini-FAT

    header = bytearray(512)
    header[:8] = bytes.fromhex("D0CF11E0A1B11AE1")
    struct.pack_into("<HHHHH", header, 24, 0x003E, 3, 0xFFFE, 9, 6)
    struct.pack_into("<I", header, 40, 0)  # directory sectors, CFB v3
    struct.pack_into("<I", header, 44, 1)  # FAT sectors
    struct.pack_into("<I", header, 48, 0)  # first directory sector
    struct.pack_into("<I", header, 56, 4096)  # mini-stream cutoff
    struct.pack_into("<II", header, 60, 3, 1)  # first mini-FAT sector and count
    struct.pack_into("<II", header, 68, _END, 0)  # no DIFAT chain
    difat = [_FREE] * 109
    difat[0] = 1
    struct.pack_into("<109I", header, 76, *difat)
    setores = (
        header
        + diretorio
        + struct.pack("<128I", *fat)
        + mini_stream.ljust(512, b"\x00")
        + struct.pack("<128I", *mini_fat)
    )
    return bytes(setores)


def _chunk(tipo: bytes, dados: bytes) -> bytes:
    return (
        struct.pack(">I", len(dados))
        + tipo
        + dados
        + struct.pack(">I", zlib.crc32(tipo + dados) & 0xFFFFFFFF)
    )


def _png() -> bytes:
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00\xff\x00\x00")
    return (
        b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")
    )


def _jpeg() -> bytes:
    def segmento(marcador: int, dados: bytes) -> bytes:
        return b"\xff" + bytes([marcador]) + struct.pack(">H", len(dados) + 2) + dados

    app0 = segmento(0xE0, b"JFIF\x00" + b"\x00" * 9)
    sof0 = segmento(0xC0, b"\x08\x00\x01\x00\x01\x01\x01\x11\x00")
    sos = segmento(0xDA, b"\x01\x01\x00\x00\x3f\x00")
    return b"\xff\xd8" + app0 + sof0 + sos + b"\x00\xff\x00\xff\xd9"


def _ooxml(extensao: str) -> bytes:
    from backend.app.modules.materials.formats import _OOXML

    parte, content_type = _OOXML[extensao]
    xml_tipos = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        f'<Override PartName="/{parte}" ContentType="{content_type}"/>'
        "</Types>"
    )
    namespace = {
        ".docx": (
            "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
            "document",
            "body",
        ),
        ".xlsx": (
            "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
            "workbook",
            "sheets",
        ),
        ".pptx": (
            "http://schemas.openxmlformats.org/presentationml/2006/main",
            "presentation",
            "sldIdLst",
        ),
    }[extensao]
    ns, root, child = namespace
    xml_parte = f'<{root} xmlns="{ns}"><{child}/></{root}>'
    xml_rels = (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        f'Target="{parte}"/></Relationships>'
    )
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as pacote:
        pacote.writestr("[Content_Types].xml", xml_tipos)
        pacote.writestr("_rels/.rels", xml_rels)
        pacote.writestr(parte, xml_parte)
    return buffer.getvalue()


def pdf_valido() -> bytes:
    """PDF estruturalmente válido e pequeno, com tabela xref e texto extraível."""
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length 39 >>\nstream\nBT /F1 12 Tf 50 700 Td (ApontaUA test) Tj ET\nendstream",
    ]
    resultado = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for indice, objeto in enumerate(objetos, start=1):
        offsets.append(len(resultado))
        resultado.extend(f"{indice} 0 obj\n".encode() + objeto + b"\nendobj\n")
    xref = len(resultado)
    resultado.extend(f"xref\n0 {len(offsets)}\n".encode())
    resultado.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        resultado.extend(f"{offset:010} 00000 n \n".encode())
    resultado.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(resultado)


def pdf_com_prefixo(conteudo: bytes, prefixo: bytes) -> bytes:
    """Adiciona bytes antes do cabeçalho e ajusta os offsets absolutos do xref clássico."""
    deslocamento = len(prefixo)
    ajustado = re.sub(
        rb"(?m)^(\d{10})(\s+\d{5}\s+n\s*)$",
        lambda match: f"{int(match.group(1)) + deslocamento:010d}".encode()
        + match.group(2),
        conteudo,
    )
    marcador = re.search(rb"startxref\s+(\d+)", ajustado)
    if marcador is None:
        raise ValueError("PDF de teste sem startxref")
    ajustado = (
        ajustado[: marcador.start(1)]
        + str(int(marcador.group(1)) + deslocamento).encode()
        + ajustado[marcador.end(1) :]
    )
    return prefixo + ajustado


def formatos_validos() -> list[tuple[str, bytes, str]]:
    """Amostras representativas de todos os formatos suportados, com MIME declarado."""
    doc = _ole_legacy({"WordDocument": b"\xec\xa5\xc1\x00" + b"\x00" * 60, "0Table": b"t" * 64})
    xls = _ole_legacy({"Workbook": struct.pack("<HHHH", 0x0809, 4, 0x0600, 0x0005) + b"\x00" * 56})
    ppt = _ole_legacy(
        {
            "PowerPoint Document": struct.pack("<HHI", 0x000F, 1000, 4) + b"\x00" * 56,
            "Current User": b"\x00" * 64,
        }
    )
    pdf = pdf_valido()
    conteudos = {
        ".pdf": pdf,
        ".md": b"# ApontaUA\n\nTexto Markdown de teste.\n",
        ".doc": doc,
        ".docx": _ooxml(".docx"),
        ".xls": xls,
        ".xlsx": _ooxml(".xlsx"),
        ".ppt": ppt,
        ".pptx": _ooxml(".pptx"),
        ".jpg": _jpeg(),
        ".jpeg": _jpeg(),
        ".png": _png(),
    }
    return [(f"exemplo{ext}", data, TIPOS_POR_EXTENSAO[ext]) for ext, data in conteudos.items()]
