# trace-to-graph: design

Agreed design for the [Relate hackathon](https://relate.devpost.com/) entry (deadline 2026-12-11). Terms are defined in [GLOSSARY.md](../GLOSSARY.md); decisions that are hard to reverse are in [docs/adr/](adr/).

## Pitch

Give your coding agent a connected graph of every Trace your agent produced, so it can answer *why* something went wrong, which trace UIs can't. The graph is the product. The Benchmark against Langfuse is supporting evidence.

**Primary user:** an agent developer debugging their own agent, locally, from a coding agent.

**Which coding agent:** any agent that speaks MCP or can run a shell command works, such as Claude Code, Codex, Cursor, Goose or opencode. Claude Code is the reference agent: the Sample's configuration, the demo and the Benchmark use it.

**Goals:** place in the hackathon, and learn Relate properly. A real user must never hit anything faked for the demo.

**Not in scope for the hackathon:** embedding the graph inside an agent so it can query its own past Traces at runtime. The core stays a plain library so this remains possible.

## Judging criteria and what they imply

| Criterion | Points | Consequence for the design |
|---|---|---|
| Relate and connected context | 30 | Shared Entities connect Traces; ships as a Relate extension; a judge can run it in minutes |
| Functionality and completeness | 25 | The core path works end to end before any breadth is added |
| Usefulness | 20 | One named user, one concrete problem, the Benchmark as evidence |
| Documentation and reproducibility | 15 | No-Docker quickstart; the Sample and the prebuilt graph are committed |
| Creativity | 10 | Prior art exists for "OTLP into a graph"; we don't chase novelty |

## Architecture

```
Export file ──► Adapter ──► Span Records ──► graph builder ──► Cypher batches ──► Relate store (.rl)
                                                                                       │
                                           coding agent ◄── relate serve --mcp / relate CLI
```

- **Input is an Export file, never a live stream.** JSON and JSONL only. See [ADR-0002](adr/0002-exports-in-span-records-out.md).
- **Every Adapter produces Span Records.** The graph builder knows nothing about Source Platforms or Conventions.
- **Packaged as a Relate extension:** `relate run trace-to-graph --file <export> -d agent.rl`. It's stdlib-only Python, and Relate owns the store. See [ADR-0001](adr/0001-relate-extension-stdlib-only.md).
- **Output is a single `.rl` file.** No live receiver, no directory store.

### Adapters

| Adapter | Formats accepted | Milestone |
|---|---|---|
| OTLP | Collector `file` exporter (enveloped `resourceSpans`), Phoenix `spans/otlpv1` (flat list); OpenInference and OTel GenAI Conventions | M1 |
| Langfuse | `observations_v2` plus `scores`, as JSON or JSONL from the UI, API v2 or blob export | M5 |
| Braintrust | Span rows from `bt sync pull` (JSONL), a JSON array or a `bt sql --json` page | M8 |

**Scores:** OTLP has no standard field for Scores, and platforms keep them separately. An OTLP Export can come with an optional Scores sidecar file (`--scores`), in the same record shape as Langfuse's score Export. The Langfuse Adapter reads its real scores file the same way.

LangSmith (Parquet only) and Arize AX (flat dataframe) are listed as future work. Claude Code's own OTel traces are out of scope for now.

### Graph model

**Rule:** a value becomes a Shared Entity node when it recurs across Traces and someone would ask "which Traces share X?" or "group by X". Everything else stays a property: timings, token counts, cost, status, input and output text. See [ADR-0003](adr/0003-shared-values-become-nodes.md).

The starting set has 18 labels, all declared in a Relate graph type with keys:

| Group | Labels |
|---|---|
| Structure | `Trace`, `Span` |
| Who | `User`, `Session`, `Person` |
| Ran on | `Model`, `Provider`, `Agent`, `Service`, `Environment`, `Release` |
| Used | `Tool`, `Prompt`, `PromptVersion`, `Document` |
| Outcome | `Score`, `ErrorSignature`, `Tag` |

Initial relationships, refined in M1:

```
(Trace)-[:ROOT]->(Span)-[:CHILD]->(Span)          (Span)-[:IN_TRACE]->(Trace)
(Trace)-[:IN_SESSION]->(Session)                  (Trace)-[:FOR_USER]->(User)
(Trace)-[:FROM_SERVICE]->(Service)                (Trace)-[:IN_ENVIRONMENT]->(Environment)
(Trace)-[:ON_RELEASE]->(Release)                  (Trace)-[:TAGGED]->(Tag)
(Span)-[:BY_AGENT]->(Agent)                       (Span)-[:CALLED]->(Tool)
(Span)-[:USED_MODEL]->(Model)-[:FROM_PROVIDER]->(Provider)
(Span)-[:USED_PROMPT]->(PromptVersion)-[:VERSION_OF]->(Prompt)
(Span)-[:RETRIEVED {rank}]->(Document)            (Span)-[:FAILED_WITH]->(ErrorSignature)
(Score)-[:JUDGES]->(Trace|Span)                   (Score)-[:GIVEN_BY]->(Person)
```

- **Missing data:** an Adapter emits only what its format carries. A missing value creates no node.
- **Ranks and raw errors:** a Span has one `RETRIEVED` edge per rank, so a Document returned twice keeps both ranks. A failed Span keeps its raw error message; its Error Signature stays normalised.
- **Tool attribute:** `CALLED` records the attribute key that named the Tool, so a Service's Convention stays visible. `gen_ai.tool.name` wins over `tool.name` when a platform adds the second.
- **Privacy:** `--hash-user-ids` replaces User ids with a stable hash before anything is written. An optional salt comes only from the `TRACE_TO_GRAPH_USER_ID_SALT` environment variable.
- **Schema Gaps:** a Benchmark question the graph can't answer is a Schema Gap. It gets logged, and fixed by adding a node or relationship plus a Cookbook query.

### Search

- **Full-text:** a full-text index over Span input and output text, in the core.
- **Vectors (later):** an optional `--embed` that calls any OpenAI-compatible embeddings endpoint, with local Ollama documented as the default. It uses stdlib HTTP, so the extension stays dependency-free.
- **How vectors are queried:** only as "similar to this node". Relate has no built-in embedding function, so a free-text query vector would need an extra tool next to Relate's MCP server.

## Querying from a coding agent

Nothing below depends on one agent. Claude Code is used for the Sample configuration because it's the reference agent; other agents need only their own MCP config or shell permission.

- **Two first-class paths:**
  - Relate's MCP server: `relate serve --mcp stdio --database agent.rl --read-only`, which exposes `get_schema` and `read_cypher`.
  - The `relate` CLI over Bash, read-only with JSON output.
- **`sample/` works with no setup.** It contains `.mcp.json`, `.claude/settings.json` (allowing only read-only `relate query` on `agent.rl`) and the `trace-forensics` skill. A judge runs `cd sample && claude`.
- **The `trace-forensics` skill holds:** the graph model, the Cookbook, and how to write an Investigation Report. It complements Relate's own generic Cypher skill.
- **Investigation Reports** go to `investigations/<date>-<slug>.md`. Each has the answer, the Cypher used, and a Mermaid diagram. Claude Code's terminal doesn't render Mermaid, so reports are opened in an editor preview or on GitHub.

## Sample and Planted Bugs

- **Generator:**
  - Built on the OTel Python SDK, with explicit timestamps and a fixed seed.
  - Text is templated, never written by an LLM.
  - It writes collector-format OTLP JSON and can send the same spans to a local Source Platform for Round Trips.
- **The observed agent:** a customer-support agent with tools `search_kb`, `crm_lookup`, `track_shipment`, `issue_refund` (OpenInference Service only) and `send_receipt_sms` (OTel GenAI Service only), plus a retriever. It runs as two Services: one instrumented with OpenInference, one with OTel GenAI. That gives about 100 Traces over 7 simulated days, with Planted Bugs overlapping so queries have to tell them apart:

| # | Planted Bug | Relate strength it shows |
|---|---|---|
| 1 | The outdated document `kb/refund-policy-2023` is retrieved, and those Traces get thumbs-down Scores | Path from a bad answer back to the shared Document that caused it |
| 2 | Prompt Version v2 makes `search_kb` loop 4 or more times | Pattern matching plus prompt lineage |
| 3 | A `crm_lookup` timeout causes retries and fallbacks that inflate cost | Cost summed over a subtree, grouping by Error Signature |
| 4 | From one Release onward, in one Environment, a routing bug sends the `plan:enterprise` segment (a Tag on Traces) to the expensive Model; decoys use it elsewhere | Aggregation over Shared Entities |
| 5 | The same Tool is reported under both Conventions | One node across two SDKs |

The Planted Bugs also use `Release`, `Environment` and `Agent`, so every Shared Entity label appears in the Sample. The **Oracle** is the generator's own record of what it planted. See [ADR-0004](adr/0004-benchmark-validity.md).

## Testing

Tests check public behaviour only. The Span Record stays internal, so it can be refactored without breaking tests.

1. **Main seam: Export in, graph out.** Give an Export to the ingestion entry point, writing into an in-memory `relate-db`, then check the graph with Cypher. Written test-first. It covers:
   - every Adapter and Convention, with one small fixture per format;
   - **equivalence (M5):** the Sample as OTLP, as a Langfuse Round Trip and as a Phoenix Round Trip gives the same graph;
   - **Cookbook against Oracle:** every Cookbook query returns the Oracle's answer on the Sample.

   A lower-level test is added only when a format edge case can't be seen through the graph.
2. **Extension smoke test:** the real `relate run trace-to-graph` on a small Export. It needs the `relate` CLI and is marked as an integration test.
3. **Benchmark seam:** a question and a System in, a scored Trial out. A fake `claude` executable checks the isolation setup and returns canned output, so tests make no API calls.

## Benchmark

- **Stage 1 (M6):** about 50 questions.
  - 25 on Planted Bugs.
  - 15 inside single Traces (lookups, timings, paths).
  - 10 aggregates where ClickHouse is expected to tie or win.
  - Published as a written comparison: what each question takes in Langfuse compared with Cypher, with screenshots.
- **Stage 2 (M7):** the same questions, measured. Results and the written comparison are in [benchmark.md](benchmark.md).

| System | Store and tools |
|---|---|
| R1 | Relate through MCP |
| R1-sh | Relate's CLI in a sandboxed full shell (pipes, `jq`, `python3`); headline CLI System |
| R1-cli | Single-command variant of R1-sh: Bash limited to read-only `relate query` on the store |
| L1 | Langfuse's native MCP server (`/api/public/mcp`), read-only tools only |
| L2-sh | Langfuse's official CLI (`@langfuse/cli`, pinned) in a sandboxed full shell; headline CLI System |
| L2 | Single-command variant of L2-sh: Bash limited to the CLI's `api` prefix, write actions denied |
| L3 (optional) | Langfuse's ClickHouse through read-only SQL; self-hosted only, not part of the default matrix because a coding agent has no such access by default |
| R2 (after `--embed`) | Relate through MCP, with vectors |

- **Trials:** 3 per System per question.
- **Isolation:** each Trial is a headless `claude -p` started in an empty folder, with only that System's MCP server, its one Bash command prefix or (R1-sh, L2-sh) Bash inside Claude Code's sandbox, and no other tools. The sandbox hides the repo, the home directory and other Trials' folders, writes only in the Trial folder, and gives R1-sh no network and L2-sh only the local Langfuse. Single-command Bash systems still allow Claude Code's harmless built-in commands (`echo`, `pwd`, `ls` of the empty folder) next to the allowed prefix.
- **Scoring:** each question asks for a structured final answer, compared exactly with the Oracle. No LLM judge.
- **Model:** a cheaper model during development; the final model only for the published table.
- **Similarity questions:** marked n/a for every System except R2.

## Repository layout

| Path | Contents | Needed for |
|---|---|---|
| `src/` | Adapters, Convention mapping, graph builder, extension entry point | Everything |
| `sample/` | Exports, prebuilt `agent.rl`, coding-agent config (Claude Code as reference), `trace-forensics` skill | Using trace-to-graph and trying the Sample |
| `generator/` | Sample generator and Oracle | Rebuilding the Sample |
| `bench/` | Questions, Trial runner, published results | Rerunning the Benchmark |
| `dev/platforms/` | OTel Collector, Phoenix, pinned download of Langfuse's official compose file | Round Trips and the Langfuse side of the Benchmark (Docker) |

**Secrets:** keys come from environment variables only. The repository never contains `.env` files.

**Stack:** Python 3.12, `uv` for development, `pytest`, `ruff`, Apache-2.0.

## Milestones

Each milestone is one PR into `main`, and `main` always has a working state.

| | Milestone | Done when |
|---|---|---|
| M0 | Spike | Confirm a Python extension runs under `relate run`; Claude Code queries the store through MCP and through the CLI; read-only access works; two readers can open one `.rl` together. If the extension path fails, ADR-0001 is reopened. |
| M1 | Core | Span Record, OTLP Adapter (both Conventions), graph builder, graph type, extension. Adapter and graph tests pass. |
| M2 | Sample | Generator with the five Planted Bugs, the Oracle, committed OTLP Sample and `agent.rl` |
| M3 | Agent path | `sample/` config, the `trace-forensics` skill and Cookbook, Investigation Reports with Mermaid. Cookbook tests pass. |
| M4 | Submittable | README quickstart, Devpost draft |
| M5 | Langfuse | Langfuse Adapter, Score and Person nodes, Round Trips through Langfuse and Phoenix, equivalence tests |
| M6 | Benchmark stage 1 | Written comparison over about 50 questions |
| M7 | Benchmark stage 2 | Trial runner, results for R1, R1-sh, R1-cli, L1, L2-sh, L2 |
| M8 | Stretch | `--embed` and R2, Braintrust Adapter, datasets and experiments, conventions metagraph, deterministic Mermaid renderer |

## Demo story (about 3 minutes)

1. "Your support agent gave wrong refund answers last week."
2. Export from Langfuse, then one `relate run trace-to-graph` command.
3. In `claude`: "Why are refund answers wrong?"
4. Claude follows the path from the thumbs-down Scores to the one outdated Document shared across many Traces, and writes an Investigation Report with Mermaid.
5. The same question in Langfuse: clicking through Traces one at a time.
6. The Benchmark table.

## Stretch and follow-ups

- **Conventions metagraph:** the attribute mappings stored as graph data, to answer "which attributes in my Export went unmapped?". RDF and Relate's preview ontology procedures stay out.
- **Datasets and experiments:** `Experiment`, `Dataset` and `DatasetItem` nodes, starting from Langfuse dataset runs.
- **Embedded agent:** an agent that keeps its own graph and queries its past Traces at runtime.
