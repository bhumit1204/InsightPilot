"""The user's focus: the measure, period, grouping and filters they said they need."""

from app.core.errors import AppError
from app.models.focus import Focus, FocusState
from app.services import storage
from app.services.analysis_service import LoadedView, ViewRequest, get_analysis, load_view
from app.services.wording import humanize_column


def _day(value) -> str:
    return f"{value.day} {value.strftime('%b %Y')}"


def describe(session_id: str, request: ViewRequest) -> str:
    """The view in one line: "Average salary for IT, by department, 1 Nov 2026 – 1 Dec 2026"."""
    return phrase(load_view(session_id, request), request.group)


def phrase(v: LoadedView, group: str | None = None) -> str:
    parts = [v.measure.what]
    if v.filters:
        parts[0] += " for " + " and ".join(f.value for f in v.filters)
    if group:
        parts.append(f"by {humanize_column(group).lower()}")
    if v.start is not None and v.end is not None:
        parts.append(f"{_day(v.start)} – {_day(v.end)}")
    elif v.start is not None:
        parts.append(f"from {_day(v.start)}")
    elif v.end is not None:
        parts.append(f"up to {_day(v.end)}")
    return ", ".join(parts)


def _request(focus: Focus) -> ViewRequest:
    return ViewRequest(
        measure=focus.measure,
        how=focus.how,
        grain=focus.grain,
        start=focus.start,
        end=focus.end,
        group=focus.group,
        filters=list(focus.filters),
    )


def get_focus(session_id: str) -> FocusState:
    storage.get_existing_session(session_id)
    saved = storage.read_json(session_id, storage.FOCUS_FILE)
    focus = Focus(**saved) if saved else Focus()
    sentence = describe(session_id, _request(focus)) if focus.mode == "custom" else None
    return FocusState(focus=focus, sentence=sentence)


def save_focus(session_id: str, focus: Focus) -> FocusState:
    storage.get_existing_session(session_id)
    if focus.mode != "custom":
        focus = Focus(mode=focus.mode)
    else:
        request = _request(focus)
        if request.start and request.end and request.start > request.end:
            raise AppError("INVALID_VIEW", "The start date is after the end date.")
        # Checks every choice (columns, filters, dates, time scale) before keeping them.
        analysis = get_analysis(session_id, request)
        if not analysis.charts and not analysis.insights:
            raise AppError("EMPTY_FOCUS", "No rows match these choices. Try a wider period.")
    storage.write_json(session_id, storage.FOCUS_FILE, focus.model_dump())
    return get_focus(session_id)
