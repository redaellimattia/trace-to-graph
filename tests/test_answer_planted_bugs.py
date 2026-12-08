import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "answer_planted_bugs.py"

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("relate") is None, reason="relate CLI not on PATH"),
]


def _run(*args: str) -> str:
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True, check=True
    ).stdout


def test_the_script_prints_each_planted_bug_s_culprit_from_the_sample_graph() -> None:
    planted = json.loads((ROOT / "generator/oracle.json").read_text())["planted_bugs"]

    output = _run()

    assert planted["1"]["document"] in output
    assert (
        f"prompt: {planted['2']['prompt']} | prompt_version: {planted['2']['prompt_version']}"
        in output
    )
    assert planted["3"]["error_signature"] in output
    assert planted["4"]["environment"] in output
    assert planted["5"]["tool"] in output
    assert "payment_label: False" in output


def test_the_script_asks_the_readme_s_suggested_questions() -> None:
    readme = (ROOT / "README.md").read_text()
    questions = [line[2:] for line in _run().splitlines() if line.startswith("? ")]

    assert len(questions) == 6
    assert all(f"| {question} |" in readme for question in questions)


def test_the_script_gives_the_same_answers_through_relate_s_mcp_server() -> None:
    assert _run("--mcp") == _run()
