import json
from pathlib import Path

import pytest
import relate

from trace_to_graph.ingest import ingest
from trace_to_graph.writers import InMemoryWriter

FIXTURE = Path(__file__).parent / "fixtures" / "openinference_enveloped.jsonl"
GENAI_FIXTURE = Path(__file__).parent / "fixtures" / "otel_genai_enveloped.jsonl"
TRACE_E1 = "e1" + "0" * 30
TRACE_E2 = "e2" + "0" * 30
TRACE_E3 = "e3" + "0" * 30
WHO_WHERE_FIXTURE = Path(__file__).parent / "fixtures" / "who_and_where.jsonl"
LLM_FIXTURE = Path(__file__).parent / "fixtures" / "openinference_llm.jsonl"
USED_FIXTURE = Path(__file__).parent / "fixtures" / "prompts_documents_errors.jsonl"
TRACE_F3 = "f3" + "0" * 30
STATUS_FIXTURE = Path(__file__).parent / "fixtures" / "status_messages.jsonl"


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


@pytest.fixture(scope="module")
def who_where() -> InMemoryWriter:
    writer = InMemoryWriter()
    ingest(WHO_WHERE_FIXTURE, writer)
    return writer


def test_user_and_session_ids_from_either_convention_link_from_their_trace(
    who_where: InMemoryWriter,
) -> None:
    users = who_where.query(
        "MATCH (t:Trace)-[:FOR_USER]->(u:User) RETURN t.id AS trace, u.id AS user ORDER BY trace"
    )
    sessions = who_where.query(
        "MATCH (t:Trace)-[:IN_SESSION]->(s:Session) "
        "RETURN t.id AS trace, s.id AS session ORDER BY trace"
    )

    assert users == [
        {"trace": TRACE_E1, "user": "u-1"},
        {"trace": TRACE_E2, "user": "u-1"},
    ]
    assert sessions == [
        {"trace": TRACE_E1, "session": "s-1"},
        {"trace": TRACE_E2, "session": "s-2"},
    ]


def test_resource_attributes_link_each_trace_to_service_environment_and_release(
    who_where: InMemoryWriter,
) -> None:
    rows = who_where.query(
        "MATCH (t:Trace)-[:FROM_SERVICE]->(s:Service), (t)-[:IN_ENVIRONMENT]->(e:Environment), "
        "(t)-[:ON_RELEASE]->(r:Release) "
        "RETURN t.id AS trace, s.name AS service, e.name AS environment, r.name AS release "
        "ORDER BY trace"
    )

    assert rows == [
        {
            "trace": TRACE_E1,
            "service": "checkout-agent",
            "environment": "staging",
            "release": "1.4.0",
        },
        {
            "trace": TRACE_E2,
            "service": "checkout-agent",
            "environment": "qa",
            "release": "1.5.0",
        },
    ]


def test_agent_names_from_either_convention_are_shared_nodes_that_spans_link_to(
    who_where: InMemoryWriter,
) -> None:
    rows = who_where.query(
        "MATCH (s:Span)-[:BY_AGENT]->(a:Agent) "
        "RETURN a.name AS agent, s.span_id AS span ORDER BY agent, span"
    )

    assert rows == [
        {"agent": "planner", "span": "e200000000000001"},
        {"agent": "researcher", "span": "e100000000000002"},
        {"agent": "researcher", "span": "e200000000000002"},
    ]


def test_each_tag_in_a_traces_tag_list_is_a_shared_node_the_trace_links_to(
    who_where: InMemoryWriter,
) -> None:
    rows = who_where.query(
        "MATCH (t:Trace)-[:TAGGED]->(g:Tag) RETURN t.id AS trace, g.name AS tag ORDER BY tag"
    )

    assert rows == [
        {"trace": TRACE_E1, "tag": "beta"},
        {"trace": TRACE_E1, "tag": "vip"},
    ]


def test_a_trace_with_none_of_these_values_links_to_no_shared_entity(
    who_where: InMemoryWriter,
) -> None:
    rows = who_where.query(
        "MATCH (:Trace {id: '" + TRACE_E3 + "'})-[r]->(n) WHERE type(r) <> 'ROOT' "
        "RETURN type(r) AS edge"
    )
    nodes = who_where.query(
        "MATCH (n) WHERE n:User OR n:Session OR n:Service OR n:Environment OR n:Release "
        "OR n:Agent OR n:Tag RETURN labels(n) AS label"
    )

    assert rows == []
    assert len(nodes) == 12


