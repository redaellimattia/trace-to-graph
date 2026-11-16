---
status: accepted
---

# Ship as a stdlib-only Relate extension

trace-to-graph runs as `relate run trace-to-graph` rather than as its own CLI. Judges then install only the `relate` CLI, the tool sits next to Relate's own `git-to-graph` and `fs-to-graph`, and Relate owns the store while we only send Cypher over the extension's MCP stdio channel. Staying on the Python standard library keeps installation to "have `python3`", which is why Parquet input and in-process embedding models are ruled out. The M0 spike proved the extension path, so the standalone `uvx trace-to-graph` CLI writing through `relate-db` stays only a fallback.

## Consequences learned in the spike

- The generated Python client is stdlib-only and supports `batch_cypher` (up to 4096 statements per call).
- A `.rl` store is exclusive: no reader can open it while the extension writes, and no writer while a reader holds it. Ingest before an agent connects.
- Agents read it with `relate serve --mcp stdio --database PATH --read-only` or `relate query --read-only --json`.
