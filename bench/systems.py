import atexit
import json
import shutil
import stat
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
SAMPLE_STORE = REPO / "sample" / "agent.rl"
LANGFUSE_CLI_VERSION = "1.3.1"
LANGFUSE_CLI_DIR = REPO / "bench" / ".cache" / "langfuse-cli"
LANGFUSE_URL = "http://127.0.0.1:3000"
EXCLUDED_MCP_TOOLS = ("listSkills", "getSkill", "loadSkill", "loadSkillResource")
KIT_ROOT = Path("/private/tmp")


@dataclass(frozen=True)
class Sandbox:
    read_paths: tuple[str, ...]
    network_domains: tuple[str, ...] = ()


@dataclass(frozen=True)
class System:
    name: str
    store_line: str
    mcp_servers: dict[str, dict[str, object]]
    allowed_tools: tuple[str, ...]
    builtin_tools: tuple[str, ...] = ()
    disallowed_tools: tuple[str, ...] = ()
    sandbox: Sandbox | None = None
    applies_as: str | None = None
    env: Mapping[str, str] = field(default_factory=dict, repr=False)

    @property
    def mcp_config(self) -> dict[str, object]:
        return {"mcpServers": self.mcp_servers}

    @property
    def visible_tools(self) -> set[str]:
        mcp = {tool for tool in self.allowed_tools if tool.startswith("mcp__")}
        return {*self.builtin_tools, *mcp}


def relate_mcp(relate: str, store: Path) -> System:
    server = {
        "command": relate,
        "args": ["serve", "--mcp", "stdio", "--database", str(store), "--read-only"],
    }
    return System(
        name="R1",
        store_line="The data is a Relate graph of the Traces.",
        mcp_servers={"relate": server},
        allowed_tools=("mcp__relate__get_schema", "mcp__relate__read_cypher"),
    )


def relate_cli(relate: str, store: Path) -> System:
    prefix = f"{relate} query --database {store} --read-only"
    return System(
        name="R1-cli",
        store_line=(
            "The data is a Relate graph of the Traces. "
            f'The only command you may run is `{prefix} "<statement>"`.'
        ),
        mcp_servers={},
        allowed_tools=(
            f"Bash({prefix}:*)",
            f"Bash({relate} --help:*)",
            f"Bash({relate} query --help:*)",
        ),
        builtin_tools=("Bash",),
    )


def stage_kit(root: Path) -> Path:
    kit = Path(tempfile.mkdtemp(prefix="t2g-kit-", dir=root)).resolve()
    atexit.register(shutil.rmtree, kit, True)
    return kit


def relate_shell(kit: Path) -> System:
    command = f'{kit}/relate query --database {kit}/store.rl --read-only "<statement>"'
    return System(
        name="R1-sh",
        applies_as="R1-cli",
        store_line=(
            f"The data is a Relate graph of the Traces. Your shell has the Relate CLI: `{command}`."
        ),
        mcp_servers={},
        allowed_tools=("Bash",),
        builtin_tools=("Bash",),
        sandbox=Sandbox(read_paths=(str(kit),)),
    )


def stage_relate_kit(relate: str, store: Path, root: Path = KIT_ROOT) -> System:
    kit = stage_kit(root)
    shutil.copy2(relate, kit / "relate")
    shutil.copy2(store, kit / "store.rl")
    return relate_shell(kit)


def langfuse_shell(
    kit: Path, schema: Mapping[str, Any], url: str, public: str, secret: str
) -> System:
    cli = f"{kit}/langfuse"
    return System(
        name="L2-sh",
        applies_as="L2",
        store_line=(
            "The data is a Langfuse project holding the Traces. "
            f"Your shell has the Langfuse CLI: `{cli} api ...`."
        ),
        mcp_servers={},
        allowed_tools=("Bash",),
        disallowed_tools=langfuse_write_rules(cli, schema),
        builtin_tools=("Bash",),
        sandbox=Sandbox(read_paths=(str(kit),), network_domains=("127.0.0.1",)),
        env={
            "LANGFUSE_PUBLIC_KEY": public,
            "LANGFUSE_SECRET_KEY": secret,
            "LANGFUSE_BASE_URL": url,
        },
    )


def stage_langfuse_kit(node: Path, cli_dir: Path, root: Path = KIT_ROOT) -> Path:
    kit = stage_kit(root)
    shutil.copy2(node.resolve(), kit / "node")
    shutil.copytree(cli_dir / "node_modules" / "@langfuse" / "cli", kit / "cli")
    wrapper = kit / "langfuse"
    wrapper.write_text(
        f'#!/bin/sh\nNODE_USE_ENV_PROXY=1 exec {kit}/node {kit}/cli/bin/langfuse.mjs "$@"\n'
    )
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IEXEC)
    return kit


