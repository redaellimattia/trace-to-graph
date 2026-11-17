import json
from pathlib import Path

from bench.facts import Facts, build_facts
from bench.q_aggregates import aggregate_questions
from bench.q_bugs import bug_questions
from bench.q_similarity import similarity_questions
from bench.q_traces import single_trace_questions
from bench.question import Question

BENCH = Path(__file__).resolve().parent
QUESTIONS_FILE = BENCH / "questions.json"
REFERENCE_DIR = BENCH / "reference"


def build_questions(facts: Facts | None = None) -> list[Question]:
    facts = facts or build_facts()
    questions = [
        *bug_questions(facts),
        *single_trace_questions(facts),
        *aggregate_questions(facts),
        *similarity_questions(facts),
    ]
    ids = [question.id for question in questions]
    assert len(ids) == len(set(ids)), "question ids must be unique"
    return questions


def render(questions: list[Question]) -> str:
    return json.dumps([q.to_json() for q in questions], indent=2, sort_keys=True) + "\n"


def load_questions(path: Path = QUESTIONS_FILE) -> list[dict]:
    return json.loads(path.read_text())
