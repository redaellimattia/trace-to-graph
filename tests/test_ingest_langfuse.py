import json
from pathlib import Path
from typing import Any

import pytest

from trace_to_graph.ingest import ingest
from trace_to_graph.writers import InMemoryWriter

TRACE = "e1000000000000000000000000000000"
ROOT = "e100000000000001"
CHILD = "e100000000000002"


def _observation(span_id: str, parent: str | None = None, **overrides: Any) -> dict[str, Any]:
    observation: dict[str, Any] = {
        "id": span_id,
        "traceId": TRACE,
        "parentObservationId": parent,
        "name": "step",
        "type": "SPAN",
        "level": "DEFAULT",
        "statusMessage": "",
        "startTime": "2025-03-09T19:26:20.000Z",
        "endTime": "2025-03-09T19:26:21.500Z",
        "input": None,
        "output": None,
        "metadata": {},
        "tags": [],
        "userId": "",
        "sessionId": "",
        "environment": "default",
    }
    return observation | overrides


def _write_jsonl(tmp_path: Path, *observations: dict[str, Any]) -> Path:
    path = tmp_path / "export.jsonl"
    path.write_text("".join(json.dumps(item) + "\n" for item in observations))
    return path


def _ingest(path: Path, scores: Path | None = None) -> tuple[InMemoryWriter, Any]:
    writer = InMemoryWriter()
    summary = ingest(path, writer, scores=scores)
    return writer, summary


def test_langfuse_jsonl_ingests_spans_with_hierarchy_and_millisecond_times(tmp_path: Path) -> None:
    path = _write_jsonl(tmp_path, _observation(ROOT), _observation(CHILD, ROOT))

    writer, summary = _ingest(path)

    assert (summary.traces, summary.spans) == (1, 2)
    assert writer.query("MATCH (:Trace)-[:ROOT]->(s:Span) RETURN s.span_id AS id") == [{"id": ROOT}]
    assert writer.query(
        "MATCH (p:Span)-[:CHILD]->(c:Span) RETURN p.span_id AS parent, c.span_id AS child"
    ) == [{"parent": ROOT, "child": CHILD}]
    assert writer.query("MATCH (s:Span {span_id: '" + ROOT + "'}) RETURN s.duration_ms AS ms") == [
        {"ms": 1500}
    ]
    assert writer.query("MATCH (n:Environment) RETURN n.name AS name") == []


def test_a_time_with_an_offset_is_stored_in_utc(tmp_path: Path) -> None:
    observation = _observation(
        ROOT, startTime="2025-03-09T21:26:20.000+02:00", endTime="2025-03-09T21:26:21.500+02:00"
    )

    writer, _ = _ingest(_write_jsonl(tmp_path, observation))

    assert writer.query("MATCH (s:Span) RETURN s.start_time AS start") == [
        {"start": "2025-03-09T19:26:20.000000Z"}
    ]


def test_original_attributes_in_metadata_drive_the_convention_mapping(tmp_path: Path) -> None:
    llm = _observation(
        CHILD,
        ROOT,
        type="GENERATION",
        input="hello",
        output="world",
        totalCost=99.0,
        metadata={
            "attributes.openinference.span.kind": "LLM",
            "attributes.llm.model_name": "gpt-4o-mini",
            "attributes.llm.provider": "openai",
            "attributes.llm.token_count.prompt": 10,
            "attributes.llm.token_count.completion": 4,
            "attributes.llm.cost.total": 0.25,
            "resourceAttributes.service.name": "support-bot",
            "resourceAttributes.deployment.environment.name": "staging",
            "resourceAttributes.service.version": "1.9.0",
            "scope.name": "support-agent",
        },
    )
    writer, _ = _ingest(_write_jsonl(tmp_path, _observation(ROOT), llm))

    assert writer.query(
        "MATCH (s:Span {span_id: '" + CHILD + "'})-[:USED_MODEL]->(m:Model) "
        "RETURN s.kind AS kind, s.input AS input, s.output AS output, s.input_tokens AS tin, "
        "s.output_tokens AS tout, s.cost AS cost, m.name AS model"
    ) == [
        {
            "kind": "LLM",
            "input": "hello",
            "output": "world",
            "tin": 10,
            "tout": 4,
            "cost": 0.25,
            "model": "gpt-4o-mini",
        }
    ]
    assert writer.query("MATCH (n:Service) RETURN n.name AS name") == [{"name": "support-bot"}]
    assert writer.query("MATCH (n:Environment) RETURN n.name AS name") == [{"name": "staging"}]
    assert writer.query("MATCH (n:Release) RETURN n.name AS name") == [{"name": "1.9.0"}]


