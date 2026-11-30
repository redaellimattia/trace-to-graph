import json
import stat
import sys
from pathlib import Path
from typing import Any

import pytest
from bench import run
from bench.questions import load_questions
from bench.systems import (
    REPO,
    System,
    clickhouse_mcp,
    langfuse_cli,
    langfuse_mcp,
    langfuse_shell,
    langfuse_write_rules,
    relate_cli,
    relate_mcp,
    relate_shell,
    stage_langfuse_kit,
    stage_relate_kit,
)
from bench.trial import PREAMBLE, run_trial

R1_TOOLS = ["mcp__relate__get_schema", "mcp__relate__read_cypher"]
QUESTION = {
    "id": "q1",
    "category": "Planted Bugs",
    "text": "Which document?\n\nReply with only a JSON object in exactly this format: {...}",
    "shape": {"document": {"type": "string"}, "rate": {"type": "number", "decimals": 2}},
    "expected": {"document": "kb/a", "rate": 0.83},
    "systems": ["R1", "R1-cli", "L1", "L2", "L3", "R2"],
}
SIMILARITY = {**QUESTION, "id": "sim", "systems": ["R2"]}


def init_event(tools: list[str] = R1_TOOLS, servers: list[str] | None = None) -> dict[str, Any]:
    names = ["relate"] if servers is None else servers
    return {
        "type": "system",
        "subtype": "init",
        "tools": tools,
        "mcp_servers": [{"name": n, "status": "connected"} for n in names],
    }


def tool_call(call_id: str) -> dict[str, Any]:
    block = {"type": "tool_use", "id": call_id, "name": R1_TOOLS[1], "input": {}}
    return {"type": "assistant", "message": {"content": [block]}}


def result_event(text: str, **overrides: Any) -> dict[str, Any]:
    event = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "result": text,
        "num_turns": 3,
        "total_cost_usd": 0.0123,
        "usage": {
            "input_tokens": 100,
            "output_tokens": 40,
            "cache_creation_input_tokens": 7,
            "cache_read_input_tokens": 900,
        },
    }
    return {**event, **overrides}


CORRECT = '{"document": "kb/a", "rate": 0.8333}'


def good_run(text: str = CORRECT) -> list[Any]:
    return [init_event(), tool_call("t1"), tool_call("t2"), tool_call("t2"), result_event(text)]


class FakeClaude:
    def __init__(self, directory: Path, lines: list[Any], status: int = 0) -> None:
        self.record_file = directory / "invocations.jsonl"
        self.path = directory / "claude"
        self.path.write_text(
            f"#!{sys.executable}\n"
            "import json, os, sys\n"
            f"lines = json.loads({json.dumps(json.dumps(lines))})\n"
            "record = {'argv': sys.argv[1:], 'cwd': os.path.realpath(os.getcwd()),\n"
            "          'entries': sorted(os.listdir('.')),\n"
            "          'env_tmpdir': os.environ.get('CLAUDE_CODE_TMPDIR', '')}\n"
            f"open({str(self.record_file)!r}, 'a').write(json.dumps(record) + '\\n')\n"
            "for line in lines:\n"
            "    print(line if isinstance(line, str) else json.dumps(line))\n"
            f"sys.exit({status})\n"
        )
        self.path.chmod(self.path.stat().st_mode | stat.S_IEXEC)

    @property
    def invocations(self) -> list[dict[str, Any]]:
        if not self.record_file.exists():
            return []
        return [json.loads(line) for line in self.record_file.read_text().splitlines()]

    def only(self) -> dict[str, Any]:
        (invocation,) = self.invocations
        return invocation


def option(argv: list[str], flag: str) -> str:
    return argv[argv.index(flag) + 1]


@pytest.fixture
def r1(tmp_path: Path) -> System:
    return relate_mcp("/opt/bin/relate", tmp_path / "store.rl")


