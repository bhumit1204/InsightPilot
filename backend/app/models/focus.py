from typing import Literal

from pydantic import BaseModel, Field


class Focus(BaseModel):
    """What the user said they need, picked right after upload.

    "unset": not chosen yet (the app asks). "recommended": the app decides, as before.
    "custom": these choices become the default view everywhere: Overview, the starter
    dashboard and the starter report.
    """

    mode: Literal["unset", "recommended", "custom"] = "unset"
    measure: str | None = None
    how: str | None = None
    grain: str | None = None
    start: str | None = None
    end: str | None = None
    group: str | None = None
    filters: list[str] = Field(default_factory=list, max_length=10)  # "department=IT"


class FocusState(BaseModel):
    focus: Focus
    sentence: str | None = None  # "Average salary for IT, by department, 1 Nov – 1 Dec 2026"
