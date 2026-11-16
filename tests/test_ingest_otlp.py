from pathlib import Path

import pytest

from trace_to_graph.ingest import ingest
from trace_to_graph.writers import InMemoryWriter

FIXTURE = Path(__file__).parent / "fixtures" / "openinference_enveloped.jsonl"


@pytest.fixture(scope="module")
def graph() -> InMemoryWriter:
    writer = InMemoryWriter()
    ingest(FIXTURE, writer)
    return writer


def test_each_trace_id_becomes_one_trace_rooted_at_its_root_span(graph: InMemoryWriter) -> None:
    rows = graph.query(
        "MATCH (t:Trace)-[:ROOT]->(s:Span) RETURN t.id AS trace, s.span_id AS root ORDER BY trace"
    )

    assert rows == [
        {"trace": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa1", "root": "a100000000000001"},
        {"trace": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb2", "root": "b100000000000001"},
    ]


def test_child_edges_follow_parent_span_ids(graph: InMemoryWriter) -> None:
    rows = graph.query(
        "MATCH (p:Span)-[:CHILD]->(c:Span) "
        "RETURN p.span_id AS parent, c.span_id AS child ORDER BY parent, child"
    )

    assert rows == [
        {"parent": "a100000000000001", "child": "a100000000000002"},
        {"parent": "a100000000000001", "child": "a100000000000004"},
        {"parent": "a100000000000002", "child": "a100000000000003"},
        {"parent": "b100000000000001", "child": "b100000000000002"},
        {"parent": "b100000000000001", "child": "b100000000000003"},
    ]


def test_spans_carry_name_kind_timing_status_and_text(graph: InMemoryWriter) -> None:
    rows = graph.query(
        "MATCH (s:Span) WHERE s.span_id IN ['a100000000000003', 'b100000000000003'] "
        "RETURN s.span_id AS id, s.name AS name, s.kind AS kind, s.start_time AS start, "
        "s.end_time AS end, s.duration_ms AS duration_ms, s.status AS status, "
        "s.input AS input, s.output AS output ORDER BY id"
    )

    assert rows == [
        {
            "id": "a100000000000003",
            "name": "search_kb",
            "kind": "TOOL",
            "start": "2023-11-14T22:13:21.000000Z",
            "end": "2023-11-14T22:13:21.750000Z",
            "duration_ms": 750.0,
            "status": "OK",
            "input": "refund policy",
            "output": "doc-1",
        },
        {
            "id": "b100000000000003",
            "name": "crm_lookup",
            "kind": "TOOL",
            "start": "2023-11-14T22:13:31.000000Z",
            "end": "2023-11-14T22:13:34.000000Z",
            "duration_ms": 3000.0,
            "status": "ERROR",
            "input": "user 42",
            "output": "timeout",
        },
    ]


def test_each_tool_name_is_one_node_called_by_its_tool_spans(graph: InMemoryWriter) -> None:
    tools = graph.query("MATCH (t:Tool) RETURN t.name AS name ORDER BY name")
    calls = graph.query(
        "MATCH (s:Span)-[:CALLED]->(t:Tool) "
        "RETURN t.name AS tool, s.span_id AS span ORDER BY tool, span"
    )

    assert tools == [{"name": "crm_lookup"}, {"name": "search_kb"}]
    assert calls == [
        {"tool": "crm_lookup", "span": "b100000000000003"},
        {"tool": "search_kb", "span": "a100000000000003"},
        {"tool": "search_kb", "span": "b100000000000002"},
    ]


@pytest.mark.parametrize(
    "duplicate",
    [
        "CREATE (:Trace {id: 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa1'})",
        "CREATE (:Span {trace_id: 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa1', "
        "span_id: 'a100000000000001'})",
        "CREATE (:Tool {name: 'search_kb'})",
    ],
)
def test_graph_type_keys_reject_a_duplicate_node(graph: InMemoryWriter, duplicate: str) -> None:
    with pytest.raises(Exception, match="(?i)constraint"):
        graph.query(duplicate)


def test_graph_type_rejects_a_wrongly_typed_span_property(graph: InMemoryWriter) -> None:
    with pytest.raises(Exception, match="(?i)constraint"):
        graph.query("CREATE (:Span {trace_id: 't', span_id: 's', duration_ms: 'slow'})")


def test_ingest_reports_how_many_traces_and_spans_it_wrote() -> None:
    summary = ingest(FIXTURE, InMemoryWriter())

    assert (summary.traces, summary.spans) == (2, 7)
