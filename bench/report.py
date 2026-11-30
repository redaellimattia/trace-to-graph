"""The result tables of docs/benchmark.md, computed from the Trial records it publishes."""

import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from bench.systems import REPO

DATA = REPO / "docs" / "benchmark-data"
COUNTED_FILES: dict[str, tuple[str, ...] | None] = {
    "calibration.jsonl": ("R1", "L1"),
    "calibration2.jsonl": None,
    "full.jsonl": None,
    "sh.jsonl": None,
    "fill-bug1-document.jsonl": None,
}
AFTER_FIX_FILE = "r1-all-gaps-fixed.jsonl"
PAIRED_FILE = "paired-r1-l1.jsonl"
SYSTEM_LABELS = {
    "R1": "R1, Relate MCP",
    "R1-sh": "R1-sh, Relate CLI, sandboxed shell",
    "R1-cli": "R1-cli, Relate CLI, one command",
    "L1": "L1, Langfuse MCP",
    "L2-sh": "L2-sh, Langfuse CLI, sandboxed shell",
    "L2": "L2, Langfuse CLI, one command",
}
MISSING_IN_LANGFUSE = ("agg-ratings-per-reviewer", "agg-cost-per-environment", "bug2-rate")
"""Questions Langfuse's copy of the Sample cannot answer as defined (docs/benchmark.md)."""

Trial = dict[str, Any]


def _read(path: Path) -> list[Trial]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def counted_trials(data: Path = DATA) -> list[Trial]:
    trials = []
    for name, systems in COUNTED_FILES.items():
        trials += [t for t in _read(data / name) if systems is None or t["system"] in systems]
    return trials


def _scored(trials: Sequence[Trial], keep: Callable[[Trial], bool] = lambda _: True) -> list[Trial]:
    return [t for t in trials if t["outcome"] != "n/a" and keep(t)]


def _accuracy(trials: Sequence[Trial]) -> str:
    correct = sum(t["outcome"] == "correct" for t in trials)
    return f"{correct}/{len(trials)} ({correct / len(trials):.0%})"


def _mean(trials: Sequence[Trial], value: Callable[[Trial], float]) -> float:
    return sum(value(t) for t in trials) / len(trials)


def _tokens(trial: Trial) -> int:
    return (
        trial["input_tokens"]
        + trial["output_tokens"]
        + trial["cache_creation_input_tokens"]
        + trial["cache_read_input_tokens"]
    )


def _results_row(label: str, trials: Sequence[Trial]) -> str:
    scored = _scored(trials)
    cells = [
        label,
        _accuracy(scored),
        *(
            _accuracy([t for t in scored if t["category"] == category])
            for category in ("planted_bug", "single_trace", "aggregate")
        ),
        f"${_mean(scored, lambda t: t['cost_usd']):.3f}",
        f"{_mean(scored, lambda t: t['duration_seconds']):.1f} s",
        f"{_mean(scored, lambda t: t['tool_calls']):.1f}",
        f"{_mean(scored, _tokens) / 1000:.0f}k",
    ]
    return "| " + " | ".join(cells) + " |"


def _of(system: str, trials: Sequence[Trial]) -> list[Trial]:
    return [t for t in trials if t["system"] == system]


def results_rows(trials: Sequence[Trial]) -> list[str]:
    return [_results_row(label, _of(system, trials)) for system, label in SYSTEM_LABELS.items()]


def after_fix_rows(data: Path = DATA) -> list[str]:
    return [
        _results_row("Before the fix", _of("R1", counted_trials(data))),
        _results_row("After the fix", _read(data / AFTER_FIX_FILE)),
    ]


def _missing_in_langfuse_row(label: str, trials: Sequence[Trial]) -> str:
    answerable = _scored(trials, lambda t: t["question_id"] not in MISSING_IN_LANGFUSE)
    bugs = [t for t in answerable if t["category"] == "planted_bug"]
    return (
        f"| {label} | {_accuracy(_scored(trials))} | {_accuracy(answerable)} | {_accuracy(bugs)} |"
    )


def missing_in_langfuse_rows(data: Path = DATA) -> list[str]:
    trials = counted_trials(data)
    rows = [
        _missing_in_langfuse_row(label, _of(system, trials))
        for system, label in SYSTEM_LABELS.items()
    ]
    rows.insert(
        1, _missing_in_langfuse_row("R1, Relate MCP, after the fix", _read(data / AFTER_FIX_FILE))
    )
    return rows


def paired_rows(data: Path = DATA) -> list[str]:
    trials = _read(data / PAIRED_FILE)
    systems = {"R1": SYSTEM_LABELS["R1"], "L1": SYSTEM_LABELS["L1"]}
    return [
        *(_results_row(label, _of(system, trials)) for system, label in systems.items()),
        *(
            _missing_in_langfuse_row(label, _of(system, trials))
            for system, label in systems.items()
        ),
    ]


def question_rows(question: str, trials: Sequence[Trial]) -> list[str]:
    rows = []
    for system in SYSTEM_LABELS:
        scored = _scored(_of(system, trials), lambda t: t["question_id"] == question)
        correct = sum(t["outcome"] == "correct" for t in scored)
        cells = [
            system,
            f"{correct}/{len(scored)}",
            f"{_mean(scored, lambda t: t['tool_calls']):.1f}",
            f"${_mean(scored, lambda t: t['cost_usd']):.3f}",
            f"{_mean(scored, lambda t: t['duration_seconds']):.0f} s",
        ]
        rows.append("| " + " | ".join(cells) + " |")
    return rows


def missed_rows(trials: Sequence[Trial]) -> list[str]:
    scored = _scored(trials)
    questions = dict.fromkeys(t["question_id"] for t in scored)
    rows = []
    for question in questions:
        of_question = [t for t in scored if t["question_id"] == question]
        if all(t["outcome"] == "correct" for t in of_question):
            continue
        cells = [f"`{question}`"]
        for system in SYSTEM_LABELS:
            ran = _of(system, of_question)
            cells.append(f"{sum(t['outcome'] == 'correct' for t in ran)}/{len(ran)}")
        rows.append("| " + " | ".join(cells) + " |")
    return rows


if __name__ == "__main__":
    print("\n".join(results_rows(counted_trials())))
    print()
    print("\n".join(after_fix_rows()))
    print()
    print("\n".join(missing_in_langfuse_rows()))
    print()
    print("\n".join(paired_rows()))
