"""How well the AI reads plain-English requests: python -m scripts.eval_ai

Runs every request in evals/ai_cases.json against the model in your .env and checks the
parts of the result each case names. Needs OPENROUTER_API_KEY and LLM_MODEL; free models
are rate-limited, so it waits between requests (--pause). Nothing from the data is sent:
the same checks as in the app apply.
"""

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

import httpx

from app.core.config import get_settings
from app.core.errors import AppError
from app.services import interpret, llm, samples

CASES = Path(__file__).resolve().parents[1] / "evals" / "ai_cases.json"


def actual(result) -> dict:
    """The parts of a result that cases can check."""
    out: dict = {"kind": result.kind, "message": result.message}
    if result.tile:
        t = result.tile
        out |= {
            "measure": t.measure,
            "how": t.how,
            "show": t.show,
            "by": t.by or t.split,
            "filters": sorted(result.filters),
            "start": result.start,
            "end": result.end,
        }
    if result.question:
        q = result.question
        out |= {"question": q.kind, "measure": q.measure, "by": q.group, "order": q.order,
                "filters": sorted(q.filters)}  # fmt: skip
    return out


def matches(expect: dict, got: dict) -> list[str]:
    wrong = []
    for key, want in expect.items():
        have = got.get(key)
        if key == "filters":
            want = sorted(want)
        if key == "how" and want == "mean" and have is None:
            continue  # the recommended method for averages
        if have != want:
            wrong.append(f"{key}: wanted {want!r}, got {have!r}")
    return wrong


def requests_left(settings) -> int | None:
    """Free-model requests left today on this OpenRouter key, if it says."""
    if "openrouter.ai" not in settings.llm_url:
        return None
    try:
        reply = httpx.get(
            "https://openrouter.ai/api/v1/key",
            headers={"Authorization": f"Bearer {settings.openrouter_api_key.get_secret_value()}"},
            timeout=10,
        ).json()["data"]
    except (httpx.HTTPError, KeyError, ValueError):
        return None
    daily = reply.get("free_model_daily_requests") or {}
    return daily.get("remaining")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pause", type=float, default=5.0, help="seconds between requests")
    parser.add_argument("--only", help="run cases whose text contains this")
    parser.add_argument("--start", type=int, default=1, help="begin at this case number")
    args = parser.parse_args()
    if not llm.ai_enabled():
        print("Set OPENROUTER_API_KEY and LLM_MODEL in backend/.env first.")
        return 2
    settings = get_settings()
    settings.storage_dir = Path(tempfile.mkdtemp())
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    if args.only:
        cases = [c for c in cases if args.only.lower() in c["text"].lower()]
    sessions: dict[str, str] = {}
    passed = 0
    print(f"Model: {settings.llm_model}")
    left = requests_left(settings)
    if left is not None:
        print(f"Free AI requests left today: {left} (the run needs about {len(cases)}).")
    print()
    tried = 0
    for i, case in enumerate(cases, 1):
        if i < args.start:
            continue
        tried += 1
        name = case["sample"]
        if name not in sessions:
            sessions[name] = samples.create_session_from_sample(name).session_id
        got, wrong = {}, []
        for attempt in range(3):
            try:
                got = actual(interpret.interpret(sessions[name], case["text"]))
                wrong = matches(case["expect"], got)
                break
            except AppError as error:
                got, wrong = {}, [f"error: {error.message}"]
                if error.code == "AI_DAILY_LIMIT":
                    print(f"\nStopped at case {i}: {error.message}")
                    print(f"Run again later with --start {i}.")
                    print(f"\n{passed} of {tried - 1} right so far.")
                    return 1
                if "busy" not in error.message or attempt == 2:
                    break
                print(f"     busy, waiting 30 s before trying case {i} again…")
                time.sleep(30)
        passed += not wrong
        mark = "ok  " if not wrong else "MISS"
        print(f"{mark} {i:>2}. {case['text']}")
        for line in wrong:
            print(f"         {line}")
        if wrong and got.get("_message"):
            choices = f" Choices: {', '.join(got['_choices'])}" if got.get("_choices") else ""
            print(f"         app said: {got['_message']}{choices}")
        if wrong and got.get("message"):
            print(f"         the reply said: {got['message']}")
        time.sleep(args.pause)
    print(f"\n{passed} of {tried} right ({passed / max(tried, 1):.0%}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
