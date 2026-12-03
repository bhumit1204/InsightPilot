from typing import Literal

from pydantic import BaseModel

from app.models.analysis import ChartSpec


class Forecast(BaseModel):
    """What the next few periods may look like, as a range. Plain maths, no AI.

    reliability: "good" (past tests were close), "rough" (use as a hint), "none" (the data
    is too short or too uneven; `message` says why and there is no chart).
    """

    reliability: Literal["good", "rough", "none"]
    headline: str
    detail: str | None = None
    points: list[str] = []
    chart: ChartSpec | None = None
