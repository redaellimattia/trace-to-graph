from dataclasses import asdict, dataclass, field
from typing import Any

SYSTEMS = ("R1", "R1-cli", "L1", "L2", "R2")
SIMILARITY_SYSTEMS = ("R2",)

STRING = {"type": "string"}
INTEGER = {"type": "integer"}
SET = {"type": "set"}
LIST = {"type": "list"}


def number(decimals: int) -> dict[str, Any]:
    return {"type": "number", "decimals": decimals}


def _format(spec: dict[str, Any]) -> str:
    kind = spec["type"]
    if kind == "number":
        return f"<number rounded to {spec['decimals']} decimals>"
    return {
        "string": "<string>",
        "integer": "<integer>",
        "set": "<array of strings, any order>",
        "list": "<array of strings, in order>",
    }[kind]


@dataclass(frozen=True)
class Question:
    id: str
    category: str
    question: str
    definition: str
    shape: dict[str, dict[str, Any]]
    expected: dict[str, Any]
    bug: str | None = None
    systems: tuple[str, ...] = SYSTEMS
    schema_gap: str | None = None
    parameters: dict[str, str] = field(default_factory=dict)

    @property
    def answer_format(self) -> str:
        keys = ", ".join(f'"{key}": {_format(spec)}' for key, spec in self.shape.items())
        return "{" + keys + "}"

    @property
    def text(self) -> str:
        return (
            f"{self.question}\n\nDefinition: {self.definition}\n\n"
            f"Reply with only a JSON object in exactly this format: {self.answer_format}"
        )

    def to_json(self) -> dict[str, Any]:
        document = asdict(self)
        document["systems"] = list(self.systems)
        document["answer_format"] = self.answer_format
        document["text"] = self.text
        return document
