"""Maintainer-only: pull a Round Trip Export back out of a local Source Platform."""

import json
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

from send import LANGFUSE_URL, PHOENIX_URL

OBSERVATION_FIELDS = "core,basic,time,io,metadata,model,usage,prompt,metrics,trace_context"
PHOENIX_PROJECT = "default"
SETTLE_SECONDS = 180


def get_json(url: str, headers: dict[str, str] | None = None) -> Any:
    request = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read())


def _langfuse_pages(path: str, query: dict[str, str], authorization: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    cursor: str | None = None
    while True:
        params = dict(query)
        if cursor:
            params["cursor"] = cursor
        document = get_json(
            f"{LANGFUSE_URL}{path}?{urllib.parse.urlencode(params)}",
            {"Authorization": authorization},
        )
        rows.extend(document["data"])
        cursor = document["meta"].get("cursor")
        if not cursor:
            return rows


def langfuse_observations(authorization: str) -> list[dict[str, Any]]:
    query = {"fields": OBSERVATION_FIELDS, "limit": "1000"}
    return _langfuse_pages("/api/public/v2/observations", query, authorization)


def langfuse_scores(authorization: str) -> list[dict[str, Any]]:
    query = {"fields": "details,subject,annotation", "limit": "100"}
    return _langfuse_pages("/api/public/v3/scores", query, authorization)


def phoenix_spans() -> list[dict[str, Any]]:
    spans: list[dict[str, Any]] = []
    cursor: str | None = None
    while True:
        params = {"limit": "1000", **({"cursor": cursor} if cursor else {})}
        url = f"{PHOENIX_URL}/v1/projects/{PHOENIX_PROJECT}/spans/otlpv1"
        document = get_json(f"{url}?{urllib.parse.urlencode(params)}")
        spans.extend(document["data"])
        cursor = document["next_cursor"]
        if not cursor:
            return spans


def phoenix_annotations(trace_ids: list[str]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for start in range(0, len(trace_ids), 50):
        params = [("trace_ids", trace_id) for trace_id in trace_ids[start : start + 50]]
        params.append(("limit", "1000"))
        url = f"{PHOENIX_URL}/v1/projects/{PHOENIX_PROJECT}/trace_annotations"
        rows.extend(get_json(f"{url}?{urllib.parse.urlencode(params)}")["data"])
    return rows


def settle(fetch: Callable[[], list[dict[str, Any]]], expected: int) -> list[dict[str, Any]]:
    deadline = time.monotonic() + SETTLE_SECONDS
    while True:
        rows = fetch()
        if len(rows) >= expected:
            return rows
        if time.monotonic() > deadline:
            raise SystemExit(f"Ingestion did not settle: got {len(rows)} of {expected} rows")
        time.sleep(5)
