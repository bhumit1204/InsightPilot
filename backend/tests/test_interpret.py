import json
from pathlib import Path

import httpx
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import get_settings
from app.main import app
from app.services import interpret, llm

client = TestClient(app)
SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"


@pytest.fixture(autouse=True)
def temp_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "storage_dir", tmp_path)


class FakeAI:
    """Stands in for OpenRouter: records what was sent and answers with a function call."""

    def __init__(self, monkeypatch, reply: dict | None = None, status: int = 200, text=None,
                 replies: list | None = None):  # fmt: skip
        self.sent: list[dict] = []
        self.reply, self.status, self.text = reply, status, text
        self.replies = replies  # raw messages, one per call
        settings = get_settings()
        monkeypatch.setattr(settings, "openrouter_api_key", SecretStr("test-key"))
        monkeypatch.setattr(settings, "llm_model", "test/model")
        monkeypatch.setattr(llm, "TRANSPORT", httpx.MockTransport(self.handle))

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.sent.append(json.loads(request.content))
        if self.status != 200:
            # A long wait asked for: the app gives up at once instead of sleeping in tests.
            return httpx.Response(
                self.status, json={"error": "nope"}, headers={"Retry-After": "60"}
            )
        if self.replies:
            return httpx.Response(200, json={"choices": [{"message": self.replies.pop(0)}]})
        if self.text is not None:
            message = {"role": "assistant", "content": self.text}
        else:
            call = {"function": {"name": "make_request", "arguments": json.dumps(self.reply)}}
            message = {"role": "assistant", "tool_calls": [call]}
        return httpx.Response(200, json={"choices": [{"message": message}]})


def start(name: str) -> str:
    if not (SAMPLES_DIR / f"{name}.sample.csv").exists():
        pytest.skip("samples not generated")
    return client.post(f"/api/samples/{name}/sessions").json()["session_id"]


def ask(session_id: str, text: str) -> dict:
    response = client.post(f"/api/sessions/{session_id}/interpret", json={"text": text})
    assert response.status_code == 200, response.text
    return response.json()


