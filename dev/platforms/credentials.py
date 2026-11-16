"""Throwaway credentials for a disposable local stack. Never print or persist these."""

import secrets

from stack import REQUIRED_KEYS

PUBLIC_KEY = "LANGFUSE_INIT_PROJECT_PUBLIC_KEY"
SECRET_KEY = "LANGFUSE_INIT_PROJECT_SECRET_KEY"


def disposable_environment() -> dict[str, str]:
    values = {name: secrets.token_hex(16) for name in REQUIRED_KEYS}
    values["ENCRYPTION_KEY"] = secrets.token_hex(32)
    values[PUBLIC_KEY] = "pk-lf-" + secrets.token_hex(12)
    values[SECRET_KEY] = "sk-lf-" + secrets.token_hex(12)
    return values
