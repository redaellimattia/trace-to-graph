import argparse
import json
import shutil
import threading
from collections import defaultdict
from collections.abc import Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from datetime import UTC, datetime
from pathlib import Path

from bench.questions import load_questions
from bench.systems import REPO, System, resolve_system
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m bench.run", description="Run Benchmark Trials")
    parser.add_argument("--questions", nargs="+", help="question ids (default: all)")
    parser.add_argument("--systems", nargs="+", default=["R1"])
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--first-trial", type=int, default=1, help="number of the first Trial")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--budget-usd", type=float, default=DEFAULT_BUDGET_USD)
    parser.add_argument("--max-total-usd", type=float, help="stop before total spend could pass it")
    parser.add_argument("--jobs", type=int, default=1, help="Trials to run at once")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--claude", default=shutil.which("claude"))
    return parser


def select_questions(parser: argparse.ArgumentParser, ids: list[str] | None) -> list[dict]:
    questions = load_questions()
    if ids:
        unknown = [i for i in ids if i not in {q["id"] for q in questions}]
        if unknown:
            parser.error(f"unknown question ids: {', '.join(unknown)}")
        questions = [q for q in questions if q["id"] in ids]
    return questions


def execute(
    args: argparse.Namespace, questions: Sequence[dict], systems: Sequence[System]
) -> list[Trial]:
    args.out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = args.out / f"trials-{stamp}.jsonl"
    trials: list[Trial] = []
    spent = 0.0
    pending: set[Future[Trial]] = set()
    stopped = False
    lock = threading.Lock()

    def one(question: dict, system: System, number: int) -> Trial:
        trial = run_trial(
            question,
            system,
            number,
            claude=args.claude,
            model=args.model,
            budget_usd=args.budget_usd,
        )
        with lock:
            sink.write(json.dumps(trial.to_json()) + "\n")
            sink.flush()
            print(f"{trial.question_id} {system.name} #{number}: {trial.outcome}", flush=True)
        return trial

    def reap(done: set[Future[Trial]]) -> None:
        nonlocal spent
        for future in done:
            trials.append(future.result())
            spent += future.result().cost_usd
        pending.difference_update(done)

    def may_start() -> bool:
        if len(pending) >= args.jobs:
            return False
        cap = args.max_total_usd
        return cap is None or spent + (len(pending) + 1) * args.budget_usd <= cap

    with path.open("w") as sink, ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for question in questions:
            for system in systems:
                for number in range(args.first_trial, args.first_trial + args.trials):
                    if (system.applies_as or system.name) not in question["systems"]:
                        trials.append(one(question, system, number))
                        continue
                    while not may_start():
                        if not pending:
                            stopped = True
                            break
                        reap(wait(pending, return_when=FIRST_COMPLETED).done)
                    if stopped:
                        break
                    pending.add(pool.submit(one, question, system, number))
                if stopped:
                    break
            if stopped:
                break
        reap(wait(pending).done)
    print(summarize(trials))
    if stopped:
        print(f"stopped at the ${args.max_total_usd} spending cap; spent ${spent:.4f}")
    print(f"results: {path}")
    return trials


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.claude is None:
        parser.error("claude executable not found on PATH; pass --claude")
    questions = select_questions(parser, args.questions)
    systems = [resolve_system(name) for name in args.systems]
    execute(args, questions, systems)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
