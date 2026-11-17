import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from bench.systems import REPO

SERVER = REPO / "bench" / "l3_server.py"
PASSWORD = "pw-" + "x7q2" * 4


class FakeClickHouse:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.reply: tuple[int, bytes] = (200, b"")
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                url = urlparse(self.path)
                length = int(self.headers.get("Content-Length", 0))
                owner.requests.append(
                    {
                        "params": parse_qs(url.query),
                        "headers": dict(self.headers),
                        "body": self.rfile.read(length).decode(),
                    }
                )
                status, body = owner.reply
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: Any) -> None:
                pass

        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.httpd.server_port}"


@pytest.fixture
def clickhouse():
    fake = FakeClickHouse()
    yield fake
    fake.httpd.shutdown()


def talk(url: str, calls: list[dict[str, Any]], password: str | None = PASSWORD, **extra: str):
    env = {"PATH": "/usr/bin", "CLICKHOUSE_USER": "reader", **extra}
    if password is not None:
        env["CLICKHOUSE_PASSWORD"] = password
    done = subprocess.run(
        [sys.executable, "-I", str(SERVER), "--url", url],
        input="".join(json.dumps(c) + "\n" for c in calls),
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )
    return done, [json.loads(line) for line in done.stdout.splitlines()]


def call_query(sql: str, call_id: int = 2) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": call_id,
        "method": "tools/call",
        "params": {"name": "query", "arguments": {"sql": sql}},
    }


INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {}},
}
INITIALIZED = {"jsonrpc": "2.0", "method": "notifications/initialized"}


def text_of(reply: dict[str, Any]) -> str:
    return reply["result"]["content"][0]["text"]


def test_it_speaks_mcp_and_exposes_exactly_one_query_tool(clickhouse: FakeClickHouse) -> None:
    listing = {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}
    _, replies = talk(clickhouse.url, [INIT, INITIALIZED, listing])

    assert [r["id"] for r in replies] == [1, 2]
    assert replies[0]["result"]["protocolVersion"] == "2025-06-18"
    assert "tools" in replies[0]["result"]["capabilities"]
    (tool,) = replies[1]["result"]["tools"]
    assert tool["name"] == "query"
    assert tool["inputSchema"]["required"] == ["sql"]


def test_every_request_is_readonly_and_carries_the_query_and_credentials_in_headers(
    clickhouse: FakeClickHouse,
) -> None:
    clickhouse.reply = (200, b'{"n":1}\n')
    talk(clickhouse.url, [INIT, call_query("SELECT 1 AS n"), call_query("SHOW TABLES", 3)])

    assert len(clickhouse.requests) == 2
    for request in clickhouse.requests:
        assert request["params"]["readonly"] == ["1"]
        assert request["headers"]["X-ClickHouse-User"] == "reader"
        assert request["headers"]["X-ClickHouse-Key"] == PASSWORD
        assert PASSWORD not in json.dumps(request["params"])
    assert clickhouse.requests[0]["body"] == "SELECT 1 AS n"


def test_a_query_cannot_widen_the_session_through_its_own_settings_or_parameters(
    clickhouse: FakeClickHouse,
) -> None:
    clickhouse.reply = (200, b"")
    talk(clickhouse.url, [INIT, call_query("SELECT 1 SETTINGS readonly = 0")])

    assert clickhouse.requests[0]["params"]["readonly"] == ["1"]


def test_rows_are_returned_as_json_lines_with_no_truncation_note_when_small(
    clickhouse: FakeClickHouse,
) -> None:
    clickhouse.reply = (200, b'{"a":1}\n{"a":2}\n')
    _, replies = talk(clickhouse.url, [INIT, call_query("SELECT a")])

    assert text_of(replies[1]) == '{"a":1}\n{"a":2}'
    assert "isError" not in replies[1]["result"]


def test_too_many_rows_are_cut_and_the_agent_is_told(clickhouse: FakeClickHouse) -> None:
    clickhouse.reply = (200, b"".join(b'{"a":%d}\n' % i for i in range(500)))
    _, replies = talk(clickhouse.url, [INIT, call_query("SELECT a")], CLICKHOUSE_MCP_MAX_ROWS="7")
    text = text_of(replies[1])

    assert text.splitlines()[:7] == [f'{{"a":{i}}}' for i in range(7)]
    assert '{"a":7}' not in text
    assert "truncated" in text.lower() and "7 rows" in text


def test_too_many_bytes_are_cut_at_a_line_boundary_and_the_agent_is_told(
    clickhouse: FakeClickHouse,
) -> None:
    clickhouse.reply = (200, b'{"a":"' + b"z" * 5000 + b'"}\n' + b'{"a":"short"}\n')
    _, replies = talk(
        clickhouse.url, [INIT, call_query("SELECT a")], CLICKHOUSE_MCP_MAX_BYTES="1000"
    )
    text = text_of(replies[1])

    assert "z" * 5000 not in text
    assert len(text.encode()) < 1500
    assert "truncated" in text.lower() and "1000 bytes" in text


def test_a_clickhouse_error_is_reported_to_the_agent_as_a_tool_error(
    clickhouse: FakeClickHouse,
) -> None:
    clickhouse.reply = (500, b"Code: 164. DB::Exception: Cannot execute query in readonly mode")
    _, replies = talk(clickhouse.url, [INIT, call_query("DROP TABLE x")])

    assert replies[1]["result"]["isError"] is True
    assert "readonly mode" in text_of(replies[1])


def test_the_password_never_appears_in_anything_the_server_prints(
    clickhouse: FakeClickHouse,
) -> None:
    clickhouse.reply = (500, b"boom")
    done, _ = talk(clickhouse.url, [INIT, call_query("SELECT 1")])

    assert PASSWORD not in done.stdout and PASSWORD not in done.stderr


def test_it_refuses_a_non_loopback_url_and_a_missing_password() -> None:
    remote, _ = talk("http://10.0.0.5:8123", [INIT])
    nopass, _ = talk("http://127.0.0.1:8123", [INIT], password=None)

    assert remote.returncode != 0 and "loopback" in remote.stderr
    assert nopass.returncode != 0 and "CLICKHOUSE_PASSWORD" in nopass.stderr


def test_an_unknown_tool_is_an_error_and_unknown_notifications_are_ignored(
    clickhouse: FakeClickHouse,
) -> None:
    bad = {**call_query("x"), "params": {"name": "write", "arguments": {}}}
    _, replies = talk(clickhouse.url, [INIT, {"jsonrpc": "2.0", "method": "weird"}, bad])

    assert [r["id"] for r in replies] == [1, 2]
    assert "error" in replies[1]
    assert clickhouse.requests == []
