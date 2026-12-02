"""Dashboards: tiles of charts and numbers that the user arranges, with shared filters.

A new dashboard is made from the analysis, so nobody starts from a blank page. Each tile is
worked out by the same rules as the rest of the app. A dashboard is kept with the upload
(and so deleted with it after 24 hours); its layout can be saved as a small file and loaded
again with a new upload of the same kind of file.
"""

import pandas as pd

from app.core.errors import AppError
from app.models.dashboard import Dashboard, NumberTile, SavedDashboard, Tile, TileRender
from app.services import storage
from app.services.analysis_inputs import Grouping, Inputs, build_inputs, group_totals
from app.services.analysis_service import ViewRequest, get_analysis, load_view
from app.services.charts import breakdown_chart, group_trend_chart, trend_chart
from app.services.focus import phrase
from app.services.measures import ROWS
from app.services.wording import format_percent, humanize_column, period_label

DASHBOARD_FILE = "dashboard.json"


def _starter(session_id: str) -> Dashboard:
    """A first dashboard from what the analysis found: numbers, the trend, the breakdowns."""
    analysis = get_analysis(session_id)
    view = analysis.view
    groups = [g.column for g in analysis.controls.groups]
    best = view.group or (groups[0] if groups else None)
    second = next((g for g in groups if g != best), None)
    has_time = analysis.controls.date_max is not None
    tiles: list[Tile] = [
        Tile(id="t1", show="number", measure=view.measure, x=0, y=0, w=4, h=2),
    ]
    if view.measure != ROWS:
        tiles.append(Tile(id="t2", show="number", measure=ROWS, x=4, y=0, w=4, h=2))
    if has_time:
        tiles.append(Tile(id="t3", show="line", measure=view.measure, x=0, y=2, w=12, h=4))
    if best:
        tiles.append(Tile(id="t4", show="bars", measure=view.measure, by=best, x=0, y=6, w=6, h=4))
    if second:
        tiles.append(
            Tile(id="t5", show="bars", measure=view.measure, by=second, x=6, y=6, w=6, h=4)
        )
    if has_time and best:
        tiles.append(
            Tile(id="t6", show="lines", measure=view.measure, split=best, x=0, y=10, w=12, h=4)
        )
    return Dashboard(tiles=tiles)


def check(session_id: str, dashboard: Dashboard) -> SavedDashboard:
    """Keep what fits this data: a loaded layout may come from another file."""
    analysis = get_analysis(session_id)
    measures = {m.id for m in analysis.controls.measures}
    groups = {g.column for g in analysis.controls.groups}
    notes: list[str] = []
    kept: list[Tile] = []
    for tile in dashboard.tiles:
        missing = [
            name
            for name in (tile.measure, tile.by, tile.split)
            if name and name not in measures | groups
        ]
        if (tile.measure and tile.measure not in measures) or missing:
            notes.append(
                f"Left out a tile about {', '.join(missing) or tile.measure}: "
                "this file has no such column."
            )
            continue
        own = [f for f in tile.filters if f.partition("=")[0] in groups]
        if len(own) < len(tile.filters):
            notes.append(f"Left out a filter of “{tile.title or tile.id}”: no such column.")
        kept.append(tile.model_copy(update={"filters": own}))
    filters = []
    for f in dashboard.filters:
        column = f.partition("=")[0]
        if column in groups:
            filters.append(f)
        else:
            notes.append(f"Left out the filter on {column}: this file has no such column.")
    return SavedDashboard(
        dashboard=dashboard.model_copy(update={"tiles": kept, "filters": filters}), notes=notes
    )


def get_dashboard(session_id: str) -> SavedDashboard:
    stored = storage.read_json(session_id, DASHBOARD_FILE)
    if stored:
        return SavedDashboard(dashboard=Dashboard(**stored))
    return SavedDashboard(dashboard=_starter(session_id))


def save_dashboard(session_id: str, dashboard: Dashboard) -> SavedDashboard:
    saved = check(session_id, dashboard)
    storage.write_json(session_id, DASHBOARD_FILE, saved.dashboard.model_dump())
    return saved


def reset_dashboard(session_id: str) -> SavedDashboard:
    storage.delete_file(session_id, DASHBOARD_FILE)
    return get_dashboard(session_id)


