from collections.abc import Iterable, Iterator
from datetime import datetime
from typing import Any

from trace_to_graph import otlp
from trace_to_graph.reading import Document, MalformedRecord, ReadReport, SkippedRecord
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
    return _observations(document) is not None


def records(documents: Iterable[Document], report: ReadReport) -> Iterator[SpanRecord]:
    for document in documents:
        for observation in _observations(document.value) or []:
            try:
                if not isinstance(observation, dict):
                    raise MalformedRecord("not an observation object")
                yield _to_record(observation, report)
            except MalformedRecord as error:
                report.skipped.append(SkippedRecord(document.line, str(error)))
            except (KeyError, TypeError, AttributeError, ValueError):
                report.skipped.append(SkippedRecord(document.line, "malformed observation"))


def _observations(document: Any) -> list[Any] | None:
    if isinstance(document, dict) and isinstance(document.get("data"), list):
        document = document["data"]
    if isinstance(document, dict):
        document = [document]
    if not isinstance(document, list):
        return None
    if any(isinstance(item, dict) and all(key in item for key in _REQUIRED) for item in document):
        return document
    return None


def _to_record(observation: dict[str, Any], report: ReadReport) -> SpanRecord:
    for key in _REQUIRED:
        if not observation.get(key):
            raise MalformedRecord(f"missing {key}")
    metadata: dict[str, Any] = observation.get("metadata") or {}
    original = _strip(metadata, _ATTRIBUTE_PREFIX)
    promoted = _promoted(observation, original)
    attributes = otlp.Attributes(original | promoted)
    for key in promoted:
        attributes.mark_read(key)
    resource_values = _strip(metadata, _RESOURCE_PREFIX)
    environment = observation.get("environment")
    if environment and environment != "default" and not _has_environment(resource_values):
        resource_values["deployment.environment.name"] = environment
    resource = otlp.Attributes(resource_values)
    status = "ERROR" if observation.get("level") == "ERROR" else "UNSET"
    message = observation.get("statusMessage") or None
    report.unmapped_keys.update(_unmapped_fields(observation, metadata))
    return otlp.build_record(
        trace_id=str(observation["traceId"]),
        span_id=str(observation["id"]),
        parent_span_id=observation.get("parentObservationId") or None,
        name=str(observation.get("name") or ""),
        start=_time(observation["startTime"]),
        end=_time(observation.get("endTime") or observation["startTime"]),
        status=status,
        attributes=attributes,
        resource=resource,
        exception={"exception.message": message} if status == "ERROR" and message else {},
        status_message=None,
        report=report,
    )


def _has_environment(resource: dict[str, Any]) -> bool:
    return "deployment.environment.name" in resource or "deployment.environment" in resource


def _strip(metadata: dict[str, Any], prefix: str) -> dict[str, Any]:
    return {
        key.removeprefix(prefix): value for key, value in metadata.items() if key.startswith(prefix)
    }


def _promoted(observation: dict[str, Any], original: dict[str, Any]) -> dict[str, Any]:
    usage = observation.get("usageDetails") or {}
    is_generation = observation.get("type") == "GENERATION"
    candidates = {
        "input.value": (observation.get("input"), ("input.value",)),
        "output.value": (observation.get("output"), ("output.value",)),
        "user.id": (observation.get("userId"), ("user.id",)),
        "session.id": (observation.get("sessionId"), ("session.id", "gen_ai.conversation.id")),
        "tag.tags": (observation.get("tags"), ("tag.tags",)),
        "prompt.id": (observation.get("promptName"), ("prompt.id", "gen_ai.prompt.name")),
        "llm.prompt_template.version": (
            observation.get("promptVersion"),
            ("llm.prompt_template.version",),
        ),
        "llm.model_name": (observation.get("model") if is_generation else None, otlp.MODEL_KEYS),
        "llm.token_count.prompt": (
            usage.get("input") if is_generation else None,
            ("llm.token_count.prompt", "gen_ai.usage.input_tokens"),
        ),
        "llm.token_count.completion": (
            usage.get("output") if is_generation else None,
            ("llm.token_count.completion", "gen_ai.usage.output_tokens"),
        ),
        "openinference.span.kind": (
            _KIND_BY_TYPE.get(str(observation.get("type"))),
            ("openinference.span.kind", "gen_ai.operation.name"),
        ),
    }
    return {
        key: value
        for key, (value, original_keys) in candidates.items()
        if value not in (None, "", []) and not any(name in original for name in original_keys)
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
