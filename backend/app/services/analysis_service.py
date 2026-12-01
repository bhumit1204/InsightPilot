from datetime import UTC, datetime

from app.models.analysis import Analysis
from app.services import storage
from app.services.analysis_inputs import build_inputs
from app.services.charts import build_charts
from app.services.context_service import get_context
from app.services.insights import build_insights
from app.services.profile_service import get_profile, load_typed_data


def get_analysis(session_id: str) -> Analysis:
    """Charts and insight cards for the overview. Cached until the data or the context changes."""
    cached = storage.read_json(session_id, storage.ANALYSIS_FILE)
    if cached is not None:
        return Analysis(**cached)

    profile = get_profile(session_id)
    context = get_context(session_id).model_dump()
    inputs = build_inputs(load_typed_data(session_id), profile, context)
    analysis = Analysis(
        charts=build_charts(inputs),
        insights=build_insights(inputs),
        generated_at=datetime.now(UTC).isoformat(),
    )
    storage.write_json(session_id, storage.ANALYSIS_FILE, analysis.model_dump())
    return analysis