def test_promoted_fields_fill_in_where_the_original_attributes_are_absent(tmp_path: Path) -> None:
    root = _observation(
        ROOT, userId="u-7", sessionId="s-3", tags=["refund", "plan:free"], environment="staging"
    )
    llm = _observation(
        CHILD,
        ROOT,
        type="GENERATION",
        model="gpt-4o-mini",
        usageDetails={"input": 12, "output": 5, "total": 17},
        promptName="refund-policy",
        promptVersion=3,
    )
    writer, _ = _ingest(_write_jsonl(tmp_path, root, llm))

    assert writer.query("MATCH (n:User) RETURN n.id AS id") == [{"id": "u-7"}]
    assert writer.query("MATCH (n:Session) RETURN n.id AS id") == [{"id": "s-3"}]
    assert writer.query("MATCH (n:Tag) RETURN n.name AS name ORDER BY name") == [
        {"name": "plan:free"},
        {"name": "refund"},
    ]
    assert writer.query("MATCH (n:Environment) RETURN n.name AS name") == [{"name": "staging"}]
    assert writer.query(
        "MATCH (s:Span {span_id: '" + CHILD + "'})-[:USED_MODEL]->(m:Model) "
        "RETURN s.kind AS kind, s.input_tokens AS tin, s.output_tokens AS tout, m.name AS model"
    ) == [{"kind": "LLM", "tin": 12, "tout": 5, "model": "gpt-4o-mini"}]
    assert writer.query(
        "MATCH (:Span)-[:USED_PROMPT]->(v:PromptVersion)-[:VERSION_OF]->(p:Prompt) "
        "RETURN p.name AS name, v.version AS version"
    ) == [{"name": "refund-policy", "version": "3"}]


def test_an_error_level_observation_fails_with_a_signature_from_its_status_message(
    tmp_path: Path,
) -> None:
    failed = _observation(
        CHILD, ROOT, level="ERROR", statusMessage="crm_lookup timed out after 30000 ms for cust-12"
    )
    fine = _observation("e100000000000003", ROOT, statusMessage="ignored when not an error")
    writer, _ = _ingest(_write_jsonl(tmp_path, _observation(ROOT), failed, fine))

    assert writer.query(
        "MATCH (s:Span)-[:FAILED_WITH]->(e:ErrorSignature) "
        "RETURN s.span_id AS span, s.status AS status, e.message AS message"
    ) == [
        {
            "span": CHILD,
            "status": "ERROR",
            "message": "crm_lookup timed out after <n> ms for <n>",
        }
    ]


@pytest.mark.parametrize("layout", ["array", "api_page", "single_object"])
def test_observations_are_detected_in_json_whatever_the_file_is_called(
    tmp_path: Path, layout: str
) -> None:
    observations = [_observation(ROOT), _observation(CHILD, ROOT)]
    document: Any = {
        "array": observations,
        "api_page": {"data": observations, "meta": {"cursor": "next"}},
        "single_object": observations[0],
    }[layout]
    path = tmp_path / "export.txt"
    path.write_text(json.dumps(document, indent=2))

    _, summary = _ingest(path)

    assert summary.spans == (1 if layout == "single_object" else 2)


def test_a_record_that_is_not_an_observation_is_skipped_with_its_line(tmp_path: Path) -> None:
    path = _write_jsonl(tmp_path, _observation(ROOT), _observation(CHILD, ROOT))
    path.write_text(path.read_text() + '{"hello": "world"}\n')

    _, summary = _ingest(path)

    assert summary.spans == 2
    assert [(skip.line, skip.reason) for skip in summary.skipped_records] == [
        (3, "not an Export record")
    ]


