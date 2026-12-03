"""A fair share of the AI for each visitor.

The free AI allowance belongs to the server's key and is shared by everyone, so each
visitor (by network address) gets a set number of AI requests an hour. Kept in memory:
a restart starts everyone afresh, which is fine for a limit like this.
"""

import math
import threading
import time
from collections import defaultdict, deque

from fastapi import Request

from app.core.config import get_settings
from app.core.errors import AppError

WINDOW_SECONDS = 3600
_lock = threading.Lock()
_seen: dict[str, deque[float]] = defaultdict(deque)


def visitor(request: Request) -> str:
    # Behind Render's proxy the visitor's address is the first one forwarded.
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def ai_quota(request: Request) -> None:
    """Used as a dependency on every route that calls the AI."""
    limit = get_settings().ai_requests_per_hour
    if not limit:
        return
    now = time.monotonic()
    who = visitor(request)
    with _lock:
        times = _seen[who]
        while times and now - times[0] > WINDOW_SECONDS:
            times.popleft()
        if len(times) >= limit:
            minutes = math.ceil((WINDOW_SECONDS - (now - times[0])) / 60)
            raise AppError(
                "AI_VISITOR_LIMIT",
                f"You've used this hour's {limit} AI requests. More in about {minutes} "
                f"minute{'s' if minutes != 1 else ''}; everything else keeps working.",
                429,
            )
        times.append(now)
        if len(_seen) > 10_000:  # forget visitors who have gone quiet
            for key in [k for k, v in _seen.items() if not v or now - v[-1] > WINDOW_SECONDS]:
                del _seen[key]


def reset() -> None:
    with _lock:
        _seen.clear()
