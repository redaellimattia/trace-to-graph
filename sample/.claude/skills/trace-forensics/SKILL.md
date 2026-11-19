---
name: trace-forensics
description: Investigate why an AI agent misbehaved by querying its Traces as a graph in Relate (agent.rl), then write an Investigation Report with the answer, the Cypher, and a Mermaid diagram. Use for questions about bad answers, thumbs-down feedback, retrieved Documents, Tools, Prompt versions, errors, cost or latency in the agent's Traces.
---

# Trace forensics

The folder holds `agent.rl`, a Relate graph built from an agent's Traces. Answer questions by querying it, never by guessing. For general Cypher and CLI help, use Relate's own `relate` skill (`relate skill install`) or `relate query --help`.

## Access: read-only, from this folder

Run everything from the folder that contains `agent.rl`. Never write to the graph.

- **MCP** (preferred when the tools exist): `get_schema` for the live schema, `read_cypher` for queries. Server command: `relate serve --mcp stdio --database agent.rl --read-only`.
- **CLI** (when there are no MCP tools): `relate query -d agent.rl --read-only --json "<cypher>"`. To run a file: `relate query -d agent.rl --read-only --json < cookbook/<file>.cypher` (path relative to this skill). Bind parameters with `--param name=value`.
- `LIMIT` exploratory queries. In Relate every `RETURN` expression needs `AS` (`count(*) AS n`).
- `agent.rl` is a single file with an exclusive lock: ingest cannot write while any agent holds it open, and readers fail with `storage locked` while ingest runs. Close agent sessions before re-ingesting.

## Graph model

Keys are in brackets. Run `get_schema` (or `CALL db.schema.visualization()`) if in doubt; it is the source of truth.

**Nodes and properties**
- `Trace` [id]
- `Span` [trace_id, span_id]: name, kind (`AGENT`, `LLM`, `TOOL`, `RETRIEVER`, ...), start_time, end_time (ISO strings), duration_ms, status, input, output (text), input_tokens, output_tokens, cost, error_message (the raw message of a failed Span)
- `Document` [id]: content
- `Score` [id]: name, value (FLOAT), string_value, data_type, source, comment, timestamp. A thumbs-down is `name = 'user_feedback'` with `value = 0`.
- `ErrorSignature` [name]: kind, message
- `PromptVersion` [prompt, version], `Prompt` [name]
- Shared entities keyed by name or id: `Tool`, `Model`, `Provider`, `User`, `Session`, `Service`, `Environment`, `Release`, `Agent`, `Tag`, `Person`

**Relationships**
- `(Trace)-[:ROOT]->(Span)`, `(Span)-[:CHILD]->(Span)`
- `(Score)-[:JUDGES]->(Trace|Span)`, `(Score)-[:GIVEN_BY]->(Person)`
- `(Span)-[:RETRIEVED {rank, score}]->(Document)`: one edge per rank, so a Document returned twice has two
- `(Span)-[:CALLED {attribute}]->(Tool)`: `attribute` is the key that named the Tool (`tool.name` or `gen_ai.tool.name`)
- `(Span)-[:USED_MODEL]->(Model)`, `(Model)-[:FROM_PROVIDER]->(Provider)`
- `(Span)-[:BY_AGENT]->(Agent)`, `(Span)-[:FAILED_WITH]->(ErrorSignature)`
- `(Span)-[:USED_PROMPT]->(PromptVersion)-[:VERSION_OF]->(Prompt)`
- `(Trace)-[:FOR_USER]->(User)`, `-[:IN_SESSION]->(Session)`, `-[:FROM_SERVICE]->(Service)`, `-[:IN_ENVIRONMENT]->(Environment)`, `-[:ON_RELEASE]->(Release)`, `-[:TAGGED]->(Tag)`

Walk from a Span up to its Trace with `(t:Trace)-[:ROOT]->(:Span)-[:CHILD*0..]->(s:Span)`. To count or collect a Trace's Spans, match `(s:Span {trace_id: t.id})` instead: a Span whose parent is missing from the Export is not reachable through `CHILD`.

