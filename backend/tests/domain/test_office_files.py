# ruff: noqa: E501  (content types inline)

"""FS-113: which Word and Excel files a sales order takes."""

from __future__ import annotations

import contextlib
import io
import random
import struct
import time
import tracemalloc
import warnings
import zipfile
from pathlib import Path

import openpyxl
import pytest

from api.domain import complaints, office_files
from api.domain.office_files import DOCX, RAR, XLSX, OfficeFileError, inspect, rar, refusal

WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
SHEET = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"


def types(*parts: tuple[str, str], head: str = "", swap: bool = False) -> str:
    def one(name: str, kind: str) -> str:
        a, b = f'PartName="{name}"', f'ContentType="{kind}"'
        return f"<Override {b} {a}/>" if swap else f"<Override {a} {b}/>"
    return (f'<?xml version="1.0" encoding="UTF-8"?>{head}<Types xmlns="http://schemas.openxmlformats.org/'
            'package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/>'
            + "".join(one(*p) for p in parts) + "</Types>")


def office(main: str = "word/document.xml", kind: str = WORD, *extra: tuple[str, str],
           files: tuple[str, ...] = (), listing: str | None = None, swap: bool = False) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   listing if listing is not None else types(("/" + main, kind), *extra, swap=swap))
        z.writestr(main, "<x/>")
        for f in files:
            z.writestr(f, "x")
    return out.getvalue()


def workbook() -> bytes:
    out = io.BytesIO()
    wb = openpyxl.Workbook()
    wb.active["A1"] = "PVC PIPE 90MM"
    wb.save(out)
    return out.getvalue()


def why(data: bytes) -> str:
    with pytest.raises(OfficeFileError) as e:
        inspect(data)
    return e.value.reason


def test_a_real_workbook_and_a_document_are_taken() -> None:
    assert inspect(workbook()) == XLSX and XLSX.extension == "xlsx" and not XLSX.inline
    assert inspect(office()) == DOCX and DOCX.extension == "docx" and not DOCX.inline
    assert inspect(office(swap=True)) == DOCX, "ContentType before PartName"
    assert inspect(office("word/document2.xml")) == DOCX, "Word for the web"


def test_the_clients_own_files_are_taken() -> None:
    files = [p for p in Path("data").rglob("*") if p.suffix in (".docx", ".xlsx") and not p.name.startswith("~$")]
    if not files:
        pytest.skip("the client's files are not in the shared repo")
    for p in files:
        assert inspect(p.read_bytes()).extension == p.suffix[1:], p.name


def test_backslashes_in_the_zip_count_as_slashes() -> None:
    # patched in the bytes, so it means the same on Windows, which rewrites them itself
    data = office("xl/workbook.xml", SHEET).replace(b"xl/workbook.xml", b"xl\\workbook.xml")
    assert b"xl\\workbook.xml" in data and inspect(data) == XLSX


@pytest.mark.parametrize("data", [
    office("xl/workbook.xml", "application/vnd.ms-excel.sheet.macroEnabled.main+xml"),
    office("word/document.xml", "application/vnd.ms-word.document.macroEnabled.main+xml"),
    office("xl/workbook.xml", SHEET, ("/xl/data.bin", "application/vnd.ms-office.vbaProject"), files=("xl/data.bin",)),
    office("xl/workbook.xml", SHEET, ("/xl/data.bin", "application/vnd.ms-office.vbaProject;a=b"), files=("xl/data.bin",)),
    office("xl/workbook.xml", SHEET, ("/xl/macrosheets/sheet1.xml", "application/vnd.ms-excel.macrosheet+xml"),
           files=("xl/macrosheets/sheet1.xml",)),
    office("xl/workbook.xml", SHEET, files=("xl/vbaProject.bin",)),
    office("xl/workbook.xml", SHEET, files=("XL/VBAPROJECT.BIN",)),
], ids=["xlsm", "docm", "renamed", "parameter", "excel-4", "by-name", "upper-case"])
def test_macros_are_refused_whatever_they_are_called(data: bytes) -> None:
    assert why(data) == "macros"


@pytest.mark.parametrize(("data", "reason"), [
    (office("ppt/presentation.xml", "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"), "other"),
    (office("xl/workbook.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.template.main+xml"), "other"),
    (office("a.xml", WORD, listing="<not xml"), "damaged"),
    (office(listing=types(("/word/missing.xml", WORD))), "damaged"),
    (office("word/document.xml", WORD, ("/xl/workbook.xml", SHEET), files=("xl/workbook.xml",)), "damaged"),
    (office(listing=types(("/word/document.xml", WORD), head='<!DOCTYPE Types [<!ENTITY a "b">]>')), "damaged"),
    (office(listing=types(("/word/document.xml", WORD)) + " " * office_files.MAX_TYPES_BYTES), "damaged"),
    (office(files=tuple(f"f{i}" for i in range(office_files.MAX_ENTRIES))), "damaged"),
], ids=["pptx", "template", "bad-xml", "no-part", "two-mains", "doctype", "long-listing", "5001-entries"])
def test_what_is_not_a_plain_document_is_refused(data: bytes, reason: str) -> None:
    assert why(data) == reason


def test_a_plain_zip_is_refused() -> None:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("readme.txt", "x")
    assert why(out.getvalue()) == "other"


def _crowded(n: int) -> bytearray:
    entry = struct.pack("<4s4B4HL2L5H2L", b"PK\x01\x02", 20, 0, 20, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0) + b"a"
    body = b"PK\x03\x04" + entry * n
    return bytearray(body + struct.pack("<4s4H2LH", b"PK\x05\x06", 0, 0, 1, 1, len(entry) * n, 4, 0))


