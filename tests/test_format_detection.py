import json
from pathlib import Path

import pytest

from trace_to_graph.ingest import ingest
from trace_to_graph.writers import InMemoryWriter

FIXTURES = Path(__file__).parent / "fixtures"
ENVELOPED = FIXTURES / "phoenix_equivalence_enveloped.jsonl"
FLAT = FIXTURES / "phoenix_equivalence_flat.json"

SPAN_PROPERTIES = (
    "MATCH (s:Span) RETURN s.span_id AS id, s.name AS name, s.kind AS kind, "
    "s.start_time AS start, s.end_time AS end, s.duration_ms AS duration, s.status AS status, "
    "s.input AS input, s.output AS output, s.input_tokens AS tin, s.output_tokens AS tout, "
    "s.cost AS cost ORDER BY id"
)
NODE_COUNTS = {
    label: f"MATCH (n:{label}) RETURN count(n) AS n"
    for label in (
        "Trace",
        "Span",
        "Tool",
        "Model",
        "Provider",
        "User",
        "Session",
        "Agent",
        "Document",
        "ErrorSignature",
        "Prompt",
        "PromptVersion",
    )
}
EDGE_COUNTS = {
    edge: f"MATCH ()-[r:{edge}]->() RETURN count(r) AS n"
    for edge in (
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
    )
}
OTHER_QUERIES = (
    SPAN_PROPERTIES,
    "MATCH (s:Span)-[r:RETRIEVED]->(d:Document) RETURN s.span_id AS span, d.id AS doc, "
    "r.rank AS rank, r.score AS score, d.content AS content ORDER BY doc",
    "MATCH (s:Span)-[:FAILED_WITH]->(e:ErrorSignature) RETURN s.span_id AS span, "
    "e.kind AS kind, e.message AS message",
)


def _ingested(path: Path) -> InMemoryWriter:
    writer = InMemoryWriter()
    ingest(path, writer)
    return writer


def test_flat_list_ingests_to_the_enveloped_graph_except_service_environment_release() -> None:
    enveloped, flat = _ingested(ENVELOPED), _ingested(FLAT)

    for query in [*NODE_COUNTS.values(), *EDGE_COUNTS.values(), *OTHER_QUERIES]:
        expected = enveloped.query(query)
        assert expected and expected[0] != {"n": 0}, query
        assert flat.query(query) == expected, query


def _span(span_id: str, parent: str | None = None) -> dict[str, object]:
    return {
        "trace_id": "d1000000000000000000000000000000",
        "span_id": span_id,
        "parent_span_id": parent,
        "name": "step",
        "start_time_unix_nano": "1700002000000000000",
        "end_time_unix_nano": "1700002001000000000",
        "attributes": [],
        "status": {"code": 1},
    }


def _enveloped_document() -> dict[str, object]:
    span = {
        "traceId": "d1000000000000000000000000000000",
        "spanId": "d100000000000001",
        "name": "step",
        "startTimeUnixNano": "1700002000000000000",
        "endTimeUnixNano": "1700002001000000000",
    }
    return {"resourceSpans": [{"scopeSpans": [{"spans": [span]}]}]}


def _roots(path: Path) -> list[dict[str, object]]:
    writer = InMemoryWriter()
    ingest(path, writer)
    return writer.query("MATCH (:Trace)-[:ROOT]->(s:Span) RETURN s.span_id AS root")


def test_enveloped_single_json_document_is_detected_whatever_the_file_is_called(
    tmp_path: Path,
) -> None:
    path = tmp_path / "export.txt"
    path.write_text(json.dumps(_enveloped_document(), indent=2))

    assert _roots(path) == [{"root": "d100000000000001"}]


def test_flat_jsonl_with_one_span_per_line_is_detected_whatever_the_file_is_called(
    tmp_path: Path,
) -> None:
    path = tmp_path / "export.json"
    path.write_text(
        "\n".join(
            json.dumps(span)
            for span in (_span("d100000000000001"), _span("d100000000000002", "d100000000000001"))
        )
        + "\n"
    )

    assert _roots(path) == [{"root": "d100000000000001"}]


def test_bare_json_array_of_flat_spans_is_detected(tmp_path: Path) -> None:
    path = tmp_path / "export"
    path.write_text(json.dumps([_span("d100000000000001")]))

    assert _roots(path) == [{"root": "d100000000000001"}]


@pytest.mark.parametrize("content", ["", "not json at all", '{"hello": "world"}', "[1, 2]", "42"])
def test_file_in_no_known_format_fails_naming_the_supported_formats(
    tmp_path: Path, content: str
) -> None:
    path = tmp_path / "export.jsonl"
    path.write_text(content)

    with pytest.raises(ValueError, match=r"Supported formats: .*resourceSpans.*Phoenix"):
        ingest(path, InMemoryWriter())
