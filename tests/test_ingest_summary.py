import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from trace_to_graph.graph import Statement
from trace_to_graph.ingest import ingest
from trace_to_graph.privacy import SALT_VARIABLE
from trace_to_graph.writers import InMemoryWriter

FIXTURES = Path(__file__).parent / "fixtures"
SPANS = FIXTURES / "openinference_enveloped.jsonl"
SAMPLE = Path(__file__).parent.parent / "sample"


def test_summary_counts_traces_spans_and_nodes_per_label() -> None:
    summary = ingest(SPANS, InMemoryWriter())

    assert summary.traces == 2
    assert summary.spans == 7
    assert summary.nodes == {"Trace": 2, "Span": 7, "Tool": 2, "Service": 1}


def test_the_summary_counts_every_label_as_the_store_holds_it() -> None:
    writer = InMemoryWriter()

    summary = ingest(SAMPLE / "traces.jsonl", writer, scores=SAMPLE / "scores.json")

    rows = writer.query("MATCH (n) RETURN labels(n)[0] AS label, count(n) AS n")
    assert summary.nodes == {row["label"]: row["n"] for row in rows}


def test_a_line_that_is_not_json_is_skipped_with_its_line_number_and_the_rest_ingests(
    tmp_path: Path,
) -> None:
    first, second = SPANS.read_text().splitlines()
    path = tmp_path / "export.jsonl"
    path.write_text(f'{first}\n{{"resourceSpans": [truncated\n{second}\n')
    writer = InMemoryWriter()

    summary = ingest(path, writer)

    assert [(skip.line, skip.reason) for skip in summary.skipped_records] == [(2, "not valid JSON")]
    assert summary.spans == 7
    assert writer.query("MATCH (t:Trace) RETURN count(t) AS n") == [{"n": 2}]


def _span(span_id: str | None, **overrides: Any) -> dict[str, Any]:
    span: dict[str, Any] = {
        "traceId": "f0" + "0" * 30,
        "spanId": span_id,
        "name": "step",
        "startTimeUnixNano": "1700000000000000000",
        "endTimeUnixNano": "1700000001000000000",
        "attributes": [],
    }
    span.update(overrides)
    return {key: value for key, value in span.items() if value is not None}


def _attribute(key: str, value: str) -> dict[str, Any]:
    return {"key": key, "value": {"stringValue": value}}


def _export(*spans: dict[str, Any], resource: list[dict[str, Any]] | None = None) -> str:
    resource_spans = [
        {"resource": {"attributes": resource or []}, "scopeSpans": [{"spans": list(spans)}]}
    ]
    return json.dumps({"resourceSpans": resource_spans}) + "\n"


def test_spans_whose_parent_is_not_in_the_export_are_counted_once_per_gap(tmp_path: Path) -> None:
    path = tmp_path / "export.jsonl"
    path.write_text(
        _export(
            _span("f100000000000001"),
            _span("f100000000000002", parentSpanId="f100000000000001"),
            _span("f100000000000003", parentSpanId="f1000000000000ff"),
            _span("f100000000000004", parentSpanId="f100000000000003"),
        )
    )

    summary = ingest(path, InMemoryWriter())

    assert (summary.spans, summary.orphan_spans) == (4, 1)


@pytest.mark.parametrize(
    ("broken", "reason"),
    [
        (_span("f100000000000002", traceId=None), "missing traceId"),
        (_span(None, startTimeUnixNano="1700000000000000000"), "missing spanId"),
        (_span("f100000000000002", startTimeUnixNano="yesterday"), "invalid startTimeUnixNano"),
        (
            _span("f100000000000002", attributes=[_attribute("llm.token_count.prompt", "plenty")]),
            "invalid token count",
        ),
        (
            _span("f100000000000002", attributes=[_attribute("llm.cost.total", "free")]),
            "invalid cost",
        ),
    ],
)
def test_a_span_that_cannot_become_a_record_is_skipped_with_a_reason_and_the_rest_ingests(
    tmp_path: Path, broken: dict[str, Any], reason: str
) -> None:
    path = tmp_path / "export.jsonl"
    path.write_text(_export(_span("f100000000000001")) + _export(broken, _span("f100000000000003")))
    writer = InMemoryWriter()

    summary = ingest(path, writer)

    assert [(skip.line, skip.reason) for skip in summary.skipped_records] == [(2, reason)]
    assert writer.query("MATCH (s:Span) RETURN s.span_id AS id ORDER BY id") == [
        {"id": "f100000000000001"},
        {"id": "f100000000000003"},
    ]


