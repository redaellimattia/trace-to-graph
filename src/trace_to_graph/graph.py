from collections.abc import Iterable
from datetime import datetime
from typing import NamedTuple

from trace_to_graph.error_signature import normalise_message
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
    "s.input_tokens = row.input_tokens, s.output_tokens = row.output_tokens, s.cost = row.cost",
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
    "MERGE (s)-[:CALLED]->(t)",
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
    "MERGE (s)-[r:RETRIEVED]->(d) SET r.rank = doc.rank, r.score = doc.score",
    "WITH row WHERE row.error_name IS NOT NULL "
    "MATCH (s:Span {trace_id: row.trace_id, span_id: row.span_id}), "
    "(e:ErrorSignature {name: row.error_name}) MERGE (s)-[:FAILED_WITH]->(e)",
    "WITH row WHERE row.model IS NOT NULL AND row.provider IS NOT NULL "
    "MATCH (m:Model {name: row.model}), (p:Provider {name: row.provider}) "
    "MERGE (m)-[:FROM_PROVIDER]->(p)",
)


def build_statements(records: Iterable[SpanRecord]) -> list[Statement]:
    rows = [_row(r) for r in records]
    return [
        Statement(
            f"UNWIND $rows AS row {step}", {"rows": rows[start : start + _ROWS_PER_STATEMENT]}
        )
        for step in _STEPS
        for start in range(0, len(rows), _ROWS_PER_STATEMENT)
    ]


def _row(record: SpanRecord) -> dict[str, object]:
    error_kind = record.error_type or ("Error" if record.error_message else None)
    error_message = normalise_message(record.error_message or "")
    return {
        "error_name": f"{error_kind}: {error_message}"
        if error_kind and error_message
        else error_kind,
        "error_kind": error_kind,
        "error_message": error_message if error_kind else None,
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
        "model": record.model,
        "provider": record.provider,
        "input_tokens": record.input_tokens,
        "output_tokens": record.output_tokens,
        "cost": record.cost,
        "user_id": record.user_id,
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
