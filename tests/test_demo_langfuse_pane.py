import json
from pathlib import Path

from demo_langfuse_pane import write_pane

TOOLS = [
    {"name": "fetchTraces", "annotations": {"readOnlyHint": True}},
    {"name": "getSkill", "annotations": {}},
    {"name": "createPrompt", "annotations": {"readOnlyHint": False}},
    {"name": "deleteDataset"},
]


def test_the_langfuse_pane_gets_read_tools_and_skills_and_no_key_in_any_file(
    tmp_path: Path,
) -> None:
    write_pane(tmp_path, TOOLS)

    server = json.loads((tmp_path / ".mcp.json").read_text())["mcpServers"]["langfuse"]
    settings = json.loads((tmp_path / ".claude/settings.json").read_text())
    assert server == {
        "type": "http",
        "url": "http://127.0.0.1:3000/api/public/mcp",
        "headers": {"Authorization": "Basic ${LANGFUSE_MCP_BASIC_AUTH}"},
    }
    assert settings == {
        "enabledMcpjsonServers": ["langfuse"],
        "permissions": {
            "allow": ["mcp__langfuse__fetchTraces", "mcp__langfuse__getSkill"],
            "deny": ["mcp__langfuse__createPrompt", "mcp__langfuse__deleteDataset"],
        },
    }
    assert sorted(p.name for p in tmp_path.rglob("*") if p.is_file()) == [
        ".mcp.json",
        "settings.json",
    ]
