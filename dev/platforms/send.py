"""Maintainer-only: send the committed Sample to a local Source Platform or the Collector."""

import base64
import json
import urllib.request
from pathlib import Path
from typing import Any

from google.protobuf import json_format
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

LANGFUSE_URL = "http://127.0.0.1:3000"
PHOENIX_URL = "http://127.0.0.1:6006"
COLLECTOR_URL = "http://127.0.0.1:4318"
_HEX_IDS = ("traceId", "spanId", "parentSpanId")
_SCORE_CHUNK = 20


def basic_auth(public_key: str, secret_key: str) -> str:
    token = base64.b64encode(f"{public_key}:{secret_key}".encode()).decode()
    return f"Basic {token}"


def otlp_requests(traces_file: Path) -> list[bytes]:
    return [
        _protobuf(json.loads(line)) for line in traces_file.read_text().splitlines() if line.strip()
    ]


def _protobuf(document: dict[str, Any]) -> bytes:
    request = ExportTraceServiceRequest()
    json_format.ParseDict(_hex_ids_to_base64(document), request)
    return request.SerializeToString()


def _hex_ids_to_base64(node: Any) -> Any:
    if isinstance(node, list):
        return [_hex_ids_to_base64(item) for item in node]
    if isinstance(node, dict):
        return {
            key: base64.b64encode(bytes.fromhex(value)).decode()
            if key in _HEX_IDS
            else _hex_ids_to_base64(value)
            for key, value in node.items()
        }
    return node


def post(url: str, body: bytes, headers: dict[str, str]) -> int:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.status


def send_spans(url: str, requests: list[bytes], extra_headers: dict[str, str]) -> None:
    headers = {"Content-Type": "application/x-protobuf", **extra_headers}
    for body in requests:
        post(url, body, headers)


def send_spans_to_langfuse(requests: list[bytes], authorization: str) -> None:
    headers = {"Authorization": authorization, "x-langfuse-ingestion-version": "4"}
    send_spans(f"{LANGFUSE_URL}/api/public/otel/v1/traces", requests, headers)


def send_spans_to_phoenix(requests: list[bytes]) -> None:
    send_spans(f"{PHOENIX_URL}/v1/traces", requests, {})


def send_spans_to_collector(requests: list[bytes]) -> None:
    send_spans(f"{COLLECTOR_URL}/v1/traces", requests, {})


def langfuse_score(score: dict[str, Any]) -> dict[str, Any]:
    body = {key: score[key] for key in ("id", "traceId", "name", "value", "dataType")}
    body["comment"] = score.get("comment")
    return body


def phoenix_annotation(score: dict[str, Any]) -> dict[str, Any]:
    result = {"score": score["value"], "label": score.get("stringValue")}
    result["explanation"] = score.get("comment")
    return {
        "trace_id": score["traceId"],
        "name": score["name"],
        "annotator_kind": "HUMAN" if score["source"] == "ANNOTATION" else "CODE",
        "identifier": score["id"],
        "result": result,
    }


def send_scores_to_langfuse(scores: list[dict[str, Any]], authorization: str) -> None:
    headers = {"Authorization": authorization, "Content-Type": "application/json"}
    for start in range(0, len(scores), _SCORE_CHUNK):
        batch = [langfuse_score(score) for score in scores[start : start + _SCORE_CHUNK]]
        status = post(f"{LANGFUSE_URL}/api/public/scores", json.dumps(batch).encode(), headers)
        if status != 202:
            raise SystemExit(f"Langfuse accepted only part of a score batch (HTTP {status})")


def send_scores_to_phoenix(scores: list[dict[str, Any]]) -> None:
    body = {"data": [phoenix_annotation(score) for score in scores]}
    post(
        f"{PHOENIX_URL}/v1/trace_annotations?sync=true",
        json.dumps(body).encode(),
        {"Content-Type": "application/json"},
    )