def test_a_span_with_a_broken_attribute_entry_is_skipped_not_fatal(tmp_path: Path) -> None:
    path = tmp_path / "export.jsonl"
    path.write_text(
        _export(
            _span("f100000000000001"),
            _span("f100000000000002", attributes=[{"key": "tool.name"}]),
        )
    )

    summary = ingest(path, InMemoryWriter())

    assert [skip.reason for skip in summary.skipped_records] == ["malformed span"]
    assert summary.spans == 1


def test_an_attribute_value_that_is_not_its_type_skips_only_its_span(tmp_path: Path) -> None:
    broken = {"key": "llm.token_count.prompt", "value": {"intValue": "abc"}}
    path = tmp_path / "export.jsonl"
    path.write_text(
        _export(_span("f100000000000001"), _span("f100000000000002", attributes=[broken]))
    )

    summary = ingest(path, InMemoryWriter())

    assert [skip.reason for skip in summary.skipped_records] == ["malformed span"]
    assert summary.spans == 1


def test_a_broken_resource_or_scope_is_skipped_and_the_rest_of_the_envelope_ingests(
    tmp_path: Path,
) -> None:
    good = {"scopeSpans": [{"spans": [_span("f100000000000001")]}]}
    envelope = {
        "resourceSpans": [
            "oops",
            {"resource": "oops", "scopeSpans": [{"spans": [_span("f100000000000002")]}]},
            {"scopeSpans": ["oops", {"spans": "oops"}, {"spans": [_span("f100000000000003")]}]},
            good,
        ]
    }
    path = tmp_path / "export.jsonl"
    path.write_text(json.dumps(envelope) + "\n")
    writer = InMemoryWriter()

    summary = ingest(path, writer)

    assert [skip.reason for skip in summary.skipped_records] == [
        "resource is not an object",
        "malformed resource",
        "scope is not an object",
        "scope spans are not a list",
    ]
    assert writer.query("MATCH (s:Span) RETURN s.span_id AS id ORDER BY id") == [
        {"id": "f100000000000001"},
        {"id": "f100000000000003"},
    ]


def test_a_flat_span_without_ids_is_skipped_and_the_rest_of_the_list_ingests(
    tmp_path: Path,
) -> None:
    path = tmp_path / "export.json"
    path.write_text(json.dumps([_span("f100000000000001"), _span(None), _span("f100000000000003")]))
    writer = InMemoryWriter()

    summary = ingest(path, writer)

    assert [skip.reason for skip in summary.skipped_records] == ["missing spanId"]
    assert writer.query("MATCH (s:Span) RETURN count(s) AS n") == [{"n": 2}]


def test_a_line_that_is_json_but_not_an_export_record_is_skipped(tmp_path: Path) -> None:
    path = tmp_path / "export.jsonl"
    path.write_text(
        _export(_span("f100000000000001"))
        + '{"hello": "world"}\n'
        + _export(_span("f100000000000003"))
    )

    summary = ingest(path, InMemoryWriter())

    assert [(skip.line, skip.reason) for skip in summary.skipped_records] == [
        (2, "not an Export record")
    ]
    assert summary.spans == 2


def test_a_file_that_is_mostly_unparseable_is_an_unknown_format_not_a_pile_of_skips(
    tmp_path: Path,
) -> None:
    path = tmp_path / "export.jsonl"
    path.write_text(_export(_span("f100000000000001")) + "garbage\nmore garbage\n")

    with pytest.raises(ValueError, match="Supported formats"):
        ingest(path, InMemoryWriter())


def test_attribute_keys_no_mapping_reads_are_reported_with_counts(tmp_path: Path) -> None:
    path = tmp_path / "export.jsonl"
    mapped = [_attribute("openinference.span.kind", "TOOL"), _attribute("tool.name", "lookup")]
    path.write_text(
        _export(
            _span("f100000000000001", attributes=[*mapped, _attribute("custom.flag", "on")]),
            _span("f100000000000002", attributes=[*mapped, _attribute("custom.flag", "off")]),
            _span("f100000000000003", attributes=[*mapped, _attribute("http.url", "x")]),
            resource=[_attribute("service.name", "svc"), _attribute("host.name", "box")],
        )
    )

    summary = ingest(path, InMemoryWriter())

    assert summary.unmapped_keys == {"host.name": 3, "custom.flag": 2, "http.url": 1}


