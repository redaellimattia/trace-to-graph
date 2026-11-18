import re
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

from trace_to_graph.reading import Document, MalformedRecord, ReadReport, SkippedRecord
from trace_to_graph.span_record import RetrievedDocument, SpanRecord

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_STATUS_BY_CODE = {0: "UNSET", 1: "OK", 2: "ERROR"}
_KIND_BY_OPERATION = {
    "chat": "LLM",
    "text_completion": "LLM",
    "generate_content": "LLM",
    "embeddings": "EMBEDDING",
    "execute_tool": "TOOL",
    "invoke_agent": "AGENT",
}
MODEL_KEYS = ("llm.model_name", "gen_ai.response.model", "gen_ai.request.model")
_PROVIDER_KEYS = ("llm.provider", "gen_ai.provider.name")
_PROMPT_NAME_KEYS = ("prompt.id", "gen_ai.prompt.name")
_DOCUMENT_KEY = re.compile(r"retrieval\.documents\.(\d+)\.document\.(\w+)")
_DOCUMENT_FIELDS = ("id", "score", "content")
_STATUS_BY_NAME = {"STATUS_CODE_UNSET": 0, "STATUS_CODE_OK": 1, "STATUS_CODE_ERROR": 2}


def is_enveloped(document: Any) -> bool:
    return isinstance(document, dict) and isinstance(document.get("resourceSpans"), list)


def is_flat(document: Any) -> bool:
    return _flat_spans(document) is not None


def enveloped_records(documents: Iterable[Document], report: ReadReport) -> Iterator[SpanRecord]:
    for document in documents:
        for resource in document.value["resourceSpans"]:
            resource_attributes = _attributes(resource.get("resource", {}).get("attributes", []))
            for scope in resource.get("scopeSpans", []):
                for span in scope.get("spans", []):
                    yield from _read(span, resource_attributes, document.line, report)


def flat_records(documents: Iterable[Document], report: ReadReport) -> Iterator[SpanRecord]:
    for document in documents:
        for span in _flat_spans(document.value) or []:
            yield from _read(span, {}, document.line, report)


def _read(
    span: Any, resource: dict[str, Any], line: int, report: ReadReport
) -> Iterator[SpanRecord]:
    try:
        if not isinstance(span, dict):
            raise MalformedRecord("not a span object")
        yield _to_record(span, resource, report)
    except MalformedRecord as error:
        report.skipped.append(SkippedRecord(line, str(error)))
    except (KeyError, TypeError, AttributeError):
        report.skipped.append(SkippedRecord(line, "malformed span structure"))


def _flat_spans(document: Any) -> list[dict[str, Any]] | None:
    if isinstance(document, dict) and isinstance(document.get("data"), list):
        document = document["data"]
    if isinstance(document, dict):
        document = [document]
    if not isinstance(document, list):
        return None
    spans = [_camel_keys(span) for span in document]
    if any(isinstance(span, dict) and "traceId" in span and "spanId" in span for span in spans):
        return spans
    return None


