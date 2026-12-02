from typing import Literal

from pydantic import BaseModel


class ValueFormat(BaseModel):
    """How the frontend should write a value: ₹12.3 crore, 4.5 lakh or 3.4 million."""

    currency: str | None = None  # "INR", "USD"... for money; None for plain numbers
    indian: bool = True  # lakh and crore instead of million and billion
    average: bool = False  # values are averages, not totals
    percent: bool = False  # values are fractions (0.12) to show as percentages (12%)


class ChartSeries(BaseModel):
    name: str
    values: list[float | None]  # one per category; None where there is no data
    other: bool = False  # the "everything else" group, drawn in grey


class ChartMark(BaseModel):
    category: str  # the x-axis label to mark
    label: str
    direction: Literal["up", "down"]


class ChartAxis(BaseModel):
    """What each category of a chart stands for, so a tap on it can ask about it."""

    kind: Literal["time", "group"]
    keys: list[str | None]  # period keys ("2020-05") or group names; None: "12 others"
    grain: str | None = None  # time: monthly, yearly...
    starts: list[str] = []  # time: the first and last day of each period (ISO)
    ends: list[str] = []
    column: str | None = None  # group: the column the bars are groups of


class ChartSpec(BaseModel):
    id: str
    kind: Literal["line", "bar", "waterfall"]  # waterfall: start, steps up or down, end
    title: str
    caption: str | None = None  # the one thing to notice, in a sentence
    note: str | None = None  # small print, e.g. an incomplete month left out
    reading: str | None = None  # how to read the chart, for people new to charts
    horizontal: bool = False
    value_label: str
    value_format: ValueFormat
    categories: list[str]  # x-axis labels for lines, bar labels for bars
    series: list[ChartSeries]
    marks: list[ChartMark] = []  # unusual points to circle on a line chart
    axis: ChartAxis | None = None  # what the categories are; None: nothing to tap
    series_column: str | None = None  # lines that are groups of this column


class Question(BaseModel):
    """A question in parts, so it can be built from dropdowns and answered by rules."""

    # day: why one day (or a few days) was high or low against the days before it.
    kind: Literal["top", "growth", "compare", "peak", "why", "day"]
    measure: str | None = None  # empty: the main measure
    how: str | None = None  # empty: the recommended method
    group: str | None = None  # for top and growth
    order: Literal["most", "least"] = "most"
    period: str | None = None  # top: only this period ("2025", "2025Q3"); day: "2019-01-13"
    # or "2019-01-13..2019-01-15". For day, `before` is the stretch it is compared with
    # ("2019-01-01..2019-01-12"); empty: the 14 days before.
    before: str | None = None  # for growth and compare: the earlier period
    after: str | None = None  # the later period
    grain: str | None = None  # the grain of before and after; empty: years, quarters or months
    filters: list[str] = []  # "region=South"


class InsightCard(BaseModel):
    id: str
    headline: str
    detail: str | None = None
    direction: Literal["up", "down", "neutral"] = "neutral"
    chart_id: str | None = None
    why: Question | None = None  # "Why?" asks this question


# --- the view: what the user chose to look at ---------------------------------------------


class Filter(BaseModel):
    column: str
    value: str


class ViewState(BaseModel):
    """Everything the user can change. Empty fields mean "let the app decide"."""

    measure: str  # a column, "__rows__", or "ratio:<numerator>/<denominator>"
    how: str  # sum, mean, median, latest, ratio, count, nunique, max, min
    grain: str | None = None  # daily ... yearly; None when there is no time column
    start: str | None = None  # ISO date, inclusive
    end: str | None = None
    group: str | None = None  # the column to break the measure down by
    filters: list[Filter] = []


class MethodOption(BaseModel):
    how: str
    label: str  # "Total", "Average", "Latest value"
    recommended: bool = False
    reason: str | None = None  # why the app recommends it, in a sentence


class MeasureOption(BaseModel):
    id: str
    label: str
    methods: list[MethodOption]


class GrainOption(BaseModel):
    grain: str
    label: str  # "Month"
    available: bool
    reason: str | None = None  # why it cannot be picked


class GroupOption(BaseModel):
    column: str
    label: str  # "Region"
    values: list[str]  # most common first, for filters


class Controls(BaseModel):
    measures: list[MeasureOption]
    grains: list[GrainOption]
    groups: list[GroupOption]
    date_min: str | None = None
    date_max: str | None = None
    recommended: ViewState  # what the app would show with no choices made


# --- unusual days and months ----------------------------------------------------------------


class AnomalyCheck(BaseModel):
    """One thing checked about an unusual period, in a sentence."""

    kind: Literal["gap", "duplicates", "outlier_row", "holiday", "widespread", "concentrated"]
    verdict: Literal["data", "check", "real"]  # a data problem, worth checking, or real
    text: str
    focus: str | None = None  # the group a "concentrated" check names


class Anomaly(BaseModel):
    id: str
    label: str  # "Wed 13 Feb 2019", "25 Mar – 31 May 2020", "May 2020"
    grain: str  # daily, weekly, monthly...
    start: str  # ISO dates, inclusive
    end: str
    direction: Literal["up", "down"]
    value: float
    expected: float  # what was usual around then
    headline: str
    detail: str
    verdict: Literal["data_problem", "likely_real", "unclear"]
    checks: list[AnomalyCheck] = []
    why: Question | None = None
    chart_id: str | None = None  # the chart it is marked on
    focus: str | None = None  # the group that caused most of it, for a narrower news search


class Analysis(BaseModel):
    charts: list[ChartSpec]
    insights: list[InsightCard]
    anomalies: list[Anomaly] = []  # unusual days and months, with checks
    news_enabled: bool = False  # whether "News from around then" can be offered
    view: ViewState  # what this analysis shows, with the app's choices filled in
    controls: Controls
    notes: list[str] = []  # choices that could not be used, in words
    rows: int  # rows left after filters and the date range
    generated_at: str
