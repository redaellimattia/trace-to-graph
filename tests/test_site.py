import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from scripts.build_site import PLANTED_BUGS, graph_script, planted_bugs

from trace_to_graph.ingest import ingest
from trace_to_graph.writers import InMemoryWriter

ROOT = Path(__file__).parent.parent
SAMPLE = ROOT / "sample"
SITE = ROOT / "site"
COOKBOOK = SAMPLE / ".claude/skills/trace-forensics/cookbook"


def _committed(name: str) -> Any:
    return json.loads((SITE / name).read_text(encoding="utf-8"))


def test_the_committed_graph_is_what_the_sample_ingest_writes() -> None:
    assert graph_script(SAMPLE / "traces.jsonl", SAMPLE / "scores.json") == _committed("graph.json")


def test_the_graph_rebuilt_from_the_committed_statements_answers_like_the_ingested_sample() -> None:
    import relate

    graph = _committed("graph.json")
    rebuilt = relate.connect(":memory:")
    for text, index in graph["statements"]:
        rebuilt.execute(text, json.loads(graph["parameters"][index]))
    ingested = InMemoryWriter()
    ingest(SAMPLE / "traces.jsonl", ingested, scores=SAMPLE / "scores.json")
    queries = [
        "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n ORDER BY label",
        "MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS n ORDER BY type",
        *(path.read_text() for path in sorted(COOKBOOK.glob("*.cypher"))),
    ]

    for query in queries:
        rows = [dict(row) for row in rebuilt.execute(query, {}).fetchall()]
        assert rows == ingested.query(query)


def test_each_bug_on_the_page_asks_its_benchmark_question_with_its_cookbook_query() -> None:
    questions = {
        q["id"]: q["question"] for q in json.loads((ROOT / "bench/questions.json").read_text())
    }

    for bug in _committed("bugs.json"):
        assert bug["question"] == questions[bug["id"]]
        assert bug["cypher"] == (COOKBOOK / bug["cookbook"]).read_text().strip()
        assert bug["mermaid"].startswith("flowchart LR\n")


def test_each_diagram_highlights_what_the_oracle_planted() -> None:
    planted = json.loads((ROOT / "generator/oracle.json").read_text())["planted_bugs"]
    expected = (
        (planted["1"]["document"],),
        (f"{planted['2']['prompt']} {planted['2']['prompt_version']}",),
        (planted["3"]["error_signature"],),
        (planted["4"]["release"], planted["4"]["segment"], planted["4"]["environment"]),
        (planted["5"]["tool"],),
    )

    assert tuple(bug.highlight for bug in PLANTED_BUGS) == expected
    for bug, culprits in zip(_committed("bugs.json"), expected, strict=True):
        assert bug["mermaid"].count("style ") == len(culprits)


@pytest.mark.integration
@pytest.mark.skipif(shutil.which("relate") is None, reason="relate CLI not on PATH")
def test_the_committed_bugs_are_what_the_build_draws_from_the_sample_graph() -> None:
    assert planted_bugs(SAMPLE / "agent.rl") == _committed("bugs.json")
