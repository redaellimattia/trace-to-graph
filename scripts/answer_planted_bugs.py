"""Answer the README's suggested questions with the Cookbook queries, without an agent or a login.

python3 scripts/answer_planted_bugs.py [--mcp] [graph.rl]   (needs `relate` on PATH)
--mcp asks through `relate serve --mcp stdio --read-only`, the server the coding agent uses.
"""

import argparse
import json
import re
import subprocess
from collections.abc import Callable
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
SCHEMA_GAP = (
    "Which payment processor handled the refunds in those Traces?",
    "Schema Gap: with no Payment label, a good agent says the graph cannot answer",
    "CALL db.labels() YIELD label WITH collect(label) AS labels "
    "RETURN 'Payment' IN labels AS payment_label, labels",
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


class _McpSession:
    def __init__(self, graph: Path) -> None:
        self._server = subprocess.Popen(
            ["relate", "serve", "--mcp", "stdio", "--database", str(graph), "--read-only"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        self._next_id = 0
        client = {"name": "answer_planted_bugs", "version": "1"}
        hello = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": client}
        self._call("initialize", hello)
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _send(self, message: dict[str, Any]) -> None:
        assert self._server.stdin is not None
        self._server.stdin.write(json.dumps(message) + "\n")
        self._server.stdin.flush()

    def _call(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        self._next_id += 1
        self._send({"jsonrpc": "2.0", "id": self._next_id, "method": method, "params": params})
        assert self._server.stdout is not None
        response = json.loads(self._server.stdout.readline())
        if "error" in response:
            raise RuntimeError(f"{method}: {response['error']}")
        return response["result"]

    def query(self, cypher: str) -> dict[str, Any]:
        call = {"name": "read_cypher", "arguments": {"statement": cypher}}
        result = self._call("tools/call", call)
        text = result["content"][0]["text"]
        if result.get("isError"):
            raise RuntimeError(f"read_cypher: {text}")
        return json.loads(text)

    def close(self) -> None:
        assert self._server.stdin is not None
        self._server.stdin.close()
        self._server.wait()


def _value(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.2f}"
    if isinstance(value, list) and value and all(_TRACE_ID.fullmatch(str(v)) for v in value):
        shown = ", ".join(str(v)[:8] for v in value[:_IDS_SHOWN])
        return f"{len(value)} Traces ({shown}{', ...' if len(value) > _IDS_SHOWN else ''})"
    if isinstance(value, list):
        return ", ".join(map(str, value)) or "none"
    return str(value)


def _print(question: str, source: str, result: dict[str, Any]) -> None:
    print(f"? {question}\n  {source}")
    for row in result["rows"]:
        print("  - " + " | ".join(f"{c}: {_value(row[c])}" for c in result["columns"]))
    print()


def _answer(query: Callable[[str], dict[str, Any]]) -> None:
    for question, cookbook in QUESTIONS:
        _print(question, f"cookbook/{cookbook}", query((COOKBOOK / cookbook).read_text()))
    question, why, cypher = SCHEMA_GAP
    _print(question, why, query(cypher))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "graph", nargs="?", type=Path, default=ROOT / "sample/agent.rl", help="default: the Sample"
    )
    parser.add_argument("--mcp", action="store_true", help="query through Relate's MCP server")
    args = parser.parse_args()
    if not args.mcp:
        _answer(lambda cypher: _query(args.graph, cypher))
        return
    session = _McpSession(args.graph)
    try:
        _answer(session.query)
    finally:
        session.close()


if __name__ == "__main__":
    main()
