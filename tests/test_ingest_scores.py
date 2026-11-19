from pathlib import Path

import pytest
import relate

from trace_to_graph.ingest import ingest
from trace_to_graph.writers import InMemoryWriter

FIXTURES = Path(__file__).parent / "fixtures"
SPANS = FIXTURES / "openinference_enveloped.jsonl"
SCORES = FIXTURES / "scores.json"
TRACE_A = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa1"
TRACE_B = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb2"


def test_a_score_judges_the_span_it_names_or_else_its_trace() -> None:
    writer = InMemoryWriter()
    ingest(SPANS, writer, scores=SCORES)

    trace_level = writer.query(
        "MATCH (s:Score)-[:JUDGES]->(t:Trace) "
        "RETURN s.id AS id, s.name AS name, s.value AS value, s.string_value AS string_value, "
        "s.data_type AS data_type, s.source AS source, s.comment AS comment, "
        "s.timestamp AS timestamp, t.id AS trace ORDER BY id"
    )
    span_level = writer.query(
        "MATCH (s:Score)-[:JUDGES]->(p:Span) "
        "RETURN s.id AS id, s.value AS value, s.string_value AS string_value, "
        "p.trace_id AS trace, p.span_id AS span ORDER BY id"
    )

    assert trace_level == [
        {
            "id": "sc-1",
            "name": "user-feedback",
            "value": 0.0,
            "string_value": "False",
            "data_type": "BOOLEAN",
            "source": "ANNOTATION",
            "comment": "wrong refund window",
            "timestamp": "2023-11-14T22:14:00.000Z",
            "trace": TRACE_A,
        }
    ]
    assert span_level == [
        {
            "id": "sc-2",
            "value": 0.25,
            "string_value": None,
            "trace": TRACE_B,
            "span": "b100000000000003",
        },
        {
            "id": "sc-3",
            "value": None,
            "string_value": "curt",
            "trace": TRACE_A,
            "span": "a100000000000003",
        },
    ]


def test_scores_load_the_same_from_an_api_page_jsonl_or_a_blob_export(tmp_path: Path) -> None:
    page = tmp_path / "page.json"
    page.write_text(
        '{"data": [{"id": "p1", "name": "helpful", "value": 1, "traceId": "'
        + TRACE_A
        + '"}], "meta": {"page": 1}}'
    )
    jsonl = tmp_path / "scores.jsonl"
    jsonl.write_text(
        '{"id": "j1", "name": "helpful", "value": 1, "traceId": "' + TRACE_A + '"}\n\n'
        '{"id": "j2", "name": "tone", "value": "curt", "traceId": "' + TRACE_B + '"}\n'
    )
    blob = tmp_path / "blob.jsonl"
    blob.write_text(
        '{"id": "b1", "name": "helpful", "value": 1, "trace_id": "' + TRACE_A + '", '
        '"observation_id": "a100000000000003", "data_type": "BOOLEAN", "string_value": "True", '
        '"author_user_id": "reviewer-ann"}\n'
    )
    writer = InMemoryWriter()
    for scores in (page, jsonl, blob):
        ingest(SPANS, writer, scores=scores)

    rows = writer.query(
        "MATCH (s:Score)-[:JUDGES]->(x) RETURN s.id AS id, s.value AS value, "
        "s.string_value AS string_value, s.data_type AS data_type, labels(x) AS judged ORDER BY id"
    )

    assert rows == [
        {
            "id": "b1",
            "value": 1.0,
            "string_value": "True",
            "data_type": "BOOLEAN",
            "judged": ["Span"],
        },
        {"id": "j1", "value": 1.0, "string_value": None, "data_type": None, "judged": ["Trace"]},
        {"id": "j2", "value": None, "string_value": "curt", "data_type": None, "judged": ["Trace"]},
        {"id": "p1", "value": 1.0, "string_value": None, "data_type": None, "judged": ["Trace"]},
    ]


def test_scores_for_an_unknown_trace_or_span_are_skipped_and_reported() -> None:
    writer = InMemoryWriter()

    summary = ingest(SPANS, writer, scores=SCORES)

    stored = writer.query("MATCH (s:Score) RETURN s.id AS id ORDER BY id")
    assert [row["id"] for row in stored] == ["sc-1", "sc-2", "sc-3"]
    assert summary.scores == 3
    assert summary.skipped_scores == 2
    assert (summary.traces, summary.spans) == (2, 7)


def test_a_broken_line_in_the_scores_file_is_skipped_with_its_reason(tmp_path: Path) -> None:
    scores = tmp_path / "scores.jsonl"
    scores.write_text(
        '{"id": "ok", "name": "helpful", "value": 1, "traceId": "' + TRACE_A + '"}\n'
        "not json\n"
        "5\n"
        '{"id": "bad", "name": "helpful", "value": "1", "result": 7}\n'
    )

    summary = ingest(SPANS, InMemoryWriter(), scores=scores)

    assert summary.scores == 1
    assert summary.skipped_scores == 3
    assert [(skip.line, skip.reason) for skip in summary.skipped_score_records] == [
        (2, "not valid JSON"),
        (3, "score is not an object"),
        (4, "malformed score"),
    ]


def test_a_score_with_an_author_is_given_by_a_person_not_a_user() -> None:
    writer = InMemoryWriter()
    ingest(SPANS, writer, scores=SCORES)

    given = writer.query(
        "MATCH (s:Score)-[:GIVEN_BY]->(p:Person) RETURN s.id AS score, p.id AS person"
    )
    people = writer.query("MATCH (p:Person) RETURN p.id AS id")
    users = writer.query("MATCH (u:User) RETURN u")

    assert given == [{"score": "sc-1", "person": "reviewer-ann"}]
    assert people == [{"id": "reviewer-ann"}]
    assert users == []


def test_reingesting_scores_changes_nothing_and_blank_values_create_no_node(
    tmp_path: Path,
) -> None:
    scores = tmp_path / "scores.json"
    scores.write_text(
        '[{"id": "k1", "name": "helpful", "value": 1, "comment": "  ", "authorUserId": "", '
        f'"traceId": "{TRACE_A}"}}, {{"name": "no-id", "value": 1, "traceId": "{TRACE_A}"}}]'
    )
    writer = InMemoryWriter()

    ingest(SPANS, writer, scores=scores)
    summary = ingest(SPANS, writer, scores=scores)

    rows = writer.query("MATCH (s:Score) RETURN s.id AS id, s.comment AS comment")
    people = writer.query("MATCH (p:Person) RETURN p")
    assert rows == [{"id": "k1", "comment": None}]
    assert people == []
    assert (summary.scores, summary.skipped_scores) == (1, 1)


def test_graph_type_keys_reject_a_duplicate_score_or_person() -> None:
    writer = InMemoryWriter()
    ingest(SPANS, writer, scores=SCORES)

    for duplicate in ("(:Score {id: 'sc-1'})", "(:Person {id: 'reviewer-ann'})"):
        with pytest.raises(relate.IntegrityError):
            writer.query(f"CREATE {duplicate}")
