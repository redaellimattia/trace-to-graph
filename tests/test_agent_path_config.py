import json
import re
from pathlib import Path

import pytest
from generator.generate import DEFAULT_SEED, generate

from trace_to_graph.ingest import ingest
from trace_to_graph.writers import InMemoryWriter

SAMPLE = Path(__file__).parent.parent / "sample"
COOKBOOK = SAMPLE / ".claude/skills/trace-forensics/cookbook"


def test_the_sample_mcp_config_serves_agent_rl_read_only_without_absolute_paths() -> None:
    server = json.loads((SAMPLE / ".mcp.json").read_text())["mcpServers"]["relate"]

    assert server["command"] == "relate"
    assert server["args"] == ["serve", "--mcp", "stdio", "--database", "agent.rl", "--read-only"]


READ_ONLY_QUERY = "relate query -d agent.rl --read-only"


def test_agent_settings_allow_only_read_only_relate_queries_and_enable_the_project_server() -> None:
    settings = json.loads((SAMPLE / ".claude/settings.json").read_text())
    relate_rules = [r for r in settings["permissions"]["allow"] if r.startswith("Bash(relate")]

    assert relate_rules == [f"Bash({READ_ONLY_QUERY}:*)"]
    assert "mcp__relate__read_cypher" in settings["permissions"]["allow"]
    assert "relate" in settings["enabledMcpjsonServers"]


@pytest.mark.parametrize("doc", ["AGENTS.md", ".claude/skills/trace-forensics/SKILL.md"])
def test_every_relate_query_the_agent_is_told_to_run_is_the_allowed_form(doc: str) -> None:
    commands = re.findall(r"`(relate query[^`]*)`", (SAMPLE / doc).read_text())
    runnable = [c for c in commands if c != "relate query --help"]

    assert runnable
    assert all(c.startswith(READ_ONLY_QUERY) for c in runnable), runnable


def test_every_cookbook_query_runs_against_the_sample(tmp_path: Path) -> None:
    generate(DEFAULT_SEED, sample_dir=tmp_path / "sample", oracle_path=tmp_path / "oracle.json")
    writer = InMemoryWriter()
    ingest(tmp_path / "sample/traces.jsonl", writer, scores=tmp_path / "sample/scores.json")

    queries = sorted(COOKBOOK.glob("*.cypher"))

    assert queries
    for query in queries:
        assert writer.query(query.read_text()), query.name


@pytest.mark.parametrize("script", ["render_mermaid.py", "render_report.py"])
def test_the_skill_runs_each_renderer_its_settings_allow(script: str) -> None:
    settings = json.loads((SAMPLE / ".claude/settings.json").read_text())
    command = f"python3 .claude/skills/trace-forensics/scripts/{script}"

    assert f"Bash({command}:*)" in settings["permissions"]["allow"]
    assert command in (SAMPLE / ".claude/skills/trace-forensics/SKILL.md").read_text()
    assert (SAMPLE / command.split()[1]).is_file()
