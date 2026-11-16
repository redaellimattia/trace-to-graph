from pathlib import Path

import pytest
import relate

from trace_to_graph.ingest import ingest
from trace_to_graph.writers import InMemoryWriter

FIXTURE = Path(__file__).parent / "fixtures" / "openinference_enveloped.jsonl"
GENAI_FIXTURE = Path(__file__).parent / "fixtures" / "otel_genai_enveloped.jsonl"
LLM_FIXTURE = Path(__file__).parent / "fixtures" / "openinference_llm.jsonl"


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
    with pytest.raises(relate.Error):
        graph.query(duplicate)


def test_graph_type_rejects_a_wrongly_typed_span_property(graph: InMemoryWriter) -> None:
    with pytest.raises(relate.Error):
        graph.query("CREATE (:Span {trace_id: 't', span_id: 's', duration_ms: 'slow'})")


def test_ingest_reports_how_many_traces_and_spans_it_wrote() -> None:
    summary = ingest(FIXTURE, InMemoryWriter())

    assert (summary.traces, summary.spans) == (2, 7)


@pytest.fixture(scope="module")
def mixed_graph() -> InMemoryWriter:
    writer = InMemoryWriter()
    ingest(GENAI_FIXTURE, writer)
    ingest(LLM_FIXTURE, writer)
    return writer


def test_genai_spans_have_the_same_structure_as_openinference_ones(
    mixed_graph: InMemoryWriter,
) -> None:
    spans = mixed_graph.query(
        "MATCH (:Trace {id: 'cccccccccccccccccccccccccccccccc'})-[:ROOT]->(r:Span), "
        "(r)-[:CHILD]->(c:Span) "
        "RETURN r.span_id AS root, r.kind AS root_kind, c.span_id AS child, c.kind AS kind "
        "ORDER BY child"
    )
    calls = mixed_graph.query(
        "MATCH (s:Span {trace_id: 'cccccccccccccccccccccccccccccccc'})-[:CALLED]->(t:Tool) "
        "RETURN s.span_id AS span, t.name AS tool"
    )

    assert spans == [
        {
            "root": "c100000000000001",
            "root_kind": "AGENT",
            "child": "c100000000000002",
            "kind": "TOOL",
        },
        {
            "root": "c100000000000001",
            "root_kind": "AGENT",
            "child": "c100000000000003",
            "kind": "LLM",
        },
    ]
    assert calls == [{"span": "c100000000000002", "tool": "search_kb"}]


def test_a_tool_name_on_a_span_that_is_not_a_tool_span_creates_no_call(
    mixed_graph: InMemoryWriter,
) -> None:
    assert mixed_graph.query("MATCH (t:Tool {name: 'stray_tool'}) RETURN t.name AS name") == []


def test_llm_spans_from_either_convention_link_to_their_model_and_its_provider(
    mixed_graph: InMemoryWriter,
) -> None:
    rows = mixed_graph.query(
        "MATCH (s:Span)-[:USED_MODEL]->(m:Model)-[:FROM_PROVIDER]->(p:Provider) "
        "RETURN s.span_id AS span, m.name AS model, p.name AS provider ORDER BY span"
    )

    assert rows == [
        {"span": "c100000000000003", "model": "claude-sonnet-4-20250514", "provider": "anthropic"},
        {"span": "d100000000000002", "model": "gpt-4o", "provider": "openai"},
        {"span": "d100000000000003", "model": "gpt-4o", "provider": "openai"},
    ]


def test_token_counts_and_cost_share_one_naming_and_cost_is_never_estimated(
    mixed_graph: InMemoryWriter,
) -> None:
    rows = mixed_graph.query(
        "MATCH (s:Span)-[:USED_MODEL]->(:Model) "
        "RETURN s.span_id AS span, s.input_tokens AS input_tokens, "
        "s.output_tokens AS output_tokens, s.cost AS cost ORDER BY span"
    )

    assert rows == [
        {"span": "c100000000000003", "input_tokens": 120, "output_tokens": 45, "cost": None},
        {"span": "d100000000000002", "input_tokens": 200, "output_tokens": 50, "cost": 0.0035},
        {"span": "d100000000000003", "input_tokens": 80, "output_tokens": 20, "cost": None},
    ]


@pytest.mark.parametrize(
    "duplicate",
    ["CREATE (:Model {name: 'gpt-4o'})", "CREATE (:Provider {name: 'openai'})"],
)
def test_graph_type_keys_reject_a_duplicate_model_or_provider(
    mixed_graph: InMemoryWriter, duplicate: str
) -> None:
    with pytest.raises(relate.Error):
        mixed_graph.query(duplicate)


def test_only_llm_spans_link_to_a_model(mixed_graph: InMemoryWriter) -> None:
    assert (
        mixed_graph.query("MATCH (m:Model {name: 'text-embedding-3'}) RETURN m.name AS name") == []
    )
