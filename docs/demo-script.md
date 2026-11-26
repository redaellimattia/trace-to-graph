# Demo script (2 minutes)

The story from [design.md](design.md): the same question asked side by side, Langfuse's own MCP server on the left and trace-to-graph on the right. The rules allow at most 2 minutes. Record against the real project.

## Before recording

- The local Langfuse holding the Sample: `uv run python dev/platforms/roundtrip.py --keep`, keys from the environment ([dev/platforms/README.md](../dev/platforms/README.md)).
- The Langfuse pane: `PYTHONPATH=. uv run python dev/platforms/demo_langfuse_pane.py <empty folder>`, then start Claude Code with the command it prints. It gets every read-only tool of Langfuse's MCP server, including Langfuse's own skills, and no write tools. No key is written to a file.
- The trace-to-graph pane: `relate` on `PATH`, the extension installed (see the README), `claude --model sonnet` in `sample/`.
- Both panes: same model (Sonnet 5.5, as in the Benchmark), both workspaces already trusted, the same font size, a visible clock or timer per pane, and a browser ready for the report page.
- Rehearse once. Answers vary in wording between attempts; keep a good take.

## Script

| Time | Say | On screen |
|---|---|---|
| 0:00 to 0:10 | "Your support agent gives wrong refund answers. Users leave thumbs-down, and the trace UI shows one Trace at a time." | The Langfuse Traces table with thumbs-down Scores. |
| 0:10 to 0:25 | "One command turns the Export into a Relate graph, a single file." | `relate run trace-to-graph --file sample/roundtrips/langfuse/observations_v2.jsonl --scores sample/roundtrips/langfuse/scores_v3.jsonl -d demo.rl` and its summary: 100 Traces, 675 Spans, 86 Scores, 0 skipped. |
| 0:25 to 1:15 | "Same question, same model. Left: Langfuse's own MCP server. Right: the graph and our skill." | Split screen. Paste "Why are refund answers wrong?" into both panes at once. Right: the skill loads, `get_schema`, a Cookbook query through `read_cypher`, the answer, the report written and its page opening. Left: Langfuse's tools fetching Traces and observations. Do not speed up either side. |
| 1:15 to 1:35 | "The cause is one outdated Document shared by the bad Traces, and the agent shows its evidence." | The report page: `kb/refund-policy-2023`, 10 of its 12 Traces thumbs-down, 60 days against the current 30, the diagram with the Document in red, the Cypher it ran. |
| 1:35 to 1:50 | "That was one run. The Benchmark asked 53 questions, 3 times each, with no skill on either side: close accuracy, a quarter of the cost, 3 times faster." | The MCP rows of the results table in [benchmark.md](benchmark.md): $0.032 against $0.135 and 8.9 s against 27.0 s per question, then 96% against 92% with a caption: without three questions Langfuse's data cannot answer as defined, Langfuse 98%, Relate 96%. |
| 1:50 to 2:00 | "trace-to-graph: every Trace connected, so your coding agent can answer why." | The repository URL and `relate run trace-to-graph`. |

## Keeping the side by side honest

- When the right pane finishes, the left is usually still working. Show its state at that moment, then a caption with when and how it ended (its time and answer). If it gets the answer right, say so.
- The Benchmark figures and the take measure different things. The Benchmark compares graph access with Langfuse access, with no skill on either side. The take compares both products as shipped: our graph and skill against Langfuse's MCP server with its own skills. Say which one each number comes from.
- For this question the Benchmark found a wide gap. On `bug1-document` ("Which Document is behind the thumbs-down?"), over its 3 Trials, Relate through MCP averaged 9.1 s, $0.036 and 3.3 tool calls and got 3 of 3 right. Langfuse's MCP server averaged 63.8 s, $0.426 and 24.7 tool calls and got 2 of 3 right ([raw data](benchmark.md#raw-data): `fill-bug1-document.jsonl` and `full.jsonl`). It is among the graph's best cases; the overall table is the fair summary.
- The Sample is synthetic. Say it once.

## Fallback without a running Langfuse

No side by side. Keep 0:00 to 0:25 with `sample/traces.jsonl` and `sample/scores.json` shown as "the Export from your trace pipeline" and `relate run trace-to-graph --file sample/traces.jsonl --scores sample/scores.json -d demo.rl`. Run the trace-to-graph pane alone from 0:25 to 1:35, and keep the Benchmark table and the close.
