"""Maintainer-only: set up the Langfuse pane of the side-by-side demo (docs/demo-script.md).

Needs the stack left up by `roundtrip.py --keep`, with its keys in the environment.
Run with PYTHONPATH=. so `bench` imports. No key is written: Claude Code reads the header from
the environment at launch.
"""

import base64
import json
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from bench.systems import EXCLUDED_MCP_TOOLS, LANGFUSE_URL

from credentials import PUBLIC_KEY, SECRET_KEY
from langfuse_trials import mcp_tools

LAUNCH = (
    f'LANGFUSE_MCP_BASIC_AUTH="$(printf %s "${PUBLIC_KEY}:${SECRET_KEY}" | base64 | tr -d "\\n")"'
    " claude --model sonnet"
)


def write_pane(folder: Path, tools: Sequence[Mapping[str, Any]]) -> None:
    names = [tool["name"] for tool in tools]
    read = [
        tool["name"]
        for tool in tools
        if (tool.get("annotations") or {}).get("readOnlyHint") or tool["name"] in EXCLUDED_MCP_TOOLS
    ]
    server = {
        "type": "http",
        "url": f"{LANGFUSE_URL}/api/public/mcp",
        "headers": {"Authorization": "Basic ${LANGFUSE_MCP_BASIC_AUTH}"},
    }
    settings = {
        "enabledMcpjsonServers": ["langfuse"],
        "permissions": {
            "allow": [f"mcp__langfuse__{name}" for name in read],
            "deny": [f"mcp__langfuse__{name}" for name in names if name not in read],
        },
    }
    (folder / ".claude").mkdir(parents=True, exist_ok=True)
    (folder / ".mcp.json").write_text(json.dumps({"mcpServers": {"langfuse": server}}, indent=2))
    (folder / ".claude/settings.json").write_text(json.dumps(settings, indent=2))


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: demo_langfuse_pane.py <empty folder>")
    folder = Path(sys.argv[1])
    missing = [name for name in (PUBLIC_KEY, SECRET_KEY) if not os.environ.get(name)]
    if missing:
        raise SystemExit(f"missing environment variables: {', '.join(missing)}")
    token = base64.b64encode(f"{os.environ[PUBLIC_KEY]}:{os.environ[SECRET_KEY]}".encode()).decode()
    write_pane(folder, mcp_tools(LANGFUSE_URL, token))
    print(f"Langfuse pane ready. Start it with:\n  cd {folder.resolve()} && {LAUNCH}")


if __name__ == "__main__":
    main()
