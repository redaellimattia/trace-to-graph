import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("relate") is None, reason="relate CLI not on PATH"),
]

ROOT = Path(__file__).parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "openinference_enveloped.jsonl"
SCORES = ROOT / "tests" / "fixtures" / "scores.json"


def _relate(env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["relate", *args], env=env, capture_output=True, text=True, check=True, timeout=120
    )


def test_relate_run_trace_to_graph_writes_a_queryable_store(tmp_path: Path) -> None:
    env = {**os.environ, "XDG_CONFIG_HOME": str(tmp_path / "config")}
    store = tmp_path / "agent.rl"
    package = tmp_path / "package"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_extension.py"), str(package)], check=True
    )
    _relate(env, "extension", "install", "trace-to-graph", "--from", str(package), "--force")

    _relate(
        env,
        "run",
        "trace-to-graph",
        "--file",
        str(FIXTURE),
        "--scores",
        str(SCORES),
        "-d",
        str(store),
    )

    rows = json.loads(
        _relate(
            env,
            "query",
            "-d",
            str(store),
            "--read-only",
            "--json",
            "MATCH (t:Trace)-[:ROOT]->(:Span)-[:CHILD*]->(s:Span)-[:CALLED]->(tool:Tool) "
            "RETURN t.id AS trace, tool.name AS tool, s.span_id AS span ORDER BY span",
        ).stdout
    )["data"]
    assert rows == [
        {
            "trace": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa1",
            "tool": "search_kb",
            "span": "a100000000000003",
        },
        {
            "trace": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb2",
            "tool": "search_kb",
            "span": "b100000000000002",
        },
        {
            "trace": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb2",
            "tool": "crm_lookup",
            "span": "b100000000000003",
        },
    ]

    scores = json.loads(
        _relate(
            env,
            "query",
            "-d",
            str(store),
            "--read-only",
            "--json",
            "MATCH (s:Score)-[:JUDGES]->() RETURN s.id AS id ORDER BY id",
        ).stdout
    )["data"]
    assert scores == [{"id": "sc-1"}, {"id": "sc-2"}, {"id": "sc-3"}]


def test_relate_run_trace_to_graph_ingests_a_flat_phoenix_export(tmp_path: Path) -> None:
    env = {**os.environ, "XDG_CONFIG_HOME": str(tmp_path / "config")}
    store = tmp_path / "agent.rl"
    package = tmp_path / "package"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_extension.py"), str(package)], check=True
    )
    _relate(env, "extension", "install", "trace-to-graph", "--from", str(package), "--force")

    _relate(
        env,
        "run",
        "trace-to-graph",
        "--file",
        str(ROOT / "tests" / "fixtures" / "phoenix_equivalence_flat.json"),
        "-d",
        str(store),
    )

    rows = json.loads(
        _relate(
            env,
            "query",
            "-d",
            str(store),
            "--read-only",
            "--json",
            "MATCH (s:Span) RETURN count(s) AS n",
        ).stdout
    )["data"]
    assert rows == [{"n": 5}]


def test_relate_run_reports_the_summary_and_honours_hash_user_ids(tmp_path: Path) -> None:
    env = {**os.environ, "XDG_CONFIG_HOME": str(tmp_path / "config")}
    store = tmp_path / "agent.rl"
    package = tmp_path / "package"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_extension.py"), str(package)], check=True
    )
    _relate(env, "extension", "install", "trace-to-graph", "--from", str(package), "--force")
    export = tmp_path / "export.jsonl"
    export.write_text(
        (ROOT / "tests" / "fixtures" / "who_and_where.jsonl").read_text() + "{not json\n"
    )

    run = _relate(
        env, "run", "trace-to-graph", "--file", str(export), "--hash-user-ids", "-d", str(store)
    )

    assert "1 skipped" in run.stdout + run.stderr
    assert " | 1 skipped records: " in run.stdout + run.stderr
    assert "line 4: not valid JSON" in run.stdout + run.stderr
    users = json.loads(
        _relate(
            env,
            "query",
            "-d",
            str(store),
            "--read-only",
            "--json",
            "MATCH (u:User) RETURN u.id AS id",
        ).stdout
    )["data"]
    assert len(users) == 1
    assert users[0]["id"].startswith("u_")


def test_relate_run_without_a_file_prints_the_usage(tmp_path: Path) -> None:
    env = {**os.environ, "XDG_CONFIG_HOME": str(tmp_path / "config")}
    package = tmp_path / "package"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_extension.py"), str(package)], check=True
    )
    _relate(env, "extension", "install", "trace-to-graph", "--from", str(package), "--force")

    run = subprocess.run(
        ["relate", "run", "trace-to-graph", "-d", str(tmp_path / "agent.rl")],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )

    assert run.returncode != 0
    assert "Usage: relate run trace-to-graph --file <export>" in run.stdout + run.stderr


def test_relate_run_finds_a_new_enough_python_when_python3_on_path_is_too_old(
    tmp_path: Path,
) -> None:
    old_python = tmp_path / "old-python" / "python3"
    old_python.parent.mkdir()
    old_python.write_text("#!/bin/sh\nexit 1\n")
    old_python.chmod(0o755)
    relate = shutil.which("relate")
    assert relate
    path = os.pathsep.join(
        [str(old_python.parent), str(Path(relate).parent), str(Path(sys.executable).parent), "/bin"]
    )
    env = {**os.environ, "XDG_CONFIG_HOME": str(tmp_path / "config"), "PATH": path}
    package = tmp_path / "package"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_extension.py"), str(package)], check=True
    )
    _relate(env, "extension", "install", "trace-to-graph", "--from", str(package), "--force")

    run = _relate(
        env, "run", "trace-to-graph", "--file", str(FIXTURE), "-d", str(tmp_path / "a.rl")
    )

    assert "trace-to-graph: wrote" in run.stdout + run.stderr


@pytest.mark.parametrize("flag", ["--file", "--scores"])
def test_relate_run_with_a_missing_input_file_says_so_in_one_line(
    tmp_path: Path, flag: str
) -> None:
    env = {**os.environ, "XDG_CONFIG_HOME": str(tmp_path / "config")}
    package = tmp_path / "package"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_extension.py"), str(package)], check=True
    )
    _relate(env, "extension", "install", "trace-to-graph", "--from", str(package), "--force")
    inputs = {"--file": str(FIXTURE), "--scores": str(SCORES), flag: str(tmp_path / "nope.json")}

    run = subprocess.run(
        ["relate", "run", "trace-to-graph", *(a for kv in inputs.items() for a in kv)]
        + ["-d", str(tmp_path / "agent.rl")],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )

    output = run.stdout + run.stderr
    assert run.returncode != 0
    assert (
        f"trace-to-graph: cannot read {tmp_path / 'nope.json'}: No such file or directory" in output
    )
    assert "Traceback" not in output
