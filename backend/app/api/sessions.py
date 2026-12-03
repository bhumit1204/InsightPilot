from datetime import date
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status

from app.core.ai_quota import ai_quota
from app.core.config import get_settings
from app.core.errors import AppError
from app.models.analysis import Analysis
from app.models.cleaning import CleanLog, CleanRequest, CleanResult
from app.models.common import ErrorResponse
from app.models.context import ContextResponse, ContextUpdate
from app.models.dashboard import Dashboard, SavedDashboard, TileRender, TileRequest
from app.models.explain import ExplainRequest, Explanation, RelatedNews, RelatedRequest
from app.models.focus import Focus, FocusState
from app.models.forecast import Forecast
from app.models.interpret import Interpretation, InterpretRequest
from app.models.news import NewsResult
from app.models.profile import Profile
from app.models.questions import Answer, Question, QuestionOptions
from app.models.report_doc import ReportDocument
from app.models.session import SessionCreated, SessionInfo
from app.services import (
    analysis_service,
    cleaning,
    context_service,
    dashboard,
    explain,
    focus,
    forecast,
    interpret,
    news,
    questions,
    storage,
)
from app.services.file_check import ACCEPTED
from app.services.profile_service import get_profile
from app.services.session_service import create_session_from_bytes
from app.services.usability import get_readiness


def _pdf():
    """The PDF makers, loaded on first use: their chart and PDF libraries take about 70 MB,
    which a small server should not hold until someone asks for a report."""
    from app.services import report, report_editor

    return report, report_editor


# Every route can fail with the shared error format; listing it gives the frontend its type.
ERRORS = {
    400: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    413: {"model": ErrorResponse},
    415: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
    429: {"model": ErrorResponse},
}

router = APIRouter(prefix="/sessions", tags=["sessions"], responses=ERRORS)


def read_upload(file: UploadFile) -> bytes:
    filename = (file.filename or "").lower()
    if not filename.endswith(ACCEPTED):
        if filename.endswith(".xls"):
            message = "Old Excel (.xls) files can't be read. In Excel, use Save As → .xlsx or .csv."
        else:
            message = "Please upload a .csv or .xlsx file."
        raise AppError("UNSUPPORTED_FILE", message, 415)

    limit = get_settings().max_upload_bytes
    raw = file.file.read(limit + 1)  # read one byte past the limit to detect oversize files
    if len(raw) > limit:
        raise AppError(
            "FILE_TOO_LARGE",
            f"The file is larger than {get_settings().max_upload_mb} MB. Zipping it as .csv.gz "
            "makes it much smaller.",
            413,
        )
    return raw


@router.post("", response_model=SessionCreated, status_code=status.HTTP_201_CREATED)
def create_session(file: Annotated[UploadFile, File()]) -> SessionCreated:
    raw = read_upload(file)
    return create_session_from_bytes(raw, Path(file.filename or "data.csv").name)


