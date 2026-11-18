import json
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from trace_to_graph import braintrust, langfuse, otlp
from trace_to_graph.reading import Document, ReadReport, SkippedRecord
from trace_to_graph.span_record import SpanRecord


@dataclass(frozen=True)
class Format:
    name: str
    matches: Callable[[Any], bool]
    read: Callable[[Iterable[Document], ReadReport], Iterator[SpanRecord]]


class UnknownFormatError(ValueError):
    pass


FORMATS = (
    Format(
        "Langfuse observations_v2 (JSON array, API page or JSONL)",
        langfuse.is_observation,
        langfuse.records,
    ),
    Format(
        "OTLP enveloped (resourceSpans, JSON or JSONL)", otlp.is_enveloped, otlp.enveloped_records
    ),
    Format("Phoenix flat OTLP span list (JSON or JSONL)", otlp.is_flat, otlp.flat_records),
    Format(
        "Braintrust span rows (bt sync pull JSONL, JSON array or SQL page)",
        braintrust.is_row,
        braintrust.records,
    ),
)


def read_span_records(path: Path) -> tuple[list[SpanRecord], ReadReport]:
    report = ReadReport()
    documents, total = _documents(path.read_text(), report)
    for candidate in FORMATS:
        matching = [document for document in documents if candidate.matches(document.value)]
        if len(matching) * 2 > total:
            for document in documents:
                if document not in matching:
                    report.skipped.append(SkippedRecord(document.line, "not an Export record"))
            report.skipped.sort(key=lambda skip: skip.line)
            return list(candidate.read(matching, report)), report
    supported = "; ".join(candidate.name for candidate in FORMATS)
    raise UnknownFormatError(
        f"{path.name}: unrecognised export format. Supported formats: {supported}"
    )


def _documents(text: str, report: ReadReport) -> tuple[list[Document], int]:
    try:
        return [Document(1, json.loads(text))], 1
    except json.JSONDecodeError:
        pass
    documents: list[Document] = []
    total = 0
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        total += 1
        try:
            documents.append(Document(number, json.loads(line)))
        except json.JSONDecodeError:
            report.skipped.append(SkippedRecord(number, "not valid JSON"))
    return documents, total
