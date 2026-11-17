import json
import stat
import sys
from pathlib import Path
from typing import Any

import pytest
from bench import run
from bench.questions import load_questions
from bench.systems import REPO, System, relate_mcp
from bench.trial import PREAMBLE, run_trial

R1_TOOLS = ["mcp__relate__get_schema", "mcp__relate__read_cypher"]
QUESTION = {
    "id": "q1",
    "category": "Planted Bugs",
    "text": "Which document?\n\nReply with only a JSON object in exactly this format: {...}",
    "shape": {"document": {"type": "string"}, "rate": {"type": "number", "decimals": 2}},
    "expected": {"document": "kb/a", "rate": 0.83},
    "systems": ["R1", "R2"],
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
            "          'entries': sorted(os.listdir('.'))}\n"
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


def test_the_prompt_is_a_neutral_preamble_plus_the_question_text(
    tmp_path: Path, r1: System
) -> None:
    argv = trial_with(tmp_path, r1, good_run())[0].only()["argv"]
    prompt = option(argv, "-p")

    assert prompt == f"{PREAMBLE}\n\n{QUESTION['text']}"
    assert "R1" not in prompt and "relate" not in prompt.lower()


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
    assert trial.reason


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
