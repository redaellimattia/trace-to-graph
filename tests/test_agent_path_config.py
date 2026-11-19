import json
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


def test_agent_settings_allow_the_relate_cli_and_mcp_tools_and_enable_the_project_server() -> None:
    settings = json.loads((SAMPLE / ".claude/settings.json").read_text())

    assert "Bash(relate:*)" in settings["permissions"]["allow"]
    assert "mcp__relate__read_cypher" in settings["permissions"]["allow"]
    assert "relate" in settings["enabledMcpjsonServers"]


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
