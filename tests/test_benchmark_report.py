from pathlib import Path

from bench.report import (
    after_fix_rows,
    counted_trials,
    missed_rows,
    missing_in_langfuse_rows,
    paired_rows,
    question_rows,
    results_rows,
)

BENCHMARK_DOC = Path(__file__).parent.parent / "docs" / "benchmark.md"


def _doc_lines() -> set[str]:
    return set(BENCHMARK_DOC.read_text(encoding="utf-8").splitlines())


def test_every_results_row_in_the_benchmark_doc_is_computed_from_the_raw_data() -> None:
    rows = results_rows(counted_trials())
    assert len(rows) == 6
    assert set(rows) <= _doc_lines()


def test_the_after_fix_rows_in_the_benchmark_doc_are_computed_from_the_raw_data() -> None:
    assert set(after_fix_rows()) <= _doc_lines()


def test_the_rows_without_the_questions_langfuse_lacks_data_for_match_the_raw_data() -> None:
    rows = missing_in_langfuse_rows()
    assert len(rows) == 7
    assert set(rows) <= _doc_lines()


def test_counted_trials_hold_three_trials_per_question_and_system() -> None:
    trials = counted_trials()
    keys = [(t["system"], t["question_id"], t["trial"]) for t in trials]
    assert len(keys) == len(set(keys)) == 6 * 56 * 3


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


def test_every_worked_example_table_in_the_benchmark_doc_matches_the_raw_data() -> None:
    trials = counted_trials()
    lines = _doc_lines()
    for question in WORKED_EXAMPLES:
        assert set(question_rows(question, trials)) <= lines, question


def test_the_table_of_missed_questions_lists_exactly_the_questions_some_system_missed() -> None:
    rows = missed_rows(counted_trials())
    assert len(rows) == 22
    assert set(rows) <= _doc_lines()


def test_the_paired_rerun_rows_in_the_benchmark_doc_match_the_raw_data() -> None:
    rows = paired_rows()
    assert len(rows) == 4
    assert set(rows) <= _doc_lines()
