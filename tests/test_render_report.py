import os
import re
import subprocess
import sys
from pathlib import Path

from render_report import render

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "sample/.claude/skills/trace-forensics/scripts/render_report.py"
SAMPLE_REPORT = ROOT / "sample/investigations/2026-11-16-wrong-refund-answers.md"

REPORT = """# Why are refund answers wrong?

## Answer

The `retrieve` Span ranks **kb/refund-policy-2023** first
in 12 Traces.

## Evidence

| Document | Rate |
|---|---|
| `kb/refund-policy-2023` | 83% |

- 10 of 12 got a thumbs-down
- all on four Releases
"""


def test_a_report_renders_as_a_page_with_its_question_sections_and_tables() -> None:
    page = render(REPORT)

    assert "<title>Why are refund answers wrong?</title>" in page
    assert "<h1>Why are refund answers wrong?</h1>" in page
    assert '<section id="answer">\n<h2>Answer</h2>' in page
    assert (
        "<p>The <code>retrieve</code> Span ranks <strong>kb/refund-policy-2023</strong> first"
        " in 12 Traces.</p>"
    ) in page
    assert (
        "<table>\n<thead><tr><th>Document</th><th>Rate</th></tr></thead>\n"
        "<tbody>\n<tr><td><code>kb/refund-policy-2023</code></td><td>83%</td></tr>\n</tbody>\n"
        "</table>"
    ) in page
    assert "<ul>\n<li>10 of 12 got a thumbs-down</li>\n<li>all on four Releases</li>\n</ul>" in page


def test_the_mermaid_block_is_drawn_in_the_browser_and_cypher_stays_code() -> None:
    page = render(
        "## Diagram\n\n```mermaid\nflowchart LR\n  S1 -->|RETRIEVED| D1\n```\n\n"
        "## Cypher\n\nCount Traces.\n\n```cypher\nMATCH (t:Trace) RETURN count(t) AS n\n```\n"
    )

    assert '<pre class="mermaid">\nflowchart LR\n  S1 --&gt;|RETRIEVED| D1\n</pre>' in page
    assert (
        '<pre><code class="language-cypher">MATCH (t:Trace) RETURN count(t) AS n</code></pre>'
        in page
    )
    assert page.count("<script") == 1
    assert 'from "https://cdn.jsdelivr.net/npm/mermaid@11/' in page
    assert 'securityLevel: "strict"' in page


def test_trace_text_quoted_in_a_report_cannot_inject_markup() -> None:
    hostile = '<img src=x onerror="alert(1)"><script>alert(2)</script>'
    page = render(
        f"# Why {hostile}?\n\n## Answer\n\nThe Span said {hostile} and `{hostile}`.\n\n"
        f"| Output |\n|---|\n| {hostile} |\n\n- {hostile}\n\n"
        f'```mermaid\nflowchart LR\n  S1("{hostile}")\n```\n\n```{hostile}\n{hostile}\n```\n'
    )

    assert "<img" not in page
    assert "<script>alert" not in page
    assert page.count("<script") == 1
    assert page.count("&lt;script&gt;alert(2)&lt;/script&gt;") == 8


def test_the_committed_sample_report_renders_every_section_table_and_query() -> None:
    markdown = SAMPLE_REPORT.read_text()

    page = render(markdown)

    sections = re.findall(r'<section id="([a-z-]+)"', page)
    assert sections == ["answer", "evidence", "diagram", "cypher", "schema-gaps"]
    assert page.count("<table>") == 2
    assert page.count('<pre class="mermaid">') == 1
    assert page.count('<code class="language-cypher">') == markdown.count("```cypher")
    assert "```" not in page


def test_the_script_writes_the_page_to_the_temp_folder_and_prints_its_path(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), str(SAMPLE_REPORT)],
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "TMPDIR": str(tmp_path), "BROWSER": "false"},
    )

    page = tmp_path / "trace-forensics" / f"{SAMPLE_REPORT.stem}.html"
    assert result.stdout == f"{page.resolve()}\n"
    assert page.read_text() == render(SAMPLE_REPORT.read_text())


def test_open_hands_the_page_to_the_browser(tmp_path: Path) -> None:
    opened = tmp_path / "opened"
    browser = tmp_path / "browser"
    browser.write_text(f'#!/bin/sh\nprintf %s "$1" > {opened}\n')
    browser.chmod(0o755)

    result = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), str(SAMPLE_REPORT), "--out", str(tmp_path / "r.html")],
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "BROWSER": str(browser)},
    )
    assert not opened.exists()

    subprocess.run(
        [
            sys.executable,
            "-I",
            str(SCRIPT),
            str(SAMPLE_REPORT),
            "--out",
            str(tmp_path / "r.html"),
            "--open",
        ],
        check=True,
        env={**os.environ, "BROWSER": str(browser)},
    )

    assert result.stdout == f"{(tmp_path / 'r.html').resolve()}\n"
    assert opened.read_text() == (tmp_path / "r.html").resolve().as_uri()
