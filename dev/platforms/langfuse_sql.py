"""Maintainer-only: run the Benchmark's ClickHouse SQL on a disposable Langfuse holding the Sample.

Run with PYTHONPATH=. so `bench` imports. --hold keeps the stack until the stop file appears.
"""

import argparse
import json
import os
import shlex
import subprocess
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from bench.answer import matches
from bench.questions import BENCH, load_questions

import export
import roundtrip
import send
import stack
from credentials import PUBLIC_KEY, SECRET_KEY, disposable_environment

SQL_DIR = BENCH / "clickhouse"
STOP_FILE = Path(os.environ.get("TMPDIR", "/tmp")) / "t2g-langfuse-sql.stop"
CLIENT = (
    'clickhouse-client --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" '
    "--format JSONEachRow --output_format_json_quote_64bit_integers=0"
)


def clickhouse_container() -> str:
    found = subprocess.run(
        [
            "docker", "ps",
            "--filter", f"label=com.docker.compose.project={stack.LANGFUSE_PROJECT}",
            "--filter", "label=com.docker.compose.service=clickhouse",
            "--format", "{{.Names}}",
        ],
        capture_output=True,
        text=True,
        check=True,
    )  # fmt: skip
    return found.stdout.split()[0]


def run_sql(query: str, parameters: Mapping[str, str] | None = None) -> list[dict[str, Any]]:
    flags = " ".join(
        f"--param_{key}={shlex.quote(value)}" for key, value in (parameters or {}).items()
    )
    result = subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            clickhouse_container(),
            "sh",
            "-c",
            f"{CLIENT} {flags}",
        ],
        input=query,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip())
    return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]


def answer_of(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if rows and set(rows[0]) == {"key", "value"}:
        return {row["key"]: row["value"] for row in rows}
    if len(rows) != 1:
        raise RuntimeError(f"expected one row, got {len(rows)}")
    return rows[0]


def bring_up(env: Mapping[str, str]) -> None:
    stack.up(env)
    roundtrip.wait_for(f"{send.LANGFUSE_URL}/api/public/health")
    auth = send.basic_auth(env[PUBLIC_KEY], env[SECRET_KEY])
    send.send_spans_to_langfuse(send.otlp_requests(roundtrip.SAMPLE / "traces.jsonl"), auth)
    send.send_scores_to_langfuse(roundtrip.sample_scores(), auth)
    export.settle(lambda: export.langfuse_observations(auth), roundtrip.EXPECTED["spans"])
    export.settle(lambda: export.langfuse_scores(auth), roundtrip.EXPECTED["scores"])


def check_all() -> int:
    differing = 0
    questions = {q["id"]: q for q in load_questions()}
    for path in sorted(SQL_DIR.glob("*.sql")):
        question = questions[path.stem]
        try:
            actual = answer_of(run_sql(path.read_text(), question["parameters"]))
            same = matches(question["shape"], question["expected"], actual)
            detail = "" if same else f"expected {question['expected']} got {actual}"
        except RuntimeError as error:
            same, detail = False, f"error: {error}"
        differing += not same
        print(f"{'MATCH  ' if same else 'DIFFERS'} {path.stem} {detail}")
    return differing


def main() -> None:
    parser = argparse.ArgumentParser(prog="langfuse_sql.py")
    parser.add_argument("--hold", action="store_true")
    parser.add_argument("--attach", action="store_true")
    args = parser.parse_args()
    if args.attach:
        raise SystemExit(1 if check_all() else 0)
    env = {**os.environ, **disposable_environment()}
    try:
        bring_up(env)
        if args.hold:
            STOP_FILE.unlink(missing_ok=True)
            print("READY", flush=True)
            while not STOP_FILE.exists():
                time.sleep(2)
        else:
            raise SystemExit(1 if check_all() else 0)
    finally:
        stack.down(env)
        STOP_FILE.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
