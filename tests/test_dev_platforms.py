import hashlib
from pathlib import Path

import pytest

import roundtrip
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

    stack.require_keys(env)  # raises SystemExit if anything is missing


def test_a_compose_file_that_does_not_match_the_pinned_checksum_is_refused(tmp_path: Path) -> None:
    compose = tmp_path / "docker-compose.yml"
    compose.write_text("services: {}\n")

    with pytest.raises(SystemExit):
        stack.verify_checksum(compose, hashlib.sha256(b"other").hexdigest())
    stack.verify_checksum(compose, hashlib.sha256(compose.read_bytes()).hexdigest())


def test_an_export_containing_a_key_shaped_string_or_a_live_secret_is_refused() -> None:
    env = {name: "live-secret-value" for name in stack.REQUIRED_KEYS}

    with pytest.raises(SystemExit):
        roundtrip.refuse_secrets("x", "token sk-lf-0123456789abcdef", env)
    with pytest.raises(SystemExit):
        roundtrip.refuse_secrets("x", "leaked live-secret-value here", env)
    with pytest.raises(SystemExit):
        roundtrip.refuse_secrets("x", "contact someone@corp.test", env)
    roundtrip.refuse_secrets("x", "owner maintainer-ish@example.com is fine", env)
