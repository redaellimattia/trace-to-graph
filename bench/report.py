"""The tables and figures of docs/benchmark.md, computed from the Trial records it publishes."""

import json
from collections.abc import Callable, Iterable, Sequence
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
GAPS_FIXED_FILES = ("gaps-fixed.jsonl", "gaps-fixed-cli.jsonl")
PAIRED_FILE = "paired-r1-l1.jsonl"
STOPPED_FILE = "l1-rerun-stopped.jsonl"
TRIALS_PER_QUESTION = 3
MAIN_RUN_BUDGET_USD = 0.5
SYSTEM_LABELS = {
    "R1": "R1, Relate MCP",
    "R1-sh": "R1-sh, Relate CLI, sandboxed shell",
    "R1-cli": "R1-cli, Relate CLI, one command",
    "L1": "L1, Langfuse MCP",
    "L2-sh": "L2-sh, Langfuse CLI, sandboxed shell",
    "L2": "L2, Langfuse CLI, one command",
}
CATEGORIES = ("planted_bug", "single_trace", "aggregate")
MISSING_IN_LANGFUSE = ("agg-ratings-per-reviewer", "agg-cost-per-environment", "bug2-rate")
"""Questions Langfuse's copy of the Sample cannot answer as defined (docs/benchmark.md)."""
NO_REVIEWER = "agg-ratings-per-reviewer"

RESULTS_HEADER = (
    "All questions",
    "Planted Bugs",
    "Single Traces",
    "Aggregates",
    "Cost per Trial",
    "Time per Trial",
    "Tool calls",
    "Tokens",
)
MISSING_HEADER = ("System", "All questions", "Without those 3", "Planted Bugs without `bug2-rate`")

Trial = dict[str, Any]


def _read(path: Path) -> list[Trial]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def counted_trials(data: Path = DATA) -> list[Trial]:
    trials = []
    for name, systems in COUNTED_FILES.items():
        trials += [t for t in _read(data / name) if systems is None or t["system"] in systems]
    return trials


def _scored(trials: Iterable[Trial], keep: Callable[[Trial], bool] = lambda _: True) -> list[Trial]:
    return [t for t in trials if t["outcome"] != "n/a" and keep(t)]


def _of(system: str, trials: Iterable[Trial]) -> list[Trial]:
    return [t for t in trials if t["system"] == system]


def _correct(trials: Iterable[Trial]) -> int:
    return sum(t["outcome"] == "correct" for t in trials)


def _percent(trials: Sequence[Trial]) -> str:
    return f"{_correct(trials) / len(trials):.0%}"


def _accuracy(trials: Sequence[Trial]) -> str:
    return f"{_correct(trials)}/{len(trials)} ({_percent(trials)})"


def _mean(trials: Sequence[Trial], value: Callable[[Trial], float]) -> float:
    return sum(value(t) for t in trials) / len(trials)


def _cost(trials: Sequence[Trial]) -> float:
    return _mean(trials, lambda t: t["cost_usd"])


def _seconds(trials: Sequence[Trial]) -> float:
    return _mean(trials, lambda t: t["duration_seconds"])


def _calls(trials: Sequence[Trial]) -> float:
    return _mean(trials, lambda t: t["tool_calls"])


def _tokens(trial: Trial) -> int:
    return (
        trial["input_tokens"]
        + trial["output_tokens"]
        + trial["cache_creation_input_tokens"]
        + trial["cache_read_input_tokens"]
    )


