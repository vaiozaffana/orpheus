import json
from datetime import UTC, date, datetime, timedelta
from http.client import HTTPException, HTTPSConnection
from time import monotonic
from typing import Literal, Protocol
from uuid import NAMESPACE_URL, uuid5

from pydantic import ValidationError

from repo_ai.discovery import (
    Evidence,
    ResearchResult,
    SearchProviderName,
    SearchRequest,
    SearchResponse,
    Topic,
    canonical_url,
)

LiveProvider = Literal["tavily", "exa"]
MAX_RESPONSE_BYTES = 256_000
FIXTURES = {
    "trending": (
        "How solar eclipses work",
        "https://science.nasa.gov/eclipses/",
        "An eclipse happens when the Sun, Moon, and Earth align.",
    ),
    "emerging": (
        "How solar sails move a spacecraft",
        "https://www.nasa.gov/mission/acs3/",
        "Solar sails use pressure from sunlight to move a spacecraft.",
    ),
    "underrated": (
        "How motion helps explain a process",
        "https://developer.mozilla.org/en-US/docs/Web/CSS/CSS_animations/Using_CSS_animations",
        "Animations use keyframes to define how properties change over time.",
    ),
    "evergreen": (
        "How the Moon changes shape in the sky",
        "https://science.nasa.gov/moon/moon-phases/",
        "The Moon's phases reflect how much of its sunlit side we see from Earth.",
    ),
}


class SearchProvider(Protocol):
    def search(self, request: SearchRequest, timeout_seconds: float) -> SearchResponse: ...


class FixtureSearchProvider:
    def search(self, request: SearchRequest, timeout_seconds: float) -> SearchResponse:
        title, url, snippet = FIXTURES[request.category]
        words = request.query.casefold().split()
        if words and not any(word in (title + " " + snippet).casefold() for word in words):
            return SearchResponse()
        return SearchResponse(
            sources=[
                Evidence(
                    id=uuid5(NAMESPACE_URL, url),
                    provider="fixture",
                    url=url,
                    title=title,
                    snippet=snippet,
                    retrieved_at=datetime.now(UTC),
                )
            ]
        )


class TavilySearchProvider:
    def __init__(self, key: str) -> None:
        self.key = key

    def search(self, request: SearchRequest, timeout_seconds: float) -> SearchResponse:
        body: dict[str, object] = {
            "query": request.query,
            "search_depth": "basic",
            "auto_parameters": False,
            "include_answer": False,
            "include_raw_content": False,
            "include_published_date": True,
            "filter_by_published_date": bool(request.start_date or request.end_date),
            "max_results": request.limit,
            "include_domains": request.include_domains,
            "exclude_domains": request.exclude_domains,
        }
        if request.start_date:
            body["start_date"] = request.start_date.isoformat()
        if request.end_date:
            body["end_date"] = request.end_date.isoformat()
        return request_search(
            "tavily",
            "api.tavily.com",
            {"Authorization": f"Bearer {self.key}"},
            body,
            request,
            timeout_seconds,
        )


class ExaSearchProvider:
    def __init__(self, key: str) -> None:
        self.key = key

    def search(self, request: SearchRequest, timeout_seconds: float) -> SearchResponse:
        body: dict[str, object] = {
            "query": request.query,
            "type": "lite",
            "numResults": request.limit,
            "contents": {"highlights": True},
        }
        if request.include_domains:
            body["includeDomains"] = request.include_domains
        if request.exclude_domains:
            body["excludeDomains"] = request.exclude_domains
        if request.start_date:
            body["startPublishedDate"] = request.start_date.isoformat() + "T00:00:00.000Z"
        if request.end_date:
            body["endPublishedDate"] = request.end_date.isoformat() + "T23:59:59.999Z"
        return request_search(
            "exa", "api.exa.ai", {"x-api-key": self.key}, body, request, timeout_seconds
        )


