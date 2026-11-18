from datetime import datetime
from pathlib import Path
from typing import Any

from trace_to_graph.ingest import ingest
from trace_to_graph.writers import InMemoryWriter

SAMPLE = Path(__file__).parent.parent / "sample"
PHOENIX = SAMPLE / "roundtrips" / "phoenix"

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
# Known gaps: dev/platforms/README.md, section "Phoenix: known gaps against OTLP"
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
    "MATCH (s:Span)-[c:CALLED]->(t:Tool) RETURN s.span_id AS span, t.name AS tool, "
    "c.attribute AS attribute ORDER BY span",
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


NO_RESOURCE_LABELS = ("Service", "Environment", "Release")
NO_RESOURCE_RELATIONSHIPS = ("FROM_SERVICE", "IN_ENVIRONMENT", "ON_RELEASE")
NO_RESOURCE_QUERIES = tuple(q for q in OTHER_QUERIES if "IN_ENVIRONMENT" in q)


def _ingested(spans: Path, scores: Path) -> InMemoryWriter:
    writer = InMemoryWriter()
    ingest(spans, writer, scores=scores)
    return writer


def _otlp() -> InMemoryWriter:
    return _ingested(SAMPLE / "traces.jsonl", SAMPLE / "scores.json")


def _phoenix() -> InMemoryWriter:
    return _ingested(PHOENIX / "spans_otlpv1.json", PHOENIX / "trace_annotations.jsonl")


def test_phoenix_round_trip_ingests_to_the_otlp_graph_except_what_phoenix_loses() -> None:
    otlp, phoenix = _otlp(), _phoenix()

    queries = [
        *(
            f"MATCH (n:{label}) RETURN count(n) AS n"
            for label in NODE_LABELS
            if label not in NO_RESOURCE_LABELS
        ),
        *(
            f"MATCH ()-[r:{name}]->() RETURN count(r) AS n"
            for name in RELATIONSHIPS
            if name not in NO_RESOURCE_RELATIONSHIPS
        ),
        *(q for q in OTHER_QUERIES if q not in NO_RESOURCE_QUERIES),
    ]
    for query in queries:
        expected = otlp.query(query)
        assert expected and expected[0] != {"n": 0}, query
        assert phoenix.query(query) == expected, query


def test_phoenix_drops_resource_attributes_so_no_service_environment_or_release() -> None:
    phoenix = _phoenix()

    for label in NO_RESOURCE_LABELS:
        assert phoenix.query(f"MATCH (n:{label}) RETURN count(n) AS n") == [{"n": 0}], label
    for name in NO_RESOURCE_RELATIONSHIPS:
        assert phoenix.query(f"MATCH ()-[r:{name}]->() RETURN count(r) AS n") == [{"n": 0}], name


def test_phoenix_export_ingests_without_skipped_records() -> None:
    summary = ingest(PHOENIX / "spans_otlpv1.json", InMemoryWriter())

    assert summary.skipped_records == ()


def test_phoenix_span_times_match_the_otlp_sample_to_the_double_precision_loss() -> None:
    expected, actual = _otlp().query(SPAN_TIMES), _phoenix().query(SPAN_TIMES)

    assert [row["id"] for row in actual] == [row["id"] for row in expected]
    for want, got in zip(expected, actual, strict=True):
        for key in ("start", "end"):
            assert abs(_epoch_ms(got[key]) - _epoch_ms(want[key])) <= 1, (want["id"], key)


def _epoch_ms(value: Any) -> float:
    return datetime.fromisoformat(str(value)).timestamp() * 1000
