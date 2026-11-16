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
