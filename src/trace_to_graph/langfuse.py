from collections.abc import Iterable, Iterator
from datetime import datetime
from functools import partial
from typing import Any

from trace_to_graph.conventions import RESOURCE_ALIASES, Attributes, build_record, promote
from trace_to_graph.reading import (
    Document,
    MalformedRecord,
    ReadReport,
    each_record,
    records_with_keys,
)
from trace_to_graph.span_record import SpanRecord

_ATTRIBUTE_PREFIX = "attributes."
_RESOURCE_PREFIX = "resourceAttributes."
_SCOPE_KEY = "scope.name"
_REQUIRED = ("id", "traceId", "startTime")
_MAPPED_FIELDS = frozenset(
    {
        "id",
        "traceId",
        "parentObservationId",
        "name",
        "startTime",
        "endTime",
        "input",
        "output",
        "level",
        "statusMessage",
        "type",
        "metadata",
        "tags",
        "userId",
        "sessionId",
        "environment",
        "model",
        "usageDetails",
        "promptName",
        "promptVersion",
    }
)
_KIND_BY_TYPE = {
    "GENERATION": "LLM",
    "TOOL": "TOOL",
    "AGENT": "AGENT",
    "RETRIEVER": "RETRIEVER",
    "CHAIN": "CHAIN",
    "EMBEDDING": "EMBEDDING",
}
_PLATFORM_FIELDS = frozenset(
    {
        "bookmarked",
        "completionStartTime",
        "costDetails",
        "createdAt",
        "inputCost",
        "inputPrice",
        "inputUsage",
        "internalModelId",
        "isRootObservation",
        "latency",
        "modelId",
        "modelParameters",
        "outputCost",
        "outputPrice",
        "outputUsage",
        "projectId",
        "promptId",
        "public",
        "release",
        "timeToFirstToken",
        "totalCost",
        "totalPrice",
        "totalUsage",
        "traceName",
        "updatedAt",
        "usagePricingTierId",
        "usagePricingTierName",
        "version",
    }
)


def is_observation(document: Any) -> bool:
    return records_with_keys(document, _REQUIRED) is not None


def records(documents: Iterable[Document], report: ReadReport) -> Iterator[SpanRecord]:
    for document in documents:
        observations = records_with_keys(document.value, _REQUIRED) or []
        convert = partial(_to_record, report=report)
        yield from each_record(document.line, observations, convert, report, "observation")


def _to_record(observation: dict[str, Any], report: ReadReport) -> SpanRecord:
    for key in _REQUIRED:
        if not observation.get(key):
            raise MalformedRecord(f"missing {key}")
    metadata: dict[str, Any] = observation.get("metadata") or {}
    attributes, _ = promote(_strip(metadata, _ATTRIBUTE_PREFIX), _native(observation))
    resource_values = _strip(metadata, _RESOURCE_PREFIX)
    environment = observation.get("environment")
    aliases = RESOURCE_ALIASES["environment"]
    if environment and environment != "default" and not any(k in resource_values for k in aliases):
        resource_values[aliases[0]] = environment
    resource = Attributes(resource_values)
    status = "ERROR" if observation.get("level") == "ERROR" else "UNSET"
    message = observation.get("statusMessage") or None
    report.unmapped_keys.update(_unmapped_fields(observation, metadata))
    return build_record(
        trace_id=str(observation["traceId"]),
        span_id=str(observation["id"]),
        parent_span_id=observation.get("parentObservationId") or None,
        name=str(observation.get("name") or ""),
        start=_time(observation["startTime"]),
        end=_time(observation.get("endTime") or observation["startTime"]),
        status=status,
        attributes=attributes,
        resource=resource,
        exception={},
        status_message=message,
        report=report,
    )


def _strip(metadata: dict[str, Any], prefix: str) -> dict[str, Any]:
    return {
        key.removeprefix(prefix): value for key, value in metadata.items() if key.startswith(prefix)
    }


def _native(observation: dict[str, Any]) -> dict[str, Any]:
    usage = observation.get("usageDetails") or {}
    is_generation = observation.get("type") == "GENERATION"
    return {
        "input": observation.get("input"),
        "output": observation.get("output"),
        "user_id": observation.get("userId"),
        "session_id": observation.get("sessionId"),
        "tags": observation.get("tags"),
        "prompt_name": observation.get("promptName"),
        "prompt_version": observation.get("promptVersion"),
        "model": observation.get("model") if is_generation else None,
        "input_tokens": usage.get("input") if is_generation else None,
        "output_tokens": usage.get("output") if is_generation else None,
        "kind": _KIND_BY_TYPE.get(str(observation.get("type"))),
    }


def _unmapped_fields(observation: dict[str, Any], metadata: dict[str, Any]) -> Iterator[str]:
    known = _MAPPED_FIELDS | _PLATFORM_FIELDS
    yield from (key for key in observation if key not in known)
    for key in metadata:
        if key == _SCOPE_KEY or key.startswith((_ATTRIBUTE_PREFIX, _RESOURCE_PREFIX)):
            continue
        yield f"metadata.{key}"


def _time(value: str) -> datetime:
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        raise MalformedRecord("invalid time") from None
