from typing import Literal

from pydantic import BaseModel

from app.models.analysis import ChartSpec


class Question(BaseModel):
    """A question in parts, so it can be built from dropdowns and answered by rules."""

    kind: Literal["top", "growth", "compare", "peak"]
    measure: str | None = None  # empty: the main measure
    how: str | None = None  # empty: the recommended method
    group: str | None = None  # for top and growth
    order: Literal["most", "least"] = "most"
    period: str | None = None  # for top: only this period ("2025", "2025Q3")
    before: str | None = None  # for growth and compare: the earlier period
    after: str | None = None  # the later period
    filters: list[str] = []  # "region=South"


class Suggestion(BaseModel):
    label: str  # the question in plain words
    question: Question


class PeriodOption(BaseModel):
    key: str  # "2025", "2025Q3", "2025-07"
    label: str  # "2025", "Q3 2025", "Jul 2025"


class QuestionOptions(BaseModel):
    suggestions: list[Suggestion]
    periods: list[PeriodOption]  # complete periods, oldest first
    period_noun: str | None = None  # "year", "quarter", "month"


class Answer(BaseModel):
    question: Question  # with the app's choices filled in
    text: str  # the question as a sentence
    headline: str  # the answer, in one sentence
    detail: str | None = None
    chart: ChartSpec | None = None
    follow_ups: list[Suggestion] = []
