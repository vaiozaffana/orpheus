from repo_ai.discovery import SearchProviderName, SearchRequest, SearchResponse
from repo_ai.search import (
    ExaSearchProvider,
    FixtureSearchProvider,
    SearchProvider,
    TavilySearchProvider,
    provider_order,
)
from repo_db.discovery import DiscoveryStopped, active_operation
from repo_db.models import utc_now
from repo_queue.handoff import ServiceScope
from sqlalchemy.orm import Session, sessionmaker

from api.settings import Settings


def search_topics(
    factory: sessionmaker[Session],
    settings: Settings,
    scope: ServiceScope,
    provider: SearchProviderName,
) -> SearchResponse:
    if scope.role != "research" or scope.agent_task_id is not None:
        raise DiscoveryStopped
    with factory.begin() as database:
        operation = active_operation(database, scope.run_id, scope.sub, scope.fence)
        if operation.kind != "research":
            raise DiscoveryStopped
        request = SearchRequest.model_validate(operation.request)
        order = provider_order(request)
        if provider not in order:
            raise DiscoveryStopped
        if call := operation.calls.get(provider):
            if not isinstance(call, dict) or call.get("state") != "done":
                return SearchResponse(error="search_outcome_unknown")
            return SearchResponse.model_validate(call["response"])
        if len(operation.calls) >= request.max_requests:
            raise DiscoveryStopped
        if provider != order[0]:
            first_call = operation.calls.get(order[0])
            if not isinstance(first_call, dict) or first_call.get("state") != "done":
                raise DiscoveryStopped
            response = SearchResponse.model_validate(first_call["response"])
            if not response.permits_fallback:
                raise DiscoveryStopped
        if provider != "fixture" and not settings.search_enabled(scope.sub):
            raise DiscoveryStopped
        operation.calls = {**operation.calls, provider: {"state": "invoking"}}
        assert operation.lease_expires_at is not None
        seconds = min(
            5.0,
            (min(operation.deadline_at, operation.lease_expires_at) - utc_now()).total_seconds(),
        )

    if provider == "fixture":
        response = FixtureSearchProvider().search(request, seconds)
    else:
        key = (
            settings.tavily_api_key if provider == "tavily" else settings.exa_api_key
        ).get_secret_value()
        if not key:
            response = SearchResponse(error="search_unconfigured", fallback_safe=True)
        else:
            adapter: SearchProvider = (
                TavilySearchProvider(key) if provider == "tavily" else ExaSearchProvider(key)
            )
            response = adapter.search(request, seconds)
            if key in response.model_dump_json():
                response = SearchResponse(error="search_response_invalid")

    with factory.begin() as database:
        operation = active_operation(database, scope.run_id, scope.sub, scope.fence)
        operation.calls = {
            **operation.calls,
            provider: {"state": "done", "response": response.model_dump(mode="json")},
        }
    return response
