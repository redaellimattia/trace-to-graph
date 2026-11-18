import json
from pathlib import Path
from typing import Any

import pytest

from trace_to_graph.ingest import ingest
from trace_to_graph.writers import InMemoryWriter

ROOT = "f100000000000001"
CHILD = "f100000000000002"
GRANDCHILD = "f100000000000003"


def _row(span_id: str, parent: str | None = None, **overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": f"row-{span_id}",
        "span_id": span_id,
        "root_span_id": ROOT,
        "span_parents": [parent] if parent else None,
        "is_root": parent is None,
        "span_attributes": {"name": "step", "type": "task"},
        "input": None,
        "output": None,
        "expected": None,
        "error": None,
        "scores": None,
        "metadata": None,
        "metrics": {"start": 1741548380.0, "end": 1741548381.5},
        "tags": None,
        "created": "2025-03-09T19:26:21.600Z",
        "project_id": "p-1",
        "log_id": "g",
        "_xact_id": "1000",
    }
    return row | overrides


def _write_jsonl(tmp_path: Path, *rows: dict[str, Any]) -> Path:
    path = tmp_path / "part-000001.jsonl"
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    return path


def _ingest(path: Path) -> tuple[InMemoryWriter, Any]:
    writer = InMemoryWriter()
    return writer, ingest(path, writer)


def test_sync_pull_rows_ingest_as_spans_with_hierarchy_and_second_times(tmp_path: Path) -> None:
    path = _write_jsonl(
        tmp_path, _row(ROOT), _row(CHILD, ROOT), _row(GRANDCHILD, CHILD, span_parents=[CHILD])
    )

    writer, summary = _ingest(path)

    assert (summary.traces, summary.spans) == (1, 3)
    assert writer.query("MATCH (t:Trace)-[:ROOT]->(s:Span) RETURN t.id AS t, s.span_id AS s") == [
        {"t": ROOT, "s": ROOT}
    ]
    assert writer.query(
        "MATCH (p:Span)-[:CHILD]->(c:Span) RETURN p.span_id AS parent, c.span_id AS child "
        "ORDER BY child"
    ) == [{"parent": ROOT, "child": CHILD}, {"parent": CHILD, "child": GRANDCHILD}]
    assert writer.query(
        "MATCH (s:Span {span_id: '" + ROOT + "'}) RETURN s.start_time AS start, s.duration_ms AS ms"
    ) == [{"start": "2025-03-09T19:26:20.000000Z", "ms": 1500}]


def test_an_llm_span_uses_its_model_with_tokens_cost_and_messages(tmp_path: Path) -> None:
    llm = _row(
        CHILD,
        ROOT,
        span_attributes={"name": "Chat Completion", "type": "llm"},
        input=[{"role": "user", "content": "hello"}],
        output="world",
        metadata={"model": "gpt-4o-mini", "provider": "openai"},
        metrics={
            "start": 1741548380.0,
            "end": 1741548381.0,
            "prompt_tokens": 10,
            "completion_tokens": 4,
            "tokens": 14,
            "estimated_cost": 0.25,
        },
    )
    writer, _ = _ingest(_write_jsonl(tmp_path, _row(ROOT), llm))

    assert writer.query(
        "MATCH (s:Span {span_id: '" + CHILD + "'})-[:USED_MODEL]->(m:Model)-[:FROM_PROVIDER]->(p) "
        "RETURN s.kind AS kind, s.input AS input, s.output AS output, s.input_tokens AS tin, "
        "s.output_tokens AS tout, s.cost AS cost, m.name AS model, p.name AS provider"
    ) == [
        {
            "kind": "LLM",
            "input": '[{"role": "user", "content": "hello"}]',
            "output": "world",
            "tin": 10,
            "tout": 4,
            "cost": 0.25,
            "model": "gpt-4o-mini",
            "provider": "openai",
        }
    ]


def test_a_tool_span_calls_the_tool_it_is_named_after_unless_metadata_names_one(
    tmp_path: Path,
) -> None:
    named = _row(CHILD, ROOT, span_attributes={"name": "search_kb", "type": "tool"})
    convention = _row(
        GRANDCHILD,
        ROOT,
        span_attributes={"name": "execute_tool crm", "type": "tool"},
        metadata={"gen_ai.tool.name": "crm_lookup"},
    )
    writer, _ = _ingest(_write_jsonl(tmp_path, _row(ROOT), named, convention))

    assert writer.query(
        "MATCH (s:Span)-[c:CALLED]->(t:Tool) "
        "RETURN s.span_id AS span, s.kind AS kind, t.name AS tool, c.attribute AS attribute "
        "ORDER BY span"
    ) == [
        {"span": CHILD, "kind": "TOOL", "tool": "search_kb", "attribute": "span_attributes.name"},
        {"span": GRANDCHILD, "kind": "TOOL", "tool": "crm_lookup", "attribute": "gen_ai.tool.name"},
    ]