def langfuse_mcp(
    url: str, read_tools: Iterable[str], write_tools: Iterable[str], basic_auth: str
) -> System:
    server = {
        "type": "http",
        "url": f"{url}/api/public/mcp",
        "headers": {"Authorization": "Basic ${LANGFUSE_MCP_BASIC_AUTH}"},
    }
    return System(
        name="L1",
        store_line="The data is a Langfuse project holding the Traces.",
        mcp_servers={"langfuse": server},
        allowed_tools=tuple(f"mcp__langfuse__{name}" for name in read_tools),
        disallowed_tools=tuple(f"mcp__langfuse__{name}" for name in write_tools),
        env={"LANGFUSE_MCP_BASIC_AUTH": basic_auth},
    )


def langfuse_write_rules(cli: str, schema: Mapping[str, Any]) -> tuple[str, ...]:
    rules = []
    for resource in schema["resources"]:
        for action in resource["actions"]:
            if action["method"] == "GET":
                continue
            names = [(resource["name"], action["name"])]
            names += [(a["resource"], a["action"]) for a in action.get("aliases", [])]
            rules += [f"Bash({cli} api {res} {act}:*)" for res, act in names]
    return tuple(dict.fromkeys(rules))


def langfuse_cli(cli: str, schema: Mapping[str, Any], url: str, public: str, secret: str) -> System:
    return System(
        name="L2",
        store_line=(
            "The data is a Langfuse project holding the Traces. "
            f"The only commands you may run start with `{cli} api`."
        ),
        mcp_servers={},
        allowed_tools=(f"Bash({cli} api:*)", f"Bash({cli} --help:*)", f"Bash({cli} --version:*)"),
        disallowed_tools=langfuse_write_rules(cli, schema),
        builtin_tools=("Bash",),
        env={
            "LANGFUSE_PUBLIC_KEY": public,
            "LANGFUSE_SECRET_KEY": secret,
            "LANGFUSE_BASE_URL": url,
        },
    )


def clickhouse_mcp(
    python: str, server: str, url: str, password: str, user: str = "clickhouse"
) -> System:
    config = {"command": python, "args": ["-I", server, "--url", url]}
    return System(
        name="L3",
        store_line="The data is the Langfuse ClickHouse database holding the Traces.",
        mcp_servers={"clickhouse": config},
        allowed_tools=("mcp__clickhouse__query",),
        env={"CLICKHOUSE_USER": user, "CLICKHOUSE_PASSWORD": password},
    )


def l3_for_stack(env: Mapping[str, str], url: str = "http://127.0.0.1:8123") -> System:
    server = str(REPO / "bench" / "l3_server.py")
    user = env.get("CLICKHOUSE_USER", "clickhouse")
    return clickhouse_mcp(sys.executable, server, url, env["CLICKHOUSE_PASSWORD"], user)


def ensure_langfuse_cli() -> str:
    binary = LANGFUSE_CLI_DIR / "node_modules" / ".bin" / "langfuse"
    if not binary.exists() or _cli_version(binary) != LANGFUSE_CLI_VERSION:
        npm = shutil.which("npm")
        if npm is None:
            raise SystemExit("npm is needed once to install @langfuse/cli into bench/.cache")
        LANGFUSE_CLI_DIR.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                npm, "install", "--prefix", str(LANGFUSE_CLI_DIR), "--ignore-scripts",
                "--no-audit", "--no-fund", "--save-exact", f"@langfuse/cli@{LANGFUSE_CLI_VERSION}",
            ],
            check=True,
        )  # fmt: skip
        if _cli_version(binary) != LANGFUSE_CLI_VERSION:
            raise SystemExit("installed @langfuse/cli is not the pinned version")
    return str(binary)


def _cli_version(binary: Path) -> str:
    done = subprocess.run([str(binary), "--version"], capture_output=True, text=True)
    return done.stdout.strip()


def cli_schema(cli: str) -> dict[str, Any]:
    done = subprocess.run([cli, "api", "schema", "--json"], capture_output=True, text=True)
    return json.loads(done.stdout)


def _relate() -> str:
    relate = shutil.which("relate")
    if relate is None:
        raise SystemExit("the relate binary is not on PATH")
    return str(Path(relate).resolve())


def _r1() -> System:
    return relate_mcp(_relate(), SAMPLE_STORE.resolve())


def _r1_cli() -> System:
    return relate_cli(_relate(), SAMPLE_STORE.resolve())


def _r1_sh() -> System:
    return stage_relate_kit(_relate(), SAMPLE_STORE.resolve())


BUILDERS: dict[str, Callable[[], System]] = {"R1": _r1, "R1-cli": _r1_cli, "R1-sh": _r1_sh}
STACK_SYSTEMS = ("L1", "L2", "L2-sh", "L3")


def resolve_system(name: str) -> System:
    if name in STACK_SYSTEMS:
        raise SystemExit(
            f"{name} needs a disposable Langfuse: use dev/platforms/langfuse_trials.py"
        )
    if name not in BUILDERS:
        raise SystemExit(f"unknown or not yet implemented System: {name}")
    return BUILDERS[name]()
