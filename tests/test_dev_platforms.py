import hashlib
from pathlib import Path

import pytest

import stack

SENTINEL = "value-that-must-never-appear"


def test_up_names_every_missing_variable_and_never_a_value() -> None:
    env = {"NEXTAUTH_SECRET": SENTINEL}

    with pytest.raises(SystemExit) as failure:
        stack.require_keys(env)

    message = str(failure.value)
    assert "SALT" in message
    assert "LANGFUSE_INIT_PROJECT_SECRET_KEY" in message
    assert "NEXTAUTH_SECRET" not in message
    assert SENTINEL not in message


def test_up_accepts_a_complete_environment() -> None:
    env = {name: SENTINEL for name in stack.REQUIRED_KEYS}

    stack.require_keys(env)


def test_a_compose_file_that_does_not_match_the_pinned_checksum_is_refused(tmp_path: Path) -> None:
    compose = tmp_path / "docker-compose.yml"
    compose.write_text("services: {}\n")

    with pytest.raises(SystemExit):
        stack.verify_checksum(compose, hashlib.sha256(b"other").hexdigest())
    stack.verify_checksum(compose, hashlib.sha256(compose.read_bytes()).hexdigest())
