"""Plain-word explanations of what the app found, and which headlines might be related.

Only when the user presses "Explain this". What is sent: the app's own sentences, with
every name from the data (products, branches, people...) swapped for a placeholder like
[A]. The AI never learns what the numbers are about beyond the column names. Its text is
checked: a number that was not sent means it made something up, so the app's own words
are shown instead.
"""

import re

from app.models.explain import (
    ExplainRequest,
    Explanation,
    RelatedHeadline,
    RelatedNews,
    RelatedRequest,
)
from app.services import llm
from app.services.context_service import get_context
from app.services.interpret import _values

EXPLAIN = {
    "name": "write_explanation",
    "description": "Explain the facts in plain words for someone new to data.",
    "parameters": {
        "type": "object",
        "properties": {
            "summary": {"type": "string", "description": "Two or three short sentences."},
            "next_step": {"type": "string", "description": "One practical thing to check."},
        },
        "required": ["summary"],
    },
}

EXPLAIN_RULES = """You explain numbers from a business spreadsheet to someone who has never
analysed data. Write two or three short, plain sentences: what happened, and what the facts
say about why. Then one practical next step.
- Use only the facts given. Do not add causes, events or numbers that are not there.
- Names are hidden as [A], [B]...: keep them exactly like that and never guess what they are.
- Copy numbers exactly as written (₹24.6 lakh, 25%). Do not calculate new ones.
- No jargon: say "usual", not "baseline"; "made up most of", not "contributed"."""

RELATED = {
    "name": "pick_headlines",
    "description": "Pick headlines that might plausibly relate to the change.",
    "parameters": {
        "type": "object",
        "properties": {
            "related": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "index": {"type": "integer"},
                        "reason": {"type": "string", "description": "Under 20 words."},
                    },
                    "required": ["index", "reason"],
                },
            }
        },
        "required": ["related"],
    },
}

RELATED_RULES = """You are shown a change in a business's numbers and news headlines from the
same days. Pick at most three headlines that could plausibly be connected, with a short
reason that says "may" or "could". Pick none if none fit. Never claim a headline caused the
change. Names in the change are hidden as [A], [B]..."""

NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
MIN_NAME = 2


def _placeholder(n: int) -> str:
    letters = ""
    n += 1
    while n:
        n, rest = divmod(n - 1, 26)
        letters = chr(65 + rest) + letters
    return f"[{letters}]"


class Hider:
    """Swaps names from the data for [A], [B]... and back."""

    def __init__(self, session_id: str):
        names = {v for values in _values(session_id).values() for v in values}
        # Numbers ("12", "2024") are left alone: hiding them would break the amounts.
        names = {n for n in names if not re.fullmatch(r"[\d\s.,:/-]+", n)}
        # Longest first, so "South East" is hidden before "South".
        self.names = sorted((n for n in names if len(n.strip()) >= MIN_NAME), key=len,
                            reverse=True)  # fmt: skip
        self.found: dict[str, str] = {}  # placeholder -> name

    def hide(self, text: str) -> str:
        for name in self.names:
            if name not in text:
                continue
            pattern = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)")
            if not pattern.search(text):
                continue
            tag = next((t for t, n in self.found.items() if n == name), None)
            if tag is None:
                tag = _placeholder(len(self.found))
                self.found[tag] = name
            text = pattern.sub(tag, text)
        return text

    def show(self, text: str) -> str:
        for tag, name in self.found.items():
            text = text.replace(tag, name)
        return text


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in NUMBER.findall(text)}


def _facts(request: ExplainRequest) -> str:
    lines = [request.title.strip(), *(f"- {line.strip()}" for line in request.lines if line)]
    return "\n".join(lines)[:3000]


def explain(session_id: str, request: ExplainRequest, transport=None) -> Explanation:
    hider = Hider(session_id)
    facts = _facts(request)
    sent = hider.hide(facts)
    own_words = request.title.strip()
    args = llm.call_function(EXPLAIN_RULES, sent, EXPLAIN, transport=transport)
    summary = str(args.get("summary") or "").strip()[:800]
    step = str(args.get("next_step") or "").strip()[:300] or None
    # Every number the AI wrote must be one it was given.
    made_up = _numbers(f"{summary} {step or ''}") - _numbers(sent)
    if not summary or made_up:
        return Explanation(
            text=own_words,
            checked=False,
            sent=sent,
            hidden=len(hider.found),
            note="The AI's wording used a number that is not in your data, so the app's own "
            "words are shown instead."
            if made_up
            else "The AI did not write an explanation. Try again.",
        )
    return Explanation(
        text=hider.show(summary),
        next_step=hider.show(step) if step else None,
        checked=True,
        sent=sent,
        hidden=len(hider.found),
    )


def related_news(session_id: str, request: RelatedRequest, transport=None) -> RelatedNews:
    hider = Hider(session_id)
    context = get_context(session_id)
    about = hider.hide(request.about)
    lines = [f"Change: {about}", f"Business: {context.domain_label}, {context.region}", ""]
    for i, h in enumerate(request.headlines):
        snippet = f" — {h.snippet[:200]}" if h.snippet else ""
        lines.append(f"{i}. {h.title}{snippet}")
    sent = "\n".join(lines)
    args = llm.call_function(RELATED_RULES, sent, RELATED, transport=transport)
    picked: list[RelatedHeadline] = []
    for item in args.get("related") or []:
        try:
            index = int(item.get("index"))
        except (TypeError, ValueError, AttributeError):
            continue
        if 0 <= index < len(request.headlines) and index not in {p.index for p in picked}:
            reason = hider.show(str(item.get("reason") or "").strip()[:200])
            picked.append(RelatedHeadline(index=index, reason=reason or "May be related."))
        if len(picked) == 3:
            break
    return RelatedNews(related=picked, sent=sent)
