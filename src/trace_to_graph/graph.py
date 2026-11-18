from collections.abc import Callable, Iterable
from datetime import datetime
from typing import Any, NamedTuple

from trace_to_graph.error_signature import error_signature
from trace_to_graph.score_record import ScoreRecord
from trace_to_graph.span_record import SpanRecord


class Statement(NamedTuple):
    text: str
    parameters: dict[str, object]


_ROWS_PER_STATEMENT = 1000

_STEPS = (
    "MERGE (:Trace {id: row.trace_id})",
    "MERGE (s:Span {trace_id: row.trace_id, span_id: row.span_id}) "
    "SET s.name = row.name, s.kind = row.kind, s.start_time = row.start_time, "
    "s.end_time = row.end_time, s.duration_ms = row.duration_ms, "
    "s.status = row.status, s.input = row.input, s.output = row.output, "
    "s.input_tokens = row.input_tokens, s.output_tokens = row.output_tokens, s.cost = row.cost, "
    "s.error_message = row.raw_error_message",
    "WITH row WHERE row.tool IS NOT NULL MERGE (:Tool {name: row.tool})",
    "WITH row WHERE row.model IS NOT NULL MERGE (:Model {name: row.model})",
    "WITH row WHERE row.provider IS NOT NULL MERGE (:Provider {name: row.provider})",
    "WITH row WHERE row.user_id IS NOT NULL MERGE (:User {id: row.user_id})",
    "WITH row WHERE row.session_id IS NOT NULL MERGE (:Session {id: row.session_id})",
    "WITH row WHERE row.service IS NOT NULL MERGE (:Service {name: row.service})",
    "WITH row WHERE row.environment IS NOT NULL MERGE (:Environment {name: row.environment})",
    "WITH row WHERE row.release IS NOT NULL MERGE (:Release {name: row.release})",
    "WITH row WHERE row.agent IS NOT NULL MERGE (:Agent {name: row.agent})",
    "UNWIND row.tags AS tag MERGE (:Tag {name: tag})",
    "UNWIND row.documents AS doc "
    "MERGE (d:Document {id: doc.id}) SET d.content = coalesce(doc.content, d.content)",
    "WITH row WHERE row.error_name IS NOT NULL "
    "MERGE (e:ErrorSignature {name: row.error_name}) "
    "SET e.kind = row.error_kind, e.message = row.error_message",
    "WITH row WHERE row.prompt IS NOT NULL AND row.prompt_version IS NOT NULL "
    "MERGE (:Prompt {name: row.prompt})",
    "WITH row WHERE row.prompt IS NOT NULL AND row.prompt_version IS NOT NULL "
    "MERGE (:PromptVersion {prompt: row.prompt, version: row.prompt_version})",
    "WITH row WHERE row.parent IS NULL "
    "MATCH (t:Trace {id: row.trace_id}), (s:Span {trace_id: row.trace_id, span_id: row.span_id}) "
    "MERGE (t)-[:ROOT]->(s)",
    "WITH row WHERE row.parent IS NOT NULL "
    "MATCH (p:Span {trace_id: row.trace_id, span_id: row.parent}), "
    "(c:Span {trace_id: row.trace_id, span_id: row.span_id}) "
    "MERGE (p)-[:CHILD]->(c)",
    "WITH row WHERE row.tool IS NOT NULL "
    "MATCH (s:Span {trace_id: row.trace_id, span_id: row.span_id}), (t:Tool {name: row.tool}) "
    "MERGE (s)-[c:CALLED]->(t) SET c.attribute = row.tool_attribute",
    "WITH row WHERE row.model IS NOT NULL "
    "MATCH (s:Span {trace_id: row.trace_id, span_id: row.span_id}), (m:Model {name: row.model}) "
    "MERGE (s)-[:USED_MODEL]->(m)",
    "WITH row WHERE row.user_id IS NOT NULL "
    "MATCH (t:Trace {id: row.trace_id}), (u:User {id: row.user_id}) MERGE (t)-[:FOR_USER]->(u)",
    "WITH row WHERE row.session_id IS NOT NULL "
    "MATCH (t:Trace {id: row.trace_id}), (s:Session {id: row.session_id}) "
    "MERGE (t)-[:IN_SESSION]->(s)",
    "WITH row WHERE row.service IS NOT NULL "
    "MATCH (t:Trace {id: row.trace_id}), (s:Service {name: row.service}) "
    "MERGE (t)-[:FROM_SERVICE]->(s)",
    "WITH row WHERE row.environment IS NOT NULL "
    "MATCH (t:Trace {id: row.trace_id}), (e:Environment {name: row.environment}) "
    "MERGE (t)-[:IN_ENVIRONMENT]->(e)",
    "WITH row WHERE row.release IS NOT NULL "
    "MATCH (t:Trace {id: row.trace_id}), (r:Release {name: row.release}) "
    "MERGE (t)-[:ON_RELEASE]->(r)",
    "WITH row WHERE row.agent IS NOT NULL "
    "MATCH (s:Span {trace_id: row.trace_id, span_id: row.span_id}), (a:Agent {name: row.agent}) "
    "MERGE (s)-[:BY_AGENT]->(a)",
    "UNWIND row.tags AS tag "
    "MATCH (t:Trace {id: row.trace_id}), (g:Tag {name: tag}) MERGE (t)-[:TAGGED]->(g)",
    "WITH row WHERE row.prompt IS NOT NULL AND row.prompt_version IS NOT NULL "
    "MATCH (v:PromptVersion {prompt: row.prompt, version: row.prompt_version}), "
    "(p:Prompt {name: row.prompt}) MERGE (v)-[:VERSION_OF]->(p)",
    "WITH row WHERE row.prompt IS NOT NULL AND row.prompt_version IS NOT NULL "
    "MATCH (s:Span {trace_id: row.trace_id, span_id: row.span_id}), "
    "(v:PromptVersion {prompt: row.prompt, version: row.prompt_version}) "
    "MERGE (s)-[:USED_PROMPT]->(v)",
    "UNWIND row.documents AS doc "
    "MATCH (s:Span {trace_id: row.trace_id, span_id: row.span_id}), (d:Document {id: doc.id}) "
    "MERGE (s)-[r:RETRIEVED {rank: doc.rank}]->(d) SET r.score = doc.score",
    "WITH row WHERE row.error_name IS NOT NULL "
    "MATCH (s:Span {trace_id: row.trace_id, span_id: row.span_id}), "
    "(e:ErrorSignature {name: row.error_name}) MERGE (s)-[:FAILED_WITH]->(e)",
    "WITH row WHERE row.model IS NOT NULL AND row.provider IS NOT NULL "
    "MATCH (m:Model {name: row.model}), (p:Provider {name: row.provider}) "
    "MERGE (m)-[:FROM_PROVIDER]->(p)",
)


