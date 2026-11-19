"""Render a `relate query --json` result as Mermaid, following SKILL.md's conventions.

relate query -d agent.rl --read-only --json "<cypher>" | python3 render_mermaid.py --highlight <id>
"""

import argparse
import json
import sys
from collections import Counter
from collections.abc import Iterable
from typing import Any

_PREFIXES = {
    "Trace": "T", "Span": "S", "Score": "SC", "Document": "D", "ErrorSignature": "E",
    "PromptVersion": "PV", "Prompt": "P", "Tool": "TL", "Model": "M", "Provider": "PR",
    "User": "U", "Session": "SE", "Service": "SV", "Environment": "EN", "Release": "R",
    "Agent": "A", "Tag": "TG", "Person": "PE",
}  # fmt: skip
_SHAPES = {
    "Trace": '["{}"]', "Span": '("{}")', "Score": '(["{}"])', "Document": '[("{}")]',
    "ErrorSignature": '>"{}"]',
}  # fmt: skip
_SHARED_SHAPE = '{{{{"{}"}}}}'
_SAFE_PUNCTUATION = frozenset(" _-.:/=+,@")
_MAX_LABEL = 48
_MAX_NODES = 15
_CULPRIT_STYLE = "fill:#fdd,stroke:#c00"


def render(result: dict[str, Any], highlight: Iterable[str] = ()) -> str:
    rows = [_elements(row) for row in result.get("data", [])]
    nodes = {e["id"]: e for row in rows for e in row if e.get("kind") == "node"}
    relationships = {e["id"]: e for row in rows for e in row if e.get("kind") == "relationship"}
    culprits = [key for key, node in nodes.items() if _keys(node) & set(highlight)]
    shown = _shown(nodes, rows, culprits)
    ids, summaries = _short_ids(nodes, shown)
    hidden = Counter(_label_of(node) for key, node in nodes.items() if key not in shown)
    lines = ["flowchart LR"]
    lines += [f"  {ids[key]}{_shape(node)}" for key, node in nodes.items() if key in shown]
    lines += [
        f'  {summary}["+{hidden[label]} more {label}{"s" if hidden[label] > 1 else ""}"]'
        for label, summary in summaries.items()
    ]
    solid, dotted = [], []
    for rel in relationships.values():
        start, end = rel["start_node"], rel["end_node"]
        if start in shown and end in shown:
            solid.append(f"  {ids[start]} -->|{_edge_label(rel)}| {ids[end]}")
        elif start in ids and end in ids and ids[start] != ids[end]:
            dotted.append(f"  {ids[start]} -.->|{rel['type']}| {ids[end]}")
    lines += solid + list(dict.fromkeys(dotted))
    lines += [f"  style {ids[key]} {_CULPRIT_STYLE}" for key in culprits]
    return "\n".join(lines) + "\n"


def _shown(
    nodes: dict[int, dict[str, Any]], rows: list[list[dict[str, Any]]], culprits: list[int]
) -> set[int]:
    shown = set(culprits)
    for row in rows:
        row_nodes = [e["id"] for e in row if e.get("kind") == "node"]
        if _fits(nodes, shown | set(row_nodes)):
            shown |= set(row_nodes)
            continue
        if shown == set(culprits):
            for key in row_nodes:
                if _fits(nodes, shown | {key}):
                    shown.add(key)
        break
    return shown


def _fits(nodes: dict[int, dict[str, Any]], shown: set[int]) -> bool:
    summaries = {_label_of(node) for key, node in nodes.items() if key not in shown}
    return len(shown) + len(summaries) <= _MAX_NODES


def _short_ids(
    nodes: dict[int, dict[str, Any]], shown: set[int]
) -> tuple[dict[int, str], dict[str, str]]:
    counts: Counter[str] = Counter()
    ids: dict[int, str] = {}
    summaries: dict[str, str] = {}
    for key, node in nodes.items():
        label = _label_of(node)
        if key in shown:
            prefix = _PREFIXES.get(label, "N")
            counts[prefix] += 1
            ids[key] = f"{prefix}{counts[prefix]}"
        else:
            ids[key] = summaries.setdefault(label, f"X{len(summaries) + 1}")
    return ids, summaries


def _elements(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, dict):
        if value.get("kind") in ("node", "relationship"):
            return [value]
        value = list(value.values())
    if not isinstance(value, list):
        return []
    return [element for item in value for element in _elements(item)]


def _keys(node: dict[str, Any]) -> set[str]:
    properties, label = node["properties"], _label_of(node)
    if label == "PromptVersion":
        return {f"{properties.get('prompt')} {properties.get('version')}"}
    keys = ("span_id",) if label == "Span" else ("id", "name")
    return {str(properties[key]) for key in keys if key in properties}


def _label_of(node: dict[str, Any]) -> str:
    return node["labels"][0] if node.get("labels") else "Node"


def _shape(node: dict[str, Any]) -> str:
    label = _label_of(node)
    text = _clean(_label(label, node["properties"]))
    return _SHAPES.get(label, _SHARED_SHAPE).format(text)


def _label(label: str, properties: dict[str, Any]) -> str:
    if label == "Trace":
        return f"Trace {properties['id'][:8]}"
    if label == "Span":
        return f"Span {properties.get('name') or properties['span_id'][:8]}"
    if label == "Score":
        value = properties.get("value")
        if value is None:
            value = properties.get("string_value")
        elif isinstance(value, float) and value.is_integer():
            value = int(value)
        return f"Score {properties['name']}={value}"
    if label == "Document":
        return str(properties["id"])
    if label == "ErrorSignature":
        return str(properties["name"])
    if label == "PromptVersion":
        return f"PromptVersion {properties['prompt']} {properties['version']}"
    return f"{label} {properties.get('name') or properties.get('id')}"


def _clean(text: str) -> str:
    safe = "".join(c if c.isalnum() or c in _SAFE_PUNCTUATION else " " for c in text)
    words = " ".join(safe.split())
    if len(words) > _MAX_LABEL:
        return words[: _MAX_LABEL - 3] + "..."
    return words


def _edge_label(relationship: dict[str, Any]) -> str:
    rank = relationship["properties"].get("rank")
    if relationship["type"] == "RETRIEVED" and rank is not None:
        return f"RETRIEVED rank {rank}"
    return relationship["type"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Render a relate query --json result as Mermaid.")
    parser.add_argument(
        "--highlight", action="append", default=[], help="id, name or span_id of a culprit node"
    )
    args = parser.parse_args()
    sys.stdout.write("```mermaid\n" + render(json.load(sys.stdin), args.highlight) + "```\n")


if __name__ == "__main__":
    main()