def test_without_a_key_the_app_says_so(monkeypatch):
    monkeypatch.setattr(get_settings(), "openrouter_api_key", None)
    assert client.get("/api/health").json()["ai"] is False
    session_id = start("hr_employees")
    response = client.post(f"/api/sessions/{session_id}/interpret", json={"text": "hello"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "AI_UNAVAILABLE"


def test_average_salary_for_one_department(monkeypatch):
    ai = FakeAI(monkeypatch, {
        "action": "card", "measure": "annual_salary_inr", "how": "mean", "show": "number",
        "filters": [{"value": "HR dept"}],
    })  # fmt: skip
    session_id = start("hr_employees")
    result = ask(session_id, "average salary of HR dept")
    assert result["kind"] == "card"
    assert result["filters"] == ["department=HR"]
    df = pd.read_csv(SAMPLES_DIR / "hr_employees.sample.csv")
    expected = df[df.department == "HR"].annual_salary_inr.mean()
    number = result["render"]["number"]
    assert "HR" in number["label"] and "Average" in number["label"]
    digits = float(number["value"].replace("₹", "").replace(",", "").split()[0])
    unit = 1e5 if "lakh" in number["value"] else 1e7 if "crore" in number["value"] else 1
    assert abs(digits * unit - expected) / expected < 0.01
    assert result["sentence"].startswith("Average")

    # Only the question and the column names went to the AI: no values, no rows.
    sent = json.dumps(ai.sent)
    assert "annual_salary_inr" in sent and "average salary of HR dept" in sent
    for private in ("Engineering", "Mumbai", "E00001", "928000"):
        assert private not in sent


def test_total_in_a_date_range_and_region(monkeypatch):
    FakeAI(monkeypatch, {
        "action": "card", "measure": "revenue_inr", "how": "sum", "show": "number",
        "start": "2024-11-01", "end": "2024-12-01",
        "filters": [{"column": "region", "value": "east"}],
    })  # fmt: skip
    session_id = start("retail_sales")
    result = ask(session_id, "total revenue in the east from 1 nov to 1 dec 2024")
    assert result["start"] == "2024-11-01" and result["end"] == "2024-12-01"
    assert result["filters"] == ["region=East"]
    assert "1 Nov 2024 – 1 Dec 2024" in result["sentence"]
    assert result["tile"]["over"] == "all"


def test_bars_by_group_and_a_question(monkeypatch):
    FakeAI(monkeypatch, {"action": "card", "measure": "annual salary", "show": "bars",
                         "by": "City", "how": "median"})  # fmt: skip
    session_id = start("hr_employees")
    result = ask(session_id, "typical salary by city")
    assert result["tile"]["by"] == "city" and result["tile"]["measure"] == "annual_salary_inr"
    assert result["render"]["chart"]["kind"] == "bar"

    FakeAI(monkeypatch, {"action": "question", "question": "top", "by": "region"})
    session_id = start("retail_sales")
    result = ask(session_id, "which region sells the most?")
    assert result["kind"] == "question" and result["answer"]["headline"]


def test_names_that_are_not_in_the_data(monkeypatch):
    FakeAI(monkeypatch, {"action": "card", "show": "number", "filters": [{"value": "Narnia"}]})
    session_id = start("hr_employees")
    result = ask(session_id, "salary in narnia")
    assert result["kind"] == "clarify" and "Narnia" in result["message"]


def test_matching_values_on_the_server():
    values = {"dept": ["Information Technology", "Human Resources", "Sales"], "city": ["Pune"]}
    assert interpret._match_value("IT", None, values) == (("dept", "Information Technology"), [])
    assert interpret._match_value("it dept", "dept", values)[0] == (
        "dept",
        "Information Technology",
    )
    assert interpret._match_value("sales team", None, values)[0] == ("dept", "Sales")
    assert interpret._match_value("Sails", None, values)[0] == ("dept", "Sales")
    assert interpret._match_value("hr", None, values)[0] == ("dept", "Human Resources")
    eng = {"dept": ["Engineering", "Marketing", "Sales"]}
    assert interpret._match_value("engg dept", None, eng)[0] == ("dept", "Engineering")
    assert interpret._match_value("mktg", None, eng)[0] == ("dept", "Marketing")
    match, guesses = interpret._match_value("Mars", None, values)
    assert match is None


def test_replies_the_app_cannot_use(monkeypatch):
    FakeAI(
        monkeypatch, text='Sure! ```json\n{"action": "unsupported", "message": "No forecasts."}```'
    )
    session_id = start("hr_employees")
    assert ask(session_id, "forecast next year")["message"] == "No forecasts."

    FakeAI(monkeypatch, status=429)
    response = client.post(f"/api/sessions/{session_id}/interpret", json={"text": "hello"})
    assert response.status_code == 503 and "busy" in response.json()["error"]["message"]


def test_focus_becomes_the_default_view():
    session_id = start("retail_sales")
    assert client.get(f"/api/sessions/{session_id}/focus").json()["focus"]["mode"] == "unset"
    saved = client.put(f"/api/sessions/{session_id}/focus", json={
        "mode": "custom", "measure": "units_sold", "how": "sum", "filters": ["region=East"],
        "start": "2024-01-01", "end": "2024-12-31", "group": "category",
    })  # fmt: skip
    assert saved.status_code == 200, saved.text
    assert saved.json()["sentence"].startswith("Units sold for East, by category, 1 Jan 2024")
    view = client.get(f"/api/sessions/{session_id}/analysis").json()["view"]
    assert view["measure"] == "units_sold" and view["filters"] == [
        {"column": "region", "value": "East"}
    ]
    # Explore's own choices still win.
    other = client.get(f"/api/sessions/{session_id}/analysis?measure=revenue_inr").json()
    assert other["view"]["measure"] == "revenue_inr" and other["view"]["filters"] == []

    bad = client.put(f"/api/sessions/{session_id}/focus", json={"mode": "custom",
                                                               "filters": ["nope=1"]})  # fmt: skip
    assert bad.status_code == 400
    client.put(f"/api/sessions/{session_id}/focus", json={"mode": "recommended"})
    view = client.get(f"/api/sessions/{session_id}/analysis").json()["view"]
    assert view["filters"] == []


def test_why_one_day_was_low(monkeypatch):
    session_id = start("retail_sales")
    question = {"kind": "day", "period": "2024-01-13", "before": "2024-01-01..2024-01-12"}
    response = client.post(f"/api/sessions/{session_id}/ask", json=question)
    assert response.status_code == 200, response.text
    answer = response.json()
    assert "13 Jan 2024" in answer["headline"] and "1–12 Jan 2024" in answer["detail"]
    assert answer["news"]["start"] == "2024-01-13" and answer["news"]["label"] == "13 Jan 2024"
    assert [m["category"] for m in answer["chart"]["marks"]] == ["13 Jan 2024"]
    assert any("Saturday" in p for p in answer["points"])  # 13 Jan 2024 was a Saturday
    df = pd.read_csv(SAMPLES_DIR / "retail_sales.sample.csv", parse_dates=["date"])
    day = df[df.date == "2024-01-13"].revenue_inr.sum()
    assert f"{day / 1e5:.1f}".rstrip("0").rstrip(".") in answer["headline"].replace(",", "")

    FakeAI(monkeypatch, {"action": "question", "question": "day", "period": "2024-01-13",
                         "order": "least", "compare_start": "2024-01-01",
                         "compare_end": "2024-01-12"})  # fmt: skip
    result = ask(session_id, "why were sales low on 13th jan 2024 compared with 1-12 jan")
    assert result["kind"] == "question" and result["answer"]["question"]["kind"] == "day"
    assert result["answer"]["question"]["before"] == "2024-01-01..2024-01-12"
    assert result["sentence"].startswith("Why was")


def test_untidy_replies_are_still_read(monkeypatch):
    session_id = start("hr_employees")
    card = {"action": "card", "show": "number", "measure": "annual_salary_inr", "how": "mean"}
    # Thinking with braces first, then the answer in a code block.
    FakeAI(monkeypatch, text='<think>maybe {"action": "x"</think> Here: ```json\n'
           + json.dumps(card) + "\n```")  # fmt: skip
    assert ask(session_id, "average salary")["kind"] == "card"
    # A call written out in text instead of made.
    FakeAI(monkeypatch, text=json.dumps({"name": "make_request", "arguments": card}))
    assert ask(session_id, "average salary")["kind"] == "card"
    # An empty call, then a good one on the second try.
    empty = {"role": "assistant", "tool_calls": [{"function": {"name": "make_request",
                                                               "arguments": ""}}]}  # fmt: skip
    good = {"role": "assistant", "content": json.dumps(card)}
    ai = FakeAI(monkeypatch, replies=[empty, good])
    assert ask(session_id, "average salary")["kind"] == "card"
    assert len(ai.sent) == 2
    # Two bad replies: a clear message.
    FakeAI(monkeypatch, replies=[empty, {"role": "assistant", "content": "no idea"}])
    response = client.post(f"/api/sessions/{session_id}/interpret", json={"text": "hm"})
    assert response.status_code == 503 and "could not be understood" in response.text


def test_everyday_words_and_untidy_fields(monkeypatch):
    values = {"gender": ["Male", "Female"], "status": ["Active", "Exited"]}
    assert interpret._match_value("women", None, values)[0] == ("gender", "Female")
    assert interpret._match_value("people who left", None, values)[0] is None  # a phrase
    assert interpret._match_value("left", None, values)[0] == ("status", "Exited")

    # Fields under other names, filters as a dict, a word for the method.
    FakeAI(monkeypatch, {"kind": "card", "metric": "annual_salary_inr", "aggregation": "average",
                         "filter": {"gender": "women", "department": "sales"}})  # fmt: skip
    session_id = start("hr_employees")
    result = ask(session_id, "average salary of women in sales")
    assert result["kind"] == "card", result
    assert sorted(result["filters"]) == ["department=Sales", "gender=Female"]
    assert result["tile"]["how"] == "mean"

    # A value that is not there, in a column with few values: those values are offered.
    FakeAI(monkeypatch, {"action": "card", "filters": [{"column": "status", "value": "on leave"}]})
    result = ask(session_id, "salary of people on leave")
    assert result["kind"] == "clarify" and set(result["choices"]) == {"Active", "Exited"}


def test_several_models_fall_back(monkeypatch):
    ai = FakeAI(monkeypatch, {"action": "card", "show": "number"})
    monkeypatch.setattr(get_settings(), "llm_model", "a/one:free, b/two:free")
    ask(start("hr_employees"), "salary")
    assert ai.sent[0]["model"] == "a/one:free"
    assert ai.sent[0]["models"] == ["a/one:free", "b/two:free"]


def test_dates_written_in_the_request():
    assert interpret.dates_in("smartphone revenue from 1 nov to 1 dec 2025", 2025) == (
        "2025-11-01", "2025-12-01")  # fmt: skip
    assert interpret.dates_in("sales on 13th Jan", 2024) == ("2024-01-13", "2024-01-13")
    assert interpret.dates_in("units in 2024", None) == ("2024-01-01", "2024-12-31")
    assert interpret.dates_in("2025-03-01 to 2025-03-31", None) == ("2025-03-01", "2025-03-31")
    assert interpret.dates_in("total revenue", 2025) == (None, None)


def test_free_limits(monkeypatch):
    session_id = start("hr_employees")
    FakeAI(monkeypatch)
    daily = httpx.MockTransport(lambda r: httpx.Response(
        429, json={"error": {"message": "Rate limit exceeded: free-models-per-day"}}))  # fmt: skip
    monkeypatch.setattr(llm, "TRANSPORT", daily)
    response = client.post(f"/api/sessions/{session_id}/interpret", json={"text": "salary"})
    assert response.status_code == 429 and "used up" in response.json()["error"]["message"]

    calls = []

    def minute(request):  # busy once, then fine
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"retry-after": "0"}, json={"error": "busy"})
        call = {
            "function": {
                "name": "make_request",
                "arguments": json.dumps({"action": "card", "show": "number"}),
            }
        }
        return httpx.Response(200, json={"choices": [{"message": {"tool_calls": [call]}}]})

    monkeypatch.setattr(llm, "TRANSPORT", httpx.MockTransport(minute))
    assert ask(session_id, "salary")["kind"] == "card" and len(calls) == 2