def trial_with(tmp_path: Path, system: System, lines: list[Any], status: int = 0, **kwargs: Any):
    fake = FakeClaude(tmp_path, lines, status)
    trial = run_trial(QUESTION, system, 1, claude=str(fake.path), **kwargs)
    return fake, trial


def test_each_trial_starts_in_a_new_empty_folder_outside_the_repo_and_removes_it(
    tmp_path: Path, r1: System
) -> None:
    fake, _ = trial_with(tmp_path, r1, good_run())
    run_trial(QUESTION, r1, 2, claude=str(fake.path))
    first, second = fake.invocations

    assert first["entries"] == [] and second["entries"] == []
    assert first["cwd"] != second["cwd"]
    for invocation in (first, second):
        cwd = Path(invocation["cwd"])
        assert not cwd.is_relative_to(REPO)
        assert not cwd.is_relative_to(Path.home() / "mattia-repos")
        assert not cwd.exists()


def test_only_the_systems_mcp_server_is_configured_with_an_absolute_relate_and_store(
    tmp_path: Path,
) -> None:
    system = relate_mcp("/opt/bin/relate", Path("/data/store.rl"))
    fake, _ = trial_with(tmp_path, system, good_run())
    argv = fake.only()["argv"]

    assert "--strict-mcp-config" in argv
    assert json.loads(option(argv, "--mcp-config")) == {
        "mcpServers": {
            "relate": {
                "command": "/opt/bin/relate",
                "args": [
                    "serve",
                    "--mcp",
                    "stdio",
                    "--database",
                    "/data/store.rl",
                    "--read-only",
                ],
            }
        }
    }


def test_no_built_in_tools_and_only_the_systems_tools_are_allowed(
    tmp_path: Path, r1: System
) -> None:
    argv = trial_with(tmp_path, r1, good_run())[0].only()["argv"]

    assert option(argv, "--tools") == ""
    assert option(argv, "--allowedTools").split(",") == R1_TOOLS
    assert option(argv, "--permission-mode") == "dontAsk"
    assert "--disallowedTools" not in argv


def test_user_and_project_settings_hooks_plugins_and_skills_are_kept_out(
    tmp_path: Path, r1: System
) -> None:
    argv = trial_with(tmp_path, r1, good_run())[0].only()["argv"]

    assert option(argv, "--setting-sources") == ""
    assert "--disable-slash-commands" in argv
    assert "--no-session-persistence" in argv


def test_model_and_budget_are_passed_through(tmp_path: Path, r1: System) -> None:
    argv = trial_with(tmp_path, r1, good_run(), model="some-model", budget_usd=0.07)[0].only()[
        "argv"
    ]

    assert option(argv, "--model") == "some-model"
    assert option(argv, "--max-budget-usd") == "0.07"


def test_the_prompt_is_a_neutral_preamble_then_the_systems_store_line_then_the_question(
    tmp_path: Path, r1: System
) -> None:
    argv = trial_with(tmp_path, r1, good_run())[0].only()["argv"]
    prompt = option(argv, "-p")

    assert prompt == f"{PREAMBLE}\n{r1.store_line}\n\n{QUESTION['text']}"
    assert "relate" not in PREAMBLE.lower() and "langfuse" not in PREAMBLE.lower()
    assert "R1" not in prompt


def test_each_systems_store_line_names_its_store_and_gives_no_schema_hints(l3: System) -> None:
    lines = {
        "R1": relate_mcp("/r", Path("/s.rl")).store_line,
        "R1-cli": relate_cli("/r", Path("/s.rl")).store_line,
        "L1": langfuse_mcp("http://h", ["a"], [], "x").store_line,
        "L2": langfuse_cli("/c", {"resources": []}, "http://h", "p", "s").store_line,
        "L3": l3.store_line,
    }

    assert all("Traces" in line for line in lines.values())
    assert lines["R1"].startswith("The data is a Relate graph of the Traces")
    assert lines["L1"] == "The data is a Langfuse project holding the Traces."
    for line in lines.values():
        assert not any(w in line.lower() for w in ("table", "events_core", "schema", "node"))


