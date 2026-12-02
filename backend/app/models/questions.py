from pydantic import BaseModel

from app.models.analysis import ChartSpec, Question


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


class NewsWindow(BaseModel):
    """Dates to look for news around, offered under an answer."""

    start: str
    end: str
    label: str  # "13 Jan 2019"
    focus: str | None = None  # a group that stood out, to narrow the search


class Answer(BaseModel):
    question: Question  # with the app's choices filled in
    text: str  # the question as a sentence
    headline: str  # the answer, in one sentence
    detail: str | None = None
    points: list[str] = []  # the reasons, one short line each ("Electronics: +₹3.1 crore")
    chart: ChartSpec | None = None
    follow_ups: list[Suggestion] = []
    news: NewsWindow | None = None