def request_search(
    provider: LiveProvider,
    host: str,
    headers: dict[str, str],
    payload: dict[str, object],
    request: SearchRequest,
    timeout_seconds: float,
) -> SearchResponse:
    if timeout_seconds <= 0:
        return SearchResponse(error="search_deadline")
    deadline = monotonic() + timeout_seconds
    client = HTTPSConnection(host, timeout=timeout_seconds)
    try:
        client.request(
            "POST",
            "/search",
            json.dumps(payload).encode(),
            {**headers, "Content-Type": "application/json", "Accept": "application/json"},
        )
        response = client.getresponse()
        if response.status in (401, 403):
            return SearchResponse(error="search_auth_required")
        if response.status == 429:
            return SearchResponse(error="search_rate_limited", fallback_safe=True)
        if response.status >= 500:
            return SearchResponse(error="search_outcome_unknown")
        if not 200 <= response.status < 300:
            return SearchResponse(error="search_rejected")
        raw = bytearray()
        while block := response.read1(8192):
            raw.extend(block)
            if monotonic() > deadline:
                return SearchResponse(error="search_outcome_unknown")
            if len(raw) > MAX_RESPONSE_BYTES:
                return SearchResponse(error="search_response_invalid")
        return normalize_response(provider, json.loads(raw), request)
    except (OSError, HTTPException):
        return SearchResponse(error="search_outcome_unknown")
    except (ValueError, RecursionError):
        return SearchResponse(error="search_response_invalid")
    finally:
        client.close()


def normalize_response(
    provider: LiveProvider, payload: object, request: SearchRequest
) -> SearchResponse:
    if not isinstance(payload, dict) or not isinstance(results := payload.get("results"), list):
        return SearchResponse(error="search_response_invalid")
    retrieved = datetime.now(UTC)
    sources: dict[str, Evidence] = {}
    for item in results[: request.limit]:
        if not isinstance(item, dict) or not isinstance(url := item.get("url"), str):
            continue
        try:
            key = canonical_url(url)
            published = (
                item.get("published_date") if provider == "tavily" else item.get("publishedDate")
            )
            try:
                published_date = (
                    date.fromisoformat(published[:10]) if isinstance(published, str) else None
                )
            except ValueError:
                published_date = None
            quote = item.get("content")
            if provider == "exa" and isinstance(highlights := item.get("highlights"), list):
                quote = " ".join(value[:640] for value in highlights[:4] if isinstance(value, str))
            title = item.get("title")
            source = Evidence(
                id=uuid5(NAMESPACE_URL, key),
                provider=provider,
                url=url,
                title=title[:180]
                if isinstance(title, str) and title.strip()
                else (key.split("/")[2][:180]),
                snippet=quote.strip()[:640] if isinstance(quote, str) else "",
                published_at=published_date,
                retrieved_at=retrieved,
                provider_score=item.get("score")
                if isinstance(item.get("score"), (int, float))
                else None,
            )
        except (ValueError, ValidationError):
            continue
        sources.setdefault(key, source)
    if results and not sources:
        return SearchResponse(error="search_response_invalid")

    def domain_matches(host: str, domains: list[str]) -> bool:
        return any(host == domain or host.endswith("." + domain) for domain in domains)

    filtered = []
    for key, source in sources.items():
        host = key.split("/")[2]
        if request.include_domains and not domain_matches(host, request.include_domains):
            continue
        if domain_matches(host, request.exclude_domains):
            continue
        if request.start_date and (
            not source.published_at or source.published_at < request.start_date
        ):
            continue
        if request.end_date and (not source.published_at or source.published_at > request.end_date):
            continue
        filtered.append(source)
    return SearchResponse(sources=filtered)


def provider_order(request: SearchRequest) -> list[SearchProviderName]:
    if request.provider != "auto":
        return [request.provider]
    primary: LiveProvider = "exa" if request.category in ("emerging", "underrated") else "tavily"
    secondary: LiveProvider = "tavily" if primary == "exa" else "exa"
    return [primary, secondary] if request.allow_fallback else [primary]


def classify(
    request: SearchRequest,
    sources: list[Evidence],
    attempted: list[SearchProviderName],
    warnings: list[str],
) -> ResearchResult:
    fixture = request.provider == "fixture"
    topics = []
    sources_by_url: dict[str, Evidence] = {}
    for source in sources:
        sources_by_url.setdefault(canonical_url(source.url), source)
    for source in sources_by_url.values():
        age = source.retrieved_at.date() - source.published_at if source.published_at else None
        recent = age is not None and timedelta() <= age <= timedelta(days=30)
        signals = ["recent_publication"] if recent else []
        topics.append(
            Topic(
                id=source.id,
                title=source.title,
                category="candidate",
                suggested_category=request.category,
                summary=source.snippet,
                why_now="Recent publication"
                if recent
                else ("Fixture example" if fixture else "Explore this source"),
                sources=[source],
                signals=signals,
                score_explanation=(
                    "Fixture evidence. No live interest measured."
                    if fixture
                    else "Search evidence alone does not establish interest or competition."
                ),
            )
        )
    return ResearchResult(
        mode="fixture" if fixture else "live",
        topics=topics[: request.limit],
        attempted_providers=attempted,
        warnings=warnings[:4],
    )
