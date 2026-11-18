"""Maintainer-only: run Benchmark Trials, bringing up a disposable Langfuse when a System needs it.

Run with PYTHONPATH=. so `bench` imports. Takes the arguments of `python -m bench.run`.
The stack, its throwaway keys and its volumes live only for this command, even on failure.
"""

import base64
import json
import os
import shutil
import signal
import sys
import urllib.request
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from bench import run
from bench.systems import (
    EXCLUDED_MCP_TOOLS,
    LANGFUSE_CLI_DIR,
    LANGFUSE_URL,
    STACK_SYSTEMS,
    System,
    cli_schema,
    ensure_langfuse_cli,
    l3_for_stack,
    langfuse_cli,
    langfuse_mcp,
    langfuse_shell,
    resolve_system,
    stage_langfuse_kit,
)

import langfuse_sql
import stack
from credentials import PUBLIC_KEY, SECRET_KEY, disposable_environment


def mcp_tools(url: str, basic_auth: str) -> list[dict[str, Any]]:
    headers = {
        "Authorization": f"Basic {basic_auth}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }

    def call(body: dict[str, Any], session: str | None = None) -> tuple[Any, str | None]:
        extra = {"Mcp-Session-Id": session} if session else {}
        request = urllib.request.Request(
            f"{url}/api/public/mcp", json.dumps(body).encode(), {**headers, **extra}
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            text = response.read().decode()
            if response.headers.get("Content-Type", "").startswith("text/event-stream"):
                text = next(ln[5:] for ln in text.splitlines() if ln.startswith("data:"))
            return json.loads(text), response.headers.get("Mcp-Session-Id")

    init = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "bench"}}
    _, session = call({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": init})
    listing, _ = call({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, session)
    return listing["result"]["tools"]


def langfuse_l1(env: Mapping[str, str]) -> System:
    token = base64.b64encode(f"{env[PUBLIC_KEY]}:{env[SECRET_KEY]}".encode()).decode()
    tools = mcp_tools(LANGFUSE_URL, token)
    read = [
        t["name"]
        for t in tools
        if (t.get("annotations") or {}).get("readOnlyHint") and t["name"] not in EXCLUDED_MCP_TOOLS
    ]
    write = [t["name"] for t in tools if t["name"] not in read]
    return langfuse_mcp(LANGFUSE_URL, read, write, token)


def build_system(name: str, env: Mapping[str, str]) -> System:
    if name == "L1":
        return langfuse_l1(env)
    if name == "L2":
        cli = ensure_langfuse_cli()
        return langfuse_cli(cli, cli_schema(cli), LANGFUSE_URL, env[PUBLIC_KEY], env[SECRET_KEY])
    if name == "L2-sh":
        cli = ensure_langfuse_cli()
        node = shutil.which("node")
        if node is None:
            raise SystemExit("node is needed to stage the Langfuse CLI for L2-sh")
        kit = stage_langfuse_kit(Path(node), LANGFUSE_CLI_DIR)
        return langfuse_shell(kit, cli_schema(cli), LANGFUSE_URL, env[PUBLIC_KEY], env[SECRET_KEY])
    if name == "L3":
        return l3_for_stack(env)
    return resolve_system(name)


def main() -> int:
    parser = run.build_parser()
    args = parser.parse_args()
    if args.claude is None:
        parser.error("claude executable not found on PATH; pass --claude")
    questions = run.select_questions(parser, args.questions)
    if not any(name in STACK_SYSTEMS for name in args.systems):
        run.execute(args, questions, [resolve_system(name) for name in args.systems])
        return 0
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    env = {**os.environ, **disposable_environment()}
    try:
        langfuse_sql.bring_up(env)
        systems = [build_system(name, env) for name in args.systems]
        run.execute(args, questions, systems)
    finally:
        stack.down(env)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
