# Trace forensics sample

`agent.rl` is a read-only graph of AI agent Traces. Investigate it by following
`.claude/skills/trace-forensics/SKILL.md`; the skill works with any coding agent.

- MCP: `relate serve --mcp stdio --database agent.rl --read-only` (tools `get_schema`, `read_cypher`), started from this folder.
- CLI: `relate query -d agent.rl --read-only --json "<cypher>"`.
- Write each Investigation Report to `investigations/<date>-<slug>.md`.
