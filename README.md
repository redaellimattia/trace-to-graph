# trace-to-graph

Turn exported agent Traces into one connected graph, so your coding agent can answer *why* an agent misbehaved across every Trace, not one at a time.

Built for the [Relate hackathon](https://relate.devpost.com/). It ships as a [Relate](https://github.com/relatedb/relate) extension: `relate run trace-to-graph` reads any OpenTelemetry Export using the OpenInference or OTel GenAI Conventions, plus native Langfuse, Phoenix and Braintrust Exports, and writes a single `.rl` graph file. The sample data is synthetic.

![The browser page answering Planted Bug 1: the Cookbook query's live result and the diagram from thumbs-down Scores to the outdated refund Document](docs/images/hero.png)

**Try it without installing anything:** [the Sample's graph in your browser](https://redaellimattia.github.io/trace-to-graph/), rebuilt by Relate's WebAssembly build, with the five Planted Bugs answered live and a Cypher box. To serve it yourself, see [The browser page](#the-browser-page).

**Try it in a minute, without a login:** with the `relate` CLI installed ([step 1 below](#setup-and-run)), run this from a clone. It builds the graph into a scratch file and answers the six [suggested questions](#suggested-questions-and-expected-answers): five with their Cookbook queries, and the Schema Gap one by showing the graph has no `Payment` label:

```bash
python3 scripts/build_extension.py && relate extension install trace-to-graph --from dist/trace-to-graph
out=$(mktemp -d)
relate run trace-to-graph --file sample/traces.jsonl --scores sample/scores.json -d "$out/agent.rl"
python3 scripts/answer_planted_bugs.py "$out/agent.rl"
```

Asked "why are refund answers wrong?" in `sample/`, Claude Code queries the graph and answers:

![Claude Code's answer: the outdated kb/refund-policy-2023 Document, ranked first in 12 Traces, 10 of them thumbs-down, with the Fix and the Gaps the graph cannot answer](docs/images/agent-answer.png)

**Demo video (1:47):** [youtube.com/watch?v=05WlfSyM7zA](https://www.youtube.com/watch?v=05WlfSyM7zA). **Devpost:** [devpost.com/software/trace-to-graph](https://devpost.com/software/trace-to-graph).

## Use case

You build an AI agent and watch it through a trace UI such as Langfuse or Phoenix. Those UIs show one Trace at a time. "Why are refund answers wrong?" needs a path from many thumbs-down Scores back to the one Document that caused them, and clicking through Traces does not find it.

This is for an agent developer debugging their own agent, locally, from a coding agent. The graph links every Trace through Shared Entities (Documents, Prompt Versions, Tools, Models, Releases, Error Signatures), so a graph query follows the path in one step.

Terms such as Trace, Span, Export, Adapter and Shared Entity are defined in [GLOSSARY.md](GLOSSARY.md). The design is in [docs/design.md](docs/design.md).

## How it uses Relate

- **Mode: single file.** `relate run trace-to-graph` writes one `.rl` file. The Sample's is [`sample/agent.rl`](sample/agent.rl).
- **Why this mode:** an Export is a snapshot, so its graph is built once and then only read. One file can sit next to the Export, be copied or committed, be handed to a coding agent, and be deleted when the investigation is over. An in-memory graph would be gone when ingest exits, before the agent opens it. A directory store lets readers in while a writer works, which a snapshot does not need. The price is the file's exclusive lock: close agent sessions before re-ingesting.
- **What the graph models:** every Trace as a tree of Spans, plus one node per value that recurs across Traces (Document, Prompt Version, Tool, Model, Release, Error Signature, User and more). "Which Document do the thumbs-down Traces share?" becomes one path query. See [Graph model](#graph-model).
- **Relate features used:** a Relate extension run by `relate run`, a graph type with keys, a full-text index, and Relate's MCP server and `relate query --json`, both read-only, for the coding agent. Tests use the `relate-db` Python library in memory. The [browser page](#the-browser-page) runs Relate's WebAssembly build in memory.

## Where the data lives

| Path | Contents |
|---|---|
| [`sample/agent.rl`](sample/agent.rl) | The persistent Relate store: the Sample's graph, prebuilt |
| [`sample/traces.jsonl`](sample/traces.jsonl), [`sample/scores.json`](sample/scores.json) | The Export and Scores it is built from |
| `sample/investigations/` | Where the coding agent writes its Investigation Reports; empty in the repository |
| [`site/graph.json`](site/graph.json) | The Cypher statements ingest writes for the Sample, which the browser page runs to rebuild the graph in memory |

Inspect the store without a coding agent:

```bash
cd sample && relate query -d agent.rl --read-only "MATCH (t:Trace) RETURN count(t) AS traces"
```

## Setup and run

You need Python 3.12 or newer, `git`, and a coding agent. If your `python3` is older, the extension finds `python3.12` or later by itself. No Docker, no Source Platform account and no API key beyond your coding agent's own. The extension uses only the Python standard library, so building it needs no `uv` and no `pip`.

These steps use a clone of this repository.

```bash
# 1. Install the relate CLI (read the script first if you prefer)
curl -sSfL https://relatedb.ai/install.sh | bash
export PATH="$HOME/.local/bin:$PATH"

# 2. Build and install the extension from this clone
python3 scripts/build_extension.py
relate extension install trace-to-graph --from dist/trace-to-graph

# 3. Open your coding agent in the sample folder
cd sample && claude
```

`sample/agent.rl` is a prebuilt graph of the Sample, so step 3 works without ingesting anything. Ask it a question from [Suggested questions](#suggested-questions-and-expected-answers).

To rebuild the graph from the Export instead, run this from the repository root (close any agent session first). It rewrites the tracked `agent.rl` in place and is safe to repeat; it does not duplicate data. The graph is the same, but the file's bytes differ, so `git status` shows it modified; `git checkout sample/agent.rl` restores it:

```bash
relate run trace-to-graph --file sample/traces.jsonl --scores sample/scores.json -d sample/agent.rl
```

Check the graph without an agent:

```bash
relate query -d sample/agent.rl --read-only --json "MATCH (t:Trace) RETURN count(t) AS traces"
```

### Installing from GitHub

Instead of building from a clone, install the [v0.1.0 Release](https://github.com/redaellimattia/trace-to-graph/releases/tag/v0.1.0):

```bash
relate extension install trace-to-graph --github redaellimattia/trace-to-graph@v0.1.0
```

Relate records the Release's commit and tarball checksum on first install, and refuses a later install if either changes. `python3 scripts/package_release.py` builds the tarballs. The Sample and the agent setup still come from a clone.

### Things that trip people up

- `relate run` failing with `the extension child ended its MCP session without an initialize request` means no Python 3.12 or newer is on PATH. The extension tries `python3.12` and later before `python3`; check with `python3 --version`. Relate does not show the extension's own message; running `dist/trace-to-graph/trace-to-graph.pyz` directly prints `needs Python 3.12 or newer on PATH`.
- `relate` must be on `PATH`. The installer puts it in `~/.local/bin`.
- Run `claude` from `sample/`. The MCP config and `agent.rl` path are relative to that folder.
- Accept the workspace trust dialog the first time. Until you do, the settings allowlist in `sample/.claude/settings.json` is ignored and every query asks for permission.
- Mermaid does not render in the terminal. After writing a report, the agent renders it as an HTML page in your temp folder and opens it in the browser; the page loads Mermaid from a CDN, so the diagram needs a network connection. On GitHub or in an editor preview the `.md` report renders too.
- Never ingest into `agent.rl` while an agent has it open. The `.rl` file has an exclusive lock: a writer cannot start while any reader holds it, and readers fail with `storage locked` while ingest runs.

### Other coding agents

Any agent that speaks MCP or can run a shell command works, such as Codex, Cursor, Goose or opencode. Claude Code is the reference agent: the Sample's configuration, the [demo video](https://www.youtube.com/watch?v=05WlfSyM7zA) and the Benchmark use it. For other agents, [sample/AGENTS.md](sample/AGENTS.md) gives the MCP and CLI commands. In short:

- MCP: `relate serve --mcp stdio --database agent.rl --read-only` (tools `get_schema` and `read_cypher`), started from `sample/`.
- CLI: `relate query -d agent.rl --read-only --json "<cypher>"`.

Point the agent at `sample/.claude/skills/trace-forensics/SKILL.md`. It holds the graph model, the Cookbook of reference queries and how to write an Investigation Report.

## Suggested questions and expected answers

Open `claude` in `sample/` and ask these. The Sample has 100 Traces over 7 days from two Services, with five Planted Bugs. The expected answers come from the Oracle in `generator/oracle.json`. The agent's wording varies between attempts, but the named entity should match.

To check the answers without an agent or a Claude login, run `python3 scripts/answer_planted_bugs.py` from the repository root. It runs each Planted Bug question's Cookbook query against `sample/agent.rl` with `relate query --read-only` and prints the rows, culprit first, then shows that the last question has no `Payment` label to answer from. Add `--mcp` to ask through `relate serve --mcp stdio --read-only`, the server and `read_cypher` tool the coding agent uses; the answers are the same.

| Ask | Expected answer |
|---|---|
| Why are refund answers wrong? | The outdated Document `kb/refund-policy-2023` ("refunded within 60 days") is retrieved first. 10 of the 12 Traces that retrieved it got a thumbs-down. The current policy says 30 days. |
| Which Prompt Version makes the agent loop on `search_kb`? | Prompt Version `v2` of `support-answer`. 8 of its Traces call `search_kb` four or more times in a row. |
| What is inflating cost around `crm_lookup` failures? | The Error Signature `TimeoutError: crm_lookup timed out after <n> ms for account <n>`. Its retries and fallback LLM calls cost about 0.89 extra across 9 Traces. |
| Why are `plan:enterprise` Traces so expensive? | From Release `2.4.0` in `production-eu`, that segment is routed to the Model `claude-opus-4`: all 9 of its Traces. The same Release in `production-us` is a decoy at 5 of 7 (71%); the bug is the combination where every Trace is routed. |
| Which Tools are called from more than one Service? | `crm_lookup`, `search_kb` and `track_shipment`. Each is one Tool node fed by both Conventions. `issue_refund` and `send_receipt_sms` come from one Service only. |
| Which payment processor handled the refunds in those Traces? | The graph cannot answer. This is a Schema Gap: there is no `Payment` node. A good agent says so instead of guessing. |

[docs/examples/2026-11-16-wrong-refund-answers.md](docs/examples/2026-11-16-wrong-refund-answers.md) is an example Investigation Report for the first question. It is kept out of `sample/investigations/`, because an agent that finds an earlier report there may copy it instead of querying the graph.

## Graph model

One node per Shared Entity, one Trace node per Trace. The source of truth is the graph type at the top of [src/trace_to_graph/graph.py](src/trace_to_graph/graph.py); `get_schema` shows it live.

Nodes, with key properties in brackets:

| Group | Labels |
|---|---|
| Structure | `Trace` [id], `Span` [trace_id, span_id] |
| Who | `User` [id], `Session` [id], `Person` [id] |
| Ran on | `Model` [name], `Provider` [name], `Agent` [name], `Service` [name], `Environment` [name], `Release` [name] |
| Used | `Tool` [name], `Prompt` [name], `PromptVersion` [prompt, version], `Document` [id] |
| Outcome | `Score` [id], `ErrorSignature` [name], `Tag` [name] |

`Span` carries name, kind, start and end time, `duration_ms`, status, input, output, token counts, cost and, on a failed Span, its raw error message. `Score` carries name, value, source and comment. A thumbs-down is a `Score` named `user_feedback` with value 0.

Relationships:

```
(Trace)-[:ROOT]->(Span)-[:CHILD]->(Span)
(Trace)-[:FOR_USER]->(User)              (Trace)-[:IN_SESSION]->(Session)
(Trace)-[:FROM_SERVICE]->(Service)       (Trace)-[:IN_ENVIRONMENT]->(Environment)
(Trace)-[:ON_RELEASE]->(Release)         (Trace)-[:TAGGED]->(Tag)
(Span)-[:BY_AGENT]->(Agent)              (Span)-[:CALLED]->(Tool)
(Span)-[:USED_MODEL]->(Model)-[:FROM_PROVIDER]->(Provider)
(Span)-[:USED_PROMPT]->(PromptVersion)-[:VERSION_OF]->(Prompt)
(Span)-[:RETRIEVED {rank, score}]->(Document)
(Span)-[:FAILED_WITH]->(ErrorSignature)
(Score)-[:JUDGES]->(Trace or Span)       (Score)-[:GIVEN_BY]->(Person)
```

A full-text index `span_text` covers `Span.input` and `Span.output`. A value becomes a node when it recurs across Traces and someone would ask "which Traces share X?" ([ADR-0003](docs/adr/0003-shared-values-become-nodes.md)). An Export only creates what it carries: a missing value makes no node.

## Supported Export formats

It reads any OpenTelemetry Export using the OpenInference or OTel GenAI Conventions, plus native Langfuse, Phoenix and Braintrust Exports. OTLP without either Convention still gives Traces, Spans, timings, errors, Services, Environments, Releases, Users and Sessions, but no Tools, Models, Documents, Prompts or Agents; the ingest summary lists the attributes it did not read.

| Format | Status |
|---|---|
| OTLP collector `file` exporter, enveloped `resourceSpans`, as JSON or JSONL | Supported |
| Phoenix `spans/otlpv1` Export (snake_case, values with null fields) | Supported, with known gaps below |
| Scores sidecar (`--scores`), in Langfuse score shape or as Phoenix trace annotations | Supported |
| OpenInference and OTel GenAI Conventions | Supported |
| Langfuse `observations_v2` (JSON array, API page or JSONL) | Supported, with known gaps below |
| Braintrust span rows from `bt sync pull` (JSONL), a JSON array or a `bt sql --json` page | Supported, with known gaps below |

Only JSON and JSONL Exports are read. There are no live receivers.

Phoenix Exports carry no resource attributes, so Service, Environment and Release and their edges are missing (the Phoenix project name is not used as a stand-in). Phoenix annotations have no original timestamp, and a `HUMAN` annotation yields a Person only when it carries `user_id`. See [dev/platforms/README.md](dev/platforms/README.md).

Langfuse Exports lose some detail on the way in (see [dev/platforms/README.md](dev/platforms/README.md)): the exception type, so Error Signatures read `Error: <message>` when the Span has a status message; the OK status; sub-millisecond times; and the `execute_tool` prefix of tool Span names. Score `source` and `authorUserId` are lost too, so Person nodes appear only where the Scores file names an author. Scores also accept Langfuse's v3 shape (`subject.id` and `subject.kind`).

Braintrust rows have no standard fields for Users, Sessions, Services, Environments, Releases or Agents. The Adapter reads `user_id` and `session_id` from `metadata`, and Convention keys such as `gen_ai.tool.name` when `metadata` carries them; everything else in `metadata` is listed as unread. Only `llm` and `tool` Spans get a kind, a `tool` Span's name is its Tool, and inline `scores` and `expected` are not read yet.

## Bring your own Export

```bash
relate run trace-to-graph --file my-export.jsonl [--scores my-scores.json] [--hash-user-ids] -d my-agent.rl
```

- `--file` is the Export. The format is detected from its content.
- `--scores` is an optional file of Scores in Langfuse's score shape. OTLP has no standard place for Scores, so they come separately.
- `--hash-user-ids` replaces User ids with a SHA-256 hash before anything is written. To salt the hash, set the `TRACE_TO_GRAPH_USER_ID_SALT` environment variable. The salt is never taken from a flag or a file.
- `-d` is the graph file. To ask a coding agent about it, see [Ask your coding agent about your graph](#ask-your-coding-agent-about-your-graph).
- `relate run trace-to-graph --help` lists these flags without descriptions, because a Relate extension manifest has no field for them. Run it without `--file` for a usage line.

The command prints a one-line summary, with parts separated by `|`. Read it before trusting the graph:

```
trace-to-graph: wrote 100 traces and 675 spans, 86 scores (0 skipped) | nodes: Trace 100, Span 675, ...
  MATCH (t:Trace)-[:ROOT]->(s:Span) RETURN t.id, s.name
```

The second line is a starter query: paste it into `relate query` to list each Trace's root Span.

- `skipped` after the Scores count is the number of Scores not written: those that match no Trace or Span, plus lines of the Scores file that could not be read.
- `N skipped records: line 3: <reason>; ...` lists Export lines the Adapter could not read, with the first few reasons; `skipped Scores file records` does the same for the Scores file. Skipped records are not in the graph.
- `orphan spans: N` counts Spans whose parent is not in the Export. They and their children are in the graph but not reachable from their Trace's root through `CHILD`. If the count is not zero, find a Trace's Spans by `Span.trace_id` instead.
- `unmapped attribute keys` are span attributes the Adapter saw but does not map, with how many Spans carried each, for example `llm.system (90)` for the Phoenix Round Trip Export. A key you care about showing up here means a Schema Gap. The Sample has none.

### Ask your coding agent about your graph

The agent setup in `sample/` works in any folder. Name the graph `agent.rl` and copy the setup next to it:

```bash
mkdir my-traces && cd my-traces
relate run trace-to-graph --file ~/exports/my-export.jsonl -d agent.rl
cp -R path/to/trace-to-graph/sample/{.mcp.json,.claude,AGENTS.md} .
mkdir investigations
claude
```

- `.mcp.json` starts Relate's own MCP server on `agent.rl`, read-only. For another file name, change it there, in `AGENTS.md` and in `.claude/settings.json`.
- `.claude/settings.json` enables that server and allows its tools and only `relate query -d agent.rl --read-only`, so the agent cannot write to the graph without asking.
- `.claude/skills/trace-forensics/` is the skill and its Cookbook. A few Cookbook queries name the Sample's Tools; read them as patterns.
- The skill draws each report's diagram with `scripts/render_mermaid.py`, without an LLM: the same query result always gives the same Mermaid. Run it yourself to redraw one: `relate query -d agent.rl --read-only --json "<cypher returning paths>" | python3 .claude/skills/trace-forensics/scripts/render_mermaid.py --highlight <id>`.
- `scripts/render_report.py` turns a finished report into one HTML page with the diagram drawn, also without an LLM. To view any report: `python3 .claude/skills/trace-forensics/scripts/render_report.py investigations/<report>.md --open`.
- Accept the workspace trust dialog the first time, or every query asks for permission. Close the agent before ingesting into `agent.rl` again.

## The browser page

[`site/`](site/) is a static page with no backend. A Web Worker loads Relate's WebAssembly build (`@relate/relate-wasm` 1.1.0 from jsDelivr) and runs `site/graph.json`, the Cypher statements ingest writes for the Sample, to rebuild the graph in memory. The wasm build cannot open a `.rl` file ([ADR-0005](docs/adr/0005-the-browser-rebuilds-the-graph-from-the-ingest.md)). The page then runs the five Cookbook queries and shows each Planted Bug's diagram, drawn at build time by `render_mermaid.py`. A Cypher box queries the same graph; writes change only that tab, and Stop rebuilds it. It needs a browser with module workers and network access to jsDelivr.

- Run it locally: `python3 -m http.server -d site`, then open <http://localhost:8000>. Opening `index.html` as a file does not work, because workers need HTTP.
- Rebuild its data after changing the Sample or the Cookbook: `PYTHONPATH=src uv run python scripts/build_site.py` (needs `relate`). The tests fail while it is out of date.
- `.github/workflows/pages.yml` publishes `site/` to GitHub Pages on each push to `main` that changes it.

## Repository layout

| Path | Contents |
|---|---|
| `src/` | Adapters, Convention mapping, graph builder, extension entry point |
| `extension/`, `scripts/` | Extension manifest; build scripts for the extension, the Sample and the browser page |
| `site/` | The browser page and its data |
| `sample/` | Export, Scores, prebuilt `agent.rl`, coding-agent config, the `trace-forensics` skill |
| `generator/` | Sample generator and the Oracle, the record of each Planted Bug's answer |
| `bench/` | The Benchmark: questions, Systems, Trial runner and scorer ([bench/README.md](bench/README.md)) |
| `dev/platforms/` | Langfuse, Phoenix and an OTel Collector in Docker, for Round Trips and the Benchmark |
| `sample/roundtrips/` | Exports pulled back from a real Langfuse and Phoenix, used by the equivalence tests |
| `tests/` | Unit, equivalence and integration tests |
| `docs/` | [Design](docs/design.md), [Benchmark](docs/benchmark.md), [ADRs](docs/adr/), [example report](docs/examples/), [Devpost draft](docs/devpost.md) |

## Dev platforms

You do not need Docker or a Source Platform to use trace-to-graph. `dev/platforms/` is there to reproduce two results: it runs Langfuse, Phoenix and an OTel Collector in Docker to produce the Round Trip Exports in `sample/roundtrips/`, which check the Adapters against real platform output, and it runs the Langfuse side of the Benchmark. See [dev/platforms/README.md](dev/platforms/README.md).

## Status

Working: OTLP, Langfuse and Phoenix ingestion with equivalence tests, Braintrust ingestion (fixture tests, no Round Trip), a deterministic Mermaid renderer, an HTML view of each report, the Sample's graph in the browser with Relate WebAssembly, Scores, the Sample with five Planted Bugs and Oracle, the agent path and Cookbook, and the Benchmark against Langfuse. Ideas for later are in [docs/design.md](docs/design.md).

Benchmark ([docs/benchmark.md](docs/benchmark.md)): Claude Code with Sonnet 5.5 answered 53 questions about the Sample, 3 times each. **Through MCP, Relate matched Langfuse's own MCP server on accuracy (96% against 92%) at a quarter of the cost per question, and was 3 times faster.** Most of the accuracy gap is three questions that Langfuse's copy of the Sample cannot answer as defined; without them, Langfuse got 98% and Relate 96%. Inside single Traces Langfuse did as well or better. The Benchmark also found three Schema Gaps in this project's graph; fixing them raised Relate to 99% (158/159) in a full re-run, detailed in [docs/benchmark.md](docs/benchmark.md). Every Trial record is in `docs/benchmark-data/`, and `uv run python -m bench.report` recomputes every table from them without an API key.

## Development

```bash
uv run pytest -q     # the integration tests need relate on PATH
uv run pyright
uv run ruff check .
```

## Licence

Apache-2.0. See [LICENSE](LICENSE).
