"""Maintainer-only: run the Sample through real Source Platforms and commit the Exports.

Usage:
  roundtrip.py              keys from the environment (see stack.REQUIRED_KEYS)
  roundtrip.py --disposable throwaway in-memory keys; disposable local stacks only
  roundtrip.py --keep       leave the stack up (needs keys from the environment)
Otherwise the stack is torn down with its volumes at the end.
"""

import argparse
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import export
import send
import stack
from credentials import PUBLIC_KEY, SECRET_KEY, disposable_environment

ROOT = Path(__file__).resolve().parent.parent.parent
SAMPLE = ROOT / "sample"
OUT = SAMPLE / "roundtrips"
EXPECTED = {"traces": 100, "spans": 675, "scores": 86}
SECRET_SHAPES = re.compile(r"[sp]k-lf-[0-9a-f]{6,}|[\w.+-]+@(?!example\.(?:com|org)\b)[\w-]+\.\w+")
INIT_USER = stack.SYNTHETIC_IDENTITY["LANGFUSE_INIT_USER_EMAIL"]


def wait_for(url: str) -> None:
    for _ in range(90):
        try:
            urllib.request.urlopen(url, timeout=5)
            return
        except (urllib.error.URLError, OSError):
            time.sleep(5)
    raise SystemExit(f"{url} did not become healthy")


def refuse_secrets(name: str, text: str, env: Mapping[str, str]) -> None:
    secrets_in_play = [env[key] for key in stack.REQUIRED_KEYS if env.get(key)]
    leaked = SECRET_SHAPES.search(text) or any(value in text for value in secrets_in_play)
    if leaked or INIT_USER in text:
        raise SystemExit(f"Refusing to write {name}: it contains key-like or non-synthetic text")


def write_export(path: Path, document: Any, env: Mapping[str, str], jsonl: bool = False) -> None:
    rows = document if jsonl else [document]
    text = "\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n"
    refuse_secrets(str(path), text, env)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def sample_scores() -> list[dict[str, Any]]:
    return json.loads((SAMPLE / "scores.json").read_text())


def sample_spans() -> dict[str, str | None]:
    parents: dict[str, str | None] = {}
    for line in (SAMPLE / "traces.jsonl").read_text().splitlines():
        for resource in json.loads(line)["resourceSpans"]:
            for scope in resource["scopeSpans"]:
                for span in scope["spans"]:
                    parents[span["spanId"]] = span.get("parentSpanId")
    return parents


def tree_mismatches(sent: dict[str, str | None], seen: dict[str, str | None]) -> int:
    return sum(1 for span_id, parent in sent.items() if seen.get(span_id, "<absent>") != parent)


def phoenix_version() -> str:
    with urllib.request.urlopen(f"{send.PHOENIX_URL}/healthz", timeout=10) as response:
        return response.headers.get("x-phoenix-server-version", "unreported")


def collector_file() -> list[dict[str, Any]]:
    target = Path(os.environ.get("TMPDIR", "/tmp")) / "t2g-collector.jsonl"
    compose = str(stack.HERE / "docker-compose.yml")
    command = ["docker", "compose", "-p", stack.DEV_PROJECT, "-f", compose]
    subprocess.run(
        [*command, "cp", "otel-collector:/out/collector.jsonl", str(target)],
        env={**os.environ, **{"PHOENIX_IMAGE": "x", "COLLECTOR_IMAGE": "x"}},
        check=True,
        capture_output=True,
    )
    rows = [json.loads(line) for line in target.read_text().splitlines() if line.strip()]
    target.unlink()
    return rows


def collector_matches_sample() -> bool:
    mirrored: dict[str, str | None] = {}
    for row in collector_file():
        for resource in row["resourceSpans"]:
            for scope in resource["scopeSpans"]:
                for span in scope["spans"]:
                    mirrored[span["spanId"]] = span.get("parentSpanId")
    return mirrored == sample_spans()


def run(env: Mapping[str, str]) -> dict[str, Any]:
    stack.up(env)
    wait_for(f"{send.LANGFUSE_URL}/api/public/health")
    wait_for(f"{send.PHOENIX_URL}/healthz")
    auth = send.basic_auth(env[PUBLIC_KEY], env[SECRET_KEY])
    requests = send.otlp_requests(SAMPLE / "traces.jsonl")
    scores = sample_scores()
    send.send_spans_to_langfuse(requests, auth)
    send.send_spans_to_phoenix(requests)
    send.send_spans_to_collector(requests)
    send.send_scores_to_langfuse(scores, auth)
    sent = sample_spans()

    observations = export.settle(lambda: export.langfuse_observations(auth), EXPECTED["spans"])
    lf_scores = export.settle(lambda: export.langfuse_scores(auth), EXPECTED["scores"])
    spans = export.settle(export.phoenix_spans, EXPECTED["spans"])
    trace_ids = sorted({span["trace_id"] for span in spans})
    send.send_scores_to_phoenix(scores)
    annotations = export.settle(lambda: export.phoenix_annotations(trace_ids), EXPECTED["scores"])

    write_export(OUT / "langfuse" / "observations_v2.jsonl", observations, env, jsonl=True)
    write_export(OUT / "langfuse" / "scores_v3.jsonl", lf_scores, env, jsonl=True)
    write_export(OUT / "phoenix" / "spans_otlpv1.json", {"data": spans, "next_cursor": None}, env)
    write_export(OUT / "phoenix" / "trace_annotations.jsonl", annotations, env, jsonl=True)

    lf_tree = {row["id"]: row.get("parentObservationId") for row in observations}
    phx_tree = {span["span_id"]: span.get("parent_span_id") for span in spans}
    summary = {
        "versions": {
            "langfuse": stack.PINS["langfuse"]["version"],
            "phoenix_image": stack.PINS["phoenix_image"],
            "phoenix_reported_by_server": phoenix_version(),
            "collector_image": stack.PINS["collector_image"],
        },
        "counts": {
            "langfuse_traces": len({row["traceId"] for row in observations}),
            "langfuse_observations": len(observations),
            "langfuse_scores": len(lf_scores),
            "phoenix_traces": len(trace_ids),
            "phoenix_spans": len(spans),
            "phoenix_trace_annotations": len(annotations),
            "expected": EXPECTED,
        },
        "parent_link_mismatches": {
            "langfuse": tree_mismatches(sent, lf_tree),
            "phoenix": tree_mismatches(sent, phx_tree),
        },
        "collector_spans_and_parents_match_sample": collector_matches_sample(),
    }
    write_export(OUT / "SUMMARY.json", summary, env)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(prog="roundtrip.py")
    parser.add_argument("--disposable", action="store_true")
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()
    if args.keep and args.disposable:
        raise SystemExit("--keep needs keys you hold; it cannot be combined with --disposable")
    env = {**os.environ, **(disposable_environment() if args.disposable else {})}
    stack.require_keys(env)
    try:
        print(json.dumps(run(env), indent=2))
    finally:
        if not args.keep:
            stack.down(env)


if __name__ == "__main__":
    main()
