import json
from typing import Any

import pytest
from bench.answer import matches
from bench.questions import QUESTIONS_FILE, REFERENCE_DIR, build_questions, render
from generator.generate import DEFAULT_SEED, generate

from trace_to_graph.ingest import ingest
from trace_to_graph.writers import InMemoryWriter

CATEGORIES = {"planted_bug", "single_trace", "aggregate", "similarity"}


def _committed() -> list[dict[str, Any]]:
    return json.loads(QUESTIONS_FILE.read_text())


def _answer(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if rows and set(rows[0]) == {"key", "value"}:
        return {row["key"]: row["value"] for row in rows}
    assert len(rows) == 1, "a reference query returns one row"
    return rows[0]


@pytest.fixture(scope="module")
def graph(tmp_path_factory: pytest.TempPathFactory) -> InMemoryWriter:
    root = tmp_path_factory.mktemp("sample")
    generate(DEFAULT_SEED, sample_dir=root / "sample", oracle_path=root / "oracle.json")
    writer = InMemoryWriter()
    ingest(root / "sample" / "traces.jsonl", writer, scores=root / "sample" / "scores.json")
    return writer


def test_the_committed_question_file_is_what_the_generator_builds_today() -> None:
    assert QUESTIONS_FILE.read_text() == render(build_questions())


def test_every_question_is_well_formed_and_its_expected_answer_fits_its_shape() -> None:
    questions = _committed()

    assert len({q["id"] for q in questions}) == len(questions)
    for q in questions:
        assert q["category"] in CATEGORIES
        assert matches(q["shape"], q["expected"], q["expected"]), q["id"]
        assert q["answer_format"] in q["text"]
        assert q["definition"] in q["text"]


def test_the_benchmark_has_the_planned_mix_of_questions() -> None:
    by_category: dict[str, int] = {}
    for q in _committed():
        by_category[q["category"]] = by_category.get(q["category"], 0) + 1

    assert 22 <= by_category["planted_bug"] <= 30
    assert 13 <= by_category["single_trace"] <= 18
    assert 8 <= by_category["aggregate"] <= 12
    assert 2 <= by_category["similarity"] <= 3


def test_every_planted_bug_has_questions_and_cross_bug_questions_exist() -> None:
    bugs = {q["bug"] for q in _committed() if q["category"] == "planted_bug"}

    assert bugs == {"1", "2", "3", "4", "5", "cross"}


def test_similarity_questions_are_scored_for_r2_only_and_no_other_question_is() -> None:
    for q in _committed():
        expected = ["R2"] if q["category"] == "similarity" else ["R1", "R1-cli", "L1", "L2", "R2"]
        assert q["systems"] == expected, q["id"]


def test_every_question_has_a_reference_query_unless_it_is_a_similarity_question_or_a_gap() -> None:
    wanted = {
        q["id"] for q in _committed() if q["category"] != "similarity" and not q["schema_gap"]
    }
    present = {path.stem for path in REFERENCE_DIR.glob("*.cypher")}

    assert present == wanted


def test_each_reference_query_returns_the_answer_computed_from_the_generator(
    graph: InMemoryWriter,
) -> None:
    checked = 0
    for q in _committed():
        path = REFERENCE_DIR / f"{q['id']}.cypher"
        if not path.exists():
            continue
        actual = _answer(graph.query(path.read_text(), q["parameters"]))
        assert matches(q["shape"], q["expected"], actual), (q["id"], q["expected"], actual)
        checked += 1

    assert checked >= 40


def test_schema_gap_questions_carry_a_note() -> None:
    gaps = [q for q in _committed() if q["schema_gap"]]

    assert gaps
    assert all(q["schema_gap"].strip() for q in gaps)


def test_every_clickhouse_query_belongs_to_a_known_question() -> None:
    ids = {q["id"] for q in _committed()}
    queries = {path.stem for path in (REFERENCE_DIR.parent / "clickhouse").glob("*.sql")}

    assert queries <= ids
