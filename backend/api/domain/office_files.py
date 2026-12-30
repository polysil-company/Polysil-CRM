"""Word, Excel and RAR files on a sales order (FS-113): `.docx` and `.xlsx`, no macros.

The bytes come from outside, a dealer's order included. Only the zip's directory
and `[Content_Types].xml` are read, both capped; no other part is unpacked. A RAR is
known by its first bytes and never opened here (GAP-708)."""

from __future__ import annotations

import io
import struct
import zipfile
from typing import Final, Literal
from xml.etree import ElementTree

from api.domain.complaints import Sniffed

ZIP_MAGIC: Final = b"PK\x03\x04"
# RAR 1.5 to 4, and RAR 5
RAR_MAGIC: Final = (b"Rar!\x1a\x07\x00", b"Rar!\x1a\x07\x01\x00")
OLE_MAGIC: Final = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
OFFICE_NAMES: Final = (".doc", ".docx", ".docm", ".dot", ".dotx", ".rtf", ".odt",
                       ".xls", ".xlsx", ".xlsm", ".xlsb", ".xlt", ".xltx", ".ods", ".csv")

MAX_ENTRIES: Final = 5_000
MAX_DIRECTORY_BYTES: Final = 1024 * 1024
MAX_TYPES_BYTES: Final = 1024 * 1024

DOCX: Final = Sniffed(
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx", False)
XLSX: Final = Sniffed(
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx", False)
RAR: Final = Sniffed("application/vnd.rar", "rar", False)
CONTENT_TYPES: Final = (DOCX.content_type, XLSX.content_type, RAR.content_type)

_MAIN: Final = {
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml": DOCX,
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml": XLSX,
}
_TYPES_PART: Final = "[content_types].xml"
# VBA under any name, a macro-enabled main part, and Excel 4.0 macro sheets
_MACROS: Final = ("macroenabled", "vbaproject", "macrosheet")

Reason = Literal["other", "convert", "damaged", "macros"]
MESSAGES: Final[dict[Reason, str]] = {
    "other": "JPEG, PNG, WebP, HEIC, PDF, Word (.docx), Excel (.xlsx) or RAR only.",
    "convert": "This Word or Excel file can't be added: it is an old format, has a password, or "
               "isn't one inside. Open it, use Save As, choose .docx or .xlsx without a password, "
               "and add it again.",
    "damaged": "This file is damaged. Open it, save it again and add it.",
    "macros": "This file has macros. Open it, use Save As, choose .docx or .xlsx, and add it "
              "again.",
}


class OfficeFileError(ValueError):
    """Why the file is not taken; `MESSAGES` has the words."""

    def __init__(self, reason: Reason) -> None:
        super().__init__(MESSAGES[reason])
        self.reason: Reason = reason


def is_zip(head: bytes) -> bool:
    return head.startswith(ZIP_MAGIC)


def rar(head: bytes) -> Sniffed | None:
    return RAR if head.startswith(RAR_MAGIC) else None


def refusal(head: bytes, filename: str | None) -> OfficeFileError:
    """For a file that is no picture, PDF or zip: is it an Office file to save again?"""
    if head.startswith(OLE_MAGIC) or (filename or "").strip().lower().endswith(OFFICE_NAMES):
        return OfficeFileError("convert")
    return OfficeFileError("other")


def inspect(data: bytes) -> Sniffed:
    """Which of the two it is; `OfficeFileError` for anything else, and never another error."""
    try:
        return _inspect(data)
    except OfficeFileError:
        raise
    except Exception as exc:  # zipfile and the parser raise a dozen types for a broken file
        raise OfficeFileError("damaged") from exc


def _inspect(data: bytes) -> Sniffed:
    _check_directory(data)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        entries = z.infolist()
        names = {_norm(e.filename): e for e in entries}
        # two parts of one name: this reader and Office could each take a different one
        if len(entries) > MAX_ENTRIES or len(names) != len(entries):
            raise OfficeFileError("damaged")
        listing = names.pop(_TYPES_PART, None)
        if listing is None:
            raise OfficeFileError("other")
        # Office writes no other method, and zipfile unpacks bzip2 and LZMA whole
        # whatever size it is asked for: under 1 KB can become gigabytes
        if listing.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise OfficeFileError("damaged")
        with z.open(listing) as part:
            xml = part.read(MAX_TYPES_BYTES + 1)
    if len(xml) > MAX_TYPES_BYTES:
        raise OfficeFileError("damaged")

    defaults, overrides = _part_types(xml)
    # A part's type is its own rule, or its extension's. .NET types the main part by
    # extension, and SheetJS lists a macro type for an extension it has no part of.
    kinds = {n: overrides.get(n) or defaults.get(n.rsplit(".", 1)[-1], "") for n in names}
    if (any(m in k for k in (*kinds.values(), *overrides.values()) for m in _MACROS)
            or any(n.rsplit("/", 1)[-1] == "vbaproject.bin" for n in names)):
        raise OfficeFileError("macros")
    mains = [_MAIN[k] for k in kinds.values() if k in _MAIN]
    if len(mains) != 1:
        named = any(k in _MAIN for k in overrides.values())
        raise OfficeFileError("damaged" if mains or named else "other")
    return mains[0]


def _norm(name: str) -> str:
    """Part names are case-blind, and some old exporters write backslashes."""
    return name.replace("\\", "/").lstrip("/").lower()


def _check_directory(data: bytes) -> None:
    """The footer's own figures, before `ZipFile` reads the whole directory: 200,000
    entries take it most of a second. It reads as many bytes as the footer's size says,
    so a footer that lies about the size gets a short directory, not a long one."""
    at = data.rfind(b"PK\x05\x06", max(0, len(data) - 65_557))
    if at < 0 or len(data) < at + 22:
        raise OfficeFileError("damaged")
    count, size = struct.unpack_from("<HL", data, at + 10)
    if count > MAX_ENTRIES or size > MAX_DIRECTORY_BYTES:
        raise OfficeFileError("damaged")
    # A zip64 footer replaces those figures. No 10 MB document needs one, and none of
    # the common exporters writes one; saving the file again removes it.
    if data[max(0, at - 20):at].startswith(b"PK\x06\x07"):
        raise OfficeFileError("damaged")


class _NoDoctype(ElementTree.TreeBuilder):
    def doctype(self, name: str, pubid: str | None, system: str | None) -> None:
        raise OfficeFileError("damaged")


def _part_types(xml: bytes) -> tuple[dict[str, str], dict[str, str]]:
    """The content type of each extension, and of each part named on its own."""
    root = ElementTree.fromstring(xml, parser=ElementTree.XMLParser(target=_NoDoctype()))
    defaults: dict[str, str] = {}
    overrides: dict[str, str] = {}
    for e in root:
        kind = e.get("ContentType", "").strip().lower()
        if e.get("PartName"):
            overrides[_norm(e.get("PartName", ""))] = kind
        elif e.get("Extension"):
            defaults[e.get("Extension", "").lower()] = kind
    return defaults, overrides
