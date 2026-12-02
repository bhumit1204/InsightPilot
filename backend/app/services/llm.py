"""A small client for OpenRouter's chat API, used only to turn a sentence into a request.

The model gets the question, column names and the date range; never rows or results. It
answers by calling one function, so its reply is data the app checks, not text it shows.
"""

import json
import logging
import re

import httpx

from app.core.config import get_settings
from app.core.errors import AppError

logger = logging.getLogger(__name__)

# Tests put a fake OpenRouter here.
TRANSPORT: httpx.BaseTransport | None = None


def ai_enabled() -> bool:
    settings = get_settings()
    return bool(settings.openrouter_api_key and settings.llm_model)


def _unavailable(reason: str) -> AppError:
    return AppError("AI_UNAVAILABLE", reason, status_code=503)


def _unwrap(value: dict) -> dict:
    """A call written out as {"name": ..., "arguments": {...}} instead of made: its arguments."""
    for key in ("arguments", "parameters", "args"):
        inner = value.get(key)
        if "name" in value and isinstance(inner, str):
            inner = _arguments(inner)
        if "name" in value and isinstance(inner, dict):
            return inner
    return value


def _arguments(text: str) -> dict:
    """The JSON object in a reply, even inside words, a code block or the model's thinking.

    The last object that parses is used: thinking comes first, the answer last.
    """
    text = re.sub(r"<think>.*?</think>", " ", text or "", flags=re.S)
    decoder = json.JSONDecoder()
    found: dict | None = None
    position = text.find("{")
    while position >= 0:
        try:
            value, length = decoder.raw_decode(text, position)
        except ValueError:
            position = text.find("{", position + 1)
            continue
        if isinstance(value, dict):
            found = value
        position = text.find("{", position + length)
    if found is None:
        raise ValueError("no JSON object")
    return _unwrap(found)


def _read(response: httpx.Response) -> dict:
    message = response.json()["choices"][0]["message"]
    for call in message.get("tool_calls") or []:
        raw = (call.get("function") or {}).get("arguments")
        if isinstance(raw, dict) and raw:
            return _unwrap(raw)
        if isinstance(raw, str) and raw.strip():
            return _arguments(raw)
    # Some models answer in text even when asked to call the function.
    return _arguments(message.get("content") or message.get("reasoning") or "")


def call_function(system: str, user: str, function: dict, transport=None) -> dict:
    """Ask the model to call `function` and return its arguments.

    `transport` lets tests answer instead of OpenRouter.
    """
    settings = get_settings()
    if not ai_enabled():
        raise _unavailable("AI is not set up on this server. You can still use the picks.")
    body = {
        "model": settings.llm_model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "tools": [{"type": "function", "function": function}],
        "tool_choice": {"type": "function", "function": {"name": function["name"]}},
        "temperature": 0,
        # Thinking models spend tokens before the call; too few and the call is cut off.
        "max_tokens": 4000,
        "reasoning": {"effort": "low"},
    }
    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key.get_secret_value()}",
        "X-Title": "InsightPilot",
    }
    reply_problem: Exception | None = None
    for attempt in range(2):
        if attempt:  # one more try, asking plainly for the call
            body["messages"] = [
                *body["messages"],
                {"role": "user", "content": f"Answer only by calling {function['name']}."},
            ]
        response = _post(settings, body, headers, transport)
        try:
            return _read(response)
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            reply_problem = exc
            # The reply holds only the model's words, never the user's data.
            logger.warning("AI reply could not be read (%s): %.500s", exc, response.text)
    raise _unavailable(
        "The AI's reply could not be understood. Try a shorter question, or use the picks."
    ) from reply_problem


def _post(settings, body: dict, headers: dict, transport) -> httpx.Response:
    try:
        with httpx.Client(
            transport=transport or TRANSPORT, timeout=settings.llm_timeout_seconds
        ) as client:
            response = client.post(settings.llm_url, json=body, headers=headers)
    except httpx.HTTPError as exc:
        logger.warning("AI request failed: %s", type(exc).__name__)
        raise _unavailable("The AI service could not be reached. Try again in a moment.") from exc
    if response.status_code == 429:
        raise _unavailable("The AI is busy (too many requests). Try again in a minute.")
    if response.status_code in (401, 403):
        raise _unavailable("The AI key was not accepted. Check OPENROUTER_API_KEY.")
    if response.status_code >= 400:
        logger.warning("AI request returned %s: %.300s", response.status_code, response.text)
        raise _unavailable("The AI service had a problem. Try again in a moment.")
    return response