def test_the_claude_code_version_from_the_init_event_is_recorded(
    tmp_path: Path, r1: System
) -> None:
    lines = [{**init_event(), "claude_code_version": "2.1.332"}, result_event(CORRECT)]

    assert trial_with(tmp_path, r1, lines)[1].claude_code_version == "2.1.332"
    assert trial_with(tmp_path, r1, good_run())[1].claude_code_version is None


def test_a_correct_answer_is_scored_correct_and_usage_is_recorded(
    tmp_path: Path, r1: System
) -> None:
    _, trial = trial_with(tmp_path, r1, good_run())

    assert trial.outcome == "correct"
    assert trial.answer == {"document": "kb/a", "rate": 0.8333}
    assert (trial.question_id, trial.category, trial.system, trial.trial) == (
        "q1",
        "Planted Bugs",
        "R1",
        1,
    )
    assert trial.tool_calls == 2
    assert (trial.input_tokens, trial.output_tokens) == (100, 40)
    assert (trial.cache_creation_input_tokens, trial.cache_read_input_tokens) == (7, 900)
    assert trial.cost_usd == 0.0123
    assert trial.turns == 3
    assert trial.duration_seconds > 0


def test_a_wrong_answer_is_incorrect(tmp_path: Path, r1: System) -> None:
    _, trial = trial_with(tmp_path, r1, good_run('{"document": "kb/b", "rate": 0.83}'))

    assert trial.outcome == "incorrect"
    assert trial.answer == {"document": "kb/b", "rate": 0.83}


@pytest.mark.parametrize(
    "text",
    [
        f"Here you go:\n```json\n{CORRECT}\n```\nHope that helps.",
        f'First guess {{"document": "x", "rate": 0}} then final {CORRECT}',
        f"The answer is {CORRECT}.",
    ],
)
def test_the_last_json_object_is_taken_from_fenced_or_surrounded_text(
    tmp_path: Path, r1: System, text: str
) -> None:
    assert trial_with(tmp_path, r1, good_run(text))[1].outcome == "correct"


def test_an_answer_with_no_json_is_incorrect_with_a_reason(tmp_path: Path, r1: System) -> None:
    _, trial = trial_with(tmp_path, r1, good_run("I could not find it."))

    assert trial.outcome == "incorrect"
    assert trial.answer is None
    assert trial.reason and "I could not find it." in trial.reason


def test_non_json_stdout_lines_are_ignored(tmp_path: Path, r1: System) -> None:
    lines = ["warning: something on stdout", *good_run()]

    assert trial_with(tmp_path, r1, lines)[1].outcome == "correct"


@pytest.mark.parametrize(
    "init",
    [
        init_event(tools=[*R1_TOOLS, "Bash"]),
        init_event(tools=R1_TOOLS[:1]),
        init_event(servers=["relate", "other"]),
        init_event(servers=[]),
        {**init_event(), "plugins": [{"name": "mine", "path": "/home/u/plugins/mine"}]},
        {**init_event(), "skills": ["trace-forensics"]},
    ],
)
def test_a_trial_whose_tools_or_servers_differ_is_an_isolation_failure_and_not_scored(
    tmp_path: Path, r1: System, init: dict[str, Any]
) -> None:
    lines = [init, tool_call("t1"), result_event(CORRECT)]
    _, trial = trial_with(tmp_path, r1, lines)

    assert trial.outcome == "isolation-failure"
    assert trial.answer is None
    assert trial.reason


def test_a_missing_init_event_is_an_isolation_failure(tmp_path: Path, r1: System) -> None:
    assert trial_with(tmp_path, r1, [result_event(CORRECT)])[1].outcome == "isolation-failure"


def test_an_error_result_is_recorded_as_an_error(tmp_path: Path, r1: System) -> None:
    lines = [init_event(), result_event("budget exceeded", is_error=True)]
    _, trial = trial_with(tmp_path, r1, lines)

    assert trial.outcome == "error"
    assert trial.reason == "budget exceeded"


def test_a_crash_without_a_result_is_recorded_as_an_error(tmp_path: Path, r1: System) -> None:
    _, trial = trial_with(tmp_path, r1, [init_event()], status=3)

    assert trial.outcome == "error"
    assert "3" in (trial.reason or "")


def test_a_question_not_scored_for_the_system_is_n_a_and_claude_is_not_run(
    tmp_path: Path, r1: System
) -> None:
    fake = FakeClaude(tmp_path, good_run())
    trial = run_trial(SIMILARITY, r1, 1, claude=str(fake.path))

    assert trial.outcome == "n/a"
    assert fake.invocations == []


def test_the_real_questions_leave_r1_out_of_similarity_only() -> None:
    skipped = {q["category"] for q in load_questions() if "R1" not in q["systems"]}

    assert skipped == {"similarity"}


def test_the_cli_runs_the_chosen_questions_n_times_and_writes_jsonl_and_a_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    question = next(q for q in load_questions() if q["id"] == "bug1-document")
    answer = json.dumps(question["expected"])
    fake = FakeClaude(tmp_path, good_run(answer))
    monkeypatch.setattr("bench.systems.shutil.which", lambda name: "/opt/bin/relate")
    out = tmp_path / "results"

    code = run.main(
        [
            "--questions",
            "bug1-document",
            "--trials",
            "2",
            "--out",
            str(out),
            "--claude",
            str(fake.path),
        ]
    )

    assert code == 0
    assert len(fake.invocations) == 2
    (file,) = out.glob("trials-*.jsonl")
    records = [json.loads(line) for line in file.read_text().splitlines()]
    assert [(r["question_id"], r["system"], r["trial"], r["outcome"]) for r in records] == [
        ("bug1-document", "R1", 1, "correct"),
        ("bug1-document", "R1", 2, "correct"),
    ]
    assert "R1: 2/2 correct (100%)" in capsys.readouterr().out


