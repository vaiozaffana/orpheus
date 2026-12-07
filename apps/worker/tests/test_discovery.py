import json
from datetime import date
from unittest.mock import Mock
from uuid import uuid4

import pytest
from repo_ai import search
from repo_ai.config import AiError
from repo_ai.discovery import ScriptGenerationInput, SearchRequest, SearchResponse, TopicSelection
from repo_queue.handoff import ServiceScope

from worker import discovery
from worker.settings import Settings


@pytest.mark.parametrize("provider", ["tavily", "exa"])
def test_offline_provider_wire_contract(
    provider: search.LiveProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection = Mock()
    transport = Mock(return_value=connection)
    monkeypatch.setattr(search, "HTTPSConnection", transport)
    response = connection.getresponse.return_value
    response.status = 200
    evidence = {
        "url": "https://science.example/topic?utm_source=search",
        "title": "A source",
        "published_date": "2026-11-25",
        "publishedDate": "2026-11-25T12:00:00Z",
        "content": "a Tavily snippet",
        "highlights": ["an Exa highlight"],
        "score": 0.6,
    }
    response.read1.side_effect = [
        json.dumps(
            {
                "results": [
                    evidence,
                    {**evidence, "url": "https://science.example/topic#section"},
                    {"url": "https://science.example/undated", "title": "No published date"},
                    {"url": "https://host.local./invalid", "title": "Internal link"},
                ]
            }
        ).encode(),
        b"",
    ]
    adapter = (
        search.TavilySearchProvider("test-credential")
        if provider == "tavily"
        else search.ExaSearchProvider("test-credential")
    )
    request = SearchRequest(
        provider=provider, query="signals", approve_usage=True, include_domains=["science.example"]
    )
    output = adapter.search(request, 3)
    assert len(output.sources) == 2
    assert output.sources[0].provider == provider
    assert output.sources[0].url == evidence["url"]
    assert output.sources[0].published_at == date(2026, 11, 25)
    assert output.sources[0].retrieved_at.tzinfo is not None
    assert output.sources[1].published_at is None
    method, path, wire, headers = connection.request.call_args.args
    transport.assert_called_once_with(
        f"api.{provider}.{'com' if provider == 'tavily' else 'ai'}", timeout=3
    )
    assert (method, path) == ("POST", "/search")
    options = json.loads(wire)
    if provider == "tavily":
        assert options["search_depth"] == "basic" and not options["auto_parameters"]
        assert options["include_domains"] == ["science.example"]
        assert headers["Authorization"] == "Bearer test-credential"
    else:
        assert options["type"] == "lite" and options["contents"] == {"highlights": True}
        assert options["includeDomains"] == ["science.example"]
        assert headers["x-api-key"] == "test-credential"
    filtered = search.normalize_response(
        provider,
        {"results": [evidence]},
        request.model_copy(update={"start_date": date(2026, 11, 26)}),
    )
    assert not filtered.sources and filtered.permits_fallback


@pytest.mark.parametrize(
    ("status", "error", "fallback"),
    [
        (401, "search_auth_required", False),
        (403, "search_auth_required", False),
        (429, "search_rate_limited", True),
        (503, "search_outcome_unknown", False),
        (200, "search_response_invalid", False),
        (0, "search_outcome_unknown", False),
    ],
)
def test_provider_errors_have_no_implicit_retry(
    status: int, error: str, fallback: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = Mock()
    monkeypatch.setattr(search, "HTTPSConnection", Mock(return_value=client))
    if not status:
        client.request.side_effect = TimeoutError
    client.getresponse.return_value.status = status
    client.getresponse.return_value.read1.side_effect = [b'{"bad":"provider body"}', b""]
    request = SearchRequest(provider="exa", query="example", approve_usage=True)
    result = search.ExaSearchProvider("test-credential").search(request, 1)
    assert (result.error, result.permits_fallback) == (error, fallback)
    client.request.assert_called_once()


def test_graph_budget_and_script_citations(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(search, "HTTPSConnection", Mock(side_effect=AssertionError("no network")))
    fixture = search.FixtureSearchProvider().search(SearchRequest(), 1)
    rate_limit = SearchResponse(error="search_rate_limited", fallback_safe=True)
    timeout = SearchResponse(error="search_outcome_unknown")
    call_tool = Mock(
        side_effect=[
            rate_limit.model_dump(mode="json"),
            fixture.model_dump(mode="json"),
            timeout.model_dump(mode="json"),
        ]
    )
    monkeypatch.setattr(discovery, "call_tool", call_tool)
    scope = ServiceScope(role="research", sub="owner", run_id=uuid4(), fence=1)
    approved = SearchRequest(
        query="moon", provider="auto", approve_usage=True, allow_fallback=True, max_requests=2
    )
    result = discovery.research(Settings(), scope, approved)
    assert result.attempted_providers == ["tavily", "exa"]
    assert result.topics[0].score is None and result.topics[0].confidence == "low"
    with pytest.raises(AiError, match="search_outcome_unknown"):
        discovery.research(Settings(), scope, approved)
    assert call_tool.call_count == 3
    selected = TopicSelection(
        title=fixture.sources[0].title, origin="fixture", sources=fixture.sources
    )
    request = ScriptGenerationInput(
        topic=selected, language="id", duration_seconds=30, max_tokens=1000
    )
    draft = discovery.fixture_script(request)
    saved = discovery.validate_script(draft, request)
    assert saved.mode == "fixture" and saved.sources == fixture.sources
    assert "Fase Bulan" in saved.text()
    draft.segments[0].source_ids = [uuid4()]
    with pytest.raises(AiError, match="planning_output_invalid"):
        discovery.validate_script(draft, request)
