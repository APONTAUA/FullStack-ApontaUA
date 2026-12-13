"""Extensões, tipos MIME e validação estrutural dos ficheiros académicos (US-024)."""

from __future__ import annotations

import io
import re
import struct
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import PurePath, PurePosixPath

import olefile
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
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
    ".docx": frozenset(
        {
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/zip",
        }
    ),
    ".xls": frozenset({"application/vnd.ms-excel", "application/x-ole-storage"}),
    ".xlsx": frozenset(
        {
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "application/zip",
        }
    ),
    ".ppt": frozenset({"application/vnd.ms-powerpoint", "application/x-ole-storage"}),
    ".pptx": frozenset(
        {
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "application/zip",
        }
    ),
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

_OOXML_MAIN_NAMESPACES: dict[str, tuple[str, ...]] = {
    ".docx": (
        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}",
        "{http://purl.oclc.org/ooxml/wordprocessingml/main}",
    ),
    ".xlsx": (
        "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}",
        "{http://purl.oclc.org/ooxml/spreadsheetml/main}",
    ),
    ".pptx": (
        "{http://schemas.openxmlformats.org/presentationml/2006/main}",
        "{http://purl.oclc.org/ooxml/presentationml/main}",
    ),
}


@dataclass(frozen=True, slots=True)
class LimitesOOXML:
    """Limites de inspeção para pacotes Office XML, independentes do limite HTTP de upload.

    128 MiB no total e 32 MiB por membro permitem documentos académicos comuns e deixam
    margem sobre o limite de upload de 25 MiB. A razão 1000:1 é um limite suplementar;
    os limites absolutos continuam a ser aplicados aos bytes realmente descomprimidos.
    """

    max_membros: int = 4096
    max_membro_bytes: int = 32 * 1024 * 1024
    max_total_bytes: int = 128 * 1024 * 1024
    max_razao_compressao: int = 1000
    max_xml_bytes: int = 8 * 1024 * 1024
    tamanho_bloco: int = 64 * 1024


LIMITES_OOXML = LimitesOOXML()


class MarkdownCodificacaoInvalida(ValueError):
    """O ficheiro Markdown não contém texto UTF-8 válido."""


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


def validar_conteudo(
    nome: str,
    conteudo: bytes,
    mime_cliente: str | None = None,
    *,
    limites_ooxml: LimitesOOXML = LIMITES_OOXML,
) -> bool:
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
        if extensao in _OOXML:
            return _ooxml_valido(conteudo, extensao, limites_ooxml)
        return validadores[extensao](conteudo, extensao)
    except MarkdownCodificacaoInvalida:
        raise
    except (
        OSError,
        ValueError,
        RuntimeError,
        struct.error,
        zipfile.BadZipFile,
        ElementTree.ParseError,
        DefusedXmlException,
        zlib.error,
    ):
        return False


def _pdf_valido(conteudo: bytes, _extensao: str) -> bool:
    """Validação estrutural básica, tolerante a preâmbulo e bytes posteriores ao EOF.

    A posição do cabeçalho é limitada aos primeiros 1024 bytes e só é aceite um EOF
    acompanhado por startxref que aponte para uma tabela ou stream xref estruturalmente
    plausível. Os bytes originais nunca são normalizados.
    """
    janela_inicio = conteudo[:1024]
    cabecalho = re.search(rb"%PDF-(?:1\.[0-7]|2\.0)(?:\r?\n|\s)", janela_inicio)
    if cabecalho is None:
        return False
    inicio_janela_final = max(0, len(conteudo) - 1024)
    eof_candidates = list(re.finditer(rb"%%EOF", conteudo[inicio_janela_final:]))
    if not eof_candidates:
        return False
    for candidato in reversed(eof_candidates):
        final = inicio_janela_final + candidato.start()
        correspondencia = re.search(rb"startxref\s+(\d+)\s*$", conteudo[:final].rstrip())
        if correspondencia is None:
            continue
        offset_declarado = int(correspondencia.group(1))
        # Leitores tolerantes aceitam PDFs cujo startxref é relativo ao cabeçalho
        # %PDF, apesar de existir um preâmbulo. Primeiro tentamos a posição absoluta
        # definida pelo formato; depois a posição relativa usada por esses ficheiros.
        offsets = dict.fromkeys((offset_declarado, offset_declarado + cabecalho.start()))
        for offset in offsets:
            if offset < cabecalho.start() or offset >= final:
                continue
            marcador = conteudo[offset : offset + 64].lstrip()
            if marcador.startswith(b"xref"):
                if (
                    b"trailer" in conteudo[offset : correspondencia.start()]
                    and b"/Root" in conteudo[offset : correspondencia.start()]
                ):
                    return True
                continue
            objeto_xref = re.match(rb"\d+\s+\d+\s+obj\b", marcador)
            if objeto_xref and re.search(
                rb"/Type\s*/XRef", conteudo[offset : min(final, offset + 8192)]
            ):
                return True
    return False