def test_thinking_is_turned_off_or_kept_small(monkeypatch):
    ai = FakeAI(monkeypatch, {"action": "card", "show": "number"})
    session_id = start("hr_employees")
    ask(session_id, "salary")
    assert ai.sent[0]["reasoning"] == {"effort": "none"} and ai.sent[0]["max_tokens"] <= 1500

    # A model that cannot stop thinking says so; it is asked for the minimum from then on.
    good = {"role": "assistant", "content": json.dumps({"action": "card", "show": "number"})}
    calls: list[dict] = []

    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append(body)
        if body["reasoning"]["effort"] == "none":
            return httpx.Response(400, json={"error": {"message": "Reasoning is mandatory"}})
        return httpx.Response(200, json={"choices": [{"message": good}]})

    monkeypatch.setattr(llm, "TRANSPORT", httpx.MockTransport(handle))
    monkeypatch.setattr(get_settings(), "llm_model", "x/thinker:free")
    monkeypatch.setattr(llm, "_MUST_THINK", set())
    assert ask(session_id, "salary")["kind"] == "card"
    assert [c["reasoning"]["effort"] for c in calls] == ["none", "minimal"]
    ask(session_id, "salary")
    assert calls[-1]["reasoning"]["effort"] == "minimal" and len(calls) == 3


