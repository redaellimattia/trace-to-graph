import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from render_mermaid import render

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "sample/.claude/skills/trace-forensics/scripts/render_mermaid.py"


def _node(node_id: int, label: str, **properties: Any) -> dict[str, Any]:
    return {"id": node_id, "kind": "node", "labels": [label], "properties": properties}


def _rel(rel_id: int, start: int, rel_type: str, end: int, **properties: Any) -> dict[str, Any]:
    return {
        "id": rel_id,
        "kind": "relationship",
        "start_node": start,
        "end_node": end,
        "type": rel_type,
        "properties": properties,
    }


SCORE = _node(910, "Score", name="user_feedback", value=0.0, string_value="False")
TRACE = _node(0, "Trace", id="3752862b6d9fee48be3fe82b5ce6f4fe")
ROOT_SPAN = _node(100, "Span", name="invoke_agent support_agent", span_id="8422ad394de24370")


def test_a_path_renders_as_a_left_to_right_flowchart_with_stored_directions() -> None:
    path = [SCORE, _rel(1, 910, "JUDGES", 0), TRACE, _rel(2, 0, "ROOT", 100), ROOT_SPAN]

    assert render({"data": [{"p": path}]}) == (
        "flowchart LR\n"
        '  SC1(["Score user_feedback=0"])\n'
        '  T1["Trace 3752862b"]\n'
        '  S1("Span invoke_agent support_agent")\n'
        "  SC1 -->|JUDGES| T1\n"
        "  T1 -->|ROOT| S1\n"
    )


def test_each_label_gets_its_skill_shape_and_retrieved_edges_show_their_rank() -> None:
    retrieve = _node(101, "Span", name="retrieve", span_id="0a35c94e00000002")
    document = _node(898, "Document", id="kb/refund-policy-2023", content="Refund policy")
    tool = _node(700, "Tool", name="crm_lookup")
    error = _node(905, "ErrorSignature", kind="TimeoutError", name="TimeoutError: crm timed out")
    prompt = _node(908, "PromptVersion", prompt="support-answer", version="v2")
    row = {
        "s": retrieve,
        "r": _rel(10, 101, "RETRIEVED", 898, rank=2, score=0.9),
        "d": document,
        "calls": [_rel(11, 101, "CALLED", 700, attribute="tool.name"), tool],
        "errors": [_rel(12, 101, "FAILED_WITH", 905), error],
        "prompts": [_rel(13, 101, "USED_PROMPT", 908), prompt],
    }

    assert render({"data": [row]}) == (
        "flowchart LR\n"
        '  S1("Span retrieve")\n'
        '  D1[("kb/refund-policy-2023")]\n'
        '  TL1{{"Tool crm_lookup"}}\n'
        '  E1>"TimeoutError: crm timed out"]\n'
        '  PV1{{"PromptVersion support-answer v2"}}\n'
        "  S1 -->|RETRIEVED rank 2| D1\n"
        "  S1 -->|CALLED| TL1\n"
        "  S1 -->|FAILED_WITH| E1\n"
        "  S1 -->|USED_PROMPT| PV1\n"
    )


def test_labels_drop_characters_that_break_mermaid_and_long_labels_are_cut() -> None:
    nodes = [
        _node(1, "Span", name='say "hi" (v2)\n<b>#1|x[y]{z};', span_id="a" * 16),
        _node(2, "ErrorSignature", name="TimeoutError: crm timed out after <n> ms"),
        _node(3, "Tool", name="t" * 60),
    ]

    assert render({"data": [{"n": nodes}]}).splitlines()[1:] == [
        '  S1("Span say hi v2 b 1 x y z")',
        '  E1>"TimeoutError: crm timed out after n ms"]',
        '  TL1{{"Tool ' + "t" * 40 + '..."}}',
    ]


def test_nodes_without_a_name_are_labelled_by_their_key() -> None:
    nodes = [
        _node(1, "Span", span_id="8422ad394de24370"),
        _node(2, "User", id="u-7"),
        _node(3, "Score", name="accuracy", string_value="partly"),
    ]

    assert render({"data": [{"n": nodes}]}).splitlines()[1:] == [
        '  S1("Span 8422ad39")',
        '  U1{{"User u-7"}}',
        '  SC1(["Score accuracy=partly"])',
    ]


