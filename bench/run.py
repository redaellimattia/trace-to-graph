import argparse
import json
import shutil
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from bench.questions import load_questions
from bench.systems import REPO, resolve_system
from bench.trial import DEFAULT_BUDGET_USD, DEFAULT_MODEL, Trial, run_trial

DEFAULT_OUT = REPO / "bench" / "results"


def summarize(trials: Sequence[Trial]) -> str:
    by_system: dict[str, list[Trial]] = defaultdict(list)
    for trial in trials:
        by_system[trial.system].append(trial)
    lines = []
    for system, group in by_system.items():
        ran = [t for t in group if t.outcome != "n/a"]
        correct = sum(t.outcome == "correct" for t in ran)
        failures = sum(t.outcome == "isolation-failure" for t in ran)
        errors = sum(t.outcome == "error" for t in ran)
        count = max(len(ran), 1)
        tokens = sum(
            t.input_tokens
            + t.output_tokens
            + t.cache_creation_input_tokens
            + t.cache_read_input_tokens
            for t in ran
        )
        lines.append(
            f"{system}: {correct}/{len(ran)} correct ({correct / count:.0%}), "
            f"{failures} isolation failures, {errors} errors, "
            f"{sum(t.tool_calls for t in ran) / count:.1f} tool calls/trial, "
            f"{tokens} tokens, ${sum(t.cost_usd for t in ran):.4f}, "
            f"{sum(t.duration_seconds for t in ran):.1f}s total"
        )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m bench.run", description="Run Benchmark Trials")
    parser.add_argument("--questions", nargs="+", help="question ids (default: all)")
    parser.add_argument("--systems", nargs="+", default=["R1"])
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--budget-usd", type=float, default=DEFAULT_BUDGET_USD)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--claude", default=shutil.which("claude"))
    args = parser.parse_args(argv)

    if args.claude is None:
        parser.error("claude executable not found on PATH; pass --claude")
    questions = load_questions()
    if args.questions:
        known = {q["id"] for q in questions}
        unknown = [i for i in args.questions if i not in known]
        if unknown:
            parser.error(f"unknown question ids: {', '.join(unknown)}")
        questions = [q for q in questions if q["id"] in args.questions]
    systems = [resolve_system(name) for name in args.systems]

    args.out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = args.out / f"trials-{stamp}.jsonl"
    trials: list[Trial] = []
    with path.open("w") as sink:
        for question in questions:
            for system in systems:
                for number in range(1, args.trials + 1):
                    trial = run_trial(
                        question,
                        system,
                        number,
                        claude=args.claude,
                        model=args.model,
                        budget_usd=args.budget_usd,
                    )
                    sink.write(json.dumps(trial.to_json()) + "\n")
                    sink.flush()
                    trials.append(trial)
                    print(f"{trial.question_id} {system.name} #{number}: {trial.outcome}")
    print(summarize(trials))
    print(f"results: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
