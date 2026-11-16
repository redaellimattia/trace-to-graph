from dataclasses import dataclass
from pathlib import Path

from trace_to_graph.graph import build_statements
from trace_to_graph.graph_type import GRAPH_TYPE, SPAN_TEXT_INDEX
from trace_to_graph.otlp import read_span_records
from trace_to_graph.writers import Writer


@dataclass(frozen=True)
class IngestSummary:
    traces: int
    spans: int


def ingest(path: Path, writer: Writer) -> IngestSummary:
    records = list(read_span_records(path))
    writer.write([GRAPH_TYPE, SPAN_TEXT_INDEX, *build_statements(records)])
    return IngestSummary(traces=len({record.trace_id for record in records}), spans=len(records))
