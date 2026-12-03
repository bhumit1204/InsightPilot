from pydantic import BaseModel


class ReadyItem(BaseModel):
    name: str  # "Trends and unusual days"
    ready: bool
    why: str | None = None  # why not, in a sentence


class Readiness(BaseModel):
    """What an uploaded file can be used for, and anything to know about it."""

    ready_for: list[ReadyItem]
    warnings: list[str] = []
    usable_columns: int = 0


class SessionCreated(BaseModel):
    session_id: str
    filename: str
    rows: int
    columns: int
    column_names: list[str]
    encoding: str
    delimiter: str
    sheet: str | None = None  # the Excel sheet that was read
    readiness: Readiness | None = None


class SessionInfo(SessionCreated):
    """What was uploaded. rows and columns are as uploaded, before any cleaning."""

    created_at: str
