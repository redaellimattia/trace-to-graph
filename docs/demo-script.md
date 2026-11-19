# Demo script (about 3 minutes)

The story from [design.md](design.md). Steps marked **placeholder** need the Langfuse screenshots listed in [dev/platforms/README.md](../dev/platforms/README.md). Record against the real project.

Before recording: `relate` on `PATH`, extension installed (see the README), a terminal at readable font size, `sample/` open in `claude` with the workspace already trusted, an editor or GitHub tab ready for the report.

| Time | Say | On screen |
|---|---|---|
| 0:00 to 0:15 | "Your support agent gave wrong refund answers last week. Users are leaving thumbs-down, and you don't know why." | A Langfuse Trace list with thumbs-down Scores, from the local Langfuse that `dev/platforms/roundtrip.py --keep` leaves running with the Sample in it. Without it, use the fallback below. |
| 0:15 to 0:40 | "Export the Traces and Scores from Langfuse, then one command turns them into a graph." | The Export pulled through Langfuse's public API (`sample/roundtrips/langfuse/observations_v2.jsonl` and `scores_v3.jsonl`), then `relate run trace-to-graph --file sample/roundtrips/langfuse/observations_v2.jsonl --scores sample/roundtrips/langfuse/scores_v3.jsonl -d demo.rl`, and the summary: 100 Traces, 675 Spans, 86 Scores, 0 skipped. The agent then uses `sample/agent.rl`, built from the OTLP Sample, which is the same graph apart from what Langfuse loses on the way. |
| 0:40 to 1:50 | "Now ask your coding agent." | `claude` in `sample/`. Type: "Why are refund answers wrong?". Show it calling `get_schema`, then a Cookbook query via `read_cypher`. Narrate: thumbs-down Scores, back to the Traces they judge, to the Document those Traces retrieved. |
| 1:50 to 2:15 | "The cause is one outdated Document, shared across the bad Traces." | The agent's answer: `kb/refund-policy-2023`, 10 of its 12 Traces thumbs-down, 60 days against the current 30. |
| 2:15 to 2:30 | "It writes the evidence down as an Investigation Report." | The HTML page the agent opens for the report, showing the answer, the Evidence and the drawn Mermaid diagram. |
| 2:30 to 2:50 | "In Langfuse the same question means opening Traces one at a time." | Langfuse UI clicking through several Traces. **Placeholder** until the screenshots named in [benchmark.md](benchmark.md) are taken. |
| 2:50 to 3:00 | "Across 53 Benchmark questions, here is how graph access compares." | The results table from [benchmark.md](benchmark.md). Point at the MCP rows: Relate 96% against Langfuse 92%, $0.032 against $0.135 per question, 8.9 s against 27.0 s. Say that inside single Traces Langfuse did as well or better. |

## Fallback without a running Langfuse

Use the OTLP Sample in place of the Langfuse steps. Everything on screen is real.

1. 0:00 to 0:15: show `sample/traces.jsonl` and `sample/scores.json` as "the Export from your trace pipeline", and say the Sample is synthetic.
2. 0:15 to 0:40: run `relate run trace-to-graph --file sample/traces.jsonl --scores sample/scores.json -d sample/agent.rl` from a state where no agent holds the file, and show the summary.
3. Drop the Langfuse comparison (2:30 to 2:50) and keep the Benchmark table (2:50 to 3:00). Spend the time on a second question, for example "Which Prompt Version makes the agent loop on `search_kb`?".

## Notes

- Answers vary in wording between attempts. Rehearse once and keep a good take.
- Mermaid does not render in the terminal. The agent opens the report's HTML page; it needs a network connection for Mermaid.
- Keep the Langfuse comparison honest: it shows effort, not that Langfuse cannot answer. The Benchmark decides that.
