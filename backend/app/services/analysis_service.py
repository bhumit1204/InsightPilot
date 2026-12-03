"""Charts and insights for one view of the data: the measure, method, time scale, date range,
grouping and filters the user picked, with the app's recommendations filling the gaps.
"""

import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

import pandas as pd

from app.core.errors import AppError
from app.models.analysis import (
    Analysis,
    Controls,
    Filter,
    GrainOption,
    GroupOption,
    MeasureOption,
    MethodOption,
    ViewState,
)
from app.services import news, storage
from app.services.analysis_inputs import (
    FREQ,
    GRAIN_ORDER,
    MAX_CHOSEN_POINTS,
    build_inputs,
    group_labels,
    grouping_columns,
    time_axis,
    time_column,
)
from app.services.anomalies import build_anomalies, mark_trend
from app.services.charts import build_charts
from app.services.context_service import get_context
from app.services.insights import build_insights, with_events
from app.services.measures import HOW_LABELS, ROWS, Measure, build_measure, measure_choices
from app.services.profile_service import get_profile, load_typed_data
from app.services.wording import GRAIN_NOUNS, humanize_column

MAX_CACHED_VIEWS = 20
# Bump when the analysis changes shape or content, so results saved by an older version of
# the app are rebuilt instead of shown (an old cache has no unusual days, for example).
CACHE_VERSION = "0.9.0"
MAX_FILTER_VALUES = 50
GRAIN_LABELS = {g: GRAIN_NOUNS[g].capitalize() for g in GRAIN_ORDER}


@dataclass
class ViewRequest:
    """What the user asked for. Every field is optional."""

    measure: str | None = None
    how: str | None = None
    grain: str | None = None
    start: str | None = None
    end: str | None = None
    group: str | None = None
    filters: list[str] = field(default_factory=list)  # "region=South"

    def cache_key(self) -> str:
        return json.dumps(asdict(self), sort_keys=True)


def _parse_date(value: str | None, name: str) -> pd.Timestamp | None:
    if not value:
        return None
    try:
        return pd.Timestamp(value)
    except ValueError as exc:
        raise AppError("INVALID_VIEW", f"{name} must be a date like 2024-01-31.") from exc


def parse_filters(raw: list[str], groups: list[str]) -> list[Filter]:
    filters = []
    for item in raw:
        column, sep, value = item.partition("=")
        if not sep or column not in groups:
            raise AppError("INVALID_VIEW", f"Cannot filter by {column or item!r}.")
        filters.append(Filter(column=column, value=value))
    return filters


def apply_filters(df: pd.DataFrame, filters: list[Filter]) -> pd.DataFrame:
    for f in filters:
        df = df[group_labels(df[f.column]) == f.value]
    return df


def _grain_options(dates: pd.Series, native: str | None) -> list[GrainOption]:
    if dates.empty:
        return []
    first, last = dates.min(), dates.max()
    finest = GRAIN_ORDER.index(native) if native in GRAIN_ORDER else 0
    options = []
    for index, grain in enumerate(GRAIN_ORDER):
        noun = GRAIN_NOUNS[grain]
        count = len(pd.period_range(first.to_period(FREQ[grain]), last.to_period(FREQ[grain])))
        reason = None
        if index < finest:
            reason = f"The data has at most one row per {GRAIN_NOUNS[GRAIN_ORDER[finest]]}."
        elif count < 2:
            reason = f"The dates cover less than two {noun}s."
        elif count > MAX_CHOSEN_POINTS:
            reason = f"Too many {noun}s to read. Pick a shorter date range."
        # Hours only make sense for data that has times of day.
        if grain == "hourly" and native != "hourly":
            continue
        options.append(
            GrainOption(
                grain=grain, label=GRAIN_LABELS[grain], available=reason is None, reason=reason
            )
        )
    return options


def _controls(df: pd.DataFrame, view_df: pd.DataFrame, profile: dict, context: dict) -> Controls:
    time = time_column(df, profile, context)
    choices = measure_choices(df, profile)
    groups = []
    for column in grouping_columns(df, profile):
        counts = group_labels(df[column]).value_counts()
        groups.append(
            GroupOption(
                column=column,
                label=humanize_column(column),
                values=[str(v) for v in counts.index[:MAX_FILTER_VALUES]],
            )
        )
    dates = df[time].dropna() if time else pd.Series(dtype="datetime64[ns]")
    view_dates = view_df[time].dropna() if time else dates
    native = (profile.get("time") or {}).get("grain")
    details = next((c["details"] for c in profile["column_details"] if c["name"] == time), {})
    if details.get("from_year"):
        native = "yearly"  # a column of years (2019, 2020) has nothing finer

    default, choice = build_measure(df, profile, context, None, None, time)
    auto_axis = time_axis(df, profile, context)
    return Controls(
        measures=[
            MeasureOption(
                id=c.id,
                label=c.label,
                methods=[
                    MethodOption(
                        how=m.how,
                        label=HOW_LABELS[m.how],
                        recommended=m.recommended,
                        reason=m.reason,
                    )
                    for m in c.methods
                ],
            )
            for c in choices
        ],
        grains=_grain_options(view_dates, native),
        groups=groups,
        date_min=dates.min().date().isoformat() if len(dates) else None,
        date_max=dates.max().date().isoformat() if len(dates) else None,
        recommended=ViewState(
            measure=default.id,
            how=default.how,
            grain=auto_axis.grain if auto_axis else None,
        ),
    )


