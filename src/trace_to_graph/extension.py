import json
import sys
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

from trace_to_graph.formats import UnknownFormatError
from trace_to_graph.graph import Statement
from trace_to_graph.ingest import IngestSummary, ingest
from trace_to_graph.reading import SkippedRecord

PROTOCOL_VERSION = "2025-06-18"
NAME = "trace-to-graph"
USAGE = (
    "Usage: relate run trace-to-graph --file <export> [--scores <scores>] [--hash-user-ids] "
    "-d <graph.rl>. --file: an OTLP, Langfuse, Phoenix or Braintrust Export. "
    "--scores: Scores in Langfuse's score shape. --hash-user-ids: hash User ids before writing "
    "(salt from TRACE_TO_GRAPH_USER_ID_SALT). "
    "Details: https://github.com/redaellimattia/trace-to-graph#bring-your-own-export"
)
VERSION = "0.1.0"
_DEFAULT_MAX_STATEMENTS = 4096
_DEFAULT_MAX_REQUEST_BYTES = 50_000_000
_REQUEST_HEADROOM_BYTES = 1_000_000
_SKIPS_SHOWN = 5


class Client:
    def __init__(self) -> None:
        self._next_id = 0
        self.caps: dict[str, Any] = {}

    def _send(self, message: dict[str, Any]) -> None:
        sys.stdout.write(json.dumps(message, separators=(",", ":")) + "\n")
        sys.stdout.flush()

    def request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        self._next_id += 1
        request_id = self._next_id
        self._send({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
        while True:
            line = sys.stdin.readline()
            if not line:
                raise SystemExit(f"mcp: the host closed the session before answering {method}")
            message = json.loads(line)
            if message.get("id") != request_id:
                continue
            if "error" in message:
                raise SystemExit(f"mcp: {method} refused: {json.dumps(message['error'])}")
            return message.get("result", {})

    def start(self) -> dict[str, Any]:
        line = sys.stdin.readline()
        if not line:
            raise SystemExit("mcp: the host wrote no request envelope")
        envelope = json.loads(line)
        result = self.request(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": NAME, "version": VERSION},
            },
        )
        if result.get("protocolVersion") != PROTOCOL_VERSION:
            raise SystemExit(f"mcp: the host speaks {result.get('protocolVersion')!r}")
        self.caps = result.get("caps", {})
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return envelope

    def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        result = self.request("tools/call", {"name": tool, "arguments": arguments})
        for block in result.get("content", []):
            if block.get("type") == "text":
                return json.loads(block["text"])
        raise SystemExit(f"mcp: '{tool}' answered no text content")


class ExtensionWriter:
    def __init__(self, client: Client) -> None:
        self._client = client

    def write(self, statements: Sequence[Statement]) -> None:
        for batch in self._batches(statements):
            self._client.call("batch_cypher", {"statements": batch})

    def _batches(self, statements: Sequence[Statement]) -> Iterator[list[dict[str, Any]]]:
        max_statements = self._client.caps.get("maxStatements", _DEFAULT_MAX_STATEMENTS)
        max_bytes = (
            self._client.caps.get("maxRequestBytes", _DEFAULT_MAX_REQUEST_BYTES)
            - _REQUEST_HEADROOM_BYTES
        )
        batch: list[dict[str, Any]] = []
        size = 0
        for statement in statements:
            entry = {"statement": statement.text, "parameters": statement.parameters}
            entry_size = len(json.dumps(entry))
            if batch and (len(batch) >= max_statements or size + entry_size > max_bytes):
                yield batch
                batch, size = [], 0
            batch.append(entry)
            size += entry_size
        if batch:
            yield batch


def _report(summary: IngestSummary) -> str:
    lines = [f"{NAME}: wrote {summary.traces} traces and {summary.spans} spans"]
    if summary.scores or summary.skipped_scores:
        lines[0] += f", {summary.scores} scores ({summary.skipped_scores} skipped)"
    if summary.nodes:
        lines.append("nodes: " + ", ".join(f"{label} {n}" for label, n in summary.nodes.items()))
    if summary.skipped_records:
        lines.append(_skipped("skipped records", summary.skipped_records))
    if summary.skipped_score_records:
        lines.append(_skipped("skipped Scores file records", summary.skipped_score_records))
    if summary.orphan_spans:
        lines.append(
            f"orphan spans: {summary.orphan_spans} (parent not in the Export, "
            "so not reachable from the Trace's root)"
        )
    if summary.unmapped_keys:
        keys = ", ".join(f"{key} ({n})" for key, n in summary.unmapped_keys.items())
        lines.append(f"unmapped attribute keys: {keys}")
    return " | ".join(lines)


def _skipped(title: str, skipped: tuple[SkippedRecord, ...]) -> str:
    shown = skipped[:_SKIPS_SHOWN]
    details = "; ".join(f"line {skip.line}: {skip.reason}" for skip in shown)
    more = len(skipped) - len(shown)
    return f"{len(skipped)} {title}: {details}" + (f"; and {more} more" if more else "")


def main() -> None:
    client = Client()
    envelope = client.start()
    if not envelope.get("file"):
        raise SystemExit(f"{NAME}: --file is required. {USAGE}")
    try:
        summary = ingest(
            Path(envelope["file"]),
            ExtensionWriter(client),
            scores=Path(envelope["scores"]) if envelope.get("scores") else None,
            hash_user_ids=bool(envelope.get("hash-user-ids")),
        )
    except UnknownFormatError as error:
        raise SystemExit(f"{NAME}: {error}") from error
    except OSError as error:
        raise SystemExit(f"{NAME}: cannot read {error.filename}: {error.strerror}") from error
    client.call(
        "report_output",
        {
            "text": _report(summary),
            "starters": ["MATCH (t:Trace)-[:ROOT]->(s:Span) RETURN t.id, s.name"],
        },
    )
