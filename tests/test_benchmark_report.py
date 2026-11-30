from pathlib import Path

import pytest
from bench.questions import load_questions
from bench.report import SYSTEM_LABELS, TRIALS_PER_QUESTION, counted_trials, figures, tables

BENCHMARK_DOC = Path(__file__).parent.parent / "docs" / "benchmark.md"
WORKED_EXAMPLES = (
    "bug1-document",
    "bug2-traces",
    "bug3-extra-cost",
    "bug4-release-environment-segment",
    "bug5-shared-tools",
    "cross-bugs-1-and-2",
    "trace-path-to-failed-span",
    "agg-cost-per-model",
    "agg-top-users",
)


def _doc() -> str:
    return BENCHMARK_DOC.read_text(encoding="utf-8")


@pytest.mark.parametrize("table", tables(WORKED_EXAMPLES), ids=lambda t: t.splitlines()[2][:40])
def test_each_table_in_the_benchmark_doc_is_exactly_the_one_computed_from_the_raw_data(
    table: str,
) -> None:
    assert f"\n{table}\n\n" in _doc()


@pytest.mark.parametrize("figure", figures(), ids=lambda f: f[:40])
def test_each_figure_quoted_in_the_benchmark_doc_is_computed_from_the_raw_data(
    figure: str,
) -> None:
    assert figure in _doc()


def test_counted_trials_hold_every_question_for_every_system_the_same_number_of_times() -> None:
    keys = [(t["system"], t["question_id"], t["trial"]) for t in counted_trials()]
    expected = len(SYSTEM_LABELS) * len(load_questions()) * TRIALS_PER_QUESTION
    assert len(keys) == len(set(keys)) == expected