def test_fields_with_no_mapping_are_reported_while_platform_bookkeeping_is_not(
    tmp_path: Path,
) -> None:
    observation = _observation(
        ROOT,
        bookmarked=False,
        latency=1.5,
        levelColour="red",
        metadata={
            "attributes.gen_ai.request.model": "gpt-4o-mini",
            "attributes.vendor.flag": "x",
            "resourceAttributes.host.name": "box",
            "scope.name": "support-agent",
            "custom": "y",
        },
    )

    _, summary = _ingest(_write_jsonl(tmp_path, observation))

    assert summary.unmapped_keys == {
        "gen_ai.request.model": 1,
        "vendor.flag": 1,
        "host.name": 1,
        "levelColour": 1,
        "metadata.custom": 1,
    }


def _score(score_id: str, subject: dict[str, str], **overrides: Any) -> dict[str, Any]:
    score: dict[str, Any] = {
        "id": score_id,
        "name": "user_feedback",
        "dataType": "BOOLEAN",
        "source": "API",
        "value": True,
        "comment": None,
        "authorUserId": None,
        "timestamp": "2025-03-09T19:30:00.000Z",
        "subject": subject,
    }
    return score | overrides


def _write_scores(tmp_path: Path, *scores: dict[str, Any]) -> Path:
    path = tmp_path / "scores.jsonl"
    path.write_text("".join(json.dumps(item) + "\n" for item in scores))
    return path


def test_v3_scores_judge_their_trace_or_observation_with_boolean_values(tmp_path: Path) -> None:
    spans = _write_jsonl(tmp_path, _observation(ROOT), _observation(CHILD, ROOT))
    scores = _write_scores(
        tmp_path,
        _score("s-trace", {"id": TRACE, "kind": "trace"}, value=False, comment="wrong"),
        _score("s-span", {"id": CHILD, "kind": "observation"}, dataType="NUMERIC", value=4),
        _score("s-unknown", {"id": "f" * 32, "kind": "trace"}),
    )

    writer, summary = _ingest(spans, scores)

    assert (summary.scores, summary.skipped_scores) == (2, 1)
    assert writer.query(
        "MATCH (s:Score)-[:JUDGES]->(t:Trace) RETURN s.id AS id, s.value AS value, "
        "s.data_type AS type, s.comment AS comment, t.id AS trace"
    ) == [{"id": "s-trace", "value": 0.0, "type": "BOOLEAN", "comment": "wrong", "trace": TRACE}]
    assert writer.query(
        "MATCH (s:Score)-[:JUDGES]->(p:Span) RETURN s.id AS id, s.value AS value, "
        "p.trace_id AS trace, p.span_id AS span"
    ) == [{"id": "s-span", "value": 4.0, "trace": TRACE, "span": CHILD}]


def test_score_authors_become_persons_when_the_export_names_them(tmp_path: Path) -> None:
    spans = _write_jsonl(tmp_path, _observation(ROOT))
    scores = _write_scores(
        tmp_path,
        _score("s-1", {"id": TRACE, "kind": "trace"}, authorUserId="reviewer-1"),
        _score("s-2", {"id": TRACE, "kind": "trace"}),
    )

    writer, _ = _ingest(spans, scores)

    assert writer.query(
        "MATCH (s:Score)-[:GIVEN_BY]->(p:Person) RETURN s.id AS score, p.id AS person"
    ) == [{"score": "s-1", "person": "reviewer-1"}]


def test_original_attributes_win_over_promoted_fields(tmp_path: Path) -> None:
    llm = _observation(
        ROOT,
        type="GENERATION",
        model="langfuse-normalised-model",
        usageDetails={"input": 99, "output": 99},
        metadata={
            "attributes.gen_ai.operation.name": "chat",
            "attributes.gen_ai.response.model": "gpt-4o-mini",
            "attributes.gen_ai.usage.input_tokens": 7,
            "attributes.gen_ai.usage.output_tokens": 3,
        },
    )
    writer, summary = _ingest(_write_jsonl(tmp_path, llm))

    assert writer.query(
        "MATCH (s:Span)-[:USED_MODEL]->(m:Model) "
        "RETURN m.name AS model, s.input_tokens AS tin, s.output_tokens AS tout"
    ) == [{"model": "gpt-4o-mini", "tin": 7, "tout": 3}]
    assert summary.unmapped_keys == {}