def _markdown_valido(conteudo: bytes, _extensao: str) -> bool:
    try:
        texto = conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise MarkdownCodificacaoInvalida from None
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


def _ooxml_valido(conteudo: bytes, extensao: str, limites: LimitesOOXML = LIMITES_OOXML) -> bool:
    """Valida estrutura e partes principais; não é antivírus nem validador integral OOXML."""
    main_part, main_content_type = _OOXML[extensao]
    fim_zip = _fim_diretorio_central(conteudo, limites.max_membros)
    if fim_zip is None:
        return False

    partes_xml: dict[str, bytes] = {}
    vistos: set[str] = set()
    total_declarado = 0
    with zipfile.ZipFile(io.BytesIO(conteudo)) as package:
        entries = package.infolist()
        if not entries or len(entries) > limites.max_membros:
            return False
        by_name: dict[str, zipfile.ZipInfo] = {}
        for entry in entries:
            nome = entry.filename
            canonico = nome.casefold()
            caminho = PurePosixPath(nome)
            if (
                not nome
                or "\\" in nome
                or "\x00" in nome
                or nome.startswith("/")
                or ":" in nome
                or any(parte in {"", ".", ".."} for parte in caminho.parts[:-1])
                or canonico in vistos
                or entry.flag_bits & 0x1
                or entry.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
                or entry.file_size > limites.max_membro_bytes
                or entry.file_size < 0
                or entry.compress_size < 0
            ):
                return False
            modo = (entry.external_attr >> 16) & 0xF000
            if modo == 0xA000:  # symlink no formato Unix
                return False
            if (
                entry.file_size
                and entry.file_size / max(entry.compress_size, 1) > limites.max_razao_compressao
            ):
                return False
            total_declarado += entry.file_size
            if total_declarado > limites.max_total_bytes:
                return False
            vistos.add(canonico)
            by_name[nome] = entry

        required = {"[Content_Types].xml", "_rels/.rels", main_part}
        if not required.issubset(by_name):
            return False

        # Validar cada membro por streaming de bytes comprimidos, sem extração. A contagem,
        # CRC e tamanho observado são comparados com o diretório central, não apenas aceites.
        intervalos: list[tuple[int, int]] = []
        total_real = 0
        partes_necessarias = required
        for entry in entries:
            inicio, dados_inicio, dados_fim, fim_registo = _dados_membro(conteudo, entry, fim_zip)
            intervalo = (inicio, fim_registo)
            if any(
                inicio < antigo_fim and antigo_inicio < fim_registo
                for antigo_inicio, antigo_fim in intervalos
            ):
                return False
            intervalos.append(intervalo)
            capturado = bytearray() if entry.filename in partes_necessarias else None
            tamanho_real, _crc, total_real = _validar_membro_zip(
                conteudo, entry, dados_inicio, dados_fim, capturado, total_real, limites
            )
            if tamanho_real != entry.file_size or total_real > limites.max_total_bytes:
                return False
            if capturado is not None:
                partes_xml[entry.filename] = bytes(capturado)

    if any(nome not in partes_xml for nome in required):
        return False
    namespace_tipos = "{http://schemas.openxmlformats.org/package/2006/content-types}"
    namespace_rels = "{http://schemas.openxmlformats.org/package/2006/relationships}"
    office_relationship_types = {
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument",
        "http://purl.oclc.org/ooxml/officeDocument/relationships/officeDocument",
    }
    root_name, child_name = {
        ".docx": ("document", "body"),
        ".xlsx": ("workbook", "sheets"),
        ".pptx": ("presentation", "sldIdLst"),
    }[extensao]

    content_root = ElementTree.fromstring(
        partes_xml["[Content_Types].xml"],
        forbid_dtd=True,
        forbid_entities=True,
        forbid_external=True,
    )
    if content_root.tag != f"{namespace_tipos}Types":
        return False
    declaration = next(
        (
            node
            for node in content_root.findall(f"{namespace_tipos}Override")
            if node.attrib.get("PartName") == f"/{main_part}"
        ),
        None,
    )
    if declaration is None or declaration.attrib.get("ContentType") != main_content_type:
        return False

    rels_root = ElementTree.fromstring(
        partes_xml["_rels/.rels"],
        forbid_dtd=True,
        forbid_entities=True,
        forbid_external=True,
    )
    if rels_root.tag != f"{namespace_rels}Relationships":
        return False
    office_rels = [
        node
        for node in rels_root.findall(f"{namespace_rels}Relationship")
        if node.attrib.get("Type") in office_relationship_types
    ]
    if len(office_rels) != 1 or office_rels[0].attrib.get("TargetMode", "Internal") != "Internal":
        return False
    destino = office_rels[0].attrib.get("Target", "")
    if destino.startswith("/"):
        destino = destino[1:]
    if str(PurePosixPath(destino)) != main_part or ".." in PurePosixPath(destino).parts:
        return False

    main_root = ElementTree.fromstring(
        partes_xml[main_part],
        forbid_dtd=True,
        forbid_entities=True,
        forbid_external=True,
    )
    return any(
        main_root.tag == f"{namespace}{root_name}"
        and main_root.find(f"{namespace}{child_name}") is not None
        for namespace in _OOXML_MAIN_NAMESPACES[extensao]
    )


