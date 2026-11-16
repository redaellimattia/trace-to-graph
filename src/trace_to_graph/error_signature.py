import re

_QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")
_TOKEN = re.compile(r"\w+(?:[-.]\w+)*")


def normalise_message(message: str) -> str:
    unquoted = _QUOTED.sub("<str>", message)
    numbered = _TOKEN.sub(lambda m: "<n>" if any(c.isdigit() for c in m[0]) else m[0], unquoted)
    return " ".join(numbered.split())
