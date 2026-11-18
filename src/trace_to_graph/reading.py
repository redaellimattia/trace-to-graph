from collections import Counter
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Document:
    line: int
    value: Any


@dataclass(frozen=True)
class SkippedRecord:
    line: int
    reason: str


class MalformedRecord(ValueError):
    pass


@dataclass
class ReadReport:
    skipped: list[SkippedRecord] = field(default_factory=list)
    unmapped_keys: Counter[str] = field(default_factory=Counter)


def records_with_keys(document: Any, keys: tuple[str, ...]) -> list[Any] | None:
    if isinstance(document, dict) and isinstance(document.get("data"), list):
        document = document["data"]
    if isinstance(document, dict):
        document = [document]
    if not isinstance(document, list):
        return None
    if any(isinstance(item, dict) and all(key in item for key in keys) for item in document):
        return document
    return None