@pytest.mark.parametrize(
    "duplicate",
    [
        "CREATE (:User {id: 'u-1'})",
        "CREATE (:Session {id: 's-1'})",
        "CREATE (:Service {name: 'checkout-agent'})",
        "CREATE (:Environment {name: 'qa'})",
        "CREATE (:Release {name: '1.4.0'})",
        "CREATE (:Agent {name: 'planner'})",
        "CREATE (:Tag {name: 'vip'})",
    ],
)
def test_graph_type_keys_reject_a_duplicate_shared_entity(
    who_where: InMemoryWriter, duplicate: str
) -> None:
    with pytest.raises(relate.Error):
        who_where.query(duplicate)


def test_blank_ids_and_names_create_no_shared_entity(tmp_path: Path) -> None:
    blank = {"stringValue": ""}
    span = {
        "traceId": TRACE_E3,
        "spanId": "e300000000000009",
        "name": "blank",
        "startTimeUnixNano": "1700000300000000000",
        "endTimeUnixNano": "1700000301000000000",
        "attributes": [{"key": "user.id", "value": blank}, {"key": "agent.name", "value": blank}],
    }
    resource = {"attributes": [{"key": "service.name", "value": blank}]}
    export = {"resourceSpans": [{"resource": resource, "scopeSpans": [{"spans": [span]}]}]}
    path = tmp_path / "blank.jsonl"
    path.write_text(json.dumps(export) + "\n")
    writer = InMemoryWriter()
    ingest(path, writer)

    nodes = writer.query("MATCH (n) WHERE NOT n:Trace AND NOT n:Span RETURN labels(n) AS label")

    assert nodes == []


@pytest.fixture(scope="module")
def used_and_failed() -> InMemoryWriter:
    writer = InMemoryWriter()
    ingest(USED_FIXTURE, writer)
    return writer


def test_spans_link_to_the_prompt_version_they_used_and_versions_to_their_prompt(
    used_and_failed: InMemoryWriter,
) -> None:
    rows = used_and_failed.query(
        "MATCH (s:Span)-[:USED_PROMPT]->(v:PromptVersion)-[:VERSION_OF]->(p:Prompt) "
        "RETURN s.span_id AS span, p.name AS prompt, v.version AS version ORDER BY span"
    )

    assert rows == [
        {"span": "f100000000000002", "prompt": "refund-answer", "version": "v2"},
        {"span": "f200000000000002", "prompt": "refund-answer", "version": "v1"},
    ]


def test_retrieval_spans_link_to_their_documents_with_rank_and_score_when_present(
    used_and_failed: InMemoryWriter,
) -> None:
    rows = used_and_failed.query(
        "MATCH (s:Span)-[r:RETRIEVED]->(d:Document) "
        "RETURN s.span_id AS span, d.id AS document, d.content AS content, "
        "r.rank AS rank, r.score AS score ORDER BY span, rank"
    )

    assert rows == [
        {
            "span": "f100000000000003",
            "document": "kb/refund-policy-2023",
            "content": "Refunds are accepted within 30 days.",
            "rank": 1,
            "score": 0.92,
        },
        {
            "span": "f100000000000003",
            "document": "kb/shipping",
            "content": None,
            "rank": 2,
            "score": 0.5,
        },
        {
            "span": "f200000000000003",
            "document": "kb/refund-policy-2023",
            "content": "Refunds are accepted within 30 days.",
            "rank": 1,
            "score": None,
        },
    ]


def test_errors_differing_only_in_ids_numbers_or_quoted_values_share_one_error_signature(
    used_and_failed: InMemoryWriter,
) -> None:
    rows = used_and_failed.query(
        "MATCH (s:Span)-[:FAILED_WITH]->(e:ErrorSignature) "
        "RETURN s.span_id AS span, e.kind AS kind, e.message AS message ORDER BY span"
    )

    timeout = {
        "kind": "TimeoutError",
        "message": "crm_lookup timed out after <n> for customer <str> (request <n>)",
    }
    assert rows == [
        {"span": "f100000000000004", **timeout},
        {"span": "f200000000000004", **timeout},
        {"span": "f200000000000005", "kind": "ValueError", "message": "bad input"},
    ]