**Text search.** Full-text index `span_text` over `Span.input` and `Span.output`:
`MATCH (s:Span) SEARCH s IN (FULLTEXT INDEX span_text FOR 'refund' LIMIT 10) SCORE AS relevance RETURN s.name, relevance`.
The searched `MATCH` must be a single node pattern; join to other nodes in a later `MATCH`.

## Cookbook

`cookbook/` (next to this file) holds one `.cypher` file per kind of question; the file name says which. List the directory first, read the best match, run it, and adapt it (thresholds, names) when the question differs. Prefer a Cookbook query over writing from scratch. Report the Cypher you actually ran.

## Investigation procedure

1. Restate the question in graph terms (which nodes, which relationship).
2. Check the Cookbook, then query. Confirm a suspected cause with a second query (rates and counts, not one example).
3. If the graph cannot answer, report a Schema Gap (below) instead of continuing.
4. Write the Investigation Report.
5. Render it as a page and open it: `python3 .claude/skills/trace-forensics/scripts/render_report.py investigations/<date>-<slug>.md --open`. Give the user the path it prints.

## Schema Gap rule

If the answer needs data the graph does not model, say so. Name the missing node or relationship in the model above's style (for example, "no `Payment` node, no `(Trace)-[:CHARGED]->(Payment)`", or "no network latency property on `CALLED`; only `Span.duration_ms`"). Never infer an answer from nearby data, and never invent values. You may add what the graph does show that is related, labelled as such. Still write a short report with the gap in place of the answer.

## Investigation Report

Write `investigations/<date>-<slug>.md` (date `YYYY-MM-DD` from the system date, slug in kebab-case). Sections, in order:

1. `# <question>`
2. `## Answer`: two to five sentences. Name the cause and the affected Traces by count and id.
3. `## Evidence`: the figures that support it (counts, rates, a table of top rows).
4. `## Diagram`: one Mermaid block.
5. `## Cypher`: every query that supports the answer, each in a `cypher` block with a one-line purpose.
6. `## Schema Gaps`: only when something was missing.

### Mermaid conventions (must render on GitHub)

Render the diagram from one query and paste the block it prints:
`relate query -d agent.rl --read-only --json "<cypher>" | python3 .claude/skills/trace-forensics/scripts/render_mermaid.py --highlight <culprit id or name>`.
A Span is highlighted by its `span_id`, a PromptVersion as `<prompt> <version>` (`support-answer v2`).
Return whole paths (`MATCH p = ... RETURN p AS p`, plus any Score with its `JUDGES` edge): each row is one example, the renderer keeps whole rows up to 15 nodes and summarises the rest. List that query under `## Cypher`. Draw by hand with the conventions below when no single query returns the picture.

- First line `flowchart LR`. One diagram, at most 15 nodes. Past the limit, show a few examples plus a summary node such as `X["+7 more Traces"]`.
- Short ids (`T1`, `S1`, `D1`, `SC1`); the real id goes in the label, truncated to 8 characters. Always quote labels: `T1["Trace 0a35c94e"]`.
- Shape per label: Trace `["..."]` rectangle, Span `("...")` rounded, Score `(["..."])` stadium, Document `[("...")]` cylinder, Tool and other shared entities `{{"..."}}` hexagon, ErrorSignature `>"..."]`.
- Edge label is the relationship type, direction as stored: `SC1 -->|JUDGES| T1`. Show only Spans on the path that matter and collapse chains with `CHILD` to one hop.
- No parentheses, quotes or newlines inside labels beyond the wrapping quotes; put prose in the text, not the diagram.
- Highlight the culprit with `style D1 fill:#fdd,stroke:#c00`.

Example:

```mermaid
flowchart LR
  SC1(["Score user_feedback=0"]) -->|JUDGES| T1["Trace 0a35c94e"]
  T1 -->|ROOT| S1("Span support_agent")
  S1 -->|CHILD| S2("Span retrieve")
  S2 -->|RETRIEVED| D1[("kb/refund-policy-2023")]
  style D1 fill:#fdd,stroke:#c00
```