def _cached(session_id: str, key: str) -> Analysis | None:
    cache = storage.read_json(session_id, storage.ANALYSIS_FILE) or {}
    if cache.get("version") != CACHE_VERSION:
        return None
    entry = cache.get("views", {}).get(key)
    return Analysis(**entry) if entry else None


def _remember(session_id: str, key: str, analysis: Analysis) -> None:
    cache = storage.read_json(session_id, storage.ANALYSIS_FILE) or {}
    views = cache.get("views", {}) if cache.get("version") == CACHE_VERSION else {}
    views.pop(key, None)
    views[key] = analysis.model_dump()
    while len(views) > MAX_CACHED_VIEWS:  # oldest first, as dicts keep insertion order
        views.pop(next(iter(views)))
    storage.write_json(
        session_id, storage.ANALYSIS_FILE, {"version": CACHE_VERSION, "views": views}
    )


@dataclass
class LoadedView:
    """The rows and the measure for a request, before any chart is made."""

    profile: dict
    context: dict
    full: pd.DataFrame  # every row
    df: pd.DataFrame  # after filters and the date range
    time: str | None
    groups: list[str]
    filters: list[Filter]
    start: pd.Timestamp | None
    end: pd.Timestamp | None
    measure: Measure
    notes: list[str]


def load_view(session_id: str, request: ViewRequest) -> LoadedView:
    profile = get_profile(session_id)
    context = get_context(session_id).model_dump()
    full = load_typed_data(session_id)
    time = time_column(full, profile, context)
    group_names = grouping_columns(full, profile)
    notes: list[str] = []

    # Filters and the date range narrow the rows; everything after works on what is left.
    filters = parse_filters(request.filters, group_names)
    df = apply_filters(full, filters)
    start = _parse_date(request.start, "start")
    end = _parse_date(request.end, "end")
    if time and (start is not None or end is not None):
        dates = df[time]
        if start is not None:
            df = df[dates >= start]
        if end is not None:
            # An end date means the whole of that day.
            df = df[df[time] < end + pd.Timedelta(days=1)]

    if request.group and request.group not in group_names:
        raise AppError("INVALID_VIEW", f"Cannot group by {request.group!r}.")

    measure, choice = build_measure(full, profile, context, request.measure, request.how, time)
    if request.measure and request.measure != measure.id:
        notes.append(
            f"{request.measure!r} is not a measure in this data, so {choice.label} is shown."
        )
    elif request.how and request.how != measure.how:
        notes.append(
            f"{HOW_LABELS.get(request.how, request.how)} does not suit {choice.label}, "
            f"so {HOW_LABELS[measure.how].lower()} is used."
        )
    return LoadedView(
        profile, context, full, df, time, group_names, filters, start, end, measure, notes
    )


def focus_request(session_id: str) -> ViewRequest:
    """The view the user asked for after upload, or an empty one (the app decides)."""
    focus = storage.read_json(session_id, storage.FOCUS_FILE) or {}
    if focus.get("mode") != "custom":
        return ViewRequest()
    return ViewRequest(
        measure=focus.get("measure"),
        how=focus.get("how"),
        grain=focus.get("grain"),
        start=focus.get("start"),
        end=focus.get("end"),
        group=focus.get("group"),
        filters=list(focus.get("filters") or []),
    )


def get_analysis(session_id: str, request: ViewRequest | None = None) -> Analysis:
    """Charts and insight cards for one view. Cached until the data or the context changes.

    With no choices at all, the user's focus (if they set one) is the view.
    """
    if request is None or request == ViewRequest():
        request = focus_request(session_id)
    key = request.cache_key()
    cached = _cached(session_id, key)
    if cached is not None:
        return cached

    v = load_view(session_id, request)
    profile, context, full, df = v.profile, v.context, v.full, v.df
    filters, start, end, measure, notes = v.filters, v.start, v.end, v.measure, v.notes

    controls = _controls(full, df, profile, context)
    grain = request.grain
    if grain:
        option = next((g for g in controls.grains if g.grain == grain), None)
        if option is None or not option.available:
            notes.append(
                option.reason if option and option.reason else f"{grain!r} is not a time scale."
            )
            grain = None

    if df.empty:
        notes.append("No rows match these choices. Widen the date range or remove a filter.")
        charts, insights, anomalies, inputs = [], [], [], None
    else:
        inputs = build_inputs(df, profile, context, measure, grain, request.group)
        inputs.filters = [f"{f.column}={f.value}" for f in filters]
        charts, insights = build_charts(inputs), build_insights(inputs)
        anomalies = build_anomalies(inputs, profile, context.get("region"))
        mark_trend(charts, anomalies, inputs.time.grain if inputs.time else None)
        insights = with_events(insights, anomalies)

    view = ViewState(
        measure=measure.id,
        how=measure.how,
        grain=inputs.time.grain if inputs and inputs.time else grain,
        start=start.date().isoformat() if start is not None else None,
        end=end.date().isoformat() if end is not None else None,
        group=inputs.groupings[0].column if inputs and inputs.groupings else request.group,
        filters=filters,
    )
    analysis = Analysis(
        charts=charts,
        insights=insights,
        anomalies=anomalies,
        news_enabled=news.news_available(),
        view=view,
        controls=controls,
        notes=notes,
        rows=len(df),
        generated_at=datetime.now(UTC).isoformat(),
    )
    _remember(session_id, key, analysis)
    return analysis


__all__ = ["ROWS", "ViewRequest", "get_analysis"]