_SHARED_ENTITY_COLUMNS = (
    ("Tool", "tool"),
    ("Model", "model"),
    ("Provider", "provider"),
    ("User", "user_id"),
    ("Session", "session_id"),
    ("Service", "service"),
    ("Environment", "environment"),
    ("Release", "release"),
    ("Agent", "agent"),
    ("ErrorSignature", "error_name"),
)

_SCORE_STEPS = (
    "MERGE (s:Score {id: row.id}) "
    "SET s.name = row.name, s.value = row.value, s.string_value = row.string_value, "
    "s.data_type = row.data_type, s.source = row.source, s.comment = row.comment, "
    "s.timestamp = row.timestamp",
    "WITH row WHERE row.person IS NOT NULL MERGE (:Person {id: row.person})",
    "WITH row WHERE row.person IS NOT NULL "
    "MATCH (s:Score {id: row.id}), (p:Person {id: row.person}) MERGE (s)-[:GIVEN_BY]->(p)",
    "WITH row WHERE row.span_id IS NULL "
    "MATCH (s:Score {id: row.id}), (t:Trace {id: row.trace_id}) MERGE (s)-[:JUDGES]->(t)",
    "WITH row WHERE row.span_id IS NOT NULL "
    "MATCH (s:Score {id: row.id}), (p:Span {trace_id: row.trace_id, span_id: row.span_id}) "
    "MERGE (s)-[:JUDGES]->(p)",
)


