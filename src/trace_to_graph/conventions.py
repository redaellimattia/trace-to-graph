"""Map OpenInference and OTel GenAI attributes to a Span Record (ADR-0002).
Every Adapter ends here: OTLP hands over its attributes, the native Adapters `promote` their own
fields into the same Convention keys first.
"""

import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from trace_to_graph.reading import MalformedRecord, ReadReport
from trace_to_graph.span_record import RetrievedDocument, SpanRecord

ALIASES = {
    "kind": ("openinference.span.kind", "gen_ai.operation.name"),
    "input": ("input.value",),
    "output": ("output.value",),
    "tool": ("gen_ai.tool.name", "tool.name"),
    "model": ("llm.model_name", "gen_ai.response.model", "gen_ai.request.model"),
    "provider": ("llm.provider", "gen_ai.provider.name"),
    "input_tokens": ("llm.token_count.prompt", "gen_ai.usage.input_tokens"),
    "output_tokens": ("llm.token_count.completion", "gen_ai.usage.output_tokens"),
    "cost": ("llm.cost.total",),
    "user_id": ("user.id",),
    "session_id": ("session.id", "gen_ai.conversation.id"),
    "tags": ("tag.tags",),
    "agent": ("agent.name", "gen_ai.agent.name"),
    "prompt_name": ("prompt.id", "gen_ai.prompt.name"),
    "prompt_version": ("llm.prompt_template.version",),
}
RESOURCE_ALIASES = {
    "service": ("service.name",),
    "environment": ("deployment.environment.name", "deployment.environment"),
    "release": ("service.version",),
}
_ALIAS_KEYS = tuple(key for keys in ALIASES.values() for key in keys)
_RESOURCE_ALIAS_KEYS = tuple(key for keys in RESOURCE_ALIASES.values() for key in keys)
_KIND_BY_OPERATION = {
    "chat": "LLM",
    "text_completion": "LLM",
    "generate_content": "LLM",
    "embeddings": "EMBEDDING",
    "execute_tool": "TOOL",
    "invoke_agent": "AGENT",
}
_DOCUMENT_KEY = re.compile(r"retrieval\.documents\.(\d+)\.document\.(\w+)")
_DOCUMENT_FIELDS = ("id", "score", "content")


class Attributes(dict[str, Any]):
    def __init__(self, values: Mapping[str, Any]) -> None:
        super().__init__(values)
        self._read: set[str] = set()

    def __getitem__(self, key: str) -> Any:
        self._read.add(key)
        return super().__getitem__(key)

    def __contains__(self, key: object) -> bool:
        self._read.add(str(key))
        return super().__contains__(key)

    def get(self, key: str, default: Any = None) -> Any:
        self._read.add(key)
        return super().get(key, default)

    def mark_read(self, *keys: str) -> None:
        self._read.update(keys)

    def unread(self) -> set[str]:
        return set(self) - self._read


def promote(original: Mapping[str, Any], native: Mapping[str, Any]) -> tuple[Attributes, set[str]]:
    """Add each native value under its field's first alias, unless `original` has any alias."""
    promoted = {
        field: value
        for field, value in native.items()
        if value not in (None, "", []) and not any(key in original for key in ALIASES[field])
    }
    attributes = Attributes({**original, **{ALIASES[f][0]: v for f, v in promoted.items()}})
    attributes.mark_read(*(ALIASES[field][0] for field in promoted))
    return attributes, set(promoted)


def build_record(
    *,
    trace_id: str,
    span_id: str,
    parent_span_id: str | None,
    name: str,
    start: datetime,
    end: datetime,
    status: str,
    attributes: Attributes,
    resource: Attributes,
    exception: Mapping[str, Any],
    status_message: str | None,
    report: ReadReport,
    unmapped_prefix: str = "",
) -> SpanRecord:
    kind = _kind(attributes)
    is_llm = kind == "LLM"
    tool_attribute = _first_key(attributes, "tool") if kind == "TOOL" else None
    record = SpanRecord(
        trace_id=trace_id,
        span_id=span_id,
        parent_span_id=parent_span_id,
        name=name,
        kind=kind,
        start=_utc(start),
        end=_utc(end),
        status=status,
        input=_first_present(attributes, "input"),
        output=_first_present(attributes, "output"),
        tool_name=attributes[tool_attribute] if tool_attribute else None,
        tool_attribute=tool_attribute,
        model=_first_present(attributes, "model") if is_llm else None,
        provider=_first_present(attributes, "provider") if is_llm else None,
        input_tokens=_token_count(attributes, "input_tokens"),
        output_tokens=_token_count(attributes, "output_tokens"),
        cost=as_float(_first_present(attributes, "cost"), "invalid cost"),
        user_id=_text(attributes, ALIASES["user_id"]),
        session_id=_text(attributes, ALIASES["session_id"]),
        service=_text(resource, RESOURCE_ALIASES["service"]),
        environment=_text(resource, RESOURCE_ALIASES["environment"]),
        tags=_tags(_first_present(attributes, "tags")),
        agent=_text(attributes, ALIASES["agent"]),
        release=_text(resource, RESOURCE_ALIASES["release"]),
        prompt_name=_text(attributes, ALIASES["prompt_name"]) if is_llm else None,
        prompt_version=_text(attributes, ALIASES["prompt_version"]) if is_llm else None,
        documents=_documents(attributes) if kind == "RETRIEVER" else (),
        error_type=_text(exception, ("exception.type",)),
        error_message=_text(exception, ("exception.message",))
        or (status_message if status == "ERROR" else None),
    )
    attributes.mark_read(*_ALIAS_KEYS)
    resource.mark_read(*_RESOURCE_ALIAS_KEYS)
    unread = attributes.unread() | resource.unread()
    report.unmapped_keys.update(f"{unmapped_prefix}{key}" for key in unread)
    return record


def as_float(value: Any, reason: str) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        raise MalformedRecord(reason) from None


def _kind(attributes: Attributes) -> str | None:
    kind, operation = ALIASES["kind"]
    if kind in attributes:
        return attributes[kind]
    return _KIND_BY_OPERATION.get(str(attributes.get(operation)))


def _utc(moment: datetime) -> datetime:
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)


def _text(values: Mapping[str, Any], keys: tuple[str, ...]) -> str | None:
    key = next((key for key in keys if key in values), None)
    value = None if key is None else values[key]
    return str(value) if value is not None and str(value).strip() else None


def _first_key(attributes: Attributes, field: str) -> str | None:
    return next((key for key in ALIASES[field] if key in attributes), None)


def _first_present(attributes: Attributes, field: str) -> Any:
    key = _first_key(attributes, field)
    return None if key is None else attributes[key]


def _token_count(attributes: Attributes, field: str) -> int | None:
    value = as_float(_first_present(attributes, field), "invalid token count")
    return None if value is None else int(value)


def _tags(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value,)
    return tuple(value or ())


def _documents(attributes: Attributes) -> tuple[RetrievedDocument, ...]:
    fields: dict[int, dict[str, Any]] = {}
    for key, value in attributes.items():
        match = _DOCUMENT_KEY.fullmatch(key)
        if match and match[2] in _DOCUMENT_FIELDS:
            attributes.mark_read(key)
            fields.setdefault(int(match[1]), {})[match[2]] = value
    return tuple(
        RetrievedDocument(
            id=str(doc["id"]),
            rank=index + 1,
            score=as_float(doc.get("score"), "invalid document score"),
            content=_text(doc, ("content",)),
        )
        for index, doc in sorted(fields.items())
        if doc.get("id") not in (None, "")
    )
