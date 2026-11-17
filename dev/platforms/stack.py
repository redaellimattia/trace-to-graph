"""Maintainer-only: bring the local Source Platforms up and down.

Usage: python dev/platforms/stack.py up|down
Keys come from the environment only; see require_keys for the names.
"""

import hashlib
import json
import os
import subprocess
import sys
import urllib.request
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
PINS = json.loads((HERE / "pins.json").read_text())
CACHE = HERE / ".cache"
LANGFUSE_COMPOSE = CACHE / f"langfuse-{PINS['langfuse']['version']}" / "docker-compose.yml"
LANGFUSE_PROJECT = "t2g-langfuse"
DEV_PROJECT = "t2g-dev"

REQUIRED_KEYS = (
    "NEXTAUTH_SECRET",
    "SALT",
    "ENCRYPTION_KEY",
    "POSTGRES_PASSWORD",
    "CLICKHOUSE_PASSWORD",
    "REDIS_AUTH",
    "MINIO_ROOT_PASSWORD",
    "LANGFUSE_INIT_PROJECT_PUBLIC_KEY",
    "LANGFUSE_INIT_PROJECT_SECRET_KEY",
    "LANGFUSE_INIT_USER_PASSWORD",
)
SYNTHETIC_IDENTITY = {
    "LANGFUSE_INIT_ORG_ID": "trace-to-graph",
    "LANGFUSE_INIT_ORG_NAME": "trace-to-graph",
    "LANGFUSE_INIT_PROJECT_ID": "trace-to-graph",
    "LANGFUSE_INIT_PROJECT_NAME": "trace-to-graph",
    "LANGFUSE_INIT_USER_EMAIL": "maintainer@example.com",
    "LANGFUSE_INIT_USER_NAME": "maintainer",
    "LANGFUSE_MCP_ALLOWED_HOSTS": "127.0.0.1,localhost",
}


def require_keys(env: Mapping[str, str]) -> None:
    missing = [name for name in REQUIRED_KEYS if not env.get(name)]
    if missing:
        raise SystemExit("Missing environment variables: " + ", ".join(missing))


def verify_checksum(path: Path, expected: str) -> None:
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit(f"{path} does not match the pinned SHA-256; delete it and retry")


def fetch_langfuse_compose() -> Path:
    expected = PINS["langfuse"]["compose_sha256"]
    if not LANGFUSE_COMPOSE.exists():
        version = PINS["langfuse"]["version"]
        url = f"https://raw.githubusercontent.com/langfuse/langfuse/v{version}/docker-compose.yml"
        with urllib.request.urlopen(url, timeout=60) as response:
            body = response.read()
        if hashlib.sha256(body).hexdigest() != expected:
            raise SystemExit(f"Downloaded compose for v{version} does not match the pinned SHA-256")
        LANGFUSE_COMPOSE.parent.mkdir(parents=True, exist_ok=True)
        LANGFUSE_COMPOSE.write_bytes(body)
    verify_checksum(LANGFUSE_COMPOSE, expected)
    return LANGFUSE_COMPOSE


def compose_environment(env: Mapping[str, str]) -> dict[str, str]:
    require_keys(env)
    merged = dict(env)
    merged.update(SYNTHETIC_IDENTITY)
    merged["LANGFUSE_IMAGE_TAG"] = PINS["langfuse"]["version"]
    merged["PHOENIX_IMAGE"] = PINS["phoenix_image"]
    merged["COLLECTOR_IMAGE"] = PINS["collector_image"]
    password = quote(env["POSTGRES_PASSWORD"], safe="")
    merged["DATABASE_URL"] = f"postgresql://postgres:{password}@postgres:5432/postgres"
    for name in ("EVENT", "MEDIA", "BATCH"):
        merged[f"LANGFUSE_S3_{name}_UPLOAD_SECRET_ACCESS_KEY"] = env["MINIO_ROOT_PASSWORD"]
    return merged


def _compose(env: Mapping[str, str], *args: str) -> None:
    langfuse = fetch_langfuse_compose()
    base = ["docker", "compose", "-p"]
    runs = [
        [*base, LANGFUSE_PROJECT, "-f", str(langfuse), "-f", str(HERE / "langfuse.override.yml")],
        [*base, DEV_PROJECT, "-f", str(HERE / "docker-compose.yml")],
    ]
    for run in runs:
        subprocess.run([*run, *args], env=dict(env), check=True)


def up(env: Mapping[str, str]) -> None:
    _compose(compose_environment(env), "up", "-d", "--wait")


def down(env: Mapping[str, str]) -> None:
    _compose(compose_environment(env), "down", "-v")


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in ("up", "down"):
        raise SystemExit("usage: stack.py up|down")
    (up if sys.argv[1] == "up" else down)(os.environ)


if __name__ == "__main__":
    main()
