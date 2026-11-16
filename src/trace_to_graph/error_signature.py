import re
from typing import NamedTuple

_QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")
_TOKEN = re.compile(r"\w+(?:[-.]\w+)*")


class ErrorSignature(NamedTuple):
    name: str
    kind: str
    message: str


def error_signature(error_type: str | None, error_message: str | None) -> ErrorSignature | None:
    kind = error_type or ("Error" if error_message else None)
    if kind is None:
        return None
    message = normalise_message(error_message or "")
    return ErrorSignature(f"{kind}: {message}" if message else kind, kind, message)


def normalise_message(message: str) -> str:
    unquoted = _QUOTED.sub("<str>", message)
    numbered = _TOKEN.sub(lambda m: "<n>" if any(c.isdigit() for c in m[0]) else m[0], unquoted)
    return " ".join(numbered.split())
