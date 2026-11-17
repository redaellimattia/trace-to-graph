import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SAMPLE_STORE = REPO / "sample" / "agent.rl"


@dataclass(frozen=True)
class System:
    name: str
    mcp_servers: dict[str, dict[str, object]]
    allowed_tools: tuple[str, ...]

    @property
    def mcp_config(self) -> dict[str, object]:
        return {"mcpServers": self.mcp_servers}


def relate_mcp(relate: str, store: Path) -> System:
    server = {
        "command": relate,
        "args": ["serve", "--mcp", "stdio", "--database", str(store), "--read-only"],
    }
    return System(
        name="R1",
        mcp_servers={"relate": server},
        allowed_tools=("mcp__relate__get_schema", "mcp__relate__read_cypher"),
    )


def _r1() -> System:
    relate = shutil.which("relate")
    if relate is None:
        raise SystemExit("the relate binary is not on PATH")
    return relate_mcp(str(Path(relate).resolve()), SAMPLE_STORE.resolve())


BUILDERS: dict[str, Callable[[], System]] = {"R1": _r1}


def resolve_system(name: str) -> System:
    if name not in BUILDERS:
        raise SystemExit(f"unknown or not yet implemented System: {name}")
    return BUILDERS[name]()
