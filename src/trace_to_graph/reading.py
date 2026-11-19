import json
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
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


def read_documents(text: str, report: ReadReport) -> tuple[list[Document], int]:
    """One JSON document, or one per non-blank line; returns them and the count of lines tried."""
    try:
        return [Document(1, json.loads(text))], 1
    except json.JSONDecodeError:
        pass
    documents: list[Document] = []
    total = 0
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        total += 1
        try:
            documents.append(Document(number, json.loads(line)))
        except json.JSONDecodeError:
            report.skipped.append(SkippedRecord(number, "not valid JSON"))
    return documents, total


def each_record[R](
    line: int,
    items: Iterable[Any],
    convert: Callable[[dict[str, Any]], R],
    report: ReadReport,
    noun: str,
) -> Iterator[R]:
    """Convert each item, skipping and reporting the ones that are not well-formed `noun`s."""
    for item in items:
        try:
            if not isinstance(item, dict):
                raise MalformedRecord(f"{noun} is not an object")
            yield convert(item)
        except MalformedRecord as error:
            report.skipped.append(SkippedRecord(line, str(error)))
        except (KeyError, TypeError, AttributeError, ValueError):
            report.skipped.append(SkippedRecord(line, f"malformed {noun}"))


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
