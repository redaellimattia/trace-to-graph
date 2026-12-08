"""Answer the README's suggested questions with the Cookbook queries, without an agent or a login.

python3 scripts/answer_planted_bugs.py [graph.rl]   (default sample/agent.rl; needs `relate`)
"""

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
COOKBOOK = ROOT / "sample/.claude/skills/trace-forensics/cookbook"
QUESTIONS = (
    ("Why are refund answers wrong?", "document-behind-thumbs-down.cypher"),
    (
        "Which Prompt Version makes the agent loop on `search_kb`?",
        "prompt-version-behind-search-loops.cypher",
    ),
    (
        "What is inflating cost around `crm_lookup` failures?",
        "error-signature-behind-cost-inflation.cypher",
    ),
    (
        "Why are `plan:enterprise` Traces so expensive?",
        "release-behind-expensive-model-routing.cypher",
    ),
    (
        "Which Tools are called from more than one Service?",
        "tools-called-from-several-services.cypher",
    ),
)
_TRACE_ID = re.compile(r"[0-9a-f]{32}")
_IDS_SHOWN = 3


def _query(graph: Path, cypher: str) -> dict[str, Any]:
    result = subprocess.run(
        ["relate", "query", "-d", str(graph), "--read-only", "--mode", "envelope"],
        input=cypher,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


def _value(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.2f}"
    if isinstance(value, list) and value and all(_TRACE_ID.fullmatch(str(v)) for v in value):
        shown = ", ".join(str(v)[:8] for v in value[:_IDS_SHOWN])
        return f"{len(value)} Traces ({shown}{', ...' if len(value) > _IDS_SHOWN else ''})"
    if isinstance(value, list):
        return ", ".join(map(str, value)) or "none"
    return str(value)


def main() -> None:
    graph = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "sample/agent.rl"
    for question, cookbook in QUESTIONS:
        result = _query(graph, (COOKBOOK / cookbook).read_text())
        print(f"? {question}\n  cookbook/{cookbook}")
        for row in result["rows"]:
            print("  - " + " | ".join(f"{c}: {_value(row[c])}" for c in result["columns"]))
        print()


if __name__ == "__main__":
    main()