def test_a_row_with_an_error_fails_with_a_signature_from_the_error_text(tmp_path: Path) -> None:
    failed = _row(CHILD, ROOT, error="crm_lookup timed out after 30000 ms for cust-12")
    writer, _ = _ingest(_write_jsonl(tmp_path, _row(ROOT), failed))

    assert writer.query(
        "MATCH (s:Span) OPTIONAL MATCH (s)-[:FAILED_WITH]->(e:ErrorSignature) "
        "RETURN s.span_id AS span, s.status AS status, e.message AS message ORDER BY span"
    ) == [
        {"span": ROOT, "status": "UNSET", "message": None},
        {"span": CHILD, "status": "ERROR", "message": "crm_lookup timed out after <n> ms for <n>"},
    ]


def test_metadata_user_and_session_ids_and_row_tags_become_shared_entities(
    tmp_path: Path,
) -> None:
    root = _row(
        ROOT, metadata={"user_id": "u-7", "session_id": "s-3"}, tags=["refund", "plan:free"]
    )
    writer, summary = _ingest(_write_jsonl(tmp_path, root))

    assert writer.query("MATCH (:Trace)-[:FOR_USER]->(n:User) RETURN n.id AS id") == [{"id": "u-7"}]
    assert writer.query("MATCH (:Trace)-[:IN_SESSION]->(n:Session) RETURN n.id AS id") == [
        {"id": "s-3"}
    ]
    assert writer.query("MATCH (n:Tag) RETURN n.name AS name ORDER BY name") == [
        {"name": "plan:free"},
        {"name": "refund"},
    ]
    assert summary.unmapped_keys == {}


def test_fields_with_no_mapping_are_reported_while_platform_bookkeeping_is_not(
    tmp_path: Path,
) -> None:
    llm = _row(
        CHILD,
        ROOT,
        span_attributes={"name": "Chat Completion", "type": "llm"},
        metadata={
            "model": "gpt-4o-mini",
            "temperature": 0.2,
            "identity": {"team_id": "t-1"},
            "seed": None,
        },
        metrics={"start": 1741548380.0, "end": 1741548381.0, "prompt_cached_tokens": 3},
        scores={"accuracy": 1},
        expected="hello",
        _pagination_key="p0",
        audit_data=[{"action": "upsert"}],
    )
    _, summary = _ingest(_write_jsonl(tmp_path, _row(ROOT), llm))

    assert summary.unmapped_keys == {
        "expected": 1,
        "metadata.identity.team_id": 1,
        "metadata.temperature": 1,
        "metrics.prompt_cached_tokens": 1,
        "scores": 1,
    }


@pytest.mark.parametrize("layout", ["array", "sql_page"])
def test_rows_are_detected_in_json_whatever_the_file_is_called(tmp_path: Path, layout: str) -> None:
    rows = [_row(ROOT), _row(CHILD, ROOT)]
    document = rows if layout == "array" else {"data": rows, "schema": {}, "cursor": None}
    path = tmp_path / "export.txt"
    path.write_text(json.dumps(document, indent=2))

    _, summary = _ingest(path)

    assert summary.spans == 2


def test_a_line_that_is_not_a_span_row_is_skipped_with_its_line(tmp_path: Path) -> None:
    path = _write_jsonl(tmp_path, _row(ROOT), _row(CHILD, ROOT))
    path.write_text(path.read_text() + '{"hello": "world"}\n')

    _, summary = _ingest(path)

    assert summary.spans == 2
    assert [(skip.line, skip.reason) for skip in summary.skipped_records] == [
        (3, "not an Export record")
    ]


def test_a_row_without_start_metrics_is_skipped_with_its_line(tmp_path: Path) -> None:
    path = _write_jsonl(tmp_path, _row(ROOT), _row(CHILD, ROOT, metrics={}))

    _, summary = _ingest(path)

    assert summary.spans == 1
    assert [(skip.line, skip.reason) for skip in summary.skipped_records] == [
        (2, "invalid metrics.start or metrics.end")
    ]