def _fim_diretorio_central(conteudo: bytes, max_membros: int) -> int | None:
    assinatura = b"PK\x05\x06"
    inicio = max(0, len(conteudo) - (22 + 65535))
    offset = conteudo.rfind(assinatura, inicio)
    if offset < 0 or offset + 22 > len(conteudo):
        return None
    disco, disco_central, neste_disco, total, tamanho_cd, inicio_cd, comentario = (
        struct.unpack_from("<HHHHIIH", conteudo, offset + 4)
    )
    if (
        offset + 22 + comentario != len(conteudo)
        or disco != 0
        or disco_central != 0
        or neste_disco != total
    ):
        return None
    if total == 0xFFFF or tamanho_cd == 0xFFFFFFFF or inicio_cd == 0xFFFFFFFF:
        locator = offset - 20
        if locator < 0 or conteudo[locator : locator + 4] != b"PK\x06\x07":
            return None
        disco_zip64, offset_zip64, discos = struct.unpack_from("<IQI", conteudo, locator + 4)
        if disco_zip64 != 0 or discos != 1 or offset_zip64 + 56 > len(conteudo):
            return None
        if conteudo[offset_zip64 : offset_zip64 + 4] != b"PK\x06\x06":
            return None
        disco, disco_central, neste_disco, total = struct.unpack_from(
            "<IIQQ", conteudo, offset_zip64 + 16
        )
        tamanho_cd, inicio_cd = struct.unpack_from("<QQ", conteudo, offset_zip64 + 40)
        if disco != 0 or disco_central != 0 or neste_disco != total:
            return None
    if total == 0 or total > max_membros or inicio_cd + tamanho_cd > offset:
        return None
    return inicio_cd


def _dados_membro(
    conteudo: bytes, entry: zipfile.ZipInfo, inicio_diretorio: int
) -> tuple[int, int, int, int]:
    inicio = entry.header_offset
    if inicio + 30 > inicio_diretorio or conteudo[inicio : inicio + 4] != b"PK\x03\x04":
        raise zipfile.BadZipFile("Cabeçalho local ZIP inválido")
    (
        _version,
        flags,
        metodo,
        _hora,
        _data,
        crc_local,
        comp_local,
        descomp_local,
        tamanho_nome,
        tamanho_extra,
    ) = struct.unpack_from("<HHHHHIIIHH", conteudo, inicio + 4)
    dados_inicio = inicio + 30 + tamanho_nome + tamanho_extra
    dados_fim = dados_inicio + entry.compress_size
    nome_local = conteudo[inicio + 30 : inicio + 30 + tamanho_nome].decode(
        "utf-8" if flags & 0x800 else "cp437"
    )
    if (
        flags != entry.flag_bits
        or metodo != entry.compress_type
        or nome_local != entry.filename
        or dados_fim > inicio_diretorio
    ):
        raise zipfile.BadZipFile("Cabeçalho ZIP inconsistente")
    fim_registo = dados_fim
    if flags & 0x8:
        cursor = dados_fim
        if conteudo[cursor : cursor + 4] == b"PK\x07\x08":
            cursor += 4
        if cursor + 12 > inicio_diretorio:
            raise zipfile.BadZipFile("Descritor ZIP truncado")
        crc_descritor, comp_descritor, descomp_descritor = struct.unpack_from(
            "<III", conteudo, cursor
        )
        if (
            crc_descritor != entry.CRC
            or comp_descritor != entry.compress_size
            or descomp_descritor != entry.file_size
        ):
            raise zipfile.BadZipFile("Descritor ZIP inconsistente")
        fim_registo = cursor + 12
    elif (
        crc_local != entry.CRC
        or comp_local != entry.compress_size
        or descomp_local != entry.file_size
    ):
        raise zipfile.BadZipFile("Metadados ZIP local e central inconsistentes")
    return inicio, dados_inicio, dados_fim, fim_registo


