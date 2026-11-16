import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from trace_to_graph.span_record import SpanRecord

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_STATUS_BY_CODE = {0: "UNSET", 1: "OK", 2: "ERROR"}
_STATUS_BY_NAME = {"STATUS_CODE_UNSET": 0, "STATUS_CODE_OK": 1, "STATUS_CODE_ERROR": 2}


def read_span_records(path: Path) -> Iterator[SpanRecord]:
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        for resource in json.loads(line).get("resourceSpans", []):
            for scope in resource.get("scopeSpans", []):
                for span in scope.get("spans", []):
                    yield _to_record(span)


def _to_record(span: dict[str, Any]) -> SpanRecord:
    attributes = _attributes(span.get("attributes", []))
    return SpanRecord(
        trace_id=span["traceId"],
        span_id=span["spanId"],
        parent_span_id=span.get("parentSpanId") or None,
        name=span["name"],
        kind=attributes.get("openinference.span.kind"),
        start=_from_unix_nano(span["startTimeUnixNano"]),
        end=_from_unix_nano(span["endTimeUnixNano"]),
        status=_status(span.get("status", {})),
        input=attributes.get("input.value"),
        output=attributes.get("output.value"),
        tool_name=attributes.get("tool.name"),
    )


def _attributes(entries: list[dict[str, Any]]) -> dict[str, Any]:
    return {entry["key"]: _any_value(entry["value"]) for entry in entries}


def _any_value(value: dict[str, Any]) -> Any:
    if "stringValue" in value:
        return value["stringValue"]
    if "intValue" in value:
        return int(value["intValue"])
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
