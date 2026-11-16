---
status: proposed
---

# Ship as a stdlib-only Relate extension

trace-to-graph runs as `relate run trace-to-graph` rather than as its own CLI. Judges then install only the `relate` CLI, the tool sits next to Relate's own `git-to-graph` and `fs-to-graph`, and Relate owns the store while we only send Cypher over the extension's MCP stdio channel. Staying on the Python standard library keeps installation to "have `python3`", which is why Parquet input and in-process embedding models are ruled out. It stays `proposed` until the M0 spike proves the extension path. If that spike fails, the fallback is a standalone `uvx trace-to-graph` CLI that writes through `relate-db`.
