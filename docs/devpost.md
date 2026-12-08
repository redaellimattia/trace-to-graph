# Devpost draft

Project: trace-to-graph. Repository: [github.com/redaellimattia/trace-to-graph](https://github.com/redaellimattia/trace-to-graph). Submission: [devpost.com/software/trace-to-graph](https://devpost.com/software/trace-to-graph). Demo video: [youtube.com/watch?v=05WlfSyM7zA](https://www.youtube.com/watch?v=05WlfSyM7zA). Licence: Apache-2.0. The Sample is synthetic.

This is the source of the submitted text; the Devpost page is the version judges read.

## Tagline

Turn every agent Trace into one Relate graph, so your coding agent can find why your agent misbehaved, across all Traces instead of one at a time.

## Inspiration

Trace UIs show one Trace at a time. Debugging an agent usually needs a question across all of them: which Document do the thumbs-down Traces share, which Prompt Version makes a Tool loop, which Release routes a segment to an expensive Model. Those are paths through shared things, which is what a graph is for. Relate is a local, agent-native graph database, so a coding agent can query it directly.

## What it does

`relate run trace-to-graph --file <Export>` reads any OpenTelemetry Export using the OpenInference or OTel GenAI Conventions, plus native Langfuse, Phoenix and Braintrust Exports (OTLP collector files, Langfuse observation Exports, Phoenix span lists and `bt sync pull` rows, with an optional Scores file) and writes a single Relate `.rl` file. Recurring values (Tools, Models, Documents, Prompt Versions, Releases, Error Signatures and more) become Shared Entity nodes that connect Traces. A coding agent then queries the graph read-only through Relate's MCP server or the `relate` CLI, using the bundled `trace-forensics` skill and its Cookbook of reference queries, and writes an Investigation Report with the answer, the Cypher and a Mermaid diagram.

The `sample/` folder holds a synthetic support agent: 100 Traces, two Services using different Conventions, and five Planted Bugs with a known answer. `cd sample && claude` works with no setup beyond installing `relate` and the extension.

To check the answers without an agent or a Claude login, `python3 scripts/answer_planted_bugs.py` runs the Cookbook queries and prints all six suggested answers, the Schema Gap one included. Add `--mcp` to ask through `relate serve --mcp stdio --read-only`, the same server and `read_cypher` tool the coding agent uses.

A [static page](https://redaellimattia.github.io/trace-to-graph/) (GitHub Pages, no backend) rebuilds the same graph in the browser with Relate's WebAssembly build, runs the five Cookbook queries live, draws each Planted Bug's diagram and offers a Cypher box, so a judge can explore it without installing anything.

## How we built it

- A stdlib-only Python Relate extension (ADR-0001), so judges install only `relate` and Python 3.12 or newer. If `python3` is older, the extension finds `python3.12` or later by itself.
- Adapters turn each Export record into one platform-independent Span Record; the graph builder knows nothing about Source Platforms (ADR-0002).
- A Relate graph type with keys, and batched Cypher writes through the extension's MCP channel.
- A seeded generator on the OTel Python SDK writes the Sample and an Oracle, the record of what was planted. Cookbook queries are tested against the Oracle.
- Agent config for Claude Code as the reference agent; any MCP- or shell-capable agent works.
- The browser page rebuilds the graph by running the ingest's own Cypher statements in Relate's WebAssembly build in a Web Worker, because the wasm build cannot open a `.rl` file (ADR-0005). A test checks the rebuilt graph answers every Cookbook query exactly like the ingested one.

## Challenges

- Two Conventions (OpenInference and OTel GenAI) name the same things differently; one Tool must become one node.
- The `.rl` file has an exclusive lock, so ingest and agent sessions cannot overlap. We documented it rather than hide it.
- Making answers checkable: the Sample plants bugs with decoys and the Oracle computes answers without querying the graph.
- Agent terminals do not render Mermaid, so a script turns each report into an HTML page the agent opens in the browser. Report text quotes Trace content, so the page escapes all of it.

## Accomplishments

- A working path from Export to graph to an agent-written Investigation Report, verified from a fresh clone of the public repository with isolated Relate config, no Docker and no Source Platform account. The extension also installs from the v0.1.0 GitHub Release with `relate extension install trace-to-graph --github redaellimattia/trace-to-graph@v0.1.0`.
- Five Planted Bugs, each answered by a Cookbook query that matches the Oracle.
- Ingestion that reports skipped records and unmapped attribute keys instead of failing quietly.
- Round Trips through a real local Langfuse and Phoenix: the Sample sent in and exported back builds the same graph as the OTLP Sample, apart from what each platform loses on the way, and equivalence tests check it.

## What we learned

- Relate extensions are a small surface: a manifest, an executable and batched Cypher.
- Promoting recurring values to nodes is what turns a Trace store into something you can ask "why" of.
- Telling an agent when to say "the graph cannot answer" (a Schema Gap) matters as much as the queries.
- Measuring against the incumbent pays off: the Benchmark found three Schema Gaps in our own graph (a Document retrieved at two ranks, the number in an error message, and which attribute named a Tool), and fixing them took R1 from 96% to 99% in a full re-run.

## What's next

- **Built (M5):** Langfuse Adapter, Scores and Persons from a real Source Platform's Export, Round Trips through Langfuse and Phoenix with equivalence tests.
- **Built (M6, M7):** a Benchmark of 53 questions, 3 Trials each, Claude Code with Sonnet 5.5, scored exactly against the generator's records ([docs/benchmark.md](https://github.com/redaellimattia/trace-to-graph/blob/main/docs/benchmark.md)):

  | System | Accuracy | Without 3 questions Langfuse lacks the data for | Cost per question | Time per question |
  |---|---|---|---|---|
  | Relate through MCP | 96% (99% after fixing three Schema Gaps) | 96% (99% after the fix) | $0.032 | 8.9 s |
  | Langfuse's MCP server | 92% | 98% | $0.135 | 27.0 s |
  | Relate CLI, sandboxed shell | 96% (100% after the fix) | 96% (100% after the fix) | $0.049 | 21.3 s |
  | Langfuse CLI, sandboxed shell | 89% | 95% | $0.070 | 34.2 s |

  Through MCP, Relate matched Langfuse's own MCP server on accuracy (96% against 92%) at a quarter of the cost per question, and was 3 times faster. Most of the accuracy gap is three questions Langfuse's copy of the Sample cannot answer as defined ([where the gap comes from](https://github.com/redaellimattia/trace-to-graph/blob/main/docs/benchmark.md#where-the-accuracy-gap-comes-from)). Langfuse did as well or better inside single Traces. Re-run together on the fixed graph, Relate through MCP got 100% against 92% for Langfuse's MCP server, or 100% against 97% without the three questions, at the same costs and times.
- **Built (M8):** a Braintrust Adapter for `bt sync pull` rows, tested on fixtures; no Round Trip yet. A deterministic Mermaid renderer, so an Investigation Report's diagram can be redrawn exactly from its query, and an HTML view the agent opens after writing each report. The Sample's graph in the browser with Relate WebAssembly.
- **Stretch (M8):** `--embed` vectors, datasets and experiments, a conventions metagraph.

## Judging criteria

Weights are from the hackathon rules.

| Criterion | How the project answers it |
|---|---|
| Creativity (10) | "OTLP into a graph" has prior art (below); we do not claim novelty there. The angle is agent-first forensics with a skill, Cookbook and checkable Planted Bugs, measured against the incumbent trace platform. |
| Usefulness (20) | One user (an agent developer debugging locally) and one problem (why, across Traces). The Benchmark measures it: through MCP, Relate matched Langfuse's MCP server on accuracy at a quarter of the cost and 3 times the speed. |
| Functionality (25) | End to end today: OTLP in both Conventions, Scores sidecar, five Planted Bugs answered correctly, agent skill and example report. Langfuse and Phoenix Exports ingest with equivalence tests; Braintrust Exports ingest with fixture tests, without a Round Trip. A fresh-clone check of the setup steps from the public repository, a no-login script that prints every answer through the CLI or MCP, and an install from the v0.1.0 GitHub Release. |
| Documentation (15) | README setup without Docker, committed Sample and prebuilt graph, Investigation Reports with a Mermaid diagram, opened as an HTML page, the graph explorable in the browser with nothing installed, design doc, ADRs and a glossary. |
| Relate and connected context (30) | Shared Entities connect Traces across Services and Conventions; a typed graph with keys; a full-text index; ships as a Relate extension; agents use Relate's MCP server and CLI read-only; the same graph runs in the browser on Relate's WebAssembly build. |

## Prior art

- [decision-graph/otel-to-neo4j](https://github.com/decision-graph/otel-to-neo4j): loads OpenTelemetry agent traces into Neo4j for Cypher analysis.
- [jexp/relate-ideas, agent-trace-warehouse](https://github.com/jexp/relate-ideas/blob/main/Project/agent-trace-warehouse.md): the idea of agent spans, tools and prompts as a graph in Relate.
- [relatedb/relate](https://github.com/relatedb/relate): lists the first-party `git-to-graph` and `fs-to-graph` extensions, which this project follows as a pattern.

## Built with

- **Relate:** single-file store, an extension run by `relate run`, a graph type with keys, a full-text index, the MCP server and `relate query --json` (read-only), the `relate-db` Python library in tests, and the WebAssembly build `@relate/relate-wasm` (in memory, in a Web Worker) for the browser page.
- **Third-party tools:** Python (standard library), OpenTelemetry Python SDK (generator only), Langfuse, Phoenix and an OTel Collector in Docker (Round Trips and the Benchmark only), uv, pytest, ruff, pyright. Mermaid (report pages and the browser page) and Relate's WebAssembly build (browser page) load from jsDelivr.
- **AI tools:** Claude Code wrote most of the code, tests and docs, directed and reviewed by the maintainer. Claude Code with Sonnet 5.5 is also the coding agent in the Sample, the demo video and the Benchmark.
- **Reused code:** none; the project was started on 2026-11-16.
