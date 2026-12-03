"""News from around an unusual date, as a hint at what happened outside the data.

Only search words and dates leave the server: a few words about what the data is about
(retail, India) and the dates of the unusual stretch. Never any of the data itself.

Two free sources:
- The Guardian Open Platform: the full archive since 1999, needs a free key.
- GDELT DOC 2.0: news from around the world, no key, but only about the last three months.

Headlines are cached per session, so the same search never uses the daily quota twice.
A failed or slow news service never breaks the page: the result just says so.
"""

import html
import json
import logging
import re
from datetime import UTC, date, datetime, timedelta

import httpx

from app.core.config import get_settings
from app.models.news import NewsItem, NewsResult
from app.services import storage
from app.services.context_service import get_context

logger = logging.getLogger("insightpilot")

GUARDIAN_URL = "https://content.guardianapis.com/search"
GDELT_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
GDELT_REACH = timedelta(days=90)  # GDELT's article search covers about three months
MAX_ITEMS = 5
PADDING = timedelta(days=3)  # news often comes just before or after a change

# Words for what the data is about. Broad on purpose: the dates do the narrowing.
TOPICS = {
    "retail_sales": ["retail", "shopping", "consumer", "sales", "spending", "economy"],
    "hr": ["jobs", "hiring", "layoffs", "employment"],
    "expenses": ["costs", "prices", "inflation"],
    "finance": ["markets", "stocks", "economy"],
    "marketing": ["advertising", "marketing", "consumer"],
    "saas": ["software", "technology", "subscriptions"],
    "inventory": ["supply chain", "shortage", "inventory"],
}
REGION_WORDS = {"United States": "US", "United Kingdom": "UK", "United Arab Emirates": "UAE"}
# The Guardian files country news under a tag; searching inside it keeps the results about
# that country, instead of any story that mentions it once.
GUARDIAN_TAGS = {
    "India": "world/india", "US": "us-news/us-news", "UK": "uk/uk",
    "Australia": "australia-news/australia-news", "Pakistan": "world/pakistan",
    "Bangladesh": "world/bangladesh", "Sri Lanka": "world/sri-lanka", "China": "world/china",
    "Japan": "world/japan", "Singapore": "world/singapore", "UAE": "world/united-arab-emirates",
    "Canada": "world/canada", "Germany": "world/germany", "France": "world/france",
}  # fmt: skip
ENOUGH = 3  # fewer from the country's own news: also search everywhere


def _quote(word: str) -> str:
    return f'"{word}"' if " " in word else word


def search_terms(context: dict, focus: str | None = None) -> tuple[list[str], str | None]:
    """The topic words and the place to search for."""
    words = list(TOPICS.get(context.get("domain") or "", []))
    if not words:
        metric = (context.get("primary_metric") or "").replace("_", " ").strip()
        words = [metric] if metric else ["economy"]
    if focus:
        words = [focus, *words]
    region = context.get("region")
    place = None if region in (None, "", "Global") else REGION_WORDS.get(region, region)
    return words, place


def _guardian_query(words: list[str], place: str | None) -> str:
    topic = " OR ".join(_quote(w) for w in words)
    return f"({topic}) AND {_quote(place)}" if place else f"({topic})"


def _gdelt_query(words: list[str], place: str | None) -> str:
    topic = " OR ".join(_quote(w) for w in words if len(w) > 2)
    query = f"({topic})" if len(words) > 1 else topic
    return f"{query} {_quote(place)} sourcelang:english" if place else f"{query} sourcelang:english"


def _get(url: str, params: dict) -> dict:
    """One GET request, as JSON. Replaced in tests."""
    timeout = get_settings().news_timeout_seconds
    response = httpx.get(url, params=params, timeout=timeout, follow_redirects=True)
    response.raise_for_status()
    return response.json()


def _clean(text: str | None) -> str | None:
    if not text:
        return None
    text = html.unescape(re.sub(r"<[^>]+>", "", text)).strip()
    return text[:240] + "…" if len(text) > 240 else text


def from_guardian(
    key: str, query: str, start: date, end: date, tag: str | None = None
) -> list[NewsItem]:
    params = {
        "q": query,
        "from-date": start.isoformat(),
        "to-date": end.isoformat(),
        "order-by": "relevance",
        "page-size": 10,
        "show-fields": "trailText",
        "api-key": key,
    }
    if tag:
        params["tag"] = tag
    data = _get(GUARDIAN_URL, params)
    items = []
    for result in data.get("response", {}).get("results", []):
        items.append(
            NewsItem(
                title=result.get("webTitle", "").strip(),
                url=result.get("webUrl", ""),
                source="The Guardian",
                published=(result.get("webPublicationDate") or "")[:10],
                snippet=_clean((result.get("fields") or {}).get("trailText")),
            )
        )
    return items


