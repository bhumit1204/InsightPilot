from typing import Literal

from pydantic import BaseModel


class ValueFormat(BaseModel):
    """How the frontend should write a value: ₹12.3 crore, 4.5 lakh or 3.4 million."""

    currency: str | None = None  # "INR", "USD"... for money; None for plain numbers
    indian: bool = True  # lakh and crore instead of million and billion
    average: bool = False  # values are averages, not totals


class ChartSeries(BaseModel):
    name: str
    values: list[float | None]  # one per category; None where there is no data
    other: bool = False  # the "everything else" group, drawn in grey


class ChartSpec(BaseModel):
    id: str
    kind: Literal["line", "bar"]
    title: str
    caption: str | None = None  # the one thing to notice, in a sentence
    note: str | None = None  # small print, e.g. an incomplete month left out
    horizontal: bool = False
    value_label: str
    value_format: ValueFormat
    categories: list[str]  # x-axis labels for lines, bar labels for bars
    series: list[ChartSeries]


class InsightCard(BaseModel):
    id: str
    headline: str
    detail: str | None = None
    direction: Literal["up", "down", "neutral"] = "neutral"
    chart_id: str | None = None


class Analysis(BaseModel):
    charts: list[ChartSpec]
    insights: list[InsightCard]
    generated_at: str
