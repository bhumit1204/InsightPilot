from typing import Literal

from pydantic import BaseModel, Field

from app.models.analysis import Question
from app.models.dashboard import Tile, TileRender
from app.models.questions import Answer


class InterpretRequest(BaseModel):
    text: str = Field(min_length=2, max_length=300)


class Interpretation(BaseModel):
    """What the AI understood, after the app checked it, and the result the app computed.

    card: a custom card (`tile`, with `start`, `end` and `filters`) and its `render`.
    question: one of the app's questions and its `answer`.
    clarify: the app needs one more detail; `choices` are ready-made replies.
    unsupported: the app cannot do this yet; `message` says why.
    """

    kind: Literal["card", "question", "clarify", "unsupported"]
    sentence: str | None = None  # how the request was understood, in plain words
    tile: Tile | None = None
    start: str | None = None
    end: str | None = None
    filters: list[str] = []
    render: TileRender | None = None
    question: Question | None = None
    answer: Answer | None = None
    message: str | None = None
    choices: list[str] = []
    notes: list[str] = []  # what was changed or left out, in words
