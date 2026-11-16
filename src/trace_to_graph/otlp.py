import re
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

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
_MODEL_KEYS = ("llm.model_name", "gen_ai.response.model", "gen_ai.request.model")
_PROVIDER_KEYS = ("llm.provider", "gen_ai.provider.name")
_PROMPT_NAME_KEYS = ("prompt.id", "gen_ai.prompt.name")
_DOCUMENT_KEY = re.compile(r"retrieval\.documents\.(\d+)\.document\.(\w+)")
_STATUS_BY_NAME = {"STATUS_CODE_UNSET": 0, "STATUS_CODE_OK": 1, "STATUS_CODE_ERROR": 2}


def is_enveloped(document: Any) -> bool:
    return isinstance(document, dict) and isinstance(document.get("resourceSpans"), list)


def is_flat(document: Any) -> bool:
    return _flat_spans(document) is not None


def enveloped_records(documents: Iterable[Any]) -> Iterator[SpanRecord]:
    for document in documents:
        for resource in document["resourceSpans"]:
            resource_attributes = _attributes(resource.get("resource", {}).get("attributes", []))
            for scope in resource.get("scopeSpans", []):
                for span in scope.get("spans", []):
                    yield _to_record(span, resource_attributes)


def flat_records(documents: Iterable[Any]) -> Iterator[SpanRecord]:
    for document in documents:
        for span in _flat_spans(document) or []:
            yield _to_record(span, {})


def _flat_spans(document: Any) -> list[dict[str, Any]] | None:
    if isinstance(document, dict) and isinstance(document.get("data"), list):
        document = document["data"]
    if isinstance(document, dict):
        document = [document]
    if not isinstance(document, list):
        return None
    spans = [_camel_keys(span) for span in document]
    if spans and all(
        isinstance(span, dict) and "traceId" in span and "spanId" in span for span in spans
    ):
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


def _to_record(span: dict[str, Any], resource: dict[str, Any]) -> SpanRecord:
    attributes = _attributes(span.get("attributes", []))
    status = _status(span.get("status", {}))
    exception = _exception(span.get("events", [])) if status == "ERROR" else {}
    kind = _kind(attributes)
    is_llm = kind == "LLM"
    return SpanRecord(
        trace_id=span["traceId"],
        span_id=span["spanId"],
        parent_span_id=span.get("parentSpanId") or None,
        name=span["name"],
        kind=kind,
        start=_from_unix_nano(span["startTimeUnixNano"]),
        end=_from_unix_nano(span["endTimeUnixNano"]),
        status=status,
        input=attributes.get("input.value"),
        output=attributes.get("output.value"),
        tool_name=_first_present(attributes, "tool.name", "gen_ai.tool.name")
        if kind == "TOOL"
        else None,
        model=_first_present(attributes, *_MODEL_KEYS) if is_llm else None,
        provider=_first_present(attributes, *_PROVIDER_KEYS) if is_llm else None,
        input_tokens=_first_present(
            attributes, "llm.token_count.prompt", "gen_ai.usage.input_tokens"
        ),
        output_tokens=_first_present(
            attributes, "llm.token_count.completion", "gen_ai.usage.output_tokens"
        ),
        cost=_as_float(attributes.get("llm.cost.total")),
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
        or (_text(span.get("status", {}), "message") if status == "ERROR" else None),
    )


def _kind(attributes: dict[str, Any]) -> str | None:
    if "openinference.span.kind" in attributes:
        return attributes["openinference.span.kind"]
    return _KIND_BY_OPERATION.get(str(attributes.get("gen_ai.operation.name")))


def _text(attributes: dict[str, Any], *keys: str) -> str | None:
    value = _first_present(attributes, *keys)
    return str(value) if value is not None and str(value).strip() else None


def _documents(attributes: dict[str, Any]) -> tuple[RetrievedDocument, ...]:
    fields: dict[int, dict[str, Any]] = {}
    for key, value in attributes.items():
        match = _DOCUMENT_KEY.fullmatch(key)
        if match:
            fields.setdefault(int(match[1]), {})[match[2]] = value
    return tuple(
        RetrievedDocument(
            id=str(doc["id"]),
            rank=index + 1,
            score=_as_float(doc.get("score")),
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


def _as_float(value: Any) -> float | None:
    return None if value is None else float(value)


def _first_present(attributes: dict[str, Any], *keys: str) -> Any:
    return next((attributes[key] for key in keys if key in attributes), None)


def _attributes(entries: list[dict[str, Any]]) -> dict[str, Any]:
    return {entry["key"]: _any_value(entry["value"]) for entry in entries}


def _any_value(value: dict[str, Any]) -> Any:
    if "stringValue" in value:
        return value["stringValue"]
    if "intValue" in value:
        return int(value["intValue"])
    if "arrayValue" in value:
        return [_any_value(item) for item in value["arrayValue"].get("values", [])]
    for key in ("doubleValue", "boolValue"):
        if key in value:
            return value[key]
    return None


def _status(status: dict[str, Any]) -> str:
    code = status.get("code", 0)
    if isinstance(code, str):
        code = _STATUS_BY_NAME.get(code, 0)
    return _STATUS_BY_CODE.get(code, "UNSET")


def _from_unix_nano(value: str | int) -> datetime:
    return _EPOCH + timedelta(microseconds=int(value) // 1000)
