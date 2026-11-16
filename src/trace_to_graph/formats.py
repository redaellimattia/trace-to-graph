import json
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from trace_to_graph import otlp
from trace_to_graph.span_record import SpanRecord


@dataclass(frozen=True)
class Format:
    name: str
    matches: Callable[[Any], bool]
    read: Callable[[Iterable[Any]], Iterator[SpanRecord]]


class UnknownFormatError(ValueError):
    pass


FORMATS = (
    Format(
        "OTLP enveloped (resourceSpans, JSON or JSONL)", otlp.is_enveloped, otlp.enveloped_records
    ),
    Format("Phoenix flat OTLP span list (JSON or JSONL)", otlp.is_flat, otlp.flat_records),
)


def read_span_records(path: Path) -> Iterator[SpanRecord]:
    documents = _documents(path.read_text())
    for candidate in FORMATS:
        if documents and all(candidate.matches(document) for document in documents):
            return candidate.read(documents)
    supported = "; ".join(candidate.name for candidate in FORMATS)
    raise UnknownFormatError(
        f"{path.name}: unrecognised export format. Supported formats: {supported}"
    )


def _documents(text: str) -> list[Any]:
    try:
        return [json.loads(text)]
    except json.JSONDecodeError:
        pass
    try:
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    except json.JSONDecodeError:
        return []