@router.get("/{session_id}", response_model=SessionInfo)
def read_session(session_id: str) -> SessionInfo:
    """File name, upload time and the original shape of the data."""
    storage.get_existing_session(session_id)
    metadata = storage.read_json(session_id, "metadata.json")
    if metadata is None:
        raise AppError("SESSION_NOT_FOUND", "Session not found or expired.", 404)
    known = set(SessionInfo.model_fields)
    info = SessionInfo(**{k: v for k, v in metadata.items() if k in known})
    info.readiness = get_readiness(session_id)
    return info


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(session_id: str) -> Response:
    storage.delete_session(session_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{session_id}/profile", response_model=Profile)
def read_profile(session_id: str, refresh: bool = False) -> dict:
    """Column types, roles, statistics and data-quality warnings. Cached after the first call."""
    return get_profile(session_id, refresh=refresh)


@router.post("/{session_id}/clean", response_model=CleanResult)
def clean(session_id: str, request: CleanRequest) -> CleanResult:
    """Apply one cleaning fix, log it, and return the rebuilt profile."""
    applied = cleaning.apply_fix(session_id, request)
    return CleanResult(applied=applied, profile=get_profile(session_id))


@router.get("/{session_id}/clean/log", response_model=CleanLog)
def cleaning_log(session_id: str) -> dict:
    return cleaning.get_log(session_id)


@router.post("/{session_id}/clean/reset", response_model=Profile)
def reset_cleaning(session_id: str) -> dict:
    """Undo all fixes and return the profile of the original data."""
    return cleaning.reset(session_id)


@router.get("/{session_id}/context", response_model=ContextResponse)
def read_context(session_id: str) -> ContextResponse:
    """The guessed (or confirmed) context, plus the choices for each dropdown."""
    return ContextResponse(
        context=context_service.get_context(session_id),
        options=context_service.get_options(session_id),
    )


@router.put("/{session_id}/context", response_model=ContextResponse)
def confirm_context(session_id: str, update: ContextUpdate) -> ContextResponse:
    """Confirm the context, optionally changing some fields."""
    return ContextResponse(
        context=context_service.update_context(session_id, update),
        options=context_service.get_options(session_id),
    )


def view_request(
    measure: str | None = None,
    how: str | None = None,
    grain: str | None = None,
    start: str | None = None,
    end: str | None = None,
    group: str | None = None,
    filter: Annotated[list[str], Query()] = [],  # noqa: A002, B006 - "region=South"
) -> analysis_service.ViewRequest:
    """The view parameters shared by the analysis and the PDF report."""
    return analysis_service.ViewRequest(
        measure=measure, how=how, grain=grain, start=start, end=end, group=group, filters=filter
    )


@router.get("/{session_id}/analysis", response_model=Analysis)
def read_analysis(
    session_id: str, request: Annotated[analysis_service.ViewRequest, Depends(view_request)]
) -> Analysis:
    """Up to four charts and five plain-sentence insights for one view of the data.

    Every parameter is optional; the app recommends the rest. `controls` in the response lists
    every choice that makes sense for this data, so the frontend never offers a bad one.
    """
    return analysis_service.get_analysis(session_id, request)


@router.get("/{session_id}/focus", response_model=FocusState)
def read_focus(session_id: str) -> FocusState:
    """What the user said they need after upload (mode "unset" until they choose)."""
    return focus.get_focus(session_id)


@router.put("/{session_id}/focus", response_model=FocusState)
def write_focus(session_id: str, body: Focus) -> FocusState:
    """Keep the user's choices; with mode "custom" they become the default view everywhere."""
    return focus.save_focus(session_id, body)


@router.post(
    "/{session_id}/interpret", response_model=Interpretation, dependencies=[Depends(ai_quota)]
)
def interpret_request(session_id: str, body: InterpretRequest) -> Interpretation:
    """Understand a request in plain words with AI and answer it with the app's own code.

    Only the sentence, the column names and the date range go to the AI, never the data.
    """
    storage.get_existing_session(session_id)
    return interpret.interpret(session_id, body.text)


@router.post("/{session_id}/explain", response_model=Explanation, dependencies=[Depends(ai_quota)])
def explain_facts(session_id: str, body: ExplainRequest) -> Explanation:
    """Put facts the app found into plain words with AI, only when the user asks.

    Names from the data are hidden as [A], [B]... before sending; `sent` shows exactly what
    went. Every number in the AI's text is checked against the numbers sent.
    """
    storage.get_existing_session(session_id)
    return explain.explain(session_id, body)


@router.post(
    "/{session_id}/news/related", response_model=RelatedNews, dependencies=[Depends(ai_quota)]
)
def related_news(session_id: str, body: RelatedRequest) -> RelatedNews:
    """Which headlines might be connected to a change (possible context, never a cause)."""
    storage.get_existing_session(session_id)
    return explain.related_news(session_id, body)


@router.get("/{session_id}/forecast", response_model=Forecast)
def read_forecast(
    session_id: str, request: Annotated[analysis_service.ViewRequest, Depends(view_request)]
) -> Forecast:
    """What the next few months may look like, as a range, from the data's own trend and
    seasons. Plain maths, no AI; says so when the data is too short or too uneven."""
    return forecast.forecast(session_id, request)


@router.get("/{session_id}/questions", response_model=QuestionOptions)
def suggested_questions(session_id: str) -> QuestionOptions:
    """Ready-made questions that suit this data, and the periods questions can compare."""
    return questions.options(session_id)


@router.post("/{session_id}/ask", response_model=Answer)
def ask(session_id: str, question: Question) -> Answer:
    """Answer one question (top, growth, compare or peak) in a sentence, with a chart."""
    return questions.answer(session_id, question)


@router.get("/{session_id}/news", response_model=NewsResult)
def news_around(session_id: str, start: date, end: date, focus: str | None = None) -> NewsResult:
    """Headlines from around an unusual stretch. Only a few topic words and the dates are
    sent to the news services, never the data."""
    storage.get_existing_session(session_id)
    if end < start:
        raise AppError("INVALID_DATES", "The end date is before the start date.")
    return news.find_news(session_id, start, end, focus)


@router.get(
    "/{session_id}/report.pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}, "description": "The PDF report"}},
)
def download_report(
    session_id: str, request: Annotated[analysis_service.ViewRequest, Depends(view_request)]
) -> Response:
    """A PDF of the current view: findings, unusual days and charts. Same parameters as
    /analysis, so the PDF matches what is on screen."""
    report, _ = _pdf()
    pdf, filename = report.build_report(session_id, request)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@router.get("/{session_id}/dashboard", response_model=SavedDashboard)
def read_dashboard(session_id: str) -> SavedDashboard:
    """The saved dashboard, or a starter one made from the analysis."""
    return dashboard.get_dashboard(session_id)


@router.put("/{session_id}/dashboard", response_model=SavedDashboard)
def write_dashboard(session_id: str, body: Dashboard) -> SavedDashboard:
    """Save the dashboard (also used to load a layout file). Tiles about columns this file
    does not have are left out, and `notes` says which."""
    return dashboard.save_dashboard(session_id, body)


@router.delete("/{session_id}/dashboard", response_model=SavedDashboard)
def reset_dashboard(session_id: str) -> SavedDashboard:
    """Throw the dashboard away and start again from the starter one."""
    return dashboard.reset_dashboard(session_id)


@router.post("/{session_id}/tiles", response_model=TileRender)
def render_tile(session_id: str, body: TileRequest) -> TileRender:
    """Work out one tile: a chart or a number, with the dashboard's filters applied."""
    return dashboard.render_tile(session_id, body.tile, body.start, body.end, body.filters)


@router.get("/{session_id}/report-document", response_model=ReportDocument)
def read_report_document(session_id: str) -> ReportDocument:
    """The report being edited, or a starter one written from the analysis."""
    return _pdf()[1].get_document(session_id)


@router.put("/{session_id}/report-document", response_model=ReportDocument)
def write_report_document(session_id: str, body: ReportDocument) -> ReportDocument:
    """Save the report as it is in the editor."""
    storage.get_existing_session(session_id)
    return _pdf()[1].save_document(session_id, body)


@router.delete("/{session_id}/report-document", response_model=ReportDocument)
def reset_report_document(session_id: str) -> ReportDocument:
    """Throw the edits away and start again from the starter report."""
    return _pdf()[1].reset_document(session_id)


@router.post(
    "/{session_id}/report-document/pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}, "description": "The report as a PDF"}},
)
def report_document_pdf(session_id: str, body: ReportDocument) -> Response:
    """The report exactly as it is in the editor (saved or not), as a PDF."""
    storage.get_existing_session(session_id)
    pdf, filename = _pdf()[1].to_pdf(session_id, body)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )
