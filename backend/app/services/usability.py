"""Can this file be analysed? Checked right after upload, from the profile.

A file is refused only when nothing useful can come out of it, with the reason and what a
good file looks like. Otherwise the user is told what the file is ready for, and what
it is not ready for and why, before they find a blank section.
"""

import re

from app.core.config import get_settings
from app.core.errors import AppError
from app.models.session import Readiness, ReadyItem
from app.services import storage
from app.services.file_check import GOOD_FILE
from app.services.profile_service import get_profile

FEW_ROWS = 100
MOSTLY_EMPTY = 0.8
FORECAST_DAYS = 330  # about a year

MONTHS = re.compile(
    r"^(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s\-_']*(\d{2,4})?$", re.I
)
YEAR = re.compile(r"^(fy\s*)?(19|20)\d{2}(-\d{2,4})?$", re.I)
PERSONAL = re.compile(
    r"e-?mail|phone|mobile|contact\s*no|aadha?ar|\bpan\b|passport|address|date\s*of\s*birth|\bdob\b",
    re.I,
)


def _refuse(message: str) -> AppError:
    return AppError("NOT_ANALYSABLE", f"{message} {GOOD_FILE}", 422)


def assess(session_id: str) -> Readiness:
    """Raises NOT_ANALYSABLE for files that cannot be analysed; otherwise what they can do."""
    profile = get_profile(session_id)
    roles = profile["roles"]
    rows, columns = profile["rows"], profile["columns"]

    if rows < get_settings().min_rows:
        raise _refuse(f"This file has only {rows} row{'s' if rows != 1 else ''} of data.")
    cells = rows * columns
    if cells and profile["missing_cells"] / cells > MOSTLY_EMPTY:
        raise _refuse("Most of this file is empty.")
    usable = roles["metric"] + roles["category"] + roles["time"]
    if not roles["metric"] and not roles["category"] and not roles["time"]:
        kinds = []
        if roles["identifier"]:
            kinds.append("IDs or codes")
        if roles["free_text"]:
            kinds.append("free text")
        what = " and ".join(kinds) or "values that are the same in every row"
        raise _refuse(
            f"Every column holds {what}: there is no number to add up, nothing to group by "
            "and no dates."
        )

    warnings: list[str] = []
    names = [c["name"] for c in profile["column_details"]]
    across = [n for n in names if MONTHS.match(n.strip()) or YEAR.match(n.strip())]
    if len(across) >= 3:
        warnings.append(
            "This looks like a summary table, with periods across the top "
            f"({', '.join(across[:3])}…). InsightPilot works best with one row per sale or "
            "entry and a date column."
        )
    if rows < FEW_ROWS:
        warnings.append(
            f"Only {rows} rows: patterns found in so few rows may be chance. More rows give "
            "steadier answers."
        )
    personal = [n for n in names if PERSONAL.search(n)]
    if personal:
        warnings.append(
            f"Some columns look personal ({', '.join(personal[:3])}). They stay on this server, "
            "are never sent anywhere and are deleted after 24 hours."
        )
    removed = (storage.read_json(session_id, "metadata.json") or {}).get("removed_total_rows", 0)
    if removed:
        warnings.append(
            f"Left out {removed} total row{'s' if removed > 1 else ''} at the end "
            "(like “Grand total”), so nothing is counted twice."
        )

    time = profile.get("time")
    span = 0
    if time and time.get("start") and time.get("end"):
        from datetime import date

        span = (date.fromisoformat(time["end"]) - date.fromisoformat(time["start"])).days
    ready = [
        ReadyItem(name="Totals and averages", ready=True),
        ReadyItem(
            name="Comparing groups",
            ready=bool(roles["category"]),
            why=None
            if roles["category"]
            else "There is no column of groups like region or product.",
        ),
        ReadyItem(
            name="Trends and unusual days",
            ready=bool(time),
            why=None if time else "There is no date column.",
        ),
        ReadyItem(
            name="What's next (forecast)",
            ready=span >= FORECAST_DAYS,
            why=None
            if span >= FORECAST_DAYS
            else ("There is no date column." if not time else "It needs about a year of dates."),
        ),
    ]
    readiness = Readiness(ready_for=ready, warnings=warnings, usable_columns=len(usable))
    storage.write_json(session_id, storage.READINESS_FILE, readiness.model_dump())
    return readiness


def get_readiness(session_id: str) -> Readiness | None:
    saved = storage.read_json(session_id, storage.READINESS_FILE)
    return Readiness(**saved) if saved else None
