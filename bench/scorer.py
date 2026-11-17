import json
from dataclasses import dataclass
from typing import Any

from bench.answer import matches


@dataclass(frozen=True)
class Score:
    correct: bool
    answer: dict[str, Any] | None
    reason: str | None


def extract_answer(text: str) -> dict[str, Any] | None:
    decoder = json.JSONDecoder()
    last: dict[str, Any] | None = None
    position = text.find("{")
    while position != -1:
        try:
            value, length = decoder.raw_decode(text, position)
        except ValueError:
            position = text.find("{", position + 1)
            continue
        if isinstance(value, dict):
            last = value
        position = text.find("{", position + length)
    return last


def score(question: dict[str, Any], text: str) -> Score:
    answer = extract_answer(text)
    if answer is None:
        tail = text.strip()[-300:]
        return Score(False, None, f"no JSON object in the final answer: {tail}")
    if matches(question["shape"], question["expected"], answer):
        return Score(True, answer, None)
    return Score(False, answer, "answer differs from the expected answer")