def test_a_fallback_alias_is_not_reported_when_an_earlier_alias_supplied_the_value(
    tmp_path: Path,
) -> None:
    path = tmp_path / "export.jsonl"
    path.write_text(
        _export(
            _span(
                "f100000000000001",
                attributes=[
                    _attribute("gen_ai.operation.name", "chat"),
                    _attribute("gen_ai.response.model", "claude-sonnet-4-5-20250929"),
                    _attribute("gen_ai.request.model", "claude-sonnet-4-5"),
                ],
            ),
            resource=[_attribute("service.name", "svc")],
        )
    )

    summary = ingest(path, InMemoryWriter())

    assert summary.unmapped_keys == {}


def test_unmapped_keys_are_capped_to_the_most_frequent_ten(tmp_path: Path) -> None:
    path = tmp_path / "export.jsonl"
    rare = [_attribute(f"rare.key{n:02d}", "x") for n in range(12)]
    common = [_attribute("common.key", "x")]
    path.write_text(
        _export(
            _span("f100000000000001", attributes=[*rare, *common]),
            _span("f100000000000002", attributes=common),
        )
    )

    summary = ingest(path, InMemoryWriter())

    assert len(summary.unmapped_keys) == 10
    assert next(iter(summary.unmapped_keys.items())) == ("common.key", 2)


def _users_export(*user_ids: str) -> str:
    return "".join(
        _export(
            _span(
                f"f{n}00000000000001",
                traceId=f"f{n}" + "0" * 30,
                attributes=[_attribute("user.id", user_id), _attribute("session.id", f"s-{n}")],
            )
        )
        for n, user_id in enumerate(user_ids)
    )


def _everything_stored(writer: InMemoryWriter) -> str:
    nodes = writer.query("MATCH (n) RETURN properties(n) AS p")
    edges = writer.query("MATCH ()-[r]->() RETURN properties(r) AS p")
    return json.dumps([nodes, edges])


def _hashed_user_ids(path: Path) -> tuple[InMemoryWriter, list[str]]:
    writer = InMemoryWriter()
    ingest(path, writer, hash_user_ids=True)
    rows = writer.query("MATCH (u:User) RETURN u.id AS id ORDER BY id")
    return writer, [row["id"] for row in rows]


def test_hashed_user_ids_are_stable_distinct_and_the_raw_id_never_reaches_the_store(
    tmp_path: Path,
) -> None:
    path = tmp_path / "export.jsonl"
    path.write_text(_users_export("alice@example.com", "bob@example.com"))

    writer, first = _hashed_user_ids(path)
    _, second = _hashed_user_ids(path)

    assert first == second
    assert len(set(first)) == 2
    assert all(user_id.startswith("u_") for user_id in first)
    assert "alice@example.com" not in _everything_stored(writer)
    assert "bob@example.com" not in _everything_stored(writer)


def test_the_same_user_hashes_the_same_across_exports_so_their_traces_still_join(
    tmp_path: Path,
) -> None:
    path = tmp_path / "export.jsonl"
    path.write_text(_users_export("alice@example.com", "alice@example.com"))

    writer, users = _hashed_user_ids(path)

    assert len(users) == 1
    assert writer.query("MATCH (:Trace)-[:FOR_USER]->(u:User) RETURN count(u) AS n") == [{"n": 2}]


def test_user_ids_are_stored_as_given_unless_hashing_is_asked_for(tmp_path: Path) -> None:
    path = tmp_path / "export.jsonl"
    path.write_text(_users_export("alice@example.com"))
    writer = InMemoryWriter()

    ingest(path, writer)

    assert writer.query("MATCH (u:User) RETURN u.id AS id") == [{"id": "alice@example.com"}]


def test_the_salt_comes_from_the_environment_and_never_reaches_the_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "export.jsonl"
    path.write_text(_users_export("alice@example.com"))
    _, unsalted = _hashed_user_ids(path)
    monkeypatch.setenv(SALT_VARIABLE, "pepper-123")

    writer, salted = _hashed_user_ids(path)
    _, again = _hashed_user_ids(path)

    assert salted == again
    assert salted != unsalted
    assert "pepper-123" not in _everything_stored(writer)


def test_score_authors_are_people_not_users_and_stay_unhashed(tmp_path: Path) -> None:
    path = tmp_path / "export.jsonl"
    path.write_text(_users_export("alice@example.com"))
    scores = tmp_path / "scores.json"
    scores.write_text(
        json.dumps(
            [
                {
                    "id": "sc-9",
                    "name": "helpful",
                    "value": 1,
                    "traceId": "f0" + "0" * 30,
                    "authorUserId": "reviewer-ann",
                }
            ]
        )
    )
    writer = InMemoryWriter()

    ingest(path, writer, scores=scores, hash_user_ids=True)

    assert writer.query("MATCH (p:Person) RETURN p.id AS id") == [{"id": "reviewer-ann"}]


