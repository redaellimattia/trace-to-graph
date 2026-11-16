from dataclasses import dataclass
from datetime import datetime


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
    model: str | None
    provider: str | None
    input_tokens: int | None
    output_tokens: int | None
    cost: float | None