def _validar_membro_zip(
    conteudo: bytes,
    entry: zipfile.ZipInfo,
    inicio: int,
    fim: int,
    capturado: bytearray | None,
    total_anterior: int,
    limites: LimitesOOXML,
) -> tuple[int, int, int]:
    cursor = inicio
    real = 0
    crc = 0
    decompressor = zlib.decompressobj(-15) if entry.compress_type == zipfile.ZIP_DEFLATED else None

    def aceitar(bloco: bytes) -> bool:
        nonlocal real, crc, total_anterior
        real += len(bloco)
        total_anterior += len(bloco)
        if real > limites.max_membro_bytes or total_anterior > limites.max_total_bytes:
            return False
        crc = zlib.crc32(bloco, crc)
        if capturado is not None:
            if real > limites.max_xml_bytes:
                return False
            capturado.extend(bloco)
        return True

    if decompressor is None:
        while cursor < fim:
            bloco = conteudo[cursor : min(fim, cursor + limites.tamanho_bloco)]
            cursor += len(bloco)
            if not aceitar(bloco):
                raise zipfile.BadZipFile("Limite de descompressão excedido")
    else:
        while cursor < fim:
            bloco = conteudo[cursor : min(fim, cursor + limites.tamanho_bloco)]
            cursor += len(bloco)
            pendente = bloco
            while pendente:
                saida = decompressor.decompress(pendente, limites.tamanho_bloco)
                pendente = decompressor.unconsumed_tail
                if not aceitar(saida):
                    raise zipfile.BadZipFile("Limite de descompressão excedido")
                if decompressor.unused_data:
                    raise zipfile.BadZipFile("Dados excedentes no membro ZIP")
        if not decompressor.eof or decompressor.unused_data or decompressor.unconsumed_tail:
            raise zipfile.BadZipFile("Fluxo DEFLATE truncado ou inválido")
    if real != entry.file_size or crc & 0xFFFFFFFF != entry.CRC:
        raise zipfile.BadZipFile("Tamanho ou CRC do membro ZIP inválido")
    if real and real / max(entry.compress_size, 1) > limites.max_razao_compressao:
        raise zipfile.BadZipFile("Razão de compressão excedida")
    return real, crc & 0xFFFFFFFF, total_anterior


def _jpeg_valido(conteudo: bytes, _extensao: str) -> bool:
    if len(conteudo) < 16 or not conteudo.startswith(b"\xff\xd8"):
        return False

    cursor = 2
    encontrou_frame = False
    em_scan = False
    while cursor < len(conteudo):
        if em_scan:
            inicio_marcador = conteudo.find(b"\xff", cursor)
            if inicio_marcador < 0:
                return False
            cursor = inicio_marcador + 1
            while cursor < len(conteudo) and conteudo[cursor] == 0xFF:
                cursor += 1
            if cursor >= len(conteudo):
                return False
            marker = conteudo[cursor]
            cursor += 1
            if marker == 0x00 or 0xD0 <= marker <= 0xD7:
                continue
            if marker == 0xD9:
                return encontrou_frame
            cursor = inicio_marcador
            em_scan = False
            continue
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
            em_scan = True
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
            # Bytes posteriores são preservados por compatibilidade; não são inspecionados.
            return tamanho == 0 and encontrou_ihdr and encontrou_idat
        cursor = fim
    return False