def _shape(writer: InMemoryWriter) -> dict[str, Any]:
    return {
        "nodes": writer.query("MATCH (n) RETURN labels(n) AS l, count(n) AS n ORDER BY l"),
        "edges": writer.query("MATCH ()-[r]->() RETURN type(r) AS t, count(r) AS n ORDER BY t"),
        "retrieved": writer.query(
            "MATCH (s:Span)-[r:RETRIEVED]->(d:Document) "
            "RETURN s.span_id AS span, d.id AS doc, r.rank AS rank, r.score AS score "
            "ORDER BY span, rank"
        ),
    }


@pytest.mark.parametrize(
    "fixture",
    [
        "openinference_enveloped.jsonl",
        "otel_genai_enveloped.jsonl",
        "who_and_where.jsonl",
        "prompts_documents_errors.jsonl",
        "phoenix_equivalence_flat.json",
    ],
)
def test_ingesting_the_same_export_twice_leaves_nodes_and_relationships_unchanged(
    fixture: str,
) -> None:
    writer = InMemoryWriter()
    ingest(FIXTURES / fixture, writer, scores=FIXTURES / "scores.json")
    once = _shape(writer)

    ingest(FIXTURES / fixture, writer, scores=FIXTURES / "scores.json")

    assert _shape(writer) == once
    assert once["edges"]


def test_retrieved_documents_keep_one_edge_with_their_properties_on_reingest() -> None:
    writer = InMemoryWriter()

    ingest(FIXTURES / "prompts_documents_errors.jsonl", writer)
    ingest(FIXTURES / "prompts_documents_errors.jsonl", writer)

    assert _shape(writer)["retrieved"] == [
        {"span": "f100000000000003", "doc": "kb/refund-policy-2023", "rank": 1, "score": 0.92},
        {"span": "f100000000000003", "doc": "kb/shipping", "rank": 2, "score": 0.5},
        {"span": "f200000000000003", "doc": "kb/refund-policy-2023", "rank": 1, "score": None},
    ]


def test_a_second_newer_export_adds_its_traces_and_reuses_shared_entities(tmp_path: Path) -> None:
    writer = InMemoryWriter()
    ingest(SPANS, writer)
    tools_before = writer.query("MATCH (t:Tool) RETURN t.name AS name ORDER BY name")
    newer = tmp_path / "newer.jsonl"
    newer.write_text(
        _export(
            _span(
                "f900000000000001",
                traceId="f9" + "0" * 30,
                attributes=[
                    _attribute("openinference.span.kind", "TOOL"),
                    _attribute("tool.name", "search_kb"),
                ],
            ),
            resource=[_attribute("service.name", "support-agent")],
        )
    )

    summary = ingest(newer, writer)

    assert summary.traces == 1
    assert writer.query("MATCH (t:Trace) RETURN count(t) AS n") == [{"n": 3}]
    assert writer.query("MATCH (t:Tool) RETURN t.name AS name ORDER BY name") == tools_before
    assert writer.query("MATCH (s:Service) RETURN count(s) AS n") == [{"n": 1}]
    assert writer.query(
        "MATCH (:Span)-[:CALLED]->(t:Tool {name: 'search_kb'}) RETURN count(t) AS n"
    ) == [{"n": 3}]


class _CountingWriter:
    def __init__(self) -> None:
        self.calls = 0
        self.statements = 0
        self.inner = InMemoryWriter()

    def write(self, statements: Sequence[Statement]) -> None:
        self.calls += 1
        self.statements += len(statements)
        self.inner.write(statements)


def test_thousands_of_spans_ingest_in_far_fewer_writes_than_spans(tmp_path: Path) -> None:
    spans = [
        _span(
            f"{n:016x}",
            traceId=f"{n // 10:032x}",
            attributes=[
                _attribute("openinference.span.kind", "TOOL"),
                _attribute("tool.name", "t"),
            ],
        )
        for n in range(3000)
    ]
    path = tmp_path / "export.jsonl"
    path.write_text(_export(*spans))
    writer = _CountingWriter()

    summary = ingest(path, writer)

    assert summary.spans == 3000
    assert writer.inner.query("MATCH (s:Span) RETURN count(s) AS n") == [{"n": 3000}]
    assert writer.calls < 10
    assert writer.statements < 300
