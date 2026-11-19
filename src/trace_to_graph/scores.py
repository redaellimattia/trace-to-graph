from pathlib import Path
from typing import Any

from trace_to_graph.reading import ReadReport, each_record, read_documents
from trace_to_graph.score_record import ScoreRecord

_BOOLEAN_LABELS = ("True", "False")


def read_score_records(path: Path) -> tuple[list[ScoreRecord], ReadReport]:
    report = ReadReport()
    documents, _ = read_documents(path.read_text(), report)
    records = [
        record
        for document in documents
        for record in each_record(
            document.line, _entries(document.value), _to_record, report, "score"
        )
    ]
    return records, report


def _entries(document: Any) -> list[Any]:
    if isinstance(document, dict) and isinstance(document.get("data"), list):
        return document["data"]
    return document if isinstance(document, list) else [document]


def _to_record(entry: dict[str, Any]) -> ScoreRecord:
    if "result" in entry:
        return _phoenix_annotation(entry)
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


def _phoenix_annotation(entry: dict[str, Any]) -> ScoreRecord:
    result = entry["result"] or {}
    value, label = result.get("score"), _text(result, "label")
    return ScoreRecord(
        id=_text(entry, "identifier", "id"),
        name=_text(entry, "name"),
        value=None if value is None else float(value),
        string_value=label,
        data_type="BOOLEAN"
        if label in _BOOLEAN_LABELS
        else "NUMERIC"
        if value is not None
        else "CATEGORICAL",
        source=_text(entry, "source"),
        trace_id=_text(entry, "trace_id"),
        span_id=_text(entry, "span_id"),
        comment=_text(result, "explanation"),
        author_user_id=_text(entry, "user_id"),
        timestamp=None,
    )


def _text(entry: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = entry.get(key)
        if value is not None and str(value).strip():
            return str(value)
    return None