def test_each_visitor_gets_a_share_of_the_ai(monkeypatch):
    FakeAI(monkeypatch, {"action": "card", "show": "number"})
    monkeypatch.setattr(get_settings(), "ai_requests_per_hour", 2)
    session_id = start("hr_employees")
    me = {"x-forwarded-for": "203.0.113.5, 10.0.0.1"}
    for _ in range(2):
        ok = client.post(f"/api/sessions/{session_id}/interpret", json={"text": "salary"},
                         headers=me)  # fmt: skip
        assert ok.status_code == 200
    over = client.post(f"/api/sessions/{session_id}/interpret", json={"text": "salary"},
                       headers=me)  # fmt: skip
    assert over.status_code == 429 and over.json()["error"]["code"] == "AI_VISITOR_LIMIT"
    other = client.post(f"/api/sessions/{session_id}/interpret", json={"text": "salary"},
                        headers={"x-forwarded-for": "198.51.100.7"})  # fmt: skip
    assert other.status_code == 200  # someone else still has their share


def test_the_users_words_win_over_a_careless_reply(monkeypatch):
    """A real miss: the model answered "which region had the lowest growth" with category and
    most. The request's own words put region, least and the years back."""
    FakeAI(monkeypatch, {"action": "question", "question": "top", "by": "category",
                         "order": "most"})  # fmt: skip
    session_id = start("retail_sales")
    result = ask(session_id, "which region had the lowest revenue growth in 2024?")
    q = result["answer"]["question"]
    assert (q["kind"], q["group"], q["order"]) == ("growth", "region", "least")
    assert (q["before"], q["after"]) == ("2023", "2024")
    assert result["sentence"].startswith("Which region")
    assert "least" in result["answer"]["headline"] or "fell" in result["answer"]["headline"]
