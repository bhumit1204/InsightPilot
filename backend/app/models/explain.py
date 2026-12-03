from pydantic import BaseModel, Field


class ExplainRequest(BaseModel):
    """Facts the app already shows (an answer, an unusual day), to put in plain words."""

    title: str = Field(min_length=2, max_length=300)
    lines: list[str] = Field(default_factory=list, max_length=12)


class Explanation(BaseModel):
    text: str  # two or three plain sentences, real names put back
    next_step: str | None = None  # one practical thing to check
    checked: bool  # every number in the text was among the numbers sent
    sent: str  # exactly what went to the AI, names hidden
    hidden: int = 0  # how many names were swapped for placeholders
    note: str | None = None  # why the app's own words are shown instead


class Headline(BaseModel):
    title: str = Field(max_length=400)
    snippet: str | None = Field(default=None, max_length=600)


class RelatedRequest(BaseModel):
    about: str = Field(min_length=2, max_length=300)  # "Revenue on 13 Jan was 25% below usual"
    headlines: list[Headline] = Field(min_length=1, max_length=20)


class RelatedHeadline(BaseModel):
    index: int
    reason: str


class RelatedNews(BaseModel):
    related: list[RelatedHeadline]
    sent: str
