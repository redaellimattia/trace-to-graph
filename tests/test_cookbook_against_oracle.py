import json
from pathlib import Path

from generator.generate import DEFAULT_SEED, generate

from trace_to_graph.ingest import ingest
from trace_to_graph.writers import InMemoryWriter

COOKBOOK = Path(__file__).parent.parent / "sample/.claude/skills/trace-forensics/cookbook"


def test_the_document_behind_the_thumbs_down_traces_is_the_one_the_oracle_planted(
    tmp_path: Path,
) -> None:
    sample, oracle_path = tmp_path / "sample", tmp_path / "oracle.json"
    generate(DEFAULT_SEED, sample_dir=sample, oracle_path=oracle_path)
    oracle = json.loads(oracle_path.read_text())["planted_bugs"]["1"]
    writer = InMemoryWriter()
    ingest(sample / "traces.jsonl", writer, scores=sample / "scores.json")

    rows = writer.query((COOKBOOK / "document-behind-thumbs-down.cypher").read_text())

    assert rows[0]["document"] == oracle["document"]
    assert sorted(rows[0]["thumbs_down_traces"]) == oracle["affected_traces"]


def test_end_users_never_appear_as_persons_but_reviewers_do(tmp_path: Path) -> None:
    sample, oracle_path = tmp_path / "sample", tmp_path / "oracle.json"
    generate(DEFAULT_SEED, sample_dir=sample, oracle_path=oracle_path)
    writer = InMemoryWriter()
    ingest(sample / "traces.jsonl", writer, scores=sample / "scores.json")

    persons = {row["id"] for row in writer.query("MATCH (p:Person) RETURN p.id AS id")}
    users = {row["id"] for row in writer.query("MATCH (u:User) RETURN u.id AS id")}
    given = writer.query("MATCH (:Score)-[:GIVEN_BY]->(p:Person) RETURN p.id AS id")

    assert persons
    assert persons.isdisjoint(users)
    assert given