def _row(cells: Iterable[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def _table(header: Sequence[str], rows: Iterable[str]) -> str:
    return "\n".join([_row(header), "|" + "---|" * len(header), *rows])


def _results_row(label: str, trials: Sequence[Trial]) -> str:
    scored = _scored(trials)
    return _row(
        [
            label,
            _accuracy(scored),
            *(_accuracy([t for t in scored if t["category"] == c]) for c in CATEGORIES),
            f"${_cost(scored):.3f}",
            f"{_seconds(scored):.1f} s",
            f"{_calls(scored):.1f}",
            f"{_mean(scored, _tokens) / 1000:.0f}k",
        ]
    )


def _missing_in_langfuse_row(label: str, trials: Sequence[Trial]) -> str:
    answerable = _scored(trials, lambda t: t["question_id"] not in MISSING_IN_LANGFUSE)
    bugs = [t for t in answerable if t["category"] == "planted_bug"]
    return _row([label, _accuracy(_scored(trials)), _accuracy(answerable), _accuracy(bugs)])


def _labelled(trials: Sequence[Trial], row: Callable[[str, Sequence[Trial]], str]) -> list[str]:
    return [row(label, _of(system, trials)) for system, label in SYSTEM_LABELS.items()]


def _question_table(question: str, trials: Sequence[Trial]) -> str:
    rows = []
    for system in SYSTEM_LABELS:
        scored = _scored(_of(system, trials), lambda t: t["question_id"] == question)
        rows.append(
            _row(
                [
                    system,
                    f"{_correct(scored)}/{len(scored)}",
                    f"{_calls(scored):.1f}",
                    f"${_cost(scored):.3f}",
                    f"{_seconds(scored):.0f} s",
                ]
            )
        )
    return _table(("System", "Correct", "Tool calls", "Cost", "Time"), rows)


def _missed_table(trials: Sequence[Trial]) -> str:
    scored = _scored(trials)
    order = {category: index for index, category in enumerate(CATEGORIES)}
    questions = sorted(
        {(order[t["category"]], t["question_id"]) for t in scored if t["outcome"] != "correct"}
    )
    rows = []
    for _, question in questions:
        of_question = [t for t in scored if t["question_id"] == question]
        cells = [f"`{question}`"]
        for system in SYSTEM_LABELS:
            ran = _of(system, of_question)
            cells.append(f"{_correct(ran)}/{len(ran)}")
        rows.append(_row(cells))
    return _table(("Question", *SYSTEM_LABELS), rows)


def tables(worked_examples: Iterable[str], data: Path = DATA) -> list[str]:
    trials = counted_trials(data)
    after_fix = _read(data / AFTER_FIX_FILE)
    paired = _read(data / PAIRED_FILE)
    missing = _labelled(trials, _missing_in_langfuse_row)
    missing.insert(1, _missing_in_langfuse_row("R1, Relate MCP, after the fix", after_fix))
    paired_systems = {"R1": SYSTEM_LABELS["R1"], "L1": SYSTEM_LABELS["L1"]}
    return [
        _table(("System", *RESULTS_HEADER), _labelled(trials, _results_row)),
        _table(
            ("R1, Relate MCP", *RESULTS_HEADER),
            [
                _results_row("Before the fix", _of("R1", trials)),
                _results_row("After the fix", after_fix),
            ],
        ),
        _table(MISSING_HEADER, missing),
        _table(
            ("System", *RESULTS_HEADER),
            [_results_row(label, _of(s, paired)) for s, label in paired_systems.items()],
        ),
        _table(
            MISSING_HEADER,
            [
                _missing_in_langfuse_row(label, _of(s, paired))
                for s, label in paired_systems.items()
            ],
        ),
        _missed_table(trials),
        *(_question_table(question, trials) for question in worked_examples),
    ]


def _times(numerator: float, denominator: float, decimals: int) -> str:
    return f"{numerator / denominator:.{decimals}f}"


def _with_gap_reruns(system: str, trials: Sequence[Trial], data: Path) -> list[Trial]:
    reruns = _of(system, [t for name in GAPS_FIXED_FILES for t in _read(data / name)])
    rerun_questions = {t["question_id"] for t in reruns}
    return [*(t for t in _of(system, trials) if t["question_id"] not in rerun_questions), *reruns]


def _gave_up(trial: Trial) -> bool:
    return trial["outcome"] == "incorrect" and trial["answer"] is None


def figures(data: Path = DATA) -> list[str]:
    trials = _scored(counted_trials(data))
    by = {system: _of(system, trials) for system in SYSTEM_LABELS}
    after_fix = _scored(_read(data / AFTER_FIX_FILE))
    paired = _scored(_read(data / PAIRED_FILE))
    stopped = _scored(_read(data / STOPPED_FILE))

    def reviewer_free(ts: Sequence[Trial]) -> list[Trial]:
        return [t for t in ts if t["question_id"] != NO_REVIEWER]

    def answerable(ts: Sequence[Trial]) -> list[Trial]:
        return [t for t in ts if t["question_id"] not in MISSING_IN_LANGFUSE]

    def bugs(ts: Sequence[Trial]) -> list[Trial]:
        return [t for t in ts if t["category"] == "planted_bug"]

    l1_misses = [t for t in by["L1"] if t["outcome"] != "correct"]
    l2_misses = [t for t in by["L2"] if t["outcome"] != "correct"]
    langfuse_aggregates = {
        _accuracy([t for t in reviewer_free(by[s]) if t["category"] == "aggregate"])
        for s in ("L1", "L2-sh", "L2")
    }
    (langfuse_aggregate,) = langfuse_aggregates
    bug_rates = {s: _percent(bugs(by[s])) for s in SYSTEM_LABELS}
    paired_l1 = _of("L1", paired)
    paired_misses = [t for t in paired_l1 if t["outcome"] != "correct"]
    paired_by_trial = {(t["question_id"], t["trial"]): t for t in paired_l1}
    stopped_pairs = [(t, paired_by_trial[(t["question_id"], t["trial"])]) for t in stopped]
    gave_up = {s: sum(map(_gave_up, by[s])) for s in SYSTEM_LABELS}
    other_aggregate_questions = {
        t["question_id"] for t in trials if t["category"] == "aggregate"
    } - {NO_REVIEWER, "agg-cost-per-environment"}
    other_aggregates = {
        _correct([t for t in by[s] if t["question_id"] in other_aggregate_questions])
        for s in SYSTEM_LABELS
    }
    assert gave_up["L1"] == gave_up["R1-sh"]
    without_reviewer = [f"{s} {_percent(reviewer_free(by[s]))}" for s in SYSTEM_LABELS]
    stopped_cost = sum(a["cost_usd"] for a, _ in stopped_pairs)
    paired_cost = sum(b["cost_usd"] for _, b in stopped_pairs)
    stopped_writes = sum(a["cache_creation_input_tokens"] for a, _ in stopped_pairs)
    paired_writes = sum(b["cache_creation_input_tokens"] for _, b in stopped_pairs)
    over_budget = [
        t for t in paired_l1 if t["outcome"] == "correct" and t["cost_usd"] > MAIN_RUN_BUDGET_USD
    ]
    return [
        f"Without it, the overall accuracy is {', '.join(without_reviewer[:-1])} and "
        f"{without_reviewer[-1]}, and the Langfuse Systems score {langfuse_aggregate} on "
        "Aggregates.",
        f"({_times(_cost(by['L1']), _cost(by['R1']), 1)} times cheaper), "
        f"is {_times(_seconds(by['L1']), _seconds(by['R1']), 0)} times faster and makes "
        f"{_times(_calls(by['L1']), _calls(by['R1']), 0)} times fewer tool calls",
        f"R1-sh is {_times(_cost(by['L2-sh']), _cost(by['R1-sh']), 1)} times cheaper than L2-sh "
        f"and {_times(_seconds(by['L2-sh']), _seconds(by['R1-sh']), 1)} times faster",
        f"R1 got {_percent(by['R1'])} against {_percent(by['L1'])} for L1, but "
        f"{sum(t['question_id'] in MISSING_IN_LANGFUSE for t in l1_misses)} of L1's "
        f"{len(l1_misses)} misses are on three questions",
        f"Without them, L1 got {_percent(answerable(by['L1']))} and R1 "
        f"{_percent(answerable(by['R1']))}, or {_percent(answerable(after_fix))} after",
        f"gave {_percent(_of('R1', paired))} against {_percent(paired_l1)}, and "
        f"{_percent(answerable(_of('R1', paired)))} against {_percent(answerable(paired_l1))} "
        "without the three",
        f"R1-cli against L2 is {_percent(by['R1-cli'])} against {_percent(by['L2'])}",
        f"R1 and R1-sh {bug_rates['R1']} to {bug_rates['R1-sh']}, Langfuse {bug_rates['L2']} "
        f"to {bug_rates['L1']}",
        f"without it, R1 got {_correct(bugs(answerable(by['R1'])))}/"
        f"{len(bugs(answerable(by['R1'])))} and L1 {_correct(bugs(answerable(by['L1'])))}/"
        f"{len(bugs(answerable(by['L1'])))}",
        f"R1 costs ${_cost(bugs(by['R1'])):.3f} per Trial against ${_cost(bugs(by['L1'])):.3f} for "
        f"L1 ({_times(_cost(bugs(by['L1'])), _cost(bugs(by['R1'])), 0)} times less) and takes "
        f"{_seconds(bugs(by['R1'])):.1f} s against {_seconds(bugs(by['L1'])):.1f} s",
        f"every System got {min(other_aggregates)} or {max(other_aggregates)} of "
        f"{TRIALS_PER_QUESTION * len(other_aggregate_questions)}",
        f"Without `{NO_REVIEWER}`, R1 got {_accuracy(reviewer_free(after_fix))}.",
        f"that makes R1-sh {_accuracy(_with_gap_reruns('R1-sh', by['R1-sh'], data))} and R1-cli "
        f"{_accuracy(_with_gap_reruns('R1-cli', by['R1-cli'], data))}",
        f"{sum(gave_up.values())} Trials ended without a JSON answer: {gave_up['L2']} for L2, "
        f"{gave_up['R1-cli']} for R1-cli, {gave_up['L2-sh']} for L2-sh and "
        f"{gave_up['L1']} each for L1 and R1-sh",
        f"{'more' if 2 * gave_up['L2'] > len(l2_misses) else 'less'} than half of L2's misses"
        " are give-ups",
        f"L1 got the same {_correct(paired_l1)}/{len(paired_l1)}, at ${_cost(paired_l1):.3f} per "
        f"Trial against ${_cost(by['L1']):.3f} and in {_seconds(paired_l1):.1f} s against "
        f"{_seconds(by['L1']):.1f} s",
        ", ".join(
            f"{sum(t['question_id'] == q for t in paired_misses)} on `{q}`"
            for q in ("agg-cost-per-environment", NO_REVIEWER)
        )
        + f" and {sum(t['question_id'] == 'bug2-rate' for t in paired_misses)} on `bug2-rate`",
        f"In the paired run, {len(over_budget)} correct L1 Trials cost more than "
        f"${MAIN_RUN_BUDGET_USD:.2f}",
        f"after {len(stopped)} Trials",
        f"cost {_times(stopped_cost, paired_cost, 1)} times as much in total",
        f"with {_times(stopped_writes, paired_writes, 1)} times the cache-write tokens",
        f"{sum(t['outcome'] == 'error' for t in stopped)} of them ended at the budget",
    ]


if __name__ == "__main__":
    print("\n\n".join(tables(())))
    print()
    print("\n".join(figures()))
