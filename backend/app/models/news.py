from typing import Literal

from pydantic import BaseModel


class NewsItem(BaseModel):
    title: str
    url: str
    source: str  # "The Guardian", "economictimes.indiatimes.com"
    published: str  # ISO date
    snippet: str | None = None


class NewsResult(BaseModel):
    status: Literal["ok", "none_found", "unavailable", "off"]
    message: str | None = None  # in plain words when there are no headlines
    searched_for: str  # the words sent to the news services (never any of the data)
    start: str
    end: str
    items: list[NewsItem] = []
