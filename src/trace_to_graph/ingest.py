from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path

from trace_to_graph.formats import read_span_records
from trace_to_graph.graph import build_statements, count_nodes
from trace_to_graph.privacy import user_id_hasher
from trace_to_graph.reading import ReadReport, SkippedRecord
from trace_to_graph.score_record import ScoreRecord
from trace_to_graph.scores import read_score_records
from trace_to_graph.span_record import SpanRecord
from trace_to_graph.writers import Writer

_UNMAPPED_KEYS_SHOWN = 10


@dataclass(frozen=True)
class IngestSummary:
    traces: int
    spans: int
    scores: int = 0
    skipped_scores: int = 0
    nodes: dict[str, int] = field(default_factory=dict)
    skipped_records: tuple[SkippedRecord, ...] = ()
    skipped_score_records: tuple[SkippedRecord, ...] = ()
    unmapped_keys: dict[str, int] = field(default_factory=dict)
    orphan_spans: int = 0


def ingest(
    path: Path, writer: Writer, scores: Path | None = None, hash_user_ids: bool = False
) -> IngestSummary:
    records, report = read_span_records(path)
    hash_user_id = user_id_hasher() if hash_user_ids else None
    score_records, score_report = read_score_records(scores) if scores else ([], ReadReport())
    judging = _judging_known_targets(records, score_records)
    writer.write(build_statements(records, judging.kept, hash_user_id))
    return IngestSummary(
        traces=len({record.trace_id for record in records}),
        spans=len(records),
        scores=len(judging.kept),
        skipped_scores=judging.skipped + len(score_report.skipped),
        nodes=count_nodes(records, judging.kept),
        skipped_records=tuple(report.skipped),
        skipped_score_records=tuple(score_report.skipped),
        unmapped_keys=_most_frequent(report.unmapped_keys),
        orphan_spans=_orphans(records),
    )


def _orphans(records: list[SpanRecord]) -> int:
    spans = {(record.trace_id, record.span_id) for record in records}
    return sum(
        1
        for record in records
        if record.parent_span_id and (record.trace_id, record.parent_span_id) not in spans
    )


def _most_frequent(counts: Counter[str]) -> dict[str, int]:
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return dict(ranked[:_UNMAPPED_KEYS_SHOWN])


@dataclass(frozen=True)
class _Judging:
    kept: list[ScoreRecord]
    skipped: int


def _judging_known_targets(records: list[SpanRecord], scores: Iterable[ScoreRecord]) -> _Judging:
    traces = {record.trace_id for record in records}
    spans = {(record.trace_id, record.span_id) for record in records}
    trace_of_span = {record.span_id: record.trace_id for record in records}
    kept: list[ScoreRecord] = []
    skipped = 0
    for score in scores:
        if score.span_id and not score.trace_id:
            score = replace(score, trace_id=trace_of_span.get(score.span_id))
        known = score.id is not None and (
            (score.trace_id, score.span_id) in spans if score.span_id else score.trace_id in traces
        )
        if known:
            kept.append(score)
        else:
            skipped += 1
    return _Judging(kept, skipped)