def _on_topic(items: list[NewsItem], words: list[str], place: str | None) -> list[NewsItem]:
    """Stories that say the topic words or the place in their headline or summary first:
    a TV listing that mentions India once comes after "Shops close across India"."""
    terms = [w.lower() for w in words] + ([place.lower()] if place else [])

    def score(item: NewsItem) -> int:
        text = f"{item.title} {item.snippet or ''}".lower()
        return sum(bool(re.search(rf"\b{re.escape(t)}", text)) for t in terms)

    scored = sorted(items, key=score, reverse=True)
    relevant = [i for i in scored if score(i) > 0]
    return relevant if len(relevant) >= 2 else scored


def from_gdelt(query: str, start: date, end: date) -> list[NewsItem]:
    data = _get(
        GDELT_URL,
        {
            "query": query,
            "mode": "artlist",
            "format": "json",
            "maxrecords": 15,
            "sort": "hybridrel",
            "startdatetime": start.strftime("%Y%m%d000000"),
            "enddatetime": end.strftime("%Y%m%d235959"),
        },
    )
    items = []
    for article in data.get("articles", []):
        seen = article.get("seendate", "")
        published = f"{seen[:4]}-{seen[4:6]}-{seen[6:8]}" if len(seen) >= 8 else ""
        items.append(
            NewsItem(
                title=(article.get("title") or "").strip(),
                url=article.get("url", ""),
                source=article.get("domain", ""),
                published=published,
            )
        )
    return items


def _unique(items: list[NewsItem]) -> list[NewsItem]:
    seen: set[str] = set()
    kept = []
    for item in items:
        key = re.sub(r"\W+", " ", item.title.lower()).strip()
        if item.title and item.url.startswith("http") and key not in seen:
            seen.add(key)
            kept.append(item)
    return kept


def find_news(session_id: str, start: date, end: date, focus: str | None = None) -> NewsResult:
    settings = get_settings()
    context = get_context(session_id).model_dump()
    words, place = search_terms(context, focus)
    searched_for = ", ".join(words) + (f" in {place}" if place else "")
    first, last = start - PADDING, end + PADDING
    result = NewsResult(
        status="none_found", searched_for=searched_for, start=first.isoformat(),
        end=last.isoformat(),
    )  # fmt: skip
    if not settings.news_enabled:
        result.status = "off"
        result.message = "News search is turned off on this server."
        return result

    cache = storage.read_json(session_id, storage.NEWS_FILE) or {}
    cache_key = json.dumps([words, place, result.start, result.end])
    if cache_key in cache:
        return NewsResult(**cache[cache_key])

    key = settings.guardian_api_key.get_secret_value() if settings.guardian_api_key else ""
    recent = datetime.now(UTC).date() - last <= GDELT_REACH
    items: list[NewsItem] = []
    failures = 0
    tried = 0
    if key:
        tried += 1
        try:
            tag = GUARDIAN_TAGS.get(place or "")
            if tag:  # the country's own news first
                items += from_guardian(key, _guardian_query(words, None), first, last, tag)
            if len(items) < ENOUGH:
                items += from_guardian(key, _guardian_query(words, place), first, last)
        except (httpx.HTTPError, ValueError) as exc:
            failures += 1
            logger.warning("Guardian news search failed: %s", type(exc).__name__)
    if recent:
        tried += 1
        try:
            items += from_gdelt(_gdelt_query(words, place), first, last)
        except (httpx.HTTPError, ValueError) as exc:
            failures += 1
            logger.warning("GDELT news search failed: %s", type(exc).__name__)

    result.items = _on_topic(_unique(items), words, place)[:MAX_ITEMS]
    if result.items:
        result.status = "ok"
    elif tried == 0:
        result.status = "unavailable"
        result.message = (
            "Older news needs a free Guardian key (GUARDIAN_API_KEY) on the server. "
            "Without one, only about the last three months can be searched."
        )
    elif failures == tried:
        result.status = "unavailable"
        result.message = "The news services could not be reached just now. Try again later."
    else:
        result.message = "No news found for those dates."

    # Failures are not cached, so trying again later can work.
    if failures < tried or tried == 0:
        cache[cache_key] = result.model_dump()
        storage.write_json(session_id, storage.NEWS_FILE, cache)
    return result


def news_available() -> bool:
    """Whether a news search can find anything at all on this server."""
    return get_settings().news_enabled
