"""Stdio MCP server for the L3 System: read-only SQL on Langfuse's ClickHouse. Stdlib only.

Credentials come from CLICKHOUSE_USER and CLICKHOUSE_PASSWORD in the inherited environment.
"""

import argparse
import http.client
import json
import os
import sys
from typing import Any
from urllib.parse import urlencode, urlparse

DEFAULT_MAX_ROWS = 200
DEFAULT_MAX_BYTES = 30_000
QUERY_TIMEOUT_SECONDS = 30
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")
TOOL = {
    "name": "query",
    "description": (
        "Run one read-only SQL query against the Langfuse ClickHouse database holding the "
        "Traces. Rows come back as JSON lines. Output is capped in rows and bytes and says "
        "when it was cut. Writes are rejected."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {"sql": {"type": "string", "description": "One ClickHouse SQL query"}},
        "required": ["sql"],
    },
}
SETTINGS = {
    "readonly": "1",
    "default_format": "JSONEachRow",
    "max_execution_time": str(QUERY_TIMEOUT_SECONDS),
}


class Limits:
    def __init__(self) -> None:
        self.rows = int(os.environ.get("CLICKHOUSE_MCP_MAX_ROWS", DEFAULT_MAX_ROWS))
        self.bytes = int(os.environ.get("CLICKHOUSE_MCP_MAX_BYTES", DEFAULT_MAX_BYTES))


def run_query(url: str, user: str, password: str, sql: str, limits: Limits) -> tuple[bool, str]:
    parts = urlparse(url)
    connection = http.client.HTTPConnection(
        parts.hostname or "", parts.port or 8123, timeout=QUERY_TIMEOUT_SECONDS + 5
    )
    try:
        connection.request(
            "POST",
            "/?" + urlencode(SETTINGS),
            body=sql.encode(),
            headers={"X-ClickHouse-User": user, "X-ClickHouse-Key": password},
        )
        response = connection.getresponse()
        if response.status != 200:
            detail = response.read(limits.bytes).decode(errors="replace").strip()
            return False, f"ClickHouse returned HTTP {response.status}: {detail}"
        lines: list[str] = []
        size = 0
        cut = ""
        while True:
            raw = response.readline(limits.bytes + 1)
            if not raw:
                break
            line = raw.decode(errors="replace").rstrip("\n")
            if len(lines) >= limits.rows:
                cut = f"output truncated at {limits.rows} rows"
                break
            if size + len(raw) > limits.bytes:
                cut = f"output truncated at {limits.bytes} bytes"
                break
            lines.append(line)
            size += len(raw)
        text = "\n".join(lines)
        if cut:
            text += f"\n[{cut}; more rows exist. Narrow the query with WHERE, LIMIT or GROUP BY.]"
        return True, text
    except (OSError, http.client.HTTPException) as error:
        return False, f"could not reach ClickHouse: {error}"
    finally:
        connection.close()


def reply(request_id: Any, result: Any = None, error: Any = None) -> dict[str, Any]:
    message: dict[str, Any] = {"jsonrpc": "2.0", "id": request_id}
    message["error" if error else "result"] = error or result
    return message


def handle(message: dict[str, Any], url: str, user: str, password: str, limits: Limits) -> Any:
    method, request_id = message.get("method"), message.get("id")
    if request_id is None:
        return None
    if method == "initialize":
        version = message.get("params", {}).get("protocolVersion", "2025-06-18")
        return reply(
            request_id,
            {
                "protocolVersion": version,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "langfuse-clickhouse", "version": "0.1.0"},
            },
        )
    if method == "ping":
        return reply(request_id, {})
    if method == "tools/list":
        return reply(request_id, {"tools": [TOOL]})
    if method == "tools/call":
        params = message.get("params", {})
        sql = params.get("arguments", {}).get("sql")
        if params.get("name") != TOOL["name"] or not isinstance(sql, str):
            return reply(request_id, error={"code": -32602, "message": "expected tool query(sql)"})
        ok, text = run_query(url, user, password, sql, limits)
        result: dict[str, Any] = {"content": [{"type": "text", "text": text}]}
        if not ok:
            result["isError"] = True
        return reply(request_id, result)
    return reply(request_id, error={"code": -32601, "message": f"unknown method {method}"})


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only ClickHouse MCP server")
    parser.add_argument("--url", required=True)
    args = parser.parse_args()
    if urlparse(args.url).hostname not in LOOPBACK_HOSTS:
        print("refusing a non-loopback ClickHouse URL", file=sys.stderr)
        return 2
    password = os.environ.get("CLICKHOUSE_PASSWORD")
    if not password:
        print("CLICKHOUSE_PASSWORD is not set in the environment", file=sys.stderr)
        return 2
    user = os.environ.get("CLICKHOUSE_USER", "clickhouse")
    limits = Limits()
    for line in sys.stdin:
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if not isinstance(message, dict):
            continue
        response = handle(message, args.url, user, password, limits)
        if response is not None:
            print(json.dumps(response), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
