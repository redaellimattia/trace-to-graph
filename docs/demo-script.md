# Demo script (about 3 minutes)

The story from [design.md](design.md). Steps marked **placeholder** depend on work not built yet (milestones M5 to M7). Record against the real project; fill these in when they exist.

Before recording: `relate` on `PATH`, extension installed (see the README), a terminal at readable font size, `sample/` open in `claude` with the workspace already trusted, an editor or GitHub tab ready for the report.

| Time | Say | On screen |
|---|---|---|
| 0:00 to 0:15 | "Your support agent gave wrong refund answers last week. Users are leaving thumbs-down, and you don't know why." | A Langfuse Trace list with thumbs-down Scores. **Placeholder** until the Langfuse Adapter exists; fallback below. |
| 0:15 to 0:40 | "Export the Traces and Scores from Langfuse, then one command turns them into a graph." | Langfuse Export download, then `relate run trace-to-graph --file observations.jsonl --scores scores.json -d agent.rl`, and the ingestion summary. **Placeholder** (needs the Langfuse Adapter, M5). |
| 0:40 to 1:50 | "Now ask your coding agent." | `claude` in `sample/`. Type: "Why are refund answers wrong?". Show it calling `get_schema`, then a Cookbook query via `read_cypher`. Narrate: thumbs-down Scores, back to the Traces they judge, to the Document those Traces retrieved. |
| 1:50 to 2:15 | "The cause is one outdated Document, shared across the bad Traces." | The agent's answer: `kb/refund-policy-2023`, 10 of its 12 Traces thumbs-down, 60 days against the current 30. |
| 2:15 to 2:30 | "It writes the evidence down as an Investigation Report." | `sample/investigations/2026-11-16-wrong-refund-answers.md` open in an editor preview or on GitHub, showing the rendered Mermaid diagram. |
| 2:30 to 2:50 | "In Langfuse the same question means opening Traces one at a time." | Langfuse UI clicking through several Traces. **Placeholder** until the written comparison (M6) provides screenshots. |
| 2:50 to 3:00 | "Across 53 Benchmark questions, here is how graph access compares." | The results table from [benchmark.md](benchmark.md). Point at the MCP rows: Relate 96% against Langfuse 92%, $0.032 against $0.134 per question, 8.9 s against 26.8 s. Say that inside single Traces Langfuse did as well or better. |

## Fallback until the Langfuse Adapter exists

Use the OTLP Sample in place of the Langfuse steps. Everything on screen is real.

1. 0:00 to 0:15: show `sample/traces.jsonl` and `sample/scores.json` as "the Export from your trace pipeline", and say the Sample is synthetic.
2. 0:15 to 0:40: run `relate run trace-to-graph --file sample/traces.jsonl --scores sample/scores.json -d sample/agent.rl` from a state where no agent holds the file, and show the summary.
3. Drop the Langfuse comparison (2:30 to 2:50) and keep the Benchmark table (2:50 to 3:00). Spend the time on a second question, for example "Which Prompt Version makes the agent loop on `search_kb`?".

## Notes

- Answers vary in wording between attempts. Rehearse once and keep a good take.
- Mermaid does not render in the terminal. Open the report outside it.
- Keep the Langfuse comparison honest: it shows effort, not that Langfuse cannot answer. The Benchmark decides that.
