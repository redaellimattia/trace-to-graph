import json
from pathlib import Path
from typing import Any

import pytest
from generator.generate import DEFAULT_SEED, generate

from trace_to_graph.ingest import ingest
from trace_to_graph.writers import InMemoryWriter

COOKBOOK = Path(__file__).parent.parent / "sample/.claude/skills/trace-forensics/cookbook"
ALL_LABELS = {
    "Agent", "Document", "Environment", "ErrorSignature", "Model", "Person", "Prompt",
    "PromptVersion", "Provider", "Release", "Score", "Service", "Session", "Span", "Tag",
    "Tool", "Trace", "User",
}  # fmt: skip


def _ingested_sample(tmp_path: Path) -> tuple[InMemoryWriter, dict[str, Any]]:
    sample, oracle_path = tmp_path / "sample", tmp_path / "oracle.json"
    generate(DEFAULT_SEED, sample_dir=sample, oracle_path=oracle_path)
    writer = InMemoryWriter()
    ingest(sample / "traces.jsonl", writer, scores=sample / "scores.json")
    return writer, json.loads(oracle_path.read_text())["planted_bugs"]


def test_the_document_behind_the_thumbs_down_traces_is_the_one_the_oracle_planted(
    tmp_path: Path,
) -> None:
    writer, planted = _ingested_sample(tmp_path)
    oracle = planted["1"]

    rows = writer.query((COOKBOOK / "document-behind-thumbs-down.cypher").read_text())

    assert rows[0]["document"] == oracle["document"]
    assert sorted(rows[0]["thumbs_down_traces"]) == oracle["affected_traces"]


def test_end_users_never_appear_as_persons_but_reviewers_do(tmp_path: Path) -> None:
    writer, _ = _ingested_sample(tmp_path)

    persons = {row["id"] for row in writer.query("MATCH (p:Person) RETURN p.id AS id")}
    users = {row["id"] for row in writer.query("MATCH (u:User) RETURN u.id AS id")}
    given = writer.query("MATCH (:Score)-[:GIVEN_BY]->(p:Person) RETURN p.id AS id")

    assert persons
    assert persons.isdisjoint(users)
    assert given


def test_the_prompt_version_behind_the_search_loops_is_the_one_the_oracle_planted(
    tmp_path: Path,
) -> None:
    writer, planted = _ingested_sample(tmp_path)
    oracle = planted["2"]

    rows = writer.query((COOKBOOK / "prompt-version-behind-search-loops.cypher").read_text())

    assert rows[0]["prompt"] == oracle["prompt"]
    assert rows[0]["prompt_version"] == oracle["prompt_version"]
    assert sorted(rows[0]["looping_traces"]) == oracle["affected_traces"]


def test_the_error_signature_behind_the_cost_inflation_is_the_one_the_oracle_planted(
    tmp_path: Path,
) -> None:
    writer, planted = _ingested_sample(tmp_path)
    oracle = planted["3"]

    rows = writer.query((COOKBOOK / "error-signature-behind-cost-inflation.cypher").read_text())

    assert rows[0]["error_signature"] == oracle["error_signature"]
    assert sorted(rows[0]["affected_traces"]) == oracle["affected_traces"]
    assert rows[0]["subtree_cost"] == pytest.approx(oracle["extra_cost_total"])


def test_the_release_environment_and_segment_behind_the_expensive_model_are_the_planted_ones(
    tmp_path: Path,
) -> None:
    writer, planted = _ingested_sample(tmp_path)
    oracle = planted["4"]

    rows = writer.query((COOKBOOK / "release-behind-expensive-model-routing.cypher").read_text())

    assert rows[0]["release"] == oracle["release"]
    assert rows[0]["environment"] == oracle["environment"]
    assert rows[0]["segment"] == oracle["segment"]
    assert rows[0]["model"] == oracle["model"]
    assert sorted(rows[0]["expensive_traces"]) == oracle["affected_traces"]
    assert rows[0]["expensive_share"] > rows[1]["expensive_share"]


def test_the_tools_called_from_more_than_one_service_are_the_ones_the_oracle_planted(
    tmp_path: Path,
) -> None:
    writer, planted = _ingested_sample(tmp_path)
    oracle = planted["5"]

    rows = writer.query((COOKBOOK / "tools-called-from-several-services.cypher").read_text())

    assert {row["tool"]: sorted(row["services"]) for row in rows} == oracle["shared_tools"]
    assert oracle["tool"] in oracle["shared_tools"]


def test_every_label_in_the_graph_type_has_nodes_in_the_sample(tmp_path: Path) -> None:
    writer, _ = _ingested_sample(tmp_path)

    rows = writer.query("MATCH (n) RETURN labels(n)[0] AS label, count(n) AS nodes")

    assert {row["label"] for row in rows} == ALL_LABELS
