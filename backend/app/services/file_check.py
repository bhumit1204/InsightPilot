"""What kind of file was uploaded, before trying to read it as a table.

Catches the usual wrong uploads with a clear reason (an Excel file renamed to .csv, a PDF,
a picture, a saved web page), unpacks gzip, and turns an Excel sheet into CSV so it goes
through exactly the same reading as a CSV file.
"""

import io
import zlib

from app.core.config import get_settings
from app.core.errors import AppError

ACCEPTED = (".csv", ".csv.gz", ".xlsx")
GOOD_FILE = (
    "InsightPilot needs a table: a .csv or .xlsx file with column names in the first row "
    "and one row per sale, expense, person or reading."
)


def _reject(code: str, message: str) -> AppError:
    return AppError(code, f"{message} {GOOD_FILE}", 415)


def _too_big() -> AppError:
    limit = get_settings().max_upload_mb
    return AppError(
        "FILE_TOO_LARGE",
        f"Unpacked, this file is larger than {limit} MB, the most this server can analyse.",
        413,
    )


def gunzip(raw: bytes) -> bytes:
    """Unpack, stopping as soon as it passes the size limit (a small file can unpack huge)."""
    limit = get_settings().max_upload_bytes
    unpacker = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        data = unpacker.decompress(raw, limit + 1)
    except zlib.error as exc:
        raise _reject("UNREADABLE_FILE", "This .gz file could not be unpacked.") from exc
    if len(data) > limit or unpacker.unconsumed_tail:
        raise _too_big()
    return data


def sniff(raw: bytes, filename: str) -> None:
    """Refuse files that are clearly not a table, saying what they are."""
    head = raw[:4096]
    start = head.lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if head.startswith(b"PK\x03\x04"):
        if b"xl/" in raw[:20000] or b"[Content_Types].xml" in raw[:2000]:
            raise _reject(
                "WRONG_FILE_TYPE",
                "This is an Excel file with a .csv name. Rename it to .xlsx and upload it again.",
            )
        raise _reject("WRONG_FILE_TYPE", "This is a zip archive, not a table.")
    if head.startswith(b"%PDF"):
        raise _reject("WRONG_FILE_TYPE", "This is a PDF. Tables inside PDFs can't be read.")
    if head.startswith((b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"RIFF", b"BM")):
        raise _reject("WRONG_FILE_TYPE", "This is a picture, not a table.")
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        raise _reject(
            "WRONG_FILE_TYPE",
            "This is an old Excel (.xls) or Word file. In Excel, use Save As → .xlsx or .csv.",
        )
    if start.startswith((b"<!doctype html", b"<html", b"<?xml", b"<table")):
        raise _reject("WRONG_FILE_TYPE", "This is a saved web page, not a table.")
    if start.startswith(b"{\\rtf"):
        raise _reject("WRONG_FILE_TYPE", "This is a Word (RTF) document, not a table.")
    if start[:1] in (b"{", b"[") and filename.lower().endswith(".csv"):
        raise _reject("WRONG_FILE_TYPE", "This looks like JSON, not a CSV table.")
    if b"\x00" in head and not head.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise _reject("WRONG_FILE_TYPE", "This is not a text file.")


def excel_to_csv(raw: bytes) -> tuple[bytes, str]:
    """The sheet with the most filled cells, as CSV. Returns the CSV and the sheet's name."""
    import openpyxl  # only loaded for Excel uploads
    import pandas as pd

    limit = get_settings().max_excel_mb
    if limit and len(raw) > limit * 1024 * 1024:
        # Excel files take several times more memory to open than the same data as CSV.
        raise AppError(
            "FILE_TOO_LARGE",
            f"Excel files up to {limit} MB can be opened here. In Excel, use Save As → CSV "
            "and upload that instead: CSV files can be much larger.",
            413,
        )

    try:
        book = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises many kinds for damaged files
        raise _reject("UNREADABLE_FILE", "This Excel file could not be opened.") from exc
    try:
        sizes = {ws.title: (ws.max_row or 0) * (ws.max_column or 0) for ws in book.worksheets}
    finally:
        book.close()
    if not sizes or max(sizes.values()) == 0:
        raise AppError("EMPTY_FILE", "Every sheet in this Excel file is empty.", 400)
    sheet = max(sizes, key=sizes.get)
    df = pd.read_excel(io.BytesIO(raw), sheet_name=sheet, engine="openpyxl", dtype=object)
    # Through CSV text, so Excel files are read exactly like CSV files.
    return df.to_csv(index=False).encode("utf-8"), sheet


def unpack(raw: bytes, filename: str) -> tuple[bytes, str | None]:
    """CSV bytes ready to read, and the sheet used for Excel files."""
    name = filename.lower()
    if name.endswith(".gz"):
        raw = gunzip(raw)
    if name.endswith(".xlsx"):
        if not raw.startswith(b"PK\x03\x04"):
            raise _reject("WRONG_FILE_TYPE", "This file has an .xlsx name but is not Excel.")
        return excel_to_csv(raw)
    sniff(raw, filename)
    return raw, None