# --- one tile ------------------------------------------------------------------------------


def _number(inputs: Inputs) -> NumberTile:
    """The last complete period against the one before, or the total when there are no dates."""
    m = inputs.measure
    time = inputs.time
    if time is not None and len(time.periods) >= 2:
        key = inputs.df[time.column].dt.to_period(time.periods.freq)
        values = m.aggregate_by(inputs.df, key).reindex(time.periods)
        last, before = time.periods[-1], time.periods[-2]
        now, then = float(values[last]), float(values[before])
        label = f"{m.what} in {period_label(last, time.grain)}"
        if pd.notna(now) and pd.notna(then) and then:
            change = (now - then) / abs(then)
            return NumberTile(
                label=label,
                value=m.fmt(now),
                change=(
                    f"{'up' if change > 0 else 'down'} {format_percent(change)} on "
                    f"{period_label(before, time.grain)}"
                    if abs(change) >= 0.001
                    else f"the same as {period_label(before, time.grain)}"
                ),
                direction="up" if change > 0 else "down" if change < 0 else "neutral",
            )
        if pd.notna(now):
            return NumberTile(label=label, value=m.fmt(now))
    total = m.total(inputs.df)
    return NumberTile(label=m.what, value=m.fmt(total) if pd.notna(total) else "No data")


def _grouping(inputs: Inputs, column: str) -> Grouping:
    groups = int(inputs.df[column].nunique())
    return Grouping(column, humanize_column(column), groups, 1.0)


def render_tile(
    session_id: str, tile: Tile, start: str | None, end: str | None, filters: list[str]
) -> TileRender:
    # The tile's own dates and filters win over the dashboard's for the same column.
    own = {f.partition("=")[0] for f in tile.filters}
    filters = [f for f in filters if f.partition("=")[0] not in own] + list(tile.filters)
    request = ViewRequest(
        measure=tile.measure,
        how=tile.how,
        start=tile.start or start,
        end=tile.end or end,
        filters=filters,
    )
    v = load_view(session_id, request)
    m = v.measure
    for column in (tile.by, tile.split):
        if column and column not in v.groups:
            raise AppError("INVALID_TILE", f"This file has no column {column!r} to group by.")
    if v.df.empty:
        return TileRender(title=tile.title or m.what, message="No rows match these filters.")
    inputs = build_inputs(v.df, v.profile, v.context, m, tile.grain)

    if tile.show == "number" and tile.over == "all":
        total = m.total(v.df)
        number = NumberTile(label=phrase(v), value=m.fmt(total) if pd.notna(total) else "No data")
        return TileRender(title=tile.title or number.label, number=number)
    if tile.show == "number":
        # A headline number reads best as a whole year against the year before, when the
        # data has two complete years; otherwise the time scale the charts use.
        if tile.grain is None:
            yearly = build_inputs(v.df, v.profile, v.context, m, "yearly")
            if yearly.time is not None and len(yearly.time.periods) >= 2:
                inputs = yearly
        number = _number(inputs)
        return TileRender(title=tile.title or number.label, number=number)

    chart = None
    if tile.show == "line":
        chart = trend_chart(inputs)
        missing = "This file has no dates to draw a line over time."
    elif tile.show == "lines":
        column = tile.split or tile.by
        if not column:
            raise AppError("INVALID_TILE", "One line per group needs a column of groups.")
        chart = group_trend_chart(inputs, _grouping(inputs, column))
        missing = "This needs dates and a column of groups."
        if any(f.column == column for f in v.filters):
            label = humanize_column(column).lower()
            missing = f"The filter leaves one {label}. Remove it to compare them over time."
    else:  # bars and tables
        column = tile.by
        if not column:
            raise AppError("INVALID_TILE", "Bars and tables need a column to group by.")
        if group_totals(inputs.df, column, m).empty:
            chart = None
        else:
            chart = breakdown_chart(inputs, _grouping(inputs, column), "tile")
        missing = "There is not enough data in these groups."
    if chart is None:
        return TileRender(title=tile.title or m.what, message=missing)
    chart.id = tile.id
    return TileRender(title=tile.title or chart.title, chart=chart)
