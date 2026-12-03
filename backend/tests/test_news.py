from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import get_settings
from app.main import app
from app.services import news

client = TestClient(app)
SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"

GUARDIAN_REPLY = {
    "response": {
        "results": [
            {
                "webTitle": "India begins 21-day lockdown",
                "webUrl": "https://www.theguardian.com/world/2020/mar/24/india-lockdown",
                "webPublicationDate": "2020-03-24T18:00:00Z",
                "fields": {"trailText": "Shops <strong>close</strong> across the country"},
            },
            {
                "webTitle": "India begins 21-day lockdown",  # the same story twice
                "webUrl": "https://www.theguardian.com/world/2020/mar/24/india-lockdown-live",
                "webPublicationDate": "2020-03-24T19:00:00Z",
            },
        ]
    }
}
GDELT_REPLY = {
    "articles": [
        {
            "url": "https://example.in/story",
            "title": "Festive sales jump",
            "seendate": "20261020T101500Z",
            "domain": "example.in",
        }
    ]
}


@pytest.fixture(autouse=True)
def settings(tmp_path, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "storage_dir", tmp_path)
    monkeypatch.setattr(s, "guardian_api_key", SecretStr("test-key"))
    monkeypatch.setattr(s, "news_enabled", True)
    return s


@pytest.fixture
def calls(monkeypatch):
    """Record every request instead of sending it."""
    made: list[tuple[str, dict]] = []

    def fake_get(url: str, params: dict) -> dict:
        made.append((url, params))
        return GUARDIAN_REPLY if url == news.GUARDIAN_URL else GDELT_REPLY

    monkeypatch.setattr(news, "_get", fake_get)
    return made


@pytest.fixture
def session_id():
    path = SAMPLES_DIR / "retail_sales.sample.csv"
    if not path.exists():
        pytest.skip("samples not generated")
    return client.post("/api/sessions", files={"file": (path.name, path.read_bytes())}).json()[
        "session_id"
    ]


def get_news(session_id: str, start: str, end: str, **params) -> dict:
    response = client.get(
        f"/api/sessions/{session_id}/news", params={"start": start, "end": end, **params}
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_guardian_headlines_for_an_old_stretch(session_id, calls):
    result = get_news(session_id, "2020-03-25", "2020-03-31")
    assert result["status"] == "ok"
    assert [i["title"] for i in result["items"]] == ["India begins 21-day lockdown"]
    assert result["items"][0]["snippet"] == "Shops close across the country"
    assert result["start"] == "2020-03-22" and result["end"] == "2020-04-03"
    # India's own news first (the Guardian's India tag), then everywhere if that was thin.
    url, params = calls[0]
    assert url == news.GUARDIAN_URL and params["tag"] == "world/india"
    assert params["q"] == "(retail OR shopping OR consumer OR sales OR spending OR economy)"
    assert params["from-date"] == "2020-03-22"
    wide = calls[1][1]
    assert "tag" not in wide and wide["q"].endswith(") AND India")
    assert all(url == news.GUARDIAN_URL for url, _ in calls)  # too old for GDELT


def test_stories_on_the_topic_come_first():
    def item(title, snippet=None):
        return news.NewsItem(title=title, url=f"https://x/{title}", source="x",
                             published="2020-04-01", snippet=snippet)  # fmt: skip

    items = [item("TV tonight: retiree celebs in India"), item("Police car crash in Melbourne"),
             item("Shops close", "Retail sales fall across India"),
             item("Consumer spending slumps")]  # fmt: skip
    ranked = news._on_topic(items, ["retail", "consumer", "spending"], "India")
    assert [i.title for i in ranked[:2]] == ["Shops close", "Consumer spending slumps"]
    assert "Police car crash in Melbourne" not in [i.title for i in ranked]


def test_only_topic_words_and_dates_leave_the_server(session_id, calls):
    get_news(session_id, "2020-03-25", "2020-03-31")
    sent = str(calls)
    for value in ("Electronics", "Smartphone", "South", "revenue_inr", "OL000001"):
        assert value not in sent


def test_focus_narrows_the_search(session_id, calls):
    get_news(session_id, "2020-03-25", "2020-03-31", focus="Electronics")
    assert calls[0][1]["q"].startswith("(Electronics OR retail")


def test_recent_dates_also_ask_gdelt(session_id, calls):
    recent = datetime.now(UTC).date() - timedelta(days=20)
    result = get_news(session_id, recent.isoformat(), recent.isoformat())
    assert [url for url, _ in calls] == [news.GUARDIAN_URL, news.GUARDIAN_URL, news.GDELT_URL]
    assert {i["source"] for i in result["items"]} == {"The Guardian", "example.in"}


def test_results_are_cached(session_id, calls):
    get_news(session_id, "2020-03-25", "2020-03-31")
    made = len(calls)
    get_news(session_id, "2020-03-25", "2020-03-31")
    assert len(calls) == made


def test_without_a_key_old_news_explains_why(session_id, calls, settings, monkeypatch):
    monkeypatch.setattr(settings, "guardian_api_key", None)
    result = get_news(session_id, "2020-03-25", "2020-03-31")
    assert result["status"] == "unavailable"
    assert "GUARDIAN_API_KEY" in result["message"]
    assert calls == []


def test_failures_are_not_cached(session_id, monkeypatch):
    attempts = []

    def broken(url: str, params: dict) -> dict:
        attempts.append(url)
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(news, "_get", broken)
    first = get_news(session_id, "2020-03-25", "2020-03-31")
    assert first["status"] == "unavailable" and "Try again later" in first["message"]
    get_news(session_id, "2020-03-25", "2020-03-31")
    assert len(attempts) == 2


def test_news_can_be_turned_off(session_id, calls, settings, monkeypatch):
    monkeypatch.setattr(settings, "news_enabled", False)
    assert get_news(session_id, "2020-03-25", "2020-03-31")["status"] == "off"
    assert calls == []
    analysis = client.get(f"/api/sessions/{session_id}/analysis").json()
    assert analysis["news_enabled"] is False


def test_bad_dates(session_id):
    response = client.get(
        f"/api/sessions/{session_id}/news", params={"start": "2020-03-31", "end": "2020-03-01"}
    )
    assert response.status_code == 400


def test_search_terms_for_data_with_no_known_topic():
    words, place = news.search_terms(
        {"domain": "general", "region": "Global", "primary_metric": "pop"}
    )
    assert words == ["pop"] and place is None
    assert news.search_terms({"domain": "hr", "region": "United States"})[1] == "US"


def test_unique_drops_repeats_and_bad_links():
    items = [
        news.NewsItem(title="A story", url="https://a", source="x", published=""),
        news.NewsItem(title="A  story!", url="https://b", source="y", published=""),
        news.NewsItem(title="No link", url="javascript:alert(1)", source="z", published=""),
    ]
    assert [i.url for i in news._unique(items)] == ["https://a"]