def test_the_cli_rejects_unknown_question_ids(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        run.main(["--questions", "nope", "--out", str(tmp_path), "--claude", "/bin/true"])


L3_TOOLS = ["mcp__clickhouse__query"]
L3_PASSWORD = "pw-" + "k3m9" * 4


@pytest.fixture
def l3() -> System:
    return clickhouse_mcp(
        "/opt/py/python", "/repo/bench/l3_server.py", "http://127.0.0.1:8123", L3_PASSWORD
    )


def test_l3_configures_only_the_query_server_and_its_one_tool_without_the_password_in_argv(
    tmp_path: Path, l3: System
) -> None:
    fake, _ = trial_with(tmp_path, l3, good_run())
    argv = fake.only()["argv"]

    assert json.loads(option(argv, "--mcp-config")) == {
        "mcpServers": {
            "clickhouse": {
                "command": "/opt/py/python",
                "args": ["-I", "/repo/bench/l3_server.py", "--url", "http://127.0.0.1:8123"],
            }
        }
    }
    assert option(argv, "--allowedTools").split(",") == L3_TOOLS
    assert option(argv, "--tools") == ""
    assert "--strict-mcp-config" in argv
    assert not any(L3_PASSWORD in arg for arg in argv)


def test_l3_trial_passes_isolation_only_with_its_own_tool_and_server(
    tmp_path: Path, l3: System
) -> None:
    ok = [
        init_event(tools=L3_TOOLS, servers=["clickhouse"]),
        tool_call("t1"),
        result_event(CORRECT),
    ]
    r1_init = [init_event(), tool_call("t1"), result_event(CORRECT)]

    assert trial_with(tmp_path, l3, ok)[1].outcome == "correct"
    assert trial_with(tmp_path, l3, r1_init)[1].outcome == "isolation-failure"


def test_the_password_reaches_claude_through_the_environment_and_is_never_recorded(
    tmp_path: Path, l3: System, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME_MARKER", "kept")
    seen = tmp_path / "seen.json"
    probe = tmp_path / "claude"
    probe.write_text(
        f"#!{sys.executable}\n"
        "import json, os\n"
        f"open({str(seen)!r}, 'w').write(json.dumps({{\n"
        f"    'password_matches': os.environ.get('CLICKHOUSE_PASSWORD') == {L3_PASSWORD!r},\n"
        "    'inherited': os.environ.get('HOME_MARKER')}))\n"
        f"print(json.dumps({init_event(L3_TOOLS, ['clickhouse'])!r}))\n"
        f"print(json.dumps({result_event(CORRECT)!r}))\n"
    )
    probe.chmod(probe.stat().st_mode | stat.S_IEXEC)
    trial = run_trial(QUESTION, l3, 1, claude=str(probe))

    assert json.loads(seen.read_text()) == {"password_matches": True, "inherited": "kept"}
    assert L3_PASSWORD not in json.dumps(trial.to_json())
    assert L3_PASSWORD not in repr(l3)


def test_bench_run_cannot_build_l3_without_a_stack() -> None:
    with pytest.raises(SystemExit, match="L1|L3"):
        run.main(["--systems", "L3", "--claude", "/bin/true"])


def slow_fake(directory: Path, seconds: float, cost: float) -> Path:
    path = directory / "claude"
    log = directory / "spans.jsonl"
    expected = next(q for q in load_questions() if q["id"] == "bug1-document")["expected"]
    events = [
        init_event(),
        tool_call("t1"),
        result_event(json.dumps(expected), total_cost_usd=cost),
    ]
    path.write_text(
        f"#!{sys.executable}\n"
        "import json, time\n"
        f"start = time.time(); time.sleep({seconds})\n"
        f"open({str(log)!r}, 'a').write(json.dumps([start, time.time()]) + '\\n')\n"
        f"for e in {events!r}: print(json.dumps(e))\n"
    )
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return path


def peak_overlap(log: Path) -> int:
    spans = [json.loads(line) for line in log.read_text().splitlines()]
    return max(sum(s[0] <= start < s[1] for s in spans) for start, _ in spans)


def run_cli(tmp_path: Path, fake: Path, *extra: str) -> list[dict[str, Any]]:
    out = tmp_path / "results"
    run.main(
        [
            "--questions",
            "bug1-document",
            "--trials",
            "6",
            "--out",
            str(out),
            "--claude",
            str(fake),
            *extra,
        ]
    )
    (file,) = out.glob("trials-*.jsonl")
    return [json.loads(line) for line in file.read_text().splitlines()]


def test_jobs_run_trials_concurrently_up_to_the_limit_and_record_every_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("bench.systems.shutil.which", lambda name: "/opt/bin/relate")
    fake = slow_fake(tmp_path, 0.6, 0.01)
    records = run_cli(tmp_path, fake, "--jobs", "3")

    assert sorted(r["trial"] for r in records) == [1, 2, 3, 4, 5, 6]
    assert all(r["outcome"] == "correct" for r in records)
    assert peak_overlap(tmp_path / "spans.jsonl") == 3


def test_by_default_trials_run_one_at_a_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("bench.systems.shutil.which", lambda name: "/opt/bin/relate")
    run_cli(tmp_path, slow_fake(tmp_path, 0.2, 0.01))

    assert peak_overlap(tmp_path / "spans.jsonl") == 1


def test_the_run_stops_before_the_total_spend_could_pass_the_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("bench.systems.shutil.which", lambda name: "/opt/bin/relate")
    fake = slow_fake(tmp_path, 0.2, 0.30)
    records = run_cli(
        tmp_path, fake, "--jobs", "2", "--budget-usd", "0.4", "--max-total-usd", "1.5"
    )

    spent = sum(r["cost_usd"] for r in records)
    assert len(records) == 4
    assert spent == pytest.approx(1.2)
    assert "spending cap" in capsys.readouterr().out


KEY_ID = "pk-lf-" + "a1b2" * 3
KEY_SECRET = "sk-lf-" + "c3d4" * 3
SCHEMA = {
    "resources": [
        {
            "name": "observations",
            "actions": [
                {"name": "list", "method": "GET", "aliases": []},
                {
                    "name": "delete",
                    "method": "DELETE",
                    "aliases": [{"resource": "trace", "action": "delete"}],
                },
            ],
        },
        {"name": "projects", "actions": [{"name": "create-api-key", "method": "POST"}]},
        {"name": "scores", "actions": [{"name": "list", "method": "GET"}]},
    ]
}
CLI = "/cache/bin/langfuse"


def test_r1_cli_allows_only_the_read_only_relate_query_prefix_on_the_store_through_bash(
    tmp_path: Path,
) -> None:
    system = relate_cli("/opt/bin/relate", Path("/data/store.rl"))
    argv = trial_with(tmp_path, system, good_run())[0].only()["argv"]
    prefix = "/opt/bin/relate query --database /data/store.rl --read-only"

    assert option(argv, "--tools") == "Bash"
    assert option(argv, "--allowedTools").split(",") == [
        f"Bash({prefix}:*)",
        "Bash(/opt/bin/relate --help:*)",
        "Bash(/opt/bin/relate query --help:*)",
    ]
    assert json.loads(option(argv, "--mcp-config")) == {"mcpServers": {}}
    assert "--strict-mcp-config" in argv
    assert prefix in option(argv, "-p")


def test_a_bash_system_passes_isolation_with_exactly_bash_and_no_servers(tmp_path: Path) -> None:
    system = relate_cli("/opt/bin/relate", Path("/data/store.rl"))
    ok = [init_event(["Bash"], []), tool_call("t1"), result_event(CORRECT)]
    extra = [init_event(["Bash", "Read"], []), tool_call("t1"), result_event(CORRECT)]

    assert trial_with(tmp_path, system, ok)[1].outcome == "correct"
    assert trial_with(tmp_path, system, extra)[1].outcome == "isolation-failure"


def test_l1_reaches_langfuse_over_http_with_the_key_only_as_an_env_reference_in_the_config(
    tmp_path: Path,
) -> None:
    system = langfuse_mcp("http://127.0.0.1:3000", ["listScores"], ["createScore"], "TOKEN123")
    argv = trial_with(tmp_path, system, good_run())[0].only()["argv"]
    config = json.loads(option(argv, "--mcp-config"))

    assert config == {
        "mcpServers": {
            "langfuse": {
                "type": "http",
                "url": "http://127.0.0.1:3000/api/public/mcp",
                "headers": {"Authorization": "Basic ${LANGFUSE_MCP_BASIC_AUTH}"},
            }
        }
    }
    assert option(argv, "--allowedTools") == "mcp__langfuse__listScores"
    assert option(argv, "--disallowedTools") == "mcp__langfuse__createScore"
    assert option(argv, "--tools") == ""
    assert not any("TOKEN123" in arg for arg in argv)
    assert system.env == {"LANGFUSE_MCP_BASIC_AUTH": "TOKEN123"}


def test_l2_allows_the_cli_prefix_and_denies_every_non_get_action_and_alias_by_name(
    tmp_path: Path,
) -> None:
    system = langfuse_cli(CLI, SCHEMA, "http://127.0.0.1:3000", KEY_ID, KEY_SECRET)
    argv = trial_with(tmp_path, system, good_run())[0].only()["argv"]
    allowed = option(argv, "--allowedTools").split(",")
    denied = option(argv, "--disallowedTools").split(",")

    assert option(argv, "--tools") == "Bash"
    assert f"Bash({CLI} api:*)" in allowed
    assert all(rule.startswith(f"Bash({CLI} ") for rule in allowed)
    assert f"Bash({CLI} api observations delete:*)" in denied
    assert f"Bash({CLI} api projects create-api-key:*)" in denied
    assert f"Bash({CLI} api trace delete:*)" in denied
    assert not any("list" in rule for rule in denied)
    assert not any(KEY_SECRET in arg or KEY_ID in arg for arg in argv)
    assert system.env["LANGFUSE_SECRET_KEY"] == KEY_SECRET
    assert KEY_SECRET not in repr(system)


def test_write_rules_come_from_the_schema_not_a_hardcoded_list() -> None:
    assert langfuse_write_rules(CLI, {"resources": []}) == ()
    only_get = {"resources": [{"name": "x", "actions": [{"name": "list", "method": "GET"}]}]}
    assert langfuse_write_rules(CLI, only_get) == ()


def test_commands_the_permission_system_denied_are_recorded_on_the_trial(
    tmp_path: Path, r1: System
) -> None:
    denial = {"tool_name": "Bash", "tool_input": {"command": "relate query --bad"}}
    lines = [init_event(), tool_call("t1"), result_event(CORRECT, permission_denials=[denial])]

    assert trial_with(tmp_path, r1, lines)[1].denied == ["relate query --bad"]
    assert trial_with(tmp_path, r1, good_run())[1].denied == []


KIT = Path("/private/tmp/t2g-kit-x")


def shell_systems() -> dict[str, System]:
    return {
        "R1-sh": relate_shell(KIT),
        "L2-sh": langfuse_shell(KIT, SCHEMA, "http://127.0.0.1:3000", KEY_ID, KEY_SECRET),
    }


def sandbox_of(argv: list[str]) -> dict[str, Any]:
    return json.loads(option(argv, "--settings"))["sandbox"]


@pytest.mark.parametrize("name", ["R1-sh", "L2-sh"])
def test_shell_systems_run_bash_only_inside_a_sandbox_that_fails_closed(
    tmp_path: Path, name: str
) -> None:
    fake, _ = trial_with(tmp_path, shell_systems()[name], good_run())
    argv = fake.only()["argv"]
    sandbox = sandbox_of(argv)

    assert option(argv, "--tools") == "Bash"
    assert option(argv, "--setting-sources") == ""
    assert option(argv, "--allowedTools").startswith("Bash")
    assert json.loads(option(argv, "--mcp-config")) == {"mcpServers": {}}
    assert sandbox["enabled"] is True
    assert sandbox["failIfUnavailable"] is True
    assert sandbox["allowUnsandboxedCommands"] is False
    assert "excludedCommands" not in sandbox


@pytest.mark.parametrize("name", ["R1-sh", "L2-sh"])
def test_the_sandbox_hides_the_repo_and_home_and_writes_only_in_the_trial_folder(
    tmp_path: Path, name: str
) -> None:
    fake, _ = trial_with(tmp_path, shell_systems()[name], good_run())
    invocation = fake.only()
    filesystem = sandbox_of(invocation["argv"])["filesystem"]
    folder = invocation["cwd"]

    assert str(REPO) in filesystem["denyRead"]
    assert str(Path.home()) in filesystem["denyRead"]
    assert {"/Users", "/private/tmp", "/private/var/folders"} <= set(filesystem["denyRead"])
    assert filesystem["allowWrite"] == [folder]
    assert set(filesystem["allowRead"]) == {folder, str(KIT)}
    assert not any(Path(p).is_relative_to(REPO) for p in filesystem["allowRead"])
    assert invocation["env_tmpdir"].startswith(folder)


def test_r1_sh_has_no_network_and_l2_sh_reaches_only_the_local_langfuse(tmp_path: Path) -> None:
    systems = shell_systems()
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    r1 = sandbox_of(trial_with(tmp_path / "a", systems["R1-sh"], good_run())[0].only()["argv"])
    l2 = sandbox_of(trial_with(tmp_path / "b", systems["L2-sh"], good_run())[0].only()["argv"])

    assert r1["network"]["allowedDomains"] == []
    assert not r1["network"].get("allowLocalBinding")
    assert l2["network"]["allowedDomains"] == ["127.0.0.1"]
    assert l2["network"]["allowLocalBinding"] is True


def test_systems_without_a_shell_get_no_sandbox_settings(tmp_path: Path, r1: System) -> None:
    argv = trial_with(tmp_path, r1, good_run())[0].only()["argv"]

    assert "--settings" not in argv


def test_l2_sh_denies_langfuse_write_actions_by_name_on_the_kit_cli_and_keeps_keys_out_of_argv(
    tmp_path: Path,
) -> None:
    system = shell_systems()["L2-sh"]
    argv = trial_with(tmp_path, system, good_run())[0].only()["argv"]
    denied = option(argv, "--disallowedTools").split(",")

    assert f"Bash({KIT}/langfuse api observations delete:*)" in denied
    assert not any(KEY_SECRET in arg or KEY_ID in arg for arg in argv)
    assert system.env["LANGFUSE_SECRET_KEY"] == KEY_SECRET
    assert KEY_SECRET not in repr(system)
    assert str(KIT / "langfuse") in system.store_line


def test_r1_sh_store_line_names_the_kit_binary_and_store() -> None:
    line = shell_systems()["R1-sh"].store_line

    assert f"{KIT}/relate" in line and f"{KIT}/store.rl" in line
    assert line.startswith("The data is a Relate graph of the Traces")


def test_a_shell_system_passes_isolation_with_exactly_bash(tmp_path: Path) -> None:
    ok = [init_event(["Bash"], []), tool_call("t1"), result_event(CORRECT)]
    extra = [init_event(["Bash", "Read"], []), tool_call("t1"), result_event(CORRECT)]

    assert trial_with(tmp_path, shell_systems()["R1-sh"], ok)[1].outcome == "correct"
    assert trial_with(tmp_path, shell_systems()["R1-sh"], extra)[1].outcome == "isolation-failure"


def test_the_relate_kit_is_a_copy_of_the_binary_and_store_outside_home_and_the_repo(
    tmp_path: Path,
) -> None:
    relate = tmp_path / "relate-bin"
    relate.write_text("binary")
    relate.chmod(0o755)
    store = tmp_path / "store.rl"
    store.write_text("data")
    system = stage_relate_kit(str(relate), store, root=tmp_path)
    (kit_dir,) = [p for p in tmp_path.glob("t2g-kit-*")]

    assert (kit_dir / "relate").read_text() == "binary"
    assert (kit_dir / "store.rl").read_text() == "data"
    assert (kit_dir / "relate").stat().st_mode & stat.S_IEXEC
    assert system.sandbox is not None and system.sandbox.read_paths == (str(kit_dir),)
    assert f"{kit_dir}/relate" in system.store_line


def test_the_langfuse_kit_copies_node_and_the_cli_and_wraps_them_with_the_env_proxy(
    tmp_path: Path,
) -> None:
    node = tmp_path / "node"
    node.write_text("node-binary")
    cli = tmp_path / "pkg" / "node_modules" / "@langfuse" / "cli"
    (cli / "bin").mkdir(parents=True)
    (cli / "bin" / "langfuse.mjs").write_text("cli")
    root = tmp_path / "kits"
    root.mkdir()
    kit_dir = stage_langfuse_kit(node, tmp_path / "pkg", root=root)
    wrapper = (kit_dir / "langfuse").read_text()

    assert (kit_dir / "node").read_text() == "node-binary"
    assert (kit_dir / "cli" / "bin" / "langfuse.mjs").read_text() == "cli"
    assert (kit_dir / "langfuse").stat().st_mode & stat.S_IEXEC
    assert "NODE_USE_ENV_PROXY=1" in wrapper
    assert f"{kit_dir}/node" in wrapper and f"{kit_dir}/cli/bin/langfuse.mjs" in wrapper


def test_shell_systems_are_scored_on_the_questions_of_their_single_command_variants() -> None:
    questions = load_questions()
    systems = shell_systems()

    for question in questions:
        assert ("R1-cli" in question["systems"]) == run_applies(question, systems["R1-sh"])
        assert ("L2" in question["systems"]) == run_applies(question, systems["L2-sh"])


def run_applies(question: dict[str, Any], system: System) -> bool:
    return (system.applies_as or system.name) in question["systems"]
