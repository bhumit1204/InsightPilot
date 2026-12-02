from typing import Literal

from pydantic import BaseModel, Field

from app.models.analysis import ChartSpec

Show = Literal["number", "line", "lines", "bars", "table"]


class Tile(BaseModel):
    """One tile: what to show, how, and where it sits on a 12-column grid."""

    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")
    title: str | None = Field(default=None, max_length=120)  # empty: made from the choices
    measure: str | None = None  # empty: the main measure
    how: str | None = None
    show: Show = "line"
    by: str | None = None  # the group column for bars and tables
    split: str | None = None  # for "lines": one line per value of this column
    grain: str | None = None
    # For "number": "latest" compares the last period with the one before; "all" is one
    # number over every row in the filters and dates ("average salary for IT in November").
    over: Literal["latest", "all"] = "latest"
    # The tile's own dates and filters ("only IT, November"), on top of the dashboard's.
    start: str | None = None
    end: str | None = None
    filters: list[str] = Field(default_factory=list, max_length=10)
    x: int = Field(default=0, ge=0, le=11)
    y: int = Field(default=0, ge=0, le=500)
    w: int = Field(default=6, ge=2, le=12)
    h: int = Field(default=4, ge=2, le=12)


class Dashboard(BaseModel):
    """A dashboard: tiles and the filters that apply to all of them. Also the layout file."""

    version: Literal[1] = 1
    tiles: list[Tile] = Field(default_factory=list, max_length=24)
    start: str | None = None
    end: str | None = None
    filters: list[str] = Field(default_factory=list)  # "region=South"


class SavedDashboard(BaseModel):
    dashboard: Dashboard
    notes: list[str] = []  # tiles that did not fit this data, in words


class NumberTile(BaseModel):
    label: str  # "Revenue (INR) in 2025"
    value: str  # "₹112 crore"
    change: str | None = None  # "up 3.7% on 2024"
    direction: Literal["up", "down", "neutral"] = "neutral"


class TileRender(BaseModel):
    title: str
    chart: ChartSpec | None = None
    number: NumberTile | None = None
    message: str | None = None  # when there is nothing to show, why


class TileRequest(BaseModel):
    tile: Tile
    start: str | None = None
    end: str | None = None
    filters: list[str] = []
