from dataclasses import dataclass


@dataclass(frozen=True)
class ScoreRecord:
    id: str | None
    name: str | None
    value: float | None
    string_value: str | None
    data_type: str | None
    source: str | None
    trace_id: str | None
    observation_id: str | None
    comment: str | None
    author_user_id: str | None
    timestamp: str | None
