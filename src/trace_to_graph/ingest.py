from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from trace_to_graph.graph import build_statements
from trace_to_graph.graph_type import GRAPH_TYPE, SPAN_TEXT_INDEX
from trace_to_graph.otlp import read_span_records
from trace_to_graph.score_record import ScoreRecord
from trace_to_graph.scores import read_score_records
from trace_to_graph.span_record import SpanRecord
from trace_to_graph.writers import Writer


@dataclass(frozen=True)
class IngestSummary:
    traces: int
    spans: int
    scores: int = 0
    skipped_scores: int = 0


def ingest(path: Path, writer: Writer, scores: Path | None = None) -> IngestSummary:
    records = list(read_span_records(path))
    judging = _judging_known_targets(records, read_score_records(scores) if scores else [])
    writer.write([GRAPH_TYPE, SPAN_TEXT_INDEX, *build_statements(records, judging.kept)])
    return IngestSummary(
        traces=len({record.trace_id for record in records}),
        spans=len(records),
        scores=len(judging.kept),
        skipped_scores=judging.skipped,
    )


@dataclass(frozen=True)
class _Judging:
    kept: list[ScoreRecord]
    skipped: int


def _judging_known_targets(records: list[SpanRecord], scores: Iterable[ScoreRecord]) -> _Judging:
    traces = {record.trace_id for record in records}
    spans = {(record.trace_id, record.span_id) for record in records}
    kept: list[ScoreRecord] = []
    skipped = 0
    for score in scores:
        known = score.id is not None and (
            (score.trace_id, score.observation_id) in spans
            if score.observation_id
            else score.trace_id in traces
        )
        if known:
            kept.append(score)
        else:
            skipped += 1
    return _Judging(kept, skipped)
