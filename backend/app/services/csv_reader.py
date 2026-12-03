import csv
import io
import re
from dataclasses import dataclass

import pandas as pd
from charset_normalizer import from_bytes

from app.core.config import get_settings
from app.core.errors import AppError

CANDIDATE_DELIMITERS = ",;\t|"
SNIFF_BYTES = 200_000


@dataclass
class ReadResult:
    df: pd.DataFrame
    encoding: str
    delimiter: str
    removed_total_rows: int = 0


TOTAL_WORDS = re.compile(r"^(grand\s*)?(sub\s*-?\s*)?totals?:?$|^sum$|^overall$", re.I)
TOTAL_ROWS_AT_END = 3


def drop_total_rows(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Spreadsheet exports often end with a "Grand total" row that would count everything
    twice. Only the last few rows are looked at, and only rows that say total in a text cell."""
    tail = df.tail(TOTAL_ROWS_AT_END)
    text = tail.select_dtypes(exclude="number").astype("string").apply(lambda c: c.str.strip())
    if text.empty:
        return df, 0
    is_total = text.apply(lambda c: c.str.fullmatch(TOTAL_WORDS.pattern, case=False)).fillna(False)
    found = tail.index[is_total.any(axis=1)]
    return df.drop(index=found), len(found)


def detect_encoding(raw: bytes) -> str:
    if raw.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    try:
        raw.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        pass
    best = from_bytes(raw[:SNIFF_BYTES]).best()
    return best.encoding if best else "latin-1"


def detect_delimiter(sample: str) -> str:
    lines = [line for line in sample.splitlines() if line.strip()][:20]
    try:
        return csv.Sniffer().sniff("\n".join(lines), delimiters=CANDIDATE_DELIMITERS).delimiter
    except csv.Error:
        return ","


def clean_column_names(columns) -> list[str]:
    names: list[str] = []
    seen: dict[str, int] = {}
    for i, col in enumerate(columns, start=1):
        name = str(col).strip()
        if not name:
            name = f"column_{i}"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 1
        names.append(name)
    return names


def read_raw_header(text: str, delimiter: str) -> list[str]:
    for row in csv.reader(io.StringIO(text), delimiter=delimiter):
        if any(cell.strip() for cell in row):
            return [cell.strip() for cell in row]
    return []


def looks_like_header_missing(columns: list[str]) -> bool:
    # If every column name parses as a number, the first row was probably data.
    def is_number(value: str) -> bool:
        try:
            float(value.replace(",", ""))
            return True
        except ValueError:
            return False

    return all(is_number(c) for c in columns)


CHUNK_ROWS = 50_000


def _read_table(raw: bytes, encoding: str, delimiter: str) -> pd.DataFrame:
    """Parse straight from the bytes, a slice of rows at a time.

    Decoding the whole file to text first held two or three copies of it at once; reading
    the bytes in slices keeps the parser's working memory small on small servers.
    """
    parts = []
    reader = pd.read_csv(
        io.BytesIO(raw),
        sep=delimiter,
        encoding="utf-8-sig" if encoding in ("utf-8", "utf-8-sig") else encoding,
        encoding_errors="replace",
        skip_blank_lines=True,
        chunksize=CHUNK_ROWS,
    )
    for part in reader:
        parts.append(part)
    if not parts:
        raise pd.errors.EmptyDataError("No rows")
    if len(parts) == 1:
        return parts[0]
    # Each slice guesses its own types; text in one slice and numbers in another become text.
    df = pd.concat(parts, ignore_index=True)
    return df


def read_csv_bytes(raw: bytes) -> ReadResult:
    if not raw.strip():
        raise AppError("EMPTY_FILE", "The file is empty.", 400)

    encoding = detect_encoding(raw)
    sample = raw[:SNIFF_BYTES].decode(encoding, errors="replace")
    delimiter = detect_delimiter(sample)

    try:
        df = _read_table(raw, encoding, delimiter)
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise AppError("UNREADABLE_FILE", f"Could not read the CSV: {exc}", 400) from exc
    except UnicodeDecodeError as exc:
        raise AppError("UNREADABLE_FILE", "The file's text could not be read.", 400) from exc

    # Read the header ourselves: pandas renames duplicates to "name.1" and blanks to "Unnamed: 2".
    raw_header = read_raw_header(sample, delimiter)
    if len(raw_header) != df.shape[1]:
        raw_header = [str(c) for c in df.columns]
    if looks_like_header_missing(raw_header):
        raise AppError("NO_HEADER", "The first row should contain column names, not data.", 400)

    # Excel exports sometimes repeat the header row inside the data. Only rows whose first
    # cell is the first column's name can be one, so only those are compared in full.
    first = df.iloc[:, 0].astype("string").str.strip() == raw_header[0]
    if first.any():
        candidates = df[first.fillna(False)]
        stripped = candidates.astype(str).apply(lambda col: col.str.strip())
        repeated = (stripped == raw_header).all(axis=1)
        df = df.drop(index=candidates.index[repeated])
    df.columns = clean_column_names(raw_header)

    df = df.dropna(how="all")
    df, removed = drop_total_rows(df)
    if df.empty:
        raise AppError("NO_ROWS", "The file has a header but no data rows.", 400)

    df = df.dropna(axis=1, how="all")
    if df.shape[1] < 2:
        raise AppError(
            "TOO_FEW_COLUMNS",
            "Only one column was found, so this looks like a list or plain text, not a table. "
            "InsightPilot needs at least 2 columns, with their names in the first row.",
            400,
        )
    limit = get_settings().max_rows
    cells = get_settings().max_cells
    if cells and df.size > cells:
        raise AppError(
            "TOO_MANY_CELLS",
            f"This file has {len(df):,} rows × {df.shape[1]} columns; this server takes up to "
            f"{cells:,} cells. Remove columns you don't need or older rows, then upload again.",
            413,
        )
    if limit and len(df) > limit:
        raise AppError(
            "TOO_MANY_ROWS",
            f"This file has {len(df):,} rows; this server takes up to {limit:,}. "
            "Remove older rows or split the file, then upload again.",
            413,
        )

    return ReadResult(
        df=df.reset_index(drop=True),
        encoding=encoding,
        delimiter=delimiter,
        removed_total_rows=removed,
    )