def test_only_errored_spans_with_an_exception_link_to_an_error_signature(
    used_and_failed: InMemoryWriter,
) -> None:
    rows = used_and_failed.query(
        f"MATCH (:Span {{trace_id: '{TRACE_F3}'}})-[:FAILED_WITH]->(e) RETURN e"
    )
    signatures = used_and_failed.query(
        "MATCH (e:ErrorSignature) RETURN e.name AS name ORDER BY name"
    )

    assert rows == []
    assert signatures == [
        {"name": "TimeoutError: crm_lookup timed out after <n> for customer <str> (request <n>)"},
        {"name": "ValueError: bad input"},
    ]


def test_full_text_search_finds_spans_by_a_keyword_in_their_input_or_output(
    used_and_failed: InMemoryWriter,
) -> None:
    rows = used_and_failed.query(
        "MATCH (s:Span) SEARCH s IN (FULLTEXT INDEX span_text FOR 'refund' LIMIT 10) "
        "RETURN s.span_id AS span ORDER BY span"
    )

    assert rows == [
        {"span": "f100000000000002"},
        {"span": "f100000000000003"},
        {"span": "f200000000000002"},
    ]


def test_an_errored_span_without_an_exception_event_fails_with_its_status_message() -> None:
    writer = InMemoryWriter()
    ingest(STATUS_FIXTURE, writer)

    rows = writer.query(
        "MATCH (s:Span)-[:FAILED_WITH]->(e:ErrorSignature) "
        "RETURN s.span_id AS span, e.name AS name, e.kind AS kind ORDER BY span"
    )

    shared = "Error: upstream returned <n> for <str>"
    assert rows == [
        {"span": "d100000000000002", "name": shared, "kind": "Error"},
        {"span": "d100000000000003", "name": shared, "kind": "Error"},
        {"span": "d100000000000004", "name": "ValueError: bad input", "kind": "ValueError"},
    ]


def test_a_failed_span_keeps_its_error_message_with_ids_and_numbers() -> None:
    writer = InMemoryWriter()
    ingest(STATUS_FIXTURE, writer)

    rows = writer.query(
        "MATCH (s:Span)-[:FAILED_WITH]->(:ErrorSignature) "
        "RETURN s.span_id AS span, s.error_message AS message ORDER BY span"
    )

    assert rows == [
        {"span": "d100000000000002", "message": "upstream returned 503 for 'acme'"},
        {"span": "d100000000000003", "message": "upstream returned 504 for 'globex'"},
        {"span": "d100000000000004", "message": "bad input"},
    ]


def test_a_document_returned_at_two_ranks_keeps_both_ranks(tmp_path: Path) -> None:
    def doc(index: int, doc_id: str) -> dict[str, object]:
        return {
            "key": f"retrieval.documents.{index}.document.id",
            "value": {"stringValue": doc_id},
        }

    span = {
        "traceId": "c7" + "0" * 30,
        "spanId": "c700000000000001",
        "name": "retrieve",
        "kind": 1,
        "startTimeUnixNano": "1700000400000000000",
        "endTimeUnixNano": "1700000401000000000",
        "attributes": [
            {"key": "openinference.span.kind", "value": {"stringValue": "RETRIEVER"}},
            doc(0, "kb/a"),
            doc(1, "kb/b"),
            doc(2, "kb/a"),
        ],
        "status": {"code": 1},
    }
    export = tmp_path / "repeated.jsonl"
    export.write_text(
        json.dumps({"resourceSpans": [{"resource": {}, "scopeSpans": [{"spans": [span]}]}]})
    )
    writer = InMemoryWriter()
    ingest(export, writer)

    rows = writer.query(
        "MATCH (:Span)-[r:RETRIEVED]->(d:Document) RETURN d.id AS document, r.rank AS rank "
        "ORDER BY rank"
    )

    assert rows == [
        {"document": "kb/a", "rank": 1},
        {"document": "kb/b", "rank": 2},
        {"document": "kb/a", "rank": 3},
    ]


def test_a_tool_call_records_the_attribute_that_named_its_tool() -> None:
    writer = InMemoryWriter()
    ingest(GENAI_FIXTURE, writer)
    ingest(FIXTURE, writer)

    rows = writer.query(
        "MATCH (s:Span)-[c:CALLED]->(:Tool) RETURN s.span_id AS span, c.attribute AS attribute "
        "ORDER BY span"
    )

    assert rows == [
        {"span": "a100000000000003", "attribute": "tool.name"},
        {"span": "b100000000000002", "attribute": "tool.name"},
        {"span": "b100000000000003", "attribute": "tool.name"},
        {"span": "c100000000000002", "attribute": "gen_ai.tool.name"},
    ]
