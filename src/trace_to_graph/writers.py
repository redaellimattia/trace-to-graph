from collections.abc import Sequence
from typing import Any, Protocol

from trace_to_graph.graph import Statement


class Writer(Protocol):
    def write(self, statements: Sequence[Statement]) -> None: ...


class InMemoryWriter:
    def __init__(self) -> None:
        import relate

        self._connection = relate.connect(":memory:")

    def write(self, statements: Sequence[Statement]) -> None:
        for statement in statements:
            self._connection.execute(statement.text, statement.parameters)

    def query(
        self, cypher: str, parameters: dict[str, object] | None = None
    ) -> list[dict[str, Any]]:
        return [dict(row) for row in self._connection.execute(cypher, parameters or {}).fetchall()]
