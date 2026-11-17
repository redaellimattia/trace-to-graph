import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from trace_to_graph.score_record import ScoreRecord


def read_score_records(path: Path) -> Iterator[ScoreRecord]:
    for entry in _entries(path.read_text()):
        yield _to_record(entry)


def _entries(text: str) -> list[dict[str, Any]]:
    try:
        document = json.loads(text)
    except json.JSONDecodeError:
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    if isinstance(document, dict) and isinstance(document.get("data"), list):
        return document["data"]
    return document if isinstance(document, list) else [document]


def _to_record(entry: dict[str, Any]) -> ScoreRecord:
    value = entry.get("value")
    string_value = _text(entry, "stringValue", "string_value")
    if isinstance(value, str):
        string_value = string_value or _text(entry, "value")
        value = None
    subject = entry.get("subject")
    subject = subject if isinstance(subject, dict) else {}
    subject_id = _text(subject, "id")
    kind = str(subject.get("kind", "")).lower()
    return ScoreRecord(
        id=_text(entry, "id"),
        name=_text(entry, "name"),
        value=None if value is None else float(value),
        string_value=string_value,
        data_type=_text(entry, "dataType", "data_type"),
        source=_text(entry, "source"),
        trace_id=_text(entry, "traceId", "trace_id") or (subject_id if kind == "trace" else None),
        span_id=_text(entry, "observationId", "observation_id")
        or (subject_id if kind == "observation" else None),
        comment=_text(entry, "comment"),
        author_user_id=_text(entry, "authorUserId", "author_user_id"),
        timestamp=_text(entry, "timestamp"),
    )


def _text(entry: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = entry.get(key)
        if value is not None and str(value).strip():
            return str(value)
    return None