def test_a_zip_that_is_all_directory_costs_nothing() -> None:
    data = _crowded(200_000)
    began = time.perf_counter()
    assert why(bytes(data)) == "damaged", "the footer says one entry"
    # a footer that lies about the size too, and one a zip64 footer replaces
    at = data.rfind(b"PK\x05\x06")
    struct.pack_into("<L", data, at + 12, 100)
    assert why(bytes(data)) in ("damaged", "other")
    size = at - 4
    z64 = (struct.pack("<4sQ2H2L4Q", b"PK\x06\x06", 44, 45, 45, 0, 0, 1, 1, size, 4)
           + struct.pack("<4sLQL", b"PK\x06\x07", 0, at, 1))
    assert why(bytes(data[:at]) + z64 + bytes(data[at:])) == "damaged"
    assert time.perf_counter() - began < 0.3


def test_a_damaged_file_is_refused_and_never_another_error() -> None:
    rnd = random.Random(113)
    for good in (workbook(), office()):
        for cut in (len(good) // 4, len(good) // 2, len(good) * 9 // 10, len(good) - 10):
            assert why(good[:cut]) == "damaged"
        for _ in range(300):
            bad = bytearray(good)
            for _ in range(rnd.randint(1, 12)):
                bad[rnd.randrange(4, len(bad))] = rnd.randrange(256)
            with contextlib.suppress(OfficeFileError):
                assert inspect(bytes(bad)) in (DOCX, XLSX)


def test_an_old_protected_or_renamed_file_is_told_to_save_again() -> None:
    ole = office_files.OLE_MAGIC + b"\x00" * 8
    assert refusal(ole, "po.bin").reason == "convert"
    for name in ("Export.XLS", "letter.rtf", "po.csv", " po.xlsx "):
        assert refusal(b"<html><table>", name).reason == "convert", name
    assert refusal(b"MZ", "setup.exe").reason == "other" and refusal(b"x", None).reason == "other"


def test_a_rar_is_known_by_its_first_bytes() -> None:
    assert rar(b"Rar!\x1a\x07\x00" + b"\x00" * 9) == RAR and rar(b"Rar!\x1a\x07\x01\x00" + b"\x00" * 8) == RAR
    for head in (b"", b"Rar!", b"Rar!\x1a\x07\x02", b"RE~^", b"PK\x03\x04", b"MZ" + b"Rar!\x1a\x07\x00"):
        assert rar(head) is None, head
    assert complaints.sniff(b"Rar!\x1a\x07\x00" + b"\x00" * 9) is None, "no other record takes one"


def test_the_shared_check_still_refuses_office_files() -> None:
    """Six other uploads use it: complaints, the website and more keep their list."""
    for data in (workbook(), office(), office_files.OLE_MAGIC + b"\x00" * 8):
        assert complaints.sniff(data[:16]) is None


def _listed(rules: str) -> str:
    return f'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">{rules}</Types>'


def test_files_from_common_export_tools_are_taken() -> None:
    # SheetJS lists a macro type for .bin in every plain workbook, with no .bin part
    sheetjs = _listed('<Default Extension="bin" ContentType="application/vnd.ms-excel.sheet.binary.macroEnabled.main"/>'
                      '<Default Extension="xml" ContentType="application/xml"/>'
                      f'<Override PartName="/xl/workbook.xml" ContentType="{SHEET}"/>')
    assert inspect(office("xl/workbook.xml", listing=sheetjs, files=("xl/worksheets/sheet1.xml",))) == XLSX
    # and it does count when a part has that extension
    assert why(office("xl/workbook.xml", listing=sheetjs, files=("xl/a.bin",))) == "macros"
    # .NET's packaging types the first .xml part by its extension
    dotnet = _listed(f'<Default Extension="xml" ContentType="{WORD}"/>'
                     '<Override PartName="/word/styles.xml" ContentType="application/xml"/>')
    assert inspect(office(listing=dotnet, files=("word/styles.xml",))) == DOCX


@pytest.mark.parametrize("method", [zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA], ids=["bzip2", "lzma"])
def test_a_small_file_cannot_unpack_into_a_huge_one(method: int) -> None:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", method) as z:
        z.writestr("[Content_Types].xml", b"\0" * 60_000_000)
        z.writestr("word/document.xml", "<x/>")
    tracemalloc.start()
    try:
        assert why(out.getvalue()) == "damaged"
        assert tracemalloc.get_traced_memory()[1] < 5_000_000
    finally:
        tracemalloc.stop()


@pytest.mark.parametrize("name", ["[Content_Types].xml", "[content_types].xml", "/[Content_Types].xml"])
def test_two_parts_of_one_name_are_refused(name: str) -> None:
    out = io.BytesIO(office("xl/workbook.xml", "application/vnd.ms-excel.sheet.macroEnabled.main+xml"))
    with warnings.catch_warnings(), zipfile.ZipFile(out, "a") as z:
        warnings.simplefilter("ignore")
        z.writestr(name, types(("/xl/workbook.xml", SHEET)))
    assert why(out.getvalue()) == "damaged"


def test_both_entry_counts_are_checked(monkeypatch: pytest.MonkeyPatch) -> None:
    many = bytearray(office(files=tuple(f"f{i}" for i in range(6_000))))
    struct.pack_into("<H", many, many.rfind(b"PK\x05\x06") + 10, 1)
    assert why(bytes(many)) == "damaged", "the footer says one, the directory holds 6,000"

    def never(*a: object) -> None:
        raise AssertionError("the directory was read")
    honest = office(files=tuple(f"f{i}" for i in range(office_files.MAX_ENTRIES)))
    monkeypatch.setattr(zipfile, "ZipFile", never)
    with pytest.raises(OfficeFileError) as e:
        inspect(honest)
    assert e.value.__cause__ is None, "refused from the footer alone"
