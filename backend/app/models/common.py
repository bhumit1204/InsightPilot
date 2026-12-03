from pydantic import BaseModel


class HealthStatus(BaseModel):
    status: str
    version: str = ""
    ai: bool = False  # whether "Ask anything" can be used
    # Upload limits, so the upload page always shows what this server takes.
    max_upload_mb: int = 0
    max_rows: int = 0  # 0: no limit
    max_excel_mb: int = 0
    accepted: list[str] = []


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list | dict | None = None


class ErrorResponse(BaseModel):
    """The shape of every error the API returns."""

    error: ErrorBody
