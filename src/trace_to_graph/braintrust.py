import json
from collections.abc import Iterable, Iterator
from dataclasses import replace
from datetime import UTC, datetime
from functools import partial
from typing import Any

from trace_to_graph.conventions import Attributes, build_record, promote
from trace_to_graph.reading import (
    Document,
    MalformedRecord,
    ReadReport,
    each_record,
    records_with_keys,
)
from trace_to_graph.span_record import SpanRecord

_REQUIRED = ("span_id", "root_span_id", "span_attributes")
_KIND_BY_TYPE = {"llm": "LLM", "tool": "TOOL"}
_NAME_FIELD = "span_attributes.name"
_MAPPED_FIELDS = frozenset(
    {
        "id",
        "span_id",
        "root_span_id",
        "span_parents",
        "is_root",
        "span_attributes",
        "input",
        "output",
        "error",
        "metadata",
        "metrics",
        "tags",
    }
)
_PLATFORM_FIELDS = frozenset(
    {
        "_async_scoring_state",
        "_pagination_key",
        "_xact_id",
        "audit_data",
        "classifications",
        "comments",
        "context",
        "created",
        "dataset_id",
        "experiment_id",
        "facets",
        "log_id",
        "org_id",
        "origin",
        "project_id",
    }
)
_MAPPED_METRICS = frozenset(
    {"start", "end", "prompt_tokens", "completion_tokens", "tokens", "estimated_cost"}
)


def is_row(document: Any) -> bool:
    return records_with_keys(document, _REQUIRED) is not None


def records(documents: Iterable[Document], report: ReadReport) -> Iterator[SpanRecord]:
    for document in documents:
        rows = records_with_keys(document.value, _REQUIRED) or []
        convert = partial(_to_record, report=report)
        yield from each_record(document.line, rows, convert, report, "span row")


def _to_record(row: dict[str, Any], report: ReadReport) -> SpanRecord:
    for key in ("span_id", "root_span_id"):
        if not row.get(key):
            raise MalformedRecord(f"missing {key}")
    metrics: dict[str, Any] = row.get("metrics") or {}
    metadata = _flatten(row.get("metadata") or {})
    kind = _KIND_BY_TYPE.get(str(row["span_attributes"].get("type")))
    name = str(row["span_attributes"].get("name") or "")
    start = _time(metrics.get("start"))
    end = _time(metrics["end"]) if metrics.get("end") is not None else start
    attributes, promoted = _attributes(row, kind, name, metadata, metrics)
    error = _text(row.get("error")) or None
    record = build_record(
        trace_id=str(row["root_span_id"]),
        span_id=str(row["span_id"]),
        parent_span_id=next(iter(row.get("span_parents") or []), None),
        name=name,
        start=start,
        end=end,
        status="ERROR" if error else "UNSET",
        attributes=attributes,
        resource=Attributes({}),
        exception={},
        status_message=error,
        report=report,
        unmapped_prefix="metadata.",
    )
    report.unmapped_keys.update(
        [f"metrics.{key}" for key in metrics if key not in _MAPPED_METRICS]
        + [
            key
            for key, value in row.items()
            if key not in _MAPPED_FIELDS | _PLATFORM_FIELDS and value not in (None, {}, [])
        ]
    )
    if "tool" in promoted:
        return replace(record, tool_attribute=_NAME_FIELD)
    return record


def _attributes(
    row: dict[str, Any],
    kind: str | None,
    name: str,
    metadata: dict[str, Any],
    metrics: dict[str, Any],
) -> tuple[Attributes, set[str]]:
    is_llm = kind == "LLM"
    native = {
        "kind": kind,
        "input": _text(row.get("input")),
        "output": _text(row.get("output")),
        "model": metadata.get("model") if is_llm else None,
        "provider": metadata.get("provider") if is_llm else None,
        "input_tokens": metrics.get("prompt_tokens"),
        "output_tokens": metrics.get("completion_tokens"),
        "cost": metrics.get("estimated_cost"),
        "tool": name if kind == "TOOL" else None,
        "user_id": metadata.get("user_id"),
        "session_id": metadata.get("session_id"),
        "tags": row.get("tags"),
    }
    attributes, promoted = promote(metadata, native)
    attributes.mark_read("user_id", "session_id", *(("model", "provider") if is_llm else ()))
    return attributes, promoted


def _flatten(value: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    flat: dict[str, Any] = {}
    for key, item in value.items():
        if isinstance(item, dict) and item:
            flat |= _flatten(item, f"{prefix}{key}.")
        elif item is not None:
            flat[f"{prefix}{key}"] = item
    return flat


def _text(value: Any) -> str | None:
    if value is None or isinstance(value, str):
        return value
    return json.dumps(value)


def _time(value: Any) -> datetime:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise MalformedRecord("invalid metrics.start or metrics.end")
    return datetime.fromtimestamp(value, UTC)
