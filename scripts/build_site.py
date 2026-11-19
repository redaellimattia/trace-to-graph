"""Write site/graph.json and site/bugs.json, the data of the browser page (ADR-0005).

PYTHONPATH=src uv run python scripts/build_site.py   (needs `relate` on PATH for the diagrams)
"""

import json
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, NamedTuple

from trace_to_graph.graph import Statement
from trace_to_graph.ingest import ingest

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "sample"
SITE = ROOT / "site"
SKILL = SAMPLE / ".claude/skills/trace-forensics"


class PlantedBug(NamedTuple):
    question_id: str
    cookbook: str
    diagram: str
    highlight: tuple[str, ...]


PLANTED_BUGS = (
    PlantedBug(
        "bug1-document",
        "document-behind-thumbs-down.cypher",
        "MATCH p = (:Score {name: 'user_feedback', value: 0})-[:JUDGES]->(t:Trace)-[:ROOT]->(:Span)"
        "-[:CHILD*0..]->(:Span)-[:RETRIEVED]->(:Document {id: 'kb/refund-policy-2023'})\n"
        "RETURN p AS p ORDER BY t.id LIMIT 3",
        ("kb/refund-policy-2023",),
    ),
    PlantedBug(
        "bug2-prompt-version",
        "prompt-version-behind-search-loops.cypher",
        "MATCH (t:Trace)-[:ROOT]->(:Span)-[:CHILD*0..]->(:Span)-[:USED_PROMPT]->"
        "(:PromptVersion {prompt: 'support-answer', version: 'v2'})\n"
        "MATCH (t)-[:ROOT]->(:Span)-[:CHILD*0..]->(c:Span)-[:CALLED]->(:Tool {name: 'search_kb'})\n"
        "WITH t, count(c) AS searches WHERE searches >= 4\n"
        "WITH t ORDER BY t.id LIMIT 1\n"
        "MATCH p = (t)-[:ROOT]->(:Span)-[:CHILD*0..]->(:Span)-[:USED_PROMPT|CALLED]->(x)\n"
        "WHERE x:PromptVersion OR x.name = 'search_kb'\n"
        "RETURN p AS p",
        ("support-answer v2",),
    ),
    PlantedBug(
        "bug3-error-signature",
        "error-signature-behind-cost-inflation.cypher",
        "MATCH (t:Trace)-[:ROOT]->(:Span)-[:CHILD*0..]->(f:Span)"
        "-[:FAILED_WITH]->(e:ErrorSignature)\n"
        "WHERE e.name STARTS WITH 'TimeoutError: crm_lookup'\n"
        "WITH t, f, e ORDER BY t.id LIMIT 1\n"
        "MATCH p = (e)<-[:FAILED_WITH]-(f)-[:CHILD*0..]->(s:Span) WHERE s.cost > 0\n"
        "RETURN p AS p",
        ("TimeoutError: crm_lookup timed out after <n> ms for account <n>",),
    ),
    PlantedBug(
        "bug4-release-environment-segment",
        "release-behind-expensive-model-routing.cypher",
        "MATCH p = (:Release {name: '2.4.0'})<-[:ON_RELEASE]-(t:Trace)-[:TAGGED]->"
        "(:Tag {name: 'plan:enterprise'}),\n"
        "  q = (t)-[:IN_ENVIRONMENT]->(:Environment {name: 'production-eu'}),\n"
        "  m = (t)-[:ROOT]->(:Span)-[:CHILD*0..]->(:Span)-[:USED_MODEL]->"
        "(:Model {name: 'claude-opus-4'})\n"
        "RETURN p AS p, q AS q, m AS m ORDER BY t.id LIMIT 2",
        ("2.4.0", "plan:enterprise", "production-eu"),
    ),
    PlantedBug(
        "bug5-shared-tools",
        "tools-called-from-several-services.cypher",
        "MATCH (sv:Service)<-[:FROM_SERVICE]-(t:Trace)-[:ROOT]->(:Span)-[:CHILD*0..]->(:Span)"
        "-[:CALLED]->(:Tool {name: 'track_shipment'})\n"
        "WITH sv, min(t.id) AS first\n"
        "MATCH p = (sv)<-[:FROM_SERVICE]-(:Trace {id: first})-[:ROOT]->(:Span)-[:CHILD*0..]->"
        "(:Span)-[:CALLED]->(:Tool {name: 'track_shipment'})\n"
        "RETURN p AS p ORDER BY sv.name",
        ("track_shipment",),
    ),
)


class _Recorder:
    def __init__(self) -> None:
        self.statements: list[Statement] = []

    def write(self, statements: Sequence[Statement]) -> None:
        self.statements += statements


def graph_script(traces: Path, scores: Path) -> dict[str, Any]:
    recorder = _Recorder()
    ingest(traces, recorder, scores=scores)
    parameters: dict[str, int] = {}
    statements = [
        [s.text, parameters.setdefault(_json(s.parameters), len(parameters))]
        for s in recorder.statements
    ]
    return {"parameters": list(parameters), "statements": statements}


def planted_bugs(store: Path) -> list[dict[str, str]]:
    questions = {
        q["id"]: q["question"] for q in json.loads((ROOT / "bench/questions.json").read_text())
    }
    return [
        {
            "id": bug.question_id,
            "question": questions[bug.question_id],
            "cookbook": bug.cookbook,
            "cypher": (SKILL / "cookbook" / bug.cookbook).read_text().strip(),
            "diagram_cypher": bug.diagram,
            "mermaid": _mermaid(store, bug),
        }
        for bug in PLANTED_BUGS
    ]


def _mermaid(store: Path, bug: PlantedBug) -> str:
    result = subprocess.run(
        ["relate", "query", "-d", str(store), "--read-only", "--json", bug.diagram],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    highlights = [arg for value in bug.highlight for arg in ("--highlight", value)]
    block = subprocess.run(
        [sys.executable, "-I", str(SKILL / "scripts/render_mermaid.py"), *highlights],
        input=result,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return block.removeprefix("```mermaid\n").removesuffix("```\n")


def _json(value: object) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def main() -> None:
    graph = graph_script(SAMPLE / "traces.jsonl", SAMPLE / "scores.json")
    (SITE / "graph.json").write_text(_json(graph) + "\n", encoding="utf-8")
    bugs = planted_bugs(SAMPLE / "agent.rl")
    (SITE / "bugs.json").write_text(json.dumps(bugs, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
