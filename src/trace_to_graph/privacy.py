import hashlib
import os
from collections.abc import Callable

SALT_VARIABLE = "TRACE_TO_GRAPH_USER_ID_SALT"
_HASH_PREFIX = "u_"
_HASH_HEX_LENGTH = 16


def user_id_hasher() -> Callable[[str], str]:
    salt = os.environ.get(SALT_VARIABLE, "")

    def hash_user_id(user_id: str) -> str:
        digest = hashlib.sha256(f"{salt}{user_id}".encode()).hexdigest()
        return _HASH_PREFIX + digest[:_HASH_HEX_LENGTH]

    return hash_user_id
