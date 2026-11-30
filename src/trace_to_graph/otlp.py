from collections.abc import Iterable, Iterator
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Any

from trace_to_graph.conventions import Attributes, build_record
from trace_to_graph.reading import Document, MalformedRecord, ReadReport, each_record
from trace_to_graph.span_record import SpanRecord

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_STATUS_BY_CODE = {0: "UNSET", 1: "OK", 2: "ERROR"}
_STATUS_BY_NAME = {"STATUS_CODE_UNSET": 0, "STATUS_CODE_OK": 1, "STATUS_CODE_ERROR": 2}


def is_enveloped(document: Any) -> bool:
    return isinstance(document, dict) and isinstance(document.get("resourceSpans"), list)


def is_flat(document: Any) -> bool:
    return _flat_spans(document) is not None


def enveloped_records(documents: Iterable[Document], report: ReadReport) -> Iterator[SpanRecord]:
    for document in documents:
        line = document.line
        for entries, scopes in each_record(
            line, document.value["resourceSpans"], _resource, report, "resource"
        ):
            spans = [
                span
                for scope_spans in each_record(line, scopes, _scope_spans, report, "scope")
                for span in scope_spans
            ]
            convert = partial(_to_record, resource_entries=entries, report=report)
            yield from each_record(line, spans, convert, report, "span")


def _resource(resource: dict[str, Any]) -> tuple[list[Any], list[Any]]:
    scopes = resource.get("scopeSpans", [])
    if not isinstance(scopes, list):
        raise MalformedRecord("resource scopeSpans are not a list")
    return resource.get("resource", {}).get("attributes", []), scopes


def _scope_spans(scope: dict[str, Any]) -> list[Any]:
    spans = scope.get("spans", [])
    if not isinstance(spans, list):
        raise MalformedRecord("scope spans are not a list")
    return spans


def flat_records(documents: Iterable[Document], report: ReadReport) -> Iterator[SpanRecord]:
    for document in documents:
        spans = _flat_spans(document.value) or []
        convert = partial(_to_record, resource_entries=[], report=report)
        yield from each_record(document.line, spans, convert, report, "span")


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


def _to_record(
    span: dict[str, Any], resource_entries: list[dict[str, Any]], report: ReadReport
) -> SpanRecord:
    status = _status(span.get("status", {}))
    message = span.get("status", {}).get("message")
    return build_record(
        trace_id=_required(span, "traceId"),
        span_id=_required(span, "spanId"),
        parent_span_id=span.get("parentSpanId") or None,
        name=_required(span, "name", allow_empty=True),
        start=_from_unix_nano(span, "startTimeUnixNano"),
        end=_from_unix_nano(span, "endTimeUnixNano"),
        status=status,
        attributes=Attributes(_attributes(span.get("attributes", []))),
        resource=Attributes(_attributes(resource_entries)),
        exception=_exception(span.get("events", [])) if status == "ERROR" else {},
        status_message=str(message) if message is not None and str(message).strip() else None,
        report=report,
    )


def _exception(events: list[dict[str, Any]]) -> dict[str, Any]:
    for event in events:
        if event.get("name") == "exception":
            return _attributes(event.get("attributes", []))
    return {}


def _required(span: dict[str, Any], key: str, allow_empty: bool = False) -> str:
    value = span.get(key)
    if value is None or (value == "" and not allow_empty):
        raise MalformedRecord(f"missing {key}")
    return str(value)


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
