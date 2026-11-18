from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class RetrievedDocument:
    id: str
    rank: int
    score: float | None
    content: str | None


@dataclass(frozen=True)
class SpanRecord:
    trace_id: str
    span_id: str
    parent_span_id: str | None
    name: str
    kind: str | None
    start: datetime
    end: datetime
    status: str
    input: str | None
    output: str | None
    tool_name: str | None
    tool_attribute: str | None
    model: str | None
    provider: str | None
    input_tokens: int | None
    output_tokens: int | None
    cost: float | None
    user_id: str | None
    session_id: str | None
    service: str | None
    environment: str | None
    release: str | None
    agent: str | None
    tags: tuple[str, ...]
    prompt_name: str | None
    prompt_version: str | None
    error_type: str | None
    error_message: str | None
    documents: tuple[RetrievedDocument, ...]
