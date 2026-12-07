from datetime import date
from ipaddress import ip_address
from re import fullmatch
from typing import Annotated, Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)
from pydantic.alias_generators import to_camel

SearchProviderName = Literal["fixture", "tavily", "exa"]
SearchMode = Literal["fixture", "tavily", "exa", "auto"]
Category = Literal["trending", "emerging", "underrated", "evergreen"]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)]
Domain = Annotated[
    str, StringConstraints(to_lower=True, max_length=253, pattern=r"^[a-z0-9.-]+\.[a-z]{2,63}$")
]


class DiscoveryModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class SearchRequest(DiscoveryModel):
    query: str = Field(default="", max_length=300)
    category: Category = "evergreen"
    provider: SearchMode = "fixture"
    approve_usage: bool = False
    allow_fallback: bool = False
    max_requests: int = Field(default=1, ge=1, le=2)
    limit: int = Field(default=5, ge=1, le=8)
    start_date: date | None = None
    end_date: date | None = None
    include_domains: list[Domain] = Field(default_factory=list, max_length=8)
    exclude_domains: list[Domain] = Field(default_factory=list, max_length=8)

    @field_validator("query")
    @classmethod
    def trim_query(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def validate_options(self) -> "SearchRequest":
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("The start date must precede the end date.")
        if self.provider == "fixture":
            if self.start_date or self.end_date or self.include_domains or self.exclude_domains:
                raise ValueError("Fixture search does not support date or domain filters.")
        elif not self.query or not self.approve_usage:
            raise ValueError("Live research needs a query and explicit usage approval.")
        if self.allow_fallback and (self.provider != "auto" or self.max_requests != 2):
            raise ValueError("Fallback requires Auto mode and approval for two requests.")
        return self


def canonical_url(url: str) -> str:
    if any(char.isspace() or ord(char) < 32 or char == "\\" for char in url):
        raise ValueError("Invalid evidence URL.")
    parts = urlsplit(url)
    host = (parts.hostname or "").rstrip(".")
    if (
        parts.scheme not in ("http", "https")
        or not fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", host)
        or host.endswith((".local", ".internal", ".localhost"))
        or parts.username is not None
        or parts.password is not None
        or parts.port not in (None, 80 if parts.scheme == "http" else 443)
    ):
        raise ValueError("Invalid evidence URL.")
    try:
        address = ip_address(host)
    except ValueError:
        if host.rsplit(".", 1)[-1].isdecimal():
            raise ValueError("Invalid evidence URL.") from None
    else:
        if not address.is_global:
            raise ValueError("Invalid evidence URL.")
    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_")
    ]
    return urlunsplit((parts.scheme, host, parts.path or "/", urlencode(query), ""))


class Evidence(DiscoveryModel):
    id: UUID
    provider: SearchProviderName
    url: str = Field(max_length=2048)
    title: ShortText
    snippet: str = Field(max_length=640)
    published_at: date | None = None
    retrieved_at: AwareDatetime
    provider_score: float | None = Field(default=None, allow_inf_nan=False)

    @field_validator("url")
    @classmethod
    def validate_link(cls, value: str) -> str:
        canonical_url(value)
        return value


class SearchResponse(DiscoveryModel):
    sources: list[Evidence] = Field(default_factory=list, max_length=8)
    error: str | None = None
    fallback_safe: bool = False

    @property
    def permits_fallback(self) -> bool:
        return self.fallback_safe or (self.error is None and len(self.sources) < 2)


class Topic(DiscoveryModel):
    id: UUID
    title: ShortText
    category: Category | Literal["candidate"]
    suggested_category: Category
    summary: str = Field(max_length=640)
    why_now: str = Field(max_length=240)
    sources: list[Evidence] = Field(max_length=8)
    signals: list[str] = Field(default_factory=list, max_length=8)
    confidence: Literal["low", "medium", "high"] = "low"
    score: float | None = None
    score_explanation: str


class ResearchResult(DiscoveryModel):
    mode: Literal["fixture", "live"]
    topics: list[Topic] = Field(max_length=8)
    attempted_providers: list[SearchProviderName] = Field(max_length=2)
    warnings: list[str] = Field(default_factory=list, max_length=4)


class TopicSelection(DiscoveryModel):
    title: ShortText
    origin: Literal["manual", "fixture", "live"]
    research_id: UUID | None = None
    topic_id: UUID | None = None
    sources: list[Evidence] = Field(default_factory=list, max_length=8)


class SelectTopic(DiscoveryModel):
    title: ShortText | None = None
    research_id: UUID | None = None
    topic_id: UUID | None = None

    @model_validator(mode="after")
    def validate_selection(self) -> "SelectTopic":
        if self.title is not None and self.research_id is None and self.topic_id is None:
            return self
        if self.title is None and self.research_id is not None and self.topic_id is not None:
            return self
        raise ValueError("Choose a research topic or enter a manual title.")


class GenerateScript(DiscoveryModel):
    planning_connection_id: UUID | None = None
    approve_usage: bool = False
    max_tokens: int = Field(default=1000, ge=200, le=1500)


class ScriptSegment(DiscoveryModel):
    id: Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,40}$")]
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=800)]
    source_ids: list[UUID] = Field(default_factory=list, max_length=8)


class ScriptClaim(DiscoveryModel):
    text: ShortText
    source_ids: list[UUID] = Field(min_length=1, max_length=8)


class ScriptContent(DiscoveryModel):
    language: Literal["en", "id"]
    title: ShortText
    hook: ShortText
    segments: list[ScriptSegment] = Field(min_length=1, max_length=8)
    claims: list[ScriptClaim] = Field(default_factory=list, max_length=16)
    warnings: list[ShortText] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def unique_segments(self) -> "ScriptContent":
        if len({segment.id for segment in self.segments}) != len(self.segments):
            raise ValueError("Segment IDs must be unique.")
        return self

    def text(self) -> str:
        return "\n\n".join([self.hook, *(segment.text for segment in self.segments)])


class ScriptDraft(ScriptContent):
    mode: Literal["fixture", "live"]
    estimated_duration_seconds: int = Field(ge=1)
    sources: list[Evidence] = Field(max_length=8)


class ScriptProvenance(DiscoveryModel):
    generation_operation_id: UUID
    draft: ScriptDraft
    edited: bool


class ScriptGenerationInput(DiscoveryModel):
    topic: TopicSelection
    language: Literal["en", "id"]
    duration_seconds: Literal[30, 60]
    planning_connection_id: UUID | None = None
    planning_revision: int | None = None
    max_tokens: int
