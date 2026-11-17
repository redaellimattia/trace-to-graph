from datetime import datetime
from pathlib import Path
from typing import Any

from trace_to_graph.ingest import ingest
from trace_to_graph.writers import InMemoryWriter

SAMPLE = Path(__file__).parent.parent / "sample"
LANGFUSE = SAMPLE / "roundtrips" / "langfuse"

NODE_LABELS = (
    "Trace",
    "Span",
    "Tool",
    "Model",
    "Provider",
    "User",
    "Session",
    "Service",
    "Environment",
    "Release",
    "Agent",
    "Tag",
    "Document",
    "ErrorSignature",
    "Prompt",
    "PromptVersion",
    "Score",
)
RELATIONSHIPS = (
    "ROOT",
    "CHILD",
    "CALLED",
    "USED_MODEL",
    "FROM_PROVIDER",
    "BY_AGENT",
    "FAILED_WITH",
    "USED_PROMPT",
    "VERSION_OF",
    "RETRIEVED",
    "FOR_USER",
    "IN_SESSION",
    "FROM_SERVICE",
    "IN_ENVIRONMENT",
    "ON_RELEASE",
    "TAGGED",
    "JUDGES",
)
# Langfuse loses: exception type (events are dropped), OK status (level DEFAULT covers OK and
# UNSET), sub-millisecond time, the "execute_tool " prefix of tool Span names, and for Scores
# the source, timestamp and string_value.
SPAN_PROPERTIES = (
    "MATCH (s:Span) RETURN s.trace_id AS trace, s.span_id AS id, s.name AS name, s.kind AS kind, "
    "s.status = 'ERROR' AS failed, s.input AS input, s.output AS output, "
    "s.input_tokens AS tin, s.output_tokens AS tout, s.cost AS cost ORDER BY trace, id"
)
SPAN_TIMES = (
    "MATCH (s:Span) RETURN s.span_id AS id, s.start_time AS start, s.end_time AS end ORDER BY id"
)
OTHER_QUERIES = (
    SPAN_PROPERTIES,
    "MATCH (s:Span)-[r:RETRIEVED]->(d:Document) RETURN s.span_id AS span, d.id AS doc, "
    "r.rank AS rank, r.score AS score, d.content AS content ORDER BY span, rank",
    "MATCH (s:Span)-[:FAILED_WITH]->(e:ErrorSignature) RETURN s.span_id AS span, "
    "e.message AS message ORDER BY span",
    "MATCH (s:Score)-[:JUDGES]->(t) RETURN s.id AS id, s.name AS name, s.value AS value, "
    "s.data_type AS data_type, s.comment AS comment, labels(t) AS target ORDER BY id",
    "MATCH (t:Trace)-[:TAGGED]->(g:Tag) RETURN t.id AS trace, g.name AS tag ORDER BY trace, tag",
    "MATCH (t:Trace)-[:FOR_USER]->(u:User) RETURN t.id AS trace, u.id AS user ORDER BY trace",
    "MATCH (t:Trace)-[:IN_SESSION]->(u:Session) RETURN t.id AS trace, u.id AS s ORDER BY trace",
    "MATCH (t:Trace)-[:IN_ENVIRONMENT]->(e:Environment) RETURN t.id AS trace, e.name AS e "
    "ORDER BY trace",
    "MATCH (s:Span)-[:USED_PROMPT]->(v:PromptVersion) RETURN s.span_id AS span, v.prompt AS p, "
    "v.version AS v ORDER BY span",
)


def _ingested(spans: Path, scores: Path) -> InMemoryWriter:
    writer = InMemoryWriter()
    ingest(spans, writer, scores=scores)
    return writer


def _without_langfuse_losses(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {**row, "name": row["name"].removeprefix("execute_tool ")} if "name" in row else row
        for row in rows
    ]


def test_langfuse_round_trip_ingests_to_the_otlp_graph_except_what_langfuse_loses() -> None:
    otlp = _ingested(SAMPLE / "traces.jsonl", SAMPLE / "scores.json")
    langfuse = _ingested(LANGFUSE / "observations_v2.jsonl", LANGFUSE / "scores_v3.jsonl")

    queries = [
        *(f"MATCH (n:{label}) RETURN count(n) AS n" for label in NODE_LABELS),
        *(f"MATCH ()-[r:{name}]->() RETURN count(r) AS n" for name in RELATIONSHIPS),
        *OTHER_QUERIES,
    ]
    for query in queries:
        expected = _without_langfuse_losses(otlp.query(query))
        assert expected and expected[0] != {"n": 0}, query
        assert _without_langfuse_losses(langfuse.query(query)) == expected, query


def test_langfuse_span_times_match_the_otlp_sample_to_the_millisecond() -> None:
    otlp = _ingested(SAMPLE / "traces.jsonl", SAMPLE / "scores.json")
    langfuse = _ingested(LANGFUSE / "observations_v2.jsonl", LANGFUSE / "scores_v3.jsonl")

    expected, actual = otlp.query(SPAN_TIMES), langfuse.query(SPAN_TIMES)

    assert [row["id"] for row in actual] == [row["id"] for row in expected]
    for want, got in zip(expected, actual, strict=True):
        for key in ("start", "end"):
            assert abs(_epoch_ms(got[key]) - _epoch_ms(want[key])) <= 1, (want["id"], key)


def _epoch_ms(value: Any) -> float:
    return datetime.fromisoformat(str(value)).timestamp() * 1000
