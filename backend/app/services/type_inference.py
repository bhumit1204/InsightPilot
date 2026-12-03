"""Work out what kind of data each column holds: number, date, yes/no or text.

Values are parsed, never guessed: a column counts as numeric or date only if
at least 95% of its non-empty values actually parse that way.
"""

import re
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

PARSE_THRESHOLD = 0.95
NUMERIC_SAMPLE = 500
DATE_SAMPLE_SIZE = 2000

YEAR_NAME_PATTERN = re.compile(
    r"(^|[_\s])(year|yr|fy)$|^year[_\s]|^(work|fiscal|financial)[_\s]?year", re.IGNORECASE
)

# "1.234,56" (Europe) versus "1,234.56" (India, UK, US): decided per column from its values.
EURO_NUMBER = re.compile(r"^-?\d{1,3}(\.\d{3})+(,\d+)?$|^-?\d+,\d{1,2}$|^-?\d+,\d{4,}$")
ENGLISH_NUMBER = re.compile(r"^-?\d{1,3}(,\d{2,3})+(\.\d+)?$|^-?\d+\.\d+$")

CURRENCY_PATTERN = re.compile(r"(?:₹|\$|€|£|¥|\bRs\.?|\bINR\b|\bUSD\b)", re.IGNORECASE)
TRUE_VALUES = {"true", "yes", "y", "t"}
FALSE_VALUES = {"false", "no", "n", "f"}

# Tried in order; for ambiguous dates like 03/04/2024 day-first wins (DD/MM is the norm in India).
DATE_FORMATS = [
    "%Y-%m-%d",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%d-%m-%Y",
    "%m-%d-%Y",
    "%d.%m.%Y",
    "%Y/%m/%d",
    "%d/%m/%Y %H:%M",
    "%m/%d/%Y %H:%M",
    # Two-digit years: 69-99 become 19xx and 00-68 become 20xx, so "7/1/62" is 1962.
    "%d/%m/%y",
    "%m/%d/%y",
    "%d-%m-%y",
    "%d.%m.%y",
    "%d %b %Y",
    "%d-%b-%Y",
    "%b %d, %Y",
    "%b %Y",
    "%Y-%m",
]


@dataclass
class ColumnType:
    name: str
    inferred_type: str  # "numeric" | "datetime" | "boolean" | "text"
    original_dtype: str
    parse_ratio: float = 1.0
    details: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def _non_empty_text(series: pd.Series) -> pd.Series:
    text = series.dropna().astype(str).str.strip()
    return text[text != ""]


def parse_numeric(series: pd.Series) -> tuple[pd.Series, float, dict]:
    """Parse numbers written like '₹1,23,456.00', '12.5%', '(1,200)' or '$ 99'."""
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        return series, 1.0, {}

    # Text that is clearly not numbers (names, notes) is not cleaned row by row: on big files
    # that work is most of the memory used while reading.
    head = series.dropna().head(NUMERIC_SAMPLE).astype("string").str.strip()
    head = head[head != ""]
    if len(head) and float(head.str.contains(r"\d", regex=True).mean()) < 0.5:
        return pd.Series(np.nan, index=series.index), 0.0, {}

    text = series.astype("string").str.strip()
    has_currency = bool(text.str.contains(CURRENCY_PATTERN, na=False).any())
    has_percent = bool(text.str.endswith("%", na=False).any())

    bare = (
        text.str.replace(CURRENCY_PATTERN, "", regex=True)
        .str.replace("%", "", regex=False)
        .str.replace(r"^\((.*)\)$", r"-\1", regex=True)  # accounting negatives: (1200) -> -1200
        .str.replace(r"\s+", "", regex=True)
    )
    sample = bare.dropna().head(500)
    euro = int(sample.str.fullmatch(EURO_NUMBER).sum())
    english = int(sample.str.fullmatch(ENGLISH_NUMBER).sum())
    decimal_comma = euro > english
    if decimal_comma:
        cleaned = bare.str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
    else:
        cleaned = bare.str.replace(",", "", regex=False)
    parsed = pd.to_numeric(cleaned, errors="coerce")

    non_empty = int((text.fillna("") != "").sum())
    ratio = float(parsed.notna().sum() / non_empty) if non_empty else 0.0
    details = {"currency": has_currency, "percent": has_percent}
    if decimal_comma:
        details["decimal_comma"] = True
    return parsed, ratio, details


def parse_datetime(series: pd.Series) -> tuple[pd.Series, float, dict]:
    """Find the date format that parses the most values, then parse the whole column with it."""
    sample = _non_empty_text(series.dropna().head(DATE_SAMPLE_SIZE * 2)).head(DATE_SAMPLE_SIZE)
    if sample.empty or sample.str.fullmatch(r"-?\d+(\.\d+)?").all():
        return series, 0.0, {}  # plain numbers are not dates
    if float(sample.str.contains(r"\d", regex=True).mean()) < 0.5:
        return series, 0.0, {}  # words, not dates: no need to read every row
    best_format, best_ratio = None, 0.0
    for fmt in DATE_FORMATS:
        ratio = float(pd.to_datetime(sample, format=fmt, errors="coerce").notna().mean())
        if ratio > best_ratio + 1e-9:
            best_format, best_ratio = fmt, ratio

    details: dict = {"format": best_format}
    if best_format is None or best_ratio < PARSE_THRESHOLD:
        mixed = pd.to_datetime(sample, format="mixed", dayfirst=True, errors="coerce")
        if float(mixed.notna().mean()) < PARSE_THRESHOLD:
            return series, best_ratio, {}
        best_format, details = None, {"format": "mixed"}

    full_text = series.astype("string").str.strip()
    if best_format:
        parsed = pd.to_datetime(full_text, format=best_format, errors="coerce")
    else:
        parsed = pd.to_datetime(full_text, format="mixed", dayfirst=True, errors="coerce")

    if best_format is None or "%y" in best_format:
        # Two-digit years are read as 2000-2068, so "7/1/62" lands in 2062. A date that far in
        # the future is almost always last century: move it back 100 years.
        future = parsed > pd.Timestamp.now() + pd.DateOffset(years=1)
        if future.any():
            parsed = parsed.where(~future, parsed - pd.DateOffset(years=100))
            details["shifted_century"] = int(future.sum())

    if best_format in ("%d/%m/%Y", "%d-%m-%Y", "%d/%m/%Y %H:%M", "%d/%m/%y", "%d-%m-%y"):
        # Ambiguous if no value proves the order (a day above 12 would).
        details["dayfirst_ambiguous"] = bool((parsed.dt.day <= 12).all())

    non_empty = int((full_text.fillna("") != "").sum())
    ratio = float(parsed.notna().sum() / non_empty) if non_empty else 0.0
    return parsed, ratio, details