def test_past_fifteen_nodes_the_rest_collapse_into_a_summary_and_the_culprit_stays() -> None:
    document = _node(100, "Document", id="kb/refund-policy-2023")
    rows = [
        {
            "s": _node(i, "Span", name=f"retrieve-{i}"),
            "r": _rel(1000 + i, i, "RETRIEVED", 100, rank=1),
            "d": document,
        }
        for i in range(1, 19)
    ]

    lines = render({"data": rows}, highlight=["kb/refund-policy-2023"]).splitlines()

    assert lines[:3] == [
        "flowchart LR",
        '  S1("Span retrieve-1")',
        '  D1[("kb/refund-policy-2023")]',
    ]
    assert lines[14:17] == [
        '  S13("Span retrieve-13")',
        '  X1["+5 more Spans"]',
        "  S1 -->|RETRIEVED rank 1| D1",
    ]
    assert lines[-3:] == [
        "  S13 -->|RETRIEVED rank 1| D1",
        "  X1 -.->|RETRIEVED| D1",
        "  style D1 fill:#fdd,stroke:#c00",
    ]
    assert len(lines) == 1 + 15 + 14 + 1


def test_rows_are_kept_whole_so_no_shown_trace_loses_its_score() -> None:
    rows = [
        {
            "sc": _node(i, "Score", name="user_feedback", value=0.0),
            "j": _rel(100 + i, i, "JUDGES", 50 + i),
            "t": _node(50 + i, "Trace", id=f"{i:032x}"),
        }
        for i in range(1, 11)
    ]

    lines = render({"data": rows}).splitlines()

    assert [line for line in lines if "-->" in line or "-.->" in line] == [
        *(f"  SC{i} -->|JUDGES| T{i}" for i in range(1, 7)),
        "  X1 -.->|JUDGES| X2",
    ]
    assert lines[13:15] == ['  X1["+4 more Scores"]', '  X2["+4 more Traces"]']


def test_a_tool_highlight_skips_spans_named_after_it_and_a_prompt_version_has_a_key() -> None:
    span = _node(101, "Span", name="search_kb", span_id="0a35c94e00000002")
    tool = _node(700, "Tool", name="search_kb")
    version = _node(908, "PromptVersion", prompt="support-answer", version="v2")
    row = {
        "c": [span, _rel(1, 101, "CALLED", 700), tool],
        "u": [_rel(2, 101, "USED_PROMPT", 908), version],
    }

    lines = render({"data": [row]}, highlight=["search_kb", "support-answer v2"]).splitlines()

    assert [line for line in lines if "style" in line] == [
        "  style TL1 fill:#fdd,stroke:#c00",
        "  style PV1 fill:#fdd,stroke:#c00",
    ]


def _run_script(stdin: str, *args: str, hash_seed: str = "0") -> str:
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), *args],
        input=stdin,
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "PYTHONHASHSEED": hash_seed},
    ).stdout


def test_the_script_reads_a_query_result_and_prints_a_mermaid_block_with_the_culprit() -> None:
    path = [TRACE, _rel(2, 0, "ROOT", 100), ROOT_SPAN]

    output = _run_script(
        json.dumps({"data": [{"p": path}]}), "--highlight", ROOT_SPAN["properties"]["span_id"]
    )

    assert output == (
        "```mermaid\n"
        "flowchart LR\n"
        '  T1["Trace 3752862b"]\n'
        '  S1("Span invoke_agent support_agent")\n'
        "  T1 -->|ROOT| S1\n"
        "  style S1 fill:#fdd,stroke:#c00\n"
        "```\n"
    )


@pytest.mark.integration
@pytest.mark.skipif(shutil.which("relate") is None, reason="relate CLI not on PATH")
def test_a_traces_span_tree_from_relate_renders_the_same_under_any_hash_seed(
    tmp_path: Path,
) -> None:
    store = tmp_path / "agent.rl"
    shutil.copy(ROOT / "sample/agent.rl", store)
    trace = "MATCH (t:Trace) WITH t ORDER BY t.id LIMIT 1 "

    def query(cypher: str) -> str:
        return subprocess.run(
            ["relate", "query", "-d", str(store), "--read-only", "--json", trace + cypher],
            capture_output=True,
            text=True,
            check=True,
        ).stdout

    spans = json.loads(query("MATCH (s:Span {trace_id: t.id}) RETURN count(s) AS n"))["data"]
    tree = query("MATCH p=(t)-[:ROOT]->(:Span)-[:CHILD*0..]->(:Span) RETURN p AS p")

    first, second = _run_script(tree, hash_seed="1"), _run_script(tree, hash_seed="2")

    assert first == second
    lines = first.splitlines()
    assert lines[:3] == ["```mermaid", "flowchart LR", lines[2]] and lines[2].startswith("  T1[")
    assert sum(1 for line in lines if line.startswith("  S") and '("Span ' in line) == spans[0]["n"]
    assert "  T1 -->|ROOT| S1" in lines
