import json
from collections.abc import Iterable, Iterator
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from trace_to_graph import otlp
from trace_to_graph.reading import (
    Document,
    MalformedRecord,
    ReadReport,
    SkippedRecord,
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
        for row in records_with_keys(document.value, _REQUIRED) or []:
            try:
                if not isinstance(row, dict):
                    raise MalformedRecord("not a span row")
                yield _to_record(row, report)
            except MalformedRecord as error:
                report.skipped.append(SkippedRecord(document.line, str(error)))
            except (KeyError, TypeError, AttributeError, ValueError):
                report.skipped.append(SkippedRecord(document.line, "malformed span row"))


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
    read = ReadReport()
    record = otlp.build_record(
        trace_id=str(row["root_span_id"]),
        span_id=str(row["span_id"]),
        parent_span_id=next(iter(row.get("span_parents") or []), None),
        name=name,
        start=start,
        end=end,
        status="ERROR" if error else "UNSET",
        attributes=attributes,
        resource=otlp.Attributes({}),
        exception={},
        status_message=error,
        report=read,
    )
    report.unmapped_keys.update(
        [f"metadata.{key}" for key in read.unmapped_keys]
        + [f"metrics.{key}" for key in metrics if key not in _MAPPED_METRICS]
        + [
            key
            for key, value in row.items()
            if key not in _MAPPED_FIELDS | _PLATFORM_FIELDS and value not in (None, {}, [])
        ]
    )
    if "tool.name" in promoted:
        return replace(record, tool_attribute=_NAME_FIELD)
    return record


def _attributes(
    row: dict[str, Any],
    kind: str | None,
    name: str,
    metadata: dict[str, Any],
    metrics: dict[str, Any],
) -> tuple[otlp.Attributes, set[str]]:
    is_llm = kind == "LLM"
    candidates = {
        "openinference.span.kind": (kind, ("openinference.span.kind", "gen_ai.operation.name")),
        "input.value": (_text(row.get("input")), ("input.value",)),
        "output.value": (_text(row.get("output")), ("output.value",)),
        "llm.model_name": (metadata.get("model") if is_llm else None, otlp.MODEL_KEYS),
        "llm.provider": (metadata.get("provider") if is_llm else None, otlp.PROVIDER_KEYS),
        "llm.token_count.prompt": (
            metrics.get("prompt_tokens"),
            ("llm.token_count.prompt", "gen_ai.usage.input_tokens"),
        ),
        "llm.token_count.completion": (
            metrics.get("completion_tokens"),
            ("llm.token_count.completion", "gen_ai.usage.output_tokens"),
        ),
        "llm.cost.total": (metrics.get("estimated_cost"), ("llm.cost.total",)),
        "tool.name": (name if kind == "TOOL" else None, ("tool.name", "gen_ai.tool.name")),
        "user.id": (metadata.get("user_id"), ("user.id",)),
        "session.id": (metadata.get("session_id"), ("session.id", "gen_ai.conversation.id")),
        "tag.tags": (row.get("tags"), ("tag.tags",)),
    }
    promoted = {
        key: value
        for key, (value, original_keys) in candidates.items()
        if value not in (None, "", []) and not any(name in metadata for name in original_keys)
    }
    attributes = otlp.Attributes(metadata | promoted)
    for key in [*promoted, "user_id", "session_id", *(("model", "provider") if is_llm else ())]:
        attributes.mark_read(key)
    return attributes, set(promoted)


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
