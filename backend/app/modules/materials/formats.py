"""Extensões, tipos MIME e validação estrutural dos ficheiros académicos (US-024)."""

from __future__ import annotations

import io
import re
import struct
import zipfile
import zlib
from pathlib import PurePath
from xml.etree import ElementTree

import olefile
from olefile.olefile import OleFileError

TIPOS_POR_EXTENSAO: dict[str, str] = {
    ".pdf": "application/pdf",
    ".md": "text/markdown",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".ppt": "application/vnd.ms-powerpoint",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}

NOME_MAX_LENGTH = 255

_MIMES_ACEITES: dict[str, frozenset[str]] = {
    ".pdf": frozenset({"application/pdf", "application/x-pdf"}),
    ".md": frozenset({"text/markdown", "text/x-markdown", "text/plain"}),
    ".doc": frozenset({"application/msword", "application/x-ole-storage"}),
    ".docx": frozenset({
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
    }),
    ".xls": frozenset({"application/vnd.ms-excel", "application/x-ole-storage"}),
    ".xlsx": frozenset({
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/zip",
    }),
    ".ppt": frozenset({"application/vnd.ms-powerpoint", "application/x-ole-storage"}),
    ".pptx": frozenset({
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/zip",
    }),
    ".jpg": frozenset({"image/jpeg", "image/pjpeg"}),
    ".jpeg": frozenset({"image/jpeg", "image/pjpeg"}),
    ".png": frozenset({"image/png"}),
}
_MIMES_GENERICOS = frozenset({"", "application/octet-stream", "binary/octet-stream"})

_OOXML: dict[str, tuple[str, str]] = {
    ".docx": (
        "word/document.xml",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
    ),
    ".xlsx": (
        "xl/workbook.xml",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
    ),
    ".pptx": (
        "ppt/presentation.xml",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml",
    ),
}


def nome_seguro(nome_original: str | None) -> str:
    """Só o nome do ficheiro, sem pastas, e com o tamanho que cabe na base de dados."""
    nome = PurePath((nome_original or "").replace("\\", "/")).name.strip()
    if len(nome) <= NOME_MAX_LENGTH:
        return nome
    sufixo = PurePath(nome).suffix[:20]
    return nome[: NOME_MAX_LENGTH - len(sufixo)] + sufixo


def tipo_do_ficheiro(nome: str) -> str | None:
    """Tipo MIME canónico determinado pela extensão, nunca pelo valor enviado pelo browser."""
    return TIPOS_POR_EXTENSAO.get(PurePath(nome).suffix.lower())


def validar_conteudo(nome: str, conteudo: bytes, mime_cliente: str | None = None) -> bool:
    """Confirma que o conteúdo corresponde à extensão e, se específico, ao MIME declarado.

    A validação é estrutural e proporcional ao formato. Não descodifica documentos completos,
    não executa macros e não é uma verificação antivírus. Os bytes aceites são guardados sem
    transformação.
    """
    extensao = PurePath(nome).suffix.lower()
    if extensao not in TIPOS_POR_EXTENSAO or not conteudo:
        return False

    mime = (mime_cliente or "").split(";", maxsplit=1)[0].strip().lower()
    if mime not in _MIMES_GENERICOS and mime not in _MIMES_ACEITES[extensao]:
        return False

    validadores = {
        ".pdf": _pdf_valido,
        ".md": _markdown_valido,
        ".doc": _ole_word_valido,
        ".docx": _ooxml_valido,
        ".xls": _ole_excel_valido,
        ".xlsx": _ooxml_valido,
        ".ppt": _ole_powerpoint_valido,
        ".pptx": _ooxml_valido,
        ".jpg": _jpeg_valido,
        ".jpeg": _jpeg_valido,
        ".png": _png_valido,
    }
    try:
        return validadores[extensao](conteudo, extensao)
    except (OSError, ValueError, struct.error, zipfile.BadZipFile, ElementTree.ParseError):
        return False


def _pdf_valido(conteudo: bytes, _extensao: str) -> bool:
    cabecalho = re.match(rb"%PDF-(?:1\.[0-7]|2\.0)(?:\r?\n|\s)", conteudo[:32])
    return bool(cabecalho and b"%%EOF" in conteudo[-1024:] and conteudo.rstrip().endswith(b"%%EOF"))


def _markdown_valido(conteudo: bytes, _extensao: str) -> bool:
    try:
        texto = conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        return False
    return "\x00" not in texto and all(ord(char) >= 32 or char in "\t\r\n" for char in texto)


def _ole_streams(conteudo: bytes) -> tuple[olefile.OleFileIO, dict[str, list[str]]]:
    ole = olefile.OleFileIO(
        io.BytesIO(conteudo),
        raise_defects=olefile.DEFECT_INCORRECT,
        write_mode=False,
    )
    streams = {
        "/".join(part).casefold(): part for part in ole.listdir(streams=True, storages=False)
    }
    return ole, streams


def _ole_word_valido(conteudo: bytes, _extensao: str) -> bool:
    try:
        ole, streams = _ole_streams(conteudo)
        with ole:
            word = streams.get("worddocument")
            tables = (streams.get("0table"), streams.get("1table"))
            if word is None or not any(table is not None for table in tables):
                return False
            fib = ole.openstream(word).read(32)
            if len(fib) < 32 or fib[:2] != b"\xec\xa5":
                return False
            version = struct.unpack_from("<H", fib, 2)[0]
            return 0x0065 <= version <= 0x0112
    except (OSError, TypeError, OleFileError, struct.error):
        return False