def build_statements(
    records: Iterable[SpanRecord],
    scores: Iterable[ScoreRecord] = (),
    hash_user_id: Callable[[str], str] | None = None,
) -> list[Statement]:
    return [
        *_batched(_STEPS, [_row(r, hash_user_id) for r in records]),
        *_batched(_SCORE_STEPS, [_score_row(s) for s in scores]),
    ]


def count_nodes(
    records: Iterable[SpanRecord], scores: Iterable[ScoreRecord] = ()
) -> dict[str, int]:
    keys: dict[str, set[object]] = {}

    def add(label: str, key: object) -> None:
        keys.setdefault(label, set()).add(key)

    for row in (_row(record) for record in records):
        add("Trace", row["trace_id"])
        add("Span", (row["trace_id"], row["span_id"]))
        for label, column in _SHARED_ENTITY_COLUMNS:
            if row[column] is not None:
                add(label, row[column])
        for tag in row["tags"]:
            add("Tag", tag)
        for doc in row["documents"]:
            add("Document", doc["id"])
        if row["prompt"] is not None and row["prompt_version"] is not None:
            add("Prompt", row["prompt"])
            add("PromptVersion", (row["prompt"], row["prompt_version"]))
    for score in (_score_row(score) for score in scores):
        add("Score", score["id"])
        if score["person"] is not None:
            add("Person", score["person"])
    return {label: len(found) for label, found in keys.items()}


def _batched(steps: tuple[str, ...], rows: list[dict[str, object]]) -> list[Statement]:
    return [
        Statement(
            f"UNWIND $rows AS row {step}", {"rows": rows[start : start + _ROWS_PER_STATEMENT]}
        )
        for step in steps
        for start in range(0, len(rows), _ROWS_PER_STATEMENT)
    ]


def _score_row(score: ScoreRecord) -> dict[str, Any]:
    return {
        "id": score.id,
        "name": score.name,
        "value": score.value,
        "string_value": score.string_value,
        "data_type": score.data_type,
        "source": score.source,
        "comment": score.comment,
        "timestamp": score.timestamp,
        "trace_id": score.trace_id,
        "span_id": score.span_id,
        "person": score.author_user_id,
    }


def _row(record: SpanRecord, hash_user_id: Callable[[str], str] | None = None) -> dict[str, Any]:
    signature = error_signature(record.error_type, record.error_message)
    return {
        "error_name": signature.name if signature else None,
        "error_kind": signature.kind if signature else None,
        "error_message": signature.message if signature else None,
        "raw_error_message": record.error_message if signature else None,
        "trace_id": record.trace_id,
        "span_id": record.span_id,
        "parent": record.parent_span_id,
        "name": record.name,
        "kind": record.kind,
        "start_time": _iso(record.start),
        "end_time": _iso(record.end),
        "duration_ms": (record.end - record.start).total_seconds() * 1000,
        "status": record.status,
        "input": record.input,
        "output": record.output,
        "tool": record.tool_name,
        "tool_attribute": record.tool_attribute,
        "model": record.model,
        "provider": record.provider,
        "input_tokens": record.input_tokens,
        "output_tokens": record.output_tokens,
        "cost": record.cost,
        "user_id": hash_user_id(record.user_id)
        if hash_user_id and record.user_id
        else record.user_id,
        "session_id": record.session_id,
        "service": record.service,
        "environment": record.environment,
        "release": record.release,
        "agent": record.agent,
        "tags": list(record.tags),
        "documents": [
            {"id": d.id, "rank": d.rank, "score": d.score, "content": d.content}
            for d in record.documents
        ],
        "prompt": record.prompt_name,
        "prompt_version": record.prompt_version,
    }


def _iso(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