def parse_boolean(series: pd.Series) -> tuple[pd.Series, float]:
    if pd.api.types.is_bool_dtype(series):
        return series, 1.0
    text = _non_empty_text(series).str.lower()
    if text.empty or text.nunique() != 2 or not set(text) <= TRUE_VALUES | FALSE_VALUES:
        return series, 0.0
    mapping = {v: True for v in TRUE_VALUES} | {v: False for v in FALSE_VALUES}
    parsed = series.astype("string").str.strip().str.lower().map(mapping).astype("boolean")
    return parsed, 1.0


def _is_year_column(name: str, parsed: pd.Series) -> bool:
    """A column named like "year" holding whole numbers between 1800 and 2100."""
    if not YEAR_NAME_PATTERN.search(name.strip()):
        return False
    values = parsed.dropna()
    return (
        not values.empty
        and bool((values % 1 == 0).all())
        and bool(values.between(1800, 2100).all())
    )


def infer_column(name: str, series: pd.Series) -> tuple[ColumnType, pd.Series]:
    original = str(series.dtype)

    if pd.api.types.is_datetime64_any_dtype(series):
        return ColumnType(name, "datetime", original), series

    parsed, ratio = parse_boolean(series)
    if ratio == 1.0:
        return ColumnType(name, "boolean", original), parsed

    parsed, ratio, details = parse_numeric(series)
    if ratio >= PARSE_THRESHOLD and _is_year_column(name, parsed):
        years = pd.to_datetime(
            parsed.astype("Int64").astype("string"), format="%Y", errors="coerce"
        )
        return ColumnType(
            name, "datetime", original, 1.0, {"format": "%Y", "from_year": True}
        ), years
    if ratio >= PARSE_THRESHOLD:
        values = parsed.dropna().unique()
        if len(values) == 2 and set(values) <= {0, 1}:
            return ColumnType(name, "boolean", original, ratio, {"encoding": "0/1"}), parsed
        return ColumnType(name, "numeric", original, round(ratio, 4), details), parsed

    parsed, ratio, details = parse_datetime(series)
    if ratio >= PARSE_THRESHOLD:
        return ColumnType(name, "datetime", original, round(ratio, 4), details), parsed

    return ColumnType(name, "text", original), series


SUPPORTED_TYPES = ("numeric", "datetime", "boolean", "text")


def convert_column(name: str, series: pd.Series, override: dict) -> tuple[ColumnType, pd.Series]:
    """Convert a column to the type the user chose, ignoring the 95% rule.

    Values that cannot be converted become empty; their count is reported as unparsed_values.
    """
    target = override["type"]
    original = str(series.dtype)
    non_empty = int(_non_empty_text(series).shape[0])
    details: dict = {"overridden": True}

    if target == "text":
        return ColumnType(name, "text", original, 1.0, details), series.astype("string")

    if target == "numeric":
        parsed, _, extra = parse_numeric(series)
        details |= extra
    elif target == "datetime":
        fmt = override.get("format")
        text = series.astype("string").str.strip()
        if fmt:
            parsed = pd.to_datetime(text, format=fmt, errors="coerce")
        else:
            parsed = pd.to_datetime(text, format="mixed", dayfirst=True, errors="coerce")
        details["format"] = fmt or "mixed"
    elif target == "boolean":
        parsed, ratio = parse_boolean(series)
        if ratio == 0:
            parsed = pd.Series(pd.NA, index=series.index, dtype="boolean")
    else:
        raise ValueError(f"Unsupported type: {target}")

    converted = int(parsed.notna().sum())
    ratio = converted / non_empty if non_empty else 1.0
    if converted < non_empty:
        details["unparsed_values"] = non_empty - converted
    return ColumnType(name, target, original, round(ratio, 4), details), parsed


def infer_types(
    df: pd.DataFrame, overrides: dict[str, dict] | None = None
) -> tuple[list[ColumnType], pd.DataFrame]:
    """Return the type of every column and a copy of the data converted to those types.

    overrides maps a column name to a forced type, e.g. {"pincode": {"type": "text"}}.
    """
    overrides = overrides or {}
    types: list[ColumnType] = []
    converted = {}
    for name in df.columns:
        if name in overrides:
            info, parsed = convert_column(name, df[name], overrides[name])
        else:
            info, parsed = infer_column(name, df[name])
        types.append(info)
        converted[name] = parsed
    return types, pd.DataFrame(converted, index=df.index)