def _ole_excel_valido(conteudo: bytes, _extensao: str) -> bool:
    try:
        ole, streams = _ole_streams(conteudo)
        with ole:
            workbook = streams.get("workbook") or streams.get("book")
            if workbook is None:
                return False
            bof = ole.openstream(workbook).read(8)
            if len(bof) < 8:
                return False
            record, length = struct.unpack_from("<HH", bof)
            version, substream = struct.unpack_from("<HH", bof, 4)
            return (
                record in {0x0009, 0x0209, 0x0409, 0x0809}
                and 4 <= length <= ole.get_size(workbook) - 4
                and version in {0x0200, 0x0300, 0x0400, 0x0500, 0x0600}
                and substream == 0x0005
            )
    except (OSError, TypeError, OleFileError, struct.error):
        return False


def _ole_powerpoint_valido(conteudo: bytes, _extensao: str) -> bool:
    try:
        ole, streams = _ole_streams(conteudo)
        with ole:
            document = streams.get("powerpoint document")
            if document is None or "current user" not in streams:
                return False
            record = ole.openstream(document).read(8)
            if len(record) < 8:
                return False
            version_instance, record_type, length = struct.unpack("<HHI", record)
            return (
                version_instance & 0x000F == 0x000F
                and record_type == 1000  # DocumentContainer
                and 0 < length <= ole.get_size(document) - 8
            )
    except (OSError, TypeError, OleFileError, struct.error):
        return False


def _ooxml_valido(conteudo: bytes, extensao: str) -> bool:
    main_part, main_content_type = _OOXML[extensao]
    with zipfile.ZipFile(io.BytesIO(conteudo)) as package:
        entries = package.infolist()
        names = [entry.filename for entry in entries]
        if len(names) != len(set(names)) or len(names) > 10_000:
            return False
        by_name = {entry.filename: entry for entry in entries}
        required = {"[Content_Types].xml", "_rels/.rels", main_part}
        if not required.issubset(by_name):
            return False
        if any(by_name[name].flag_bits & 0x1 for name in required):
            return False
        if by_name["[Content_Types].xml"].file_size > 256 * 1024:
            return False
        if by_name[main_part].file_size == 0:
            return False

        content_types = package.read("[Content_Types].xml")
        upper = content_types.upper()
        if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
            return False
        root = ElementTree.fromstring(content_types)
        namespace = "{http://schemas.openxmlformats.org/package/2006/content-types}"
        if root.tag != f"{namespace}Types":
            return False
        declaration = next(
            (
                node
                for node in root.findall(f"{namespace}Override")
                if node.attrib.get("PartName") == f"/{main_part}"
            ),
            None,
        )
        if declaration is None or declaration.attrib.get("ContentType") != main_content_type:
            return False
        with package.open(main_part) as main_xml:
            prefix = main_xml.read(256).lstrip(b"\xef\xbb\xbf \t\r\n")
        return prefix.startswith(b"<")


def _jpeg_valido(conteudo: bytes, _extensao: str) -> bool:
    if (
        len(conteudo) < 16
        or not conteudo.startswith(b"\xff\xd8")
        or not conteudo.endswith(b"\xff\xd9")
    ):
        return False

    cursor = 2
    encontrou_frame = False
    while cursor < len(conteudo) - 2:
        if conteudo[cursor] != 0xFF:
            return False
        while cursor < len(conteudo) and conteudo[cursor] == 0xFF:
            cursor += 1
        if cursor >= len(conteudo):
            return False
        marker = conteudo[cursor]
        cursor += 1
        if marker in {0xD8, 0xD9}:
            return False
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            continue
        if cursor + 2 > len(conteudo):
            return False
        tamanho = int.from_bytes(conteudo[cursor : cursor + 2], "big")
        if tamanho < 2 or cursor + tamanho > len(conteudo):
            return False
        if marker in {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}:
            if tamanho < 8:
                return False
            altura = int.from_bytes(conteudo[cursor + 3 : cursor + 5], "big")
            largura = int.from_bytes(conteudo[cursor + 5 : cursor + 7], "big")
            componentes = conteudo[cursor + 7]
            if not largura or not altura or componentes == 0 or tamanho < 8 + 3 * componentes:
                return False
            encontrou_frame = True
        cursor += tamanho
        if marker == 0xDA:
            # A estrutura do scan é delimitada pelo segmento SOS e pelo marcador EOI final.
            return encontrou_frame and cursor < len(conteudo) - 2
    return False


def _png_valido(conteudo: bytes, _extensao: str) -> bool:
    assinatura = b"\x89PNG\r\n\x1a\n"
    if not conteudo.startswith(assinatura):
        return False
    cursor = len(assinatura)
    encontrou_ihdr = False
    encontrou_idat = False
    while cursor + 12 <= len(conteudo):
        tamanho = struct.unpack_from(">I", conteudo, cursor)[0]
        fim = cursor + 12 + tamanho
        if fim > len(conteudo):
            return False
        tipo = conteudo[cursor + 4 : cursor + 8]
        dados = conteudo[cursor + 8 : cursor + 8 + tamanho]
        crc = struct.unpack_from(">I", conteudo, cursor + 8 + tamanho)[0]
        if zlib.crc32(tipo + dados) & 0xFFFFFFFF != crc:
            return False
        if not encontrou_ihdr:
            if tipo != b"IHDR" or tamanho != 13:
                return False
            largura, altura = struct.unpack_from(">II", dados)
            if (
                not largura
                or not altura
                or dados[10] != 0
                or dados[11] != 0
                or dados[12] not in {0, 1}
            ):
                return False
            encontrou_ihdr = True
        elif tipo == b"IHDR":
            return False
        if tipo == b"IDAT":
            encontrou_idat = encontrou_idat or tamanho > 0
        if tipo == b"IEND":
            return tamanho == 0 and encontrou_ihdr and encontrou_idat and fim == len(conteudo)
        cursor = fim
    return False
