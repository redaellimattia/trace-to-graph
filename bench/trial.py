import json
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from bench.scorer import score
from bench.systems import REPO, Sandbox, System

PREAMBLE = (
    "You are answering a question about recorded AI agent runs, using only the tools you "
    "have been given. Do not ask for clarification. Finish with the JSON answer requested."
)
DEFAULT_MODEL = "haiku"
DEFAULT_BUDGET_USD = 0.5
DEFAULT_TIMEOUT_SECONDS = 600
FORBIDDEN_ROOTS = (REPO, Path.home() / "mattia-repos")
HIDDEN_ROOTS = ("/Users", "/Volumes", "/private/tmp", "/private/var/tmp", "/private/var/folders")
TRIAL_TMP = ".tmp"


@dataclass
class Trial:
    question_id: str
    category: str
    system: str
    trial: int
    model: str
    outcome: str
    reason: str | None = None
    answer: dict[str, Any] | None = None
    tool_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    cost_usd: float = 0.0
    duration_seconds: float = 0.0
    turns: int = 0
    denied: list[str] = field(default_factory=list)
    claude_code_version: str | None = None

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


def prompt_for(question: dict[str, Any], system: System) -> str:
    return f"{PREAMBLE}\n{system.store_line}\n\n{question['text']}"


def sandbox_settings(sandbox: Sandbox, folder: Path) -> dict[str, Any]:
    hidden = list(dict.fromkeys([*HIDDEN_ROOTS, str(REPO), str(Path.home())]))
    return {
        "sandbox": {
            "enabled": True,
            "failIfUnavailable": True,
            "allowUnsandboxedCommands": False,
            "autoAllowBashIfSandboxed": True,
            "filesystem": {
                "denyRead": hidden,
                "allowRead": [str(folder), *sandbox.read_paths],
                "allowWrite": [str(folder)],
            },
            "network": {
                "allowedDomains": list(sandbox.network_domains),
                "allowLocalBinding": bool(sandbox.network_domains),
            },
        }
    }


def claude_command(
    claude: str, system: System, prompt: str, model: str, budget_usd: float, folder: Path
) -> list[str]:
    return [
        claude,
        "-p",
        prompt,
        "--model",
        model,
        "--output-format",
        "stream-json",
        "--verbose",
        "--setting-sources",
        "",
        *(
            ["--settings", json.dumps(sandbox_settings(system.sandbox, folder))]
            if system.sandbox
            else []
        ),
        "--disable-slash-commands",
        "--no-session-persistence",
        "--tools",
        ",".join(system.builtin_tools),
        "--strict-mcp-config",
        "--mcp-config",
        json.dumps(system.mcp_config),
        "--allowedTools",
        ",".join(system.allowed_tools),
        *(
            ["--disallowedTools", ",".join(system.disallowed_tools)]
            if system.disallowed_tools
            else []
        ),
        "--permission-mode",
        "dontAsk",
        "--permission-prompts",
        "none",
        "--max-budget-usd",
        str(budget_usd),
    ]


def new_trial_folder() -> Path:
    folder = Path(tempfile.mkdtemp(prefix="trial-")).resolve()
    if any(folder.is_relative_to(root.resolve()) for root in FORBIDDEN_ROOTS):
        shutil.rmtree(folder, ignore_errors=True)
        raise RuntimeError(f"temporary directory {folder} is inside a protected tree")
    return folder


def _events(stdout: str) -> list[dict[str, Any]]:
    events = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            events.append(event)
    return events


def _tool_call_ids(events: list[dict[str, Any]]) -> set[str]:
    ids = set()
    for event in events:
        if event.get("type") != "assistant":
            continue
        for block in event.get("message", {}).get("content", []):
            if isinstance(block, dict) and block.get("type") == "tool_use":
                ids.add(str(block.get("id")))
    return ids


def _denied(denial: dict[str, Any]) -> str:
    detail = denial.get("tool_input", {}).get("command") or denial.get("tool_name", "")
    return str(detail)[:200]


def _isolation_problem(init: dict[str, Any], system: System) -> str | None:
    tools = set(init.get("tools", []))
    expected_tools = system.visible_tools
    servers = {server.get("name") for server in init.get("mcp_servers", [])}
    if tools != expected_tools:
        return f"tools reported {sorted(tools)}, expected {sorted(expected_tools)}"
    if servers != set(system.mcp_servers):
        expected = sorted(system.mcp_servers)
        return f"MCP servers reported {sorted(map(str, servers))}, expected {expected}"
    loaded = [p.get("name") for p in init.get("plugins", []) if p.get("path") != "builtin"]
    if loaded or init.get("skills"):
        return f"user plugins {loaded} or skills {init.get('skills')} were loaded"
    return None


def run_trial(
    question: dict[str, Any],
    system: System,
    number: int,
    *,
    claude: str,
    model: str = DEFAULT_MODEL,
    budget_usd: float = DEFAULT_BUDGET_USD,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
) -> Trial:
    trial = Trial(question["id"], question["category"], system.name, number, model, "n/a")
    if (system.applies_as or system.name) not in question["systems"]:
        trial.reason = f"question is not scored for {system.name}"
        return trial

    folder = new_trial_folder()
    command = claude_command(
        claude, system, prompt_for(question, system), model, budget_usd, folder
    )
    env = {**os.environ, **system.env}
    if system.sandbox:
        (folder / TRIAL_TMP).mkdir()
        env["CLAUDE_CODE_TMPDIR"] = str(folder / TRIAL_TMP)
    started = time.monotonic()
    try:
        completed = subprocess.run(
            command,
            cwd=folder,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired:
        trial.outcome, trial.reason = "error", f"timed out after {timeout_seconds} seconds"
        trial.duration_seconds = time.monotonic() - started
        return trial
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    trial.duration_seconds = time.monotonic() - started

    events = _events(completed.stdout)
    init = next(
        (e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), None
    )
    result = next((e for e in reversed(events) if e.get("type") == "result"), None)
    trial.tool_calls = len(_tool_call_ids(events))
    if result is not None:
        usage = result.get("usage", {})
        trial.input_tokens = usage.get("input_tokens", 0)
        trial.output_tokens = usage.get("output_tokens", 0)
        trial.cache_creation_input_tokens = usage.get("cache_creation_input_tokens", 0)
        trial.cache_read_input_tokens = usage.get("cache_read_input_tokens", 0)
        trial.cost_usd = result.get("total_cost_usd", 0.0)
        trial.turns = result.get("num_turns", 0)
        trial.denied = [_denied(d) for d in result.get("permission_denials", [])]

    if init is None:
        trial.outcome, trial.reason = "isolation-failure", "no init event to verify isolation"
        return trial
    trial.claude_code_version = init.get("claude_code_version")
    problem = _isolation_problem(init, system)
    if problem is not None:
        trial.outcome, trial.reason = "isolation-failure", problem
        return trial
    if result is None or completed.returncode != 0 or result.get("is_error"):
        detail = result.get("result") if result else None
        trial.outcome = "error"
        trial.reason = str(detail or f"claude exited with status {completed.returncode}")
        return trial

    scored = score(question, str(result.get("result", "")))
    trial.outcome = "correct" if scored.correct else "incorrect"
    trial.reason, trial.answer = scored.reason, scored.answer
    return trial
