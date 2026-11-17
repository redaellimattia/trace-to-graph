from collections.abc import Mapping
from typing import Any

Shape = Mapping[str, Mapping[str, Any]]


def matches(shape: Shape, expected: Mapping[str, Any], actual: Mapping[str, Any]) -> bool:
    if set(actual) != set(shape) or set(expected) != set(shape):
        return False
    return all(_same(shape[key], expected[key], actual[key]) for key in shape)


def _same(spec: Mapping[str, Any], expected: Any, actual: Any) -> bool:
    kind = spec["type"]
    if kind == "string":
        return isinstance(actual, str) and actual == expected
    if kind == "integer":
        return _is_number(actual) and float(actual).is_integer() and int(actual) == expected
    if kind == "number":
        decimals = spec["decimals"]
        return _is_number(actual) and round(actual, decimals) == round(expected, decimals)
    if kind == "set":
        return isinstance(actual, list) and set(actual) == set(expected)
    if kind == "list":
        return isinstance(actual, list) and actual == list(expected)
    raise ValueError(f"unknown answer type {kind}")


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)
