import json

from pydantic import BaseModel, Field, field_validator

MAX_DOCUMENT_BYTES = 4_000_000  # text, chart data and a logo
MAX_LOGO_CHARS = 700_000  # about 500 KB of image as a data URL


class ReportCover(BaseModel):
    """The first page: who it is from and what it is."""

    organisation: str = Field(default="", max_length=120)
    title: str = Field(default="", max_length=160)
    subtitle: str = Field(default="", max_length=240)
    prepared_by: str = Field(default="", max_length=120)
    date: str = Field(default="", max_length=40)
    logo: str | None = None  # a data:image/png or data:image/jpeg URL

    @field_validator("logo")
    @classmethod
    def _logo(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        if not value.startswith(("data:image/png;base64,", "data:image/jpeg;base64,")):
            raise ValueError("The logo must be a PNG or JPEG image.")
        if len(value) > MAX_LOGO_CHARS:
            raise ValueError("The logo is too large. Use an image under 500 KB.")
        return value


class ReportDocument(BaseModel):
    """A report the user edits like a simple word processor.

    `doc` is the editor's document (ProseMirror JSON): headings, paragraphs with bold, italic
    and underline, lists, quotes, dividers, page breaks and charts. Charts carry their data,
    so the report stays as it was written even if the analysis changes.
    """

    version: int = 1
    cover: ReportCover = Field(default_factory=ReportCover)
    doc: dict

    @field_validator("doc")
    @classmethod
    def _doc(cls, value: dict) -> dict:
        if value.get("type") != "doc" or not isinstance(value.get("content", []), list):
            raise ValueError("This is not a report document.")
        if len(json.dumps(value)) > MAX_DOCUMENT_BYTES:
            raise ValueError("The report is too large. Remove some charts or pictures.")
        return value