def _camel_keys(value: Any) -> Any:
    if isinstance(value, dict):
        return {_camel(key): _camel_keys(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_camel_keys(item) for item in value]
    return value


def _camel(key: str) -> str:
    head, *rest = key.split("_")
    return head + "".join(part.capitalize() for part in rest)


class Attributes(dict[str, Any]):
    def __init__(self, values: dict[str, Any]) -> None:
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

    def mark_read(self, key: str) -> None:
        self._read.add(key)

    def unread(self) -> set[str]:
        return set(self) - self._read


def _to_record(
    span: dict[str, Any], resource_values: dict[str, Any], report: ReadReport
) -> SpanRecord:
    status = _status(span.get("status", {}))
    return build_record(
        trace_id=_required(span, "traceId"),
        span_id=_required(span, "spanId"),
        parent_span_id=span.get("parentSpanId") or None,
        name=_required(span, "name", allow_empty=True),
        start=_from_unix_nano(span, "startTimeUnixNano"),
        end=_from_unix_nano(span, "endTimeUnixNano"),
        status=status,
        attributes=Attributes(_attributes(span.get("attributes", []))),
        resource=Attributes(resource_values),
        exception=_exception(span.get("events", [])) if status == "ERROR" else {},
        status_message=_text(span.get("status", {}), "message"),
        report=report,
    )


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
    exception: dict[str, Any],
    status_message: str | None,
    report: ReadReport,
) -> SpanRecord:
    kind = _kind(attributes)
    is_llm = kind == "LLM"
    tool_attribute = (
        _first_key(attributes, "gen_ai.tool.name", "tool.name") if kind == "TOOL" else None
    )
    record = SpanRecord(
        trace_id=trace_id,
        span_id=span_id,
        parent_span_id=parent_span_id,
        name=name,
        kind=kind,
        start=start,
        end=end,
        status=status,
        input=attributes.get("input.value"),
        output=attributes.get("output.value"),
        tool_name=attributes[tool_attribute] if tool_attribute else None,
        tool_attribute=tool_attribute,
        model=_first_present(attributes, *MODEL_KEYS) if is_llm else None,
        provider=_first_present(attributes, *_PROVIDER_KEYS) if is_llm else None,
        input_tokens=_token_count(
            attributes, "llm.token_count.prompt", "gen_ai.usage.input_tokens"
        ),
        output_tokens=_token_count(
            attributes, "llm.token_count.completion", "gen_ai.usage.output_tokens"
        ),
        cost=_as_float(attributes.get("llm.cost.total"), "invalid cost"),
        user_id=_text(attributes, "user.id"),
        session_id=_text(attributes, "session.id", "gen_ai.conversation.id"),
        service=_text(resource, "service.name"),
        environment=_text(resource, "deployment.environment.name", "deployment.environment"),
        tags=_tags(attributes.get("tag.tags")),
        agent=_text(attributes, "agent.name", "gen_ai.agent.name"),
        release=_text(resource, "service.version"),
        prompt_name=_text(attributes, *_PROMPT_NAME_KEYS) if is_llm else None,
        prompt_version=_text(attributes, "llm.prompt_template.version") if is_llm else None,
        documents=_documents(attributes) if kind == "RETRIEVER" else (),
        error_type=_text(exception, "exception.type"),
        error_message=_text(exception, "exception.message")
        or (status_message if status == "ERROR" else None),
    )
    report.unmapped_keys.update(attributes.unread() | resource.unread())
    return record


def _kind(attributes: dict[str, Any]) -> str | None:
    if "openinference.span.kind" in attributes:
        return attributes["openinference.span.kind"]
    return _KIND_BY_OPERATION.get(str(attributes.get("gen_ai.operation.name")))


def _text(attributes: dict[str, Any], *keys: str) -> str | None:
    value = _first_present(attributes, *keys)
    return str(value) if value is not None and str(value).strip() else None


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
            score=_as_float(doc.get("score"), "invalid document score"),
            content=_text(doc, "content"),
        )
        for index, doc in sorted(fields.items())
        if doc.get("id") not in (None, "")
    )


def _exception(events: list[dict[str, Any]]) -> dict[str, Any]:
    for event in events:
        if event.get("name") == "exception":
            return _attributes(event.get("attributes", []))
    return {}


def _tags(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value,)
    return tuple(value or ())


def _as_float(value: Any, reason: str) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        raise MalformedRecord(reason) from None


def _token_count(attributes: dict[str, Any], *keys: str) -> int | None:
    value = _as_float(_first_present(attributes, *keys), "invalid token count")
    return None if value is None else int(value)


def _required(span: dict[str, Any], key: str, allow_empty: bool = False) -> str:
    value = span.get(key)
    if value is None or (value == "" and not allow_empty):
        raise MalformedRecord(f"missing {key}")
    return str(value)


def _first_present(attributes: dict[str, Any], *keys: str) -> Any:
    key = _first_key(attributes, *keys)
    return None if key is None else attributes[key]


def _first_key(attributes: dict[str, Any], *keys: str) -> str | None:
    return next((key for key in keys if key in attributes), None)


def _attributes(entries: list[dict[str, Any]]) -> dict[str, Any]:
    return {entry["key"]: _any_value(entry["value"]) for entry in entries}


def _any_value(value: dict[str, Any]) -> Any:
    present = {key: item for key, item in value.items() if item is not None}
    if "stringValue" in present:
        return present["stringValue"]
    if "intValue" in present:
        return int(present["intValue"])
    if "arrayValue" in present:
        return [_any_value(item) for item in present["arrayValue"].get("values", [])]
    for key in ("doubleValue", "boolValue"):
        if key in present:
            return present[key]
    return None


def _status(status: dict[str, Any]) -> str:
    code = status.get("code", 0)
    if isinstance(code, str):
        code = _STATUS_BY_NAME.get(code, 0)
    return _STATUS_BY_CODE.get(code, "UNSET")


def _from_unix_nano(span: dict[str, Any], key: str) -> datetime:
    try:
        return _EPOCH + timedelta(microseconds=int(span[key]) // 1000)
    except (KeyError, TypeError, ValueError, OverflowError):
        raise MalformedRecord(f"invalid {key}") from None
