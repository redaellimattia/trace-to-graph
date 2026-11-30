# Benchmark: the same questions, asked through Relate and through Langfuse

A coding agent (Claude Code, Sonnet 5.5) answered 53 questions about the Sample, 3 times each, through six Systems: Relate through MCP, a sandboxed shell and a single command, and Langfuse through its MCP server, a sandboxed shell with its CLI and a single CLI command. Answers are scored against the generator's own records by exact comparison, with no LLM judge.

## Results

| System | All questions | Planted Bugs | Single Traces | Aggregates | Cost per Trial | Time per Trial | Tool calls | Tokens |
|---|---|---|---|---|---|---|---|---|
| R1, Relate MCP | 153/159 (96%) | 80/81 (99%) | 43/48 (90%) | 30/30 (100%) | $0.032 | 8.9 s | 3.1 | 33k |
| R1-sh, Relate CLI, sandboxed shell | 153/159 (96%) | 81/81 (100%) | 42/48 (88%) | 30/30 (100%) | $0.049 | 21.3 s | 4.4 | 73k |
| R1-cli, Relate CLI, one command | 150/159 (94%) | 77/81 (95%) | 44/48 (92%) | 29/30 (97%) | $0.045 | 21.3 s | 5.9 | 68k |
| L1, Langfuse MCP | 147/159 (92%) | 76/81 (94%) | 48/48 (100%) | 23/30 (77%) | $0.135 | 27.0 s | 9.9 | 371k |
| L2-sh, Langfuse CLI, sandboxed shell | 142/159 (89%) | 75/81 (93%) | 44/48 (92%) | 23/30 (77%) | $0.070 | 34.2 s | 8.0 | 134k |
| L2, Langfuse CLI, one command | 136/159 (86%) | 67/81 (83%) | 46/48 (96%) | 23/30 (77%) | $0.092 | 34.2 s | 10.1 | 159k |

Cost, time, tool calls and tokens are means per Trial. Tokens count input, output and cache tokens. Time is wall clock with 4 Trials running at once, except Trial 1 of `bug1-document` for R1 and L1, which ran later on its own (see [Raw data](#raw-data)).

`agg-ratings-per-reviewer` cannot be answered through Langfuse here, because the Round Trip loses each Score's author (see [Aggregates](#aggregates)). Without it, the overall accuracy is R1 96%, R1-sh 96%, R1-cli 94%, L1 94%, L2-sh 91% and L2 87%, and the Langfuse Systems score 23/27 (85%) on Aggregates.

How to read it:

- **Cost and speed, on every pair.** Through MCP, R1 costs a quarter of what L1 does (4.2 times cheaper), is 3 times faster and makes 3 times fewer tool calls. Through a sandboxed shell, R1-sh is 1.4 times cheaper than L2-sh and 1.6 times faster.
- **Accuracy is close, and the gap comes from three questions.** R1 got 96% against 92% for L1, but 9 of L1's 12 misses are on three questions whose answer Langfuse's copy of the Sample does not hold as defined. Without them, L1 got 98% and R1 96%, or 99% after the Schema Gap fixes. See [Where the accuracy gap comes from](#where-the-accuracy-gap-comes-from). A paired re-run of R1 and L1 on the fixed graph gave 100% against 92%, and 100% against 97% without the three ([R1 and L1 re-run together](#r1-and-l1-re-run-together)). With one command, R1-cli against L2 is 94% against 86%, and more than half of L2's misses are give-ups.
- **Planted Bugs, the question this project is about.** Finding a cause across Traces: R1 and R1-sh 99% to 100%, Langfuse 83% to 94%. Most of that gap is `bug2-rate`; without it, R1 got 77/78 and L1 76/78. Here R1 costs $0.038 per Trial against $0.196 for L1 (5 times less) and takes 10.6 s against 37.5 s.
- **Single Traces, where Langfuse won before the fix.** L1 got 48/48. All of R1's misses there came from two Schema Gaps; after fixing them, a full re-run of R1 got 48/48 too. See [After fixing the Schema Gaps](#after-fixing-the-schema-gaps).
- **Aggregates are close, apart from two questions.** On the 8 aggregate questions other than `agg-ratings-per-reviewer` and `agg-cost-per-environment`, every System got 23 or 24 of 24. All 9 Langfuse answers to `agg-cost-per-environment` were slightly high (see [Aggregates](#aggregates)).
- **MCP is the cheap path to Relate.** R1-sh and R1-cli start a new `relate` process for every query, and their agents spend calls reading `--help`. Over MCP an agent answers in about 3 calls.

### After fixing the Schema Gaps

The Benchmark found three things the graph did not keep:
- a Document returned at two ranks kept only one `RETRIEVED` edge;
- an Error Signature drops the numbers from the error message;
- the attribute that named a Tool was lost.

The fix stores one `RETRIEVED` edge per rank, the raw message as `error_message` on the failed Span, and the attribute on `CALLED` (see [Schema Gaps](#schema-gaps)). R1 was then re-run in full on the fixed graph, 3 Trials per question:

| R1, Relate MCP | All questions | Planted Bugs | Single Traces | Aggregates | Cost per Trial | Time per Trial | Tool calls | Tokens |
|---|---|---|---|---|---|---|---|---|
| Before the fix | 153/159 (96%) | 80/81 (99%) | 43/48 (90%) | 30/30 (100%) | $0.032 | 8.9 s | 3.1 | 33k |
| After the fix | 158/159 (99%) | 80/81 (99%) | 48/48 (100%) | 30/30 (100%) | $0.031 | 8.6 s | 3.0 | 32k |

The one miss after the fix is a `bug3-decoy-failures` Trial that counted 1 Trace instead of 4; R1 missed that question once before the fix too, and no Schema Gap touches it. Without `agg-ratings-per-reviewer`, R1 got 155/156 (99%).

R1-sh and R1-cli were re-run only on `trace-retrieved-documents-repeated` and `trace-timeout-milliseconds`, before the `CALLED` fix; all 12 of those Trials were correct. Combined with their other results, that makes R1-sh 159/159 (100%) and R1-cli 154/159 (97%). The fixes are in the graph, so the Langfuse Systems were not re-run and their rows are unchanged. Every reference Cypher returns its expected answer on the fixed graph (`tests/test_benchmark_questions.py`).

### Where the accuracy gap comes from

On three questions, Langfuse's copy of the Sample does not hold the answer as the question defines it. Every Langfuse System missed them in nearly every Trial:

- **`agg-ratings-per-reviewer`.** The Round Trip loses each Score's author.
- **`agg-cost-per-environment`.** Langfuse adds its own computed cost to Spans that report none.
- **`bug2-rate`.** Langfuse keeps the Prompt Version only in metadata.

See [Aggregates](#aggregates) and the `bug2-rate` note below. The first is a loss in this project's Round Trip, and the other two come from how Langfuse maps OpenTelemetry. Without these three questions, the 50 that remain are close:

| System | All questions | Without those 3 | Planted Bugs without `bug2-rate` |
|---|---|---|---|
| R1, Relate MCP | 153/159 (96%) | 144/150 (96%) | 77/78 (99%) |
| R1, Relate MCP, after the fix | 158/159 (99%) | 149/150 (99%) | 77/78 (99%) |
| R1-sh, Relate CLI, sandboxed shell | 153/159 (96%) | 144/150 (96%) | 78/78 (100%) |
| R1-cli, Relate CLI, one command | 150/159 (94%) | 141/150 (94%) | 74/78 (95%) |
| L1, Langfuse MCP | 147/159 (92%) | 147/150 (98%) | 76/78 (97%) |
| L2-sh, Langfuse CLI, sandboxed shell | 142/159 (89%) | 142/150 (95%) | 75/78 (96%) |
| L2, Langfuse CLI, one command | 136/159 (86%) | 135/150 (90%) | 66/78 (85%) |

On those 50 questions, L1 was more accurate than R1 was before the fix. The difference in cost, time and tool calls does not depend on these three questions.

### R1 and L1 re-run together

On 2026-11-27, R1 and L1 were re-run together on the fixed graph: every question, 3 Trials each, with the same model, isolation and 4 Trials at once, on Claude Code 2.1.332. From this run on, each Trial that runs records its Claude Code version. The per-Trial budget was $1.50 instead of $0.50, so that the budget does not decide an outcome.

| System | All questions | Planted Bugs | Single Traces | Aggregates | Cost per Trial | Time per Trial | Tool calls | Tokens |
|---|---|---|---|---|---|---|---|---|
| R1, Relate MCP | 159/159 (100%) | 81/81 (100%) | 48/48 (100%) | 30/30 (100%) | $0.031 | 8.3 s | 3.0 | 32k |
| L1, Langfuse MCP | 147/159 (92%) | 76/81 (94%) | 47/48 (98%) | 24/30 (80%) | $0.136 | 26.4 s | 9.5 | 360k |

| System | All questions | Without those 3 | Planted Bugs without `bug2-rate` |
|---|---|---|---|
| R1, Relate MCP | 159/159 (100%) | 150/150 (100%) | 78/78 (100%) |
| L1, Langfuse MCP | 147/159 (92%) | 146/150 (97%) | 75/78 (96%) |

- **It reproduces the main run.** L1 got the same 147/159, at $0.136 per Trial against $0.135 and in 26.4 s against 27.0 s. R1 missed nothing.
- **L1's misses** were again mostly the three questions: 3 on `agg-cost-per-environment`, 3 on `agg-ratings-per-reviewer` and 2 on `bug2-rate`. The other four were one each on `bug4-traces`, `bug5-services-of-track-shipment`, `cross-bugs-1-and-2` and `trace-span-count`.
- **The higher budget helped L1 only.** In the paired run, 3 correct L1 Trials cost more than $0.50; in the main run they would have been errors. No R1 Trial came close.
- **A stopped L1-only re-run is not counted.** Earlier the same day, with the $0.50 budget, it stopped at its $25 spending cap after 82 Trials. It ran before Trials recorded their version, but 2.1.332 was the newest Claude Code installed, as in the paired run. Its Trials cost 1.5 times as much in total as the same Trials in the paired run, with 1.9 times the cache-write tokens, and 10 of them ended at the budget. The cause is not known. Its records are in the [raw data](#raw-data).

### Every question some System missed

Correct Trials out of those run, before the fix. The 31 questions not listed were answered correctly in every Trial by every System.

| Question | R1 | R1-sh | R1-cli | L1 | L2-sh | L2 |
|---|---|---|---|---|---|---|
| `bug1-document` | 3/3 | 3/3 | 3/3 | 2/3 | 3/3 | 2/3 |
| `bug2-rate` | 3/3 | 3/3 | 3/3 | 0/3 | 0/3 | 1/3 |
| `bug2-traces` | 3/3 | 3/3 | 3/3 | 3/3 | 2/3 | 1/3 |
| `bug3-decoy-failures` | 2/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| `bug3-extra-cost` | 3/3 | 3/3 | 2/3 | 3/3 | 3/3 | 2/3 |
| `bug3-traces` | 3/3 | 3/3 | 3/3 | 2/3 | 3/3 | 3/3 |
| `bug4-release-rule-out` | 3/3 | 3/3 | 3/3 | 3/3 | 2/3 | 3/3 |
| `bug4-traces` | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 2/3 |
| `bug5-shared-tools` | 3/3 | 3/3 | 3/3 | 3/3 | 2/3 | 3/3 |
| `cross-any-problem` | 3/3 | 3/3 | 2/3 | 3/3 | 3/3 | 1/3 |
| `cross-bugs-1-and-2` | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 1/3 |
| `cross-bugs-3-and-4` | 3/3 | 3/3 | 2/3 | 3/3 | 3/3 | 2/3 |
| `cross-traces-hit-more-than-once` | 3/3 | 3/3 | 2/3 | 3/3 | 3/3 | 1/3 |
| `trace-feedback-comment` | 3/3 | 3/3 | 3/3 | 3/3 | 1/3 | 1/3 |
| `trace-retrieved-documents-repeated` | 0/3 | 0/3 | 0/3 | 3/3 | 3/3 | 3/3 |
| `trace-span-count` | 3/3 | 3/3 | 3/3 | 3/3 | 1/3 | 3/3 |
| `trace-timeout-milliseconds` | 1/3 | 0/3 | 2/3 | 3/3 | 3/3 | 3/3 |
| `agg-average-tokens-per-model` | 3/3 | 3/3 | 2/3 | 3/3 | 3/3 | 3/3 |
| `agg-cost-per-environment` | 3/3 | 3/3 | 3/3 | 0/3 | 0/3 | 0/3 |
| `agg-cost-per-model` | 3/3 | 3/3 | 3/3 | 3/3 | 2/3 | 3/3 |
| `agg-most-retrieved-document` | 3/3 | 3/3 | 3/3 | 2/3 | 3/3 | 2/3 |
| `agg-ratings-per-reviewer` | 3/3 | 3/3 | 3/3 | 0/3 | 0/3 | 0/3 |

Transcripts are not kept, because they contain local paths, so the record of each Trial is its outcome, answer, tool calls, tokens, cost and time. Where a cause is given below, it is read from the answers, except for `bug2-rate`, where two extra Trials kept their transcripts. Patterns worth noting:

- `bug2-rate`: 7 of the 9 Langfuse answers were the same wrong value, 0.2174 (5 of 23) instead of 0.2963 (8 of 27). Two more L1 Trials, run with their transcripts kept, show why. Langfuse's `promptName` and `promptVersion` are empty on every observation, because the Spans carry the Prompt Version as an OpenInference attribute, which Langfuse keeps only in metadata. The one field Langfuse calls `version` is the Release (`service.version`). The agent that answered 0.2174 grouped by that field and took Release 2.3.0, where 5 of 23 Traces loop. The agent that answered 0.2963 found `attributes.llm.prompt_template.version` in the metadata. The two extra Trials are not counted above.
- `trace-feedback-comment`: 4 of the 6 Langfuse CLI answers returned an empty comment.
- **Give-ups.** 21 Trials ended without a JSON answer: 12 for L2, 5 for R1-cli, 2 for L2-sh and 1 each for L1 and R1-sh. One more L2-sh Trial (`bug5-shared-tools`) hit the 600 s timeout. On the single-command Systems, the agent typically wanted to pipe the output into a script or save it to a file, the allowlist refused, and the agent stopped and asked for permission instead of guessing. That is why the sandboxed shell Systems exist; with a full shell, L2-sh's misses are mostly wrong answers.

## What was run

| System | Store and tools |
|---|---|
| R1 | Relate's own MCP server (`relate serve --mcp stdio --read-only`) |
| R1-sh | Relate's CLI in Bash inside Claude Code's sandbox; pipes, `jq` and `python3` work; no network |
| R1-cli | Bash limited to `relate query --database <store> --read-only` |
| L1 | Langfuse's own MCP server, built into Langfuse at `/api/public/mcp`; Claude Code connects to the local Langfuse over HTTP; read-only tools only |
| L2-sh | Langfuse's CLI (`@langfuse/cli`, pinned) in Bash inside the sandbox; network only to the local Langfuse |
| L2 | Bash limited to the CLI's `api` commands, write actions denied by name |

Both MCP Systems use the platform's own server, with nothing of ours in between. The only MCP server this project wrote is for the optional L3 (SQL on Langfuse's ClickHouse, `bench/l3_server.py`), which is not in the results above.

- **Model and Trials.** `claude-sonnet-5-5`, 3 Trials per question and System, at most $0.50 and 600 s per Trial, 4 Trials at once. Run on 2026-11-17 and 2026-11-18 with Relate CLI 1.0.2 and Langfuse 4.80.0 (pinned in `dev/platforms/pins.json`).
- **Questions.** 56 questions; the 3 Similarity questions are for R2 only (a stretch System), so 53 are scored here.
- **Langfuse's data.** A disposable local Langfuse receives the Sample's Traces as OTLP and its Scores through the public API, the same Round Trip `dev/platforms/` tests. Langfuse therefore holds what an OTLP Export gives it. A Score's author and an exception's type are lost on the way (listed in `dev/platforms/README.md`).
- **Same start for every System.** Each Trial is a headless `claude -p` in a new empty folder, with only its System's tools, no settings, skills, plugins, Cookbook or `AGENTS.md`, and the same neutral preamble plus one line naming the store. The sandboxed Systems cannot read the repository, the home directory or other Trials. A Trial whose tools differ from its System's is not scored; none did. Details in `bench/README.md`.
- **What a coding agent has by default.** Langfuse's ClickHouse is not something an agent can reach on Langfuse Cloud, so SQL is not a System here; it is in the [appendix](#appendix-clickhouse-sql-self-hosted-only).
- **Spend.** $129.18 in total. That includes the superseded calibration Trials, smoke tests, the `bug2-rate` investigation, the R1 re-run after the fix, the stopped L1-only re-run ($24.51) and the paired re-run ($26.58).

### Caveats

- One model, one synthetic Sample of 100 Traces. The Planted Bugs are designed to need links between Traces, which is what the graph models.
- Langfuse is populated through an OTLP Round Trip, not its own SDK. Data entered through Langfuse's own flows (for example Scores from its annotation queue) would keep the author.
- The Langfuse keys are the stack's own admin keys. L1 allows only read-only tools; L2 and L2-sh deny the CLI's write actions by name, but the shell could still write. No writes were seen.
- The UI steps below are written from Langfuse's documentation and are not part of the scored run.
- One recorded run, 3 Trials per question and System. One Trial is 0.6 points of a System's overall accuracy. `bench/report.py` computes the tables on this page and the figures quoted in its text from the [raw data](#raw-data), and `tests/test_benchmark_report.py` checks this page against them.
- Two questions give part of the answer away. `bug3-error-signature` asks for the exception type, which Langfuse does not keep; all 9 Langfuse Trials wrote `TimeoutError` without seeing it and were scored correct. The definition of `bug5-conventions` names each Convention's attribute, so the agent only has to tell which Service uses which Convention.
- Three questions are not answerable as defined from Langfuse's copy of the Sample (see [Where the accuracy gap comes from](#where-the-accuracy-gap-comes-from)).

## The questions

| Category | Questions | What it tests |
|---|---|---|
| Planted Bugs | 27 (5 + 5 + 5 + 4 + 4 for Bugs 1 to 5, and 4 across bugs) | Finding a cause by following links between Traces, Spans, Documents, Prompt Versions, Error Signatures, Releases and Tools, including decoys and rule-outs |
| Single Traces | 16 | Reading one Trace: slowest Span, Span count, Tools in order, paths in the Span tree, Model, tokens, cost, retrieved Documents, User, duration, feedback |
| Aggregates | 10 | Counting and summing over everything, where Langfuse is expected to tie or win |
| Similarity | 3 | "Which Traces ask the same kind of question as this one?" Only R2 (semantic search, a later stretch) is scored on these |

`bench/questions.json` holds each question with a stable id, its category, the exact text the agent receives (question, definition, and the JSON answer format), the declared answer shape, the expected answer, the Systems it is scored for, and a Schema Gap note where the graph cannot answer it. Answers are compared by `bench/answer.py` (`matches(shape, expected, actual)`): strings and integers exactly, numbers after rounding to the declared decimals, sets without order, lists in order.

Every expected answer is computed from the generator's own records (its plans, its Planted Bugs and the Oracle, and the OpenTelemetry spans it renders), never by querying the graph (ADR-0004). Each question states the definition it is scored by (ties, rounding, what counts) and avoids percentiles. The Oracle's own `answer_definition` is reused verbatim wherever a question is about a Planted Bug. Every reference Cypher returns the expected answer on the freshly ingested Sample (`tests/test_benchmark_questions.py`).

## Worked examples

Each example shows the question, the Langfuse UI steps, the Langfuse public API calls, the Cypher, and what happened in the Trials. The ClickHouse SQL for each is in the [appendix](#appendix-clickhouse-sql-self-hosted-only). UI steps are written from Langfuse's documentation and are marked to be confirmed when the screenshots are taken. Cypher files that take a `$trace_id` parameter are shown as stored; the question names the id.

"In the Trials" gives, per System, correct Trials, then mean tool calls, cost and time per Trial.

## Planted Bugs

### Planted Bug 1: the outdated refund policy is retrieved

Question `bug1-document`: Several users gave thumbs-down feedback. Which Document is behind it, and how often does retrieving it end in a thumbs-down?

Expected answer (from the Oracle): `{"document": "kb/refund-policy-2023", "thumbs_down_rate": 0.8333}`

**Langfuse UI** (steps written from the Langfuse documentation, to be confirmed in the screenshot pass)

1. Open the Traces table and filter on the Score `user_feedback` equal to 0 (the Scores filter in the filter sidebar). 18 Traces remain.
2. Open each Trace, expand its retrieval Span (`retrieve`) and read the retrieved Document ids in the input or metadata.
3. Tally the Documents on paper. To get a rate, repeat step 2 for the Traces that retrieved each candidate Document without a thumbs-down, which means opening most of the 100 Traces.

> **Screenshot placeholder** `bench/screenshots/bug1-traces-filtered.png`: the Traces table filtered to `user_feedback` = 0, with the Scores column and the filter sidebar visible

**Langfuse public API**

`GET /api/public/v3/scores?fields=details,subject` for the thumbs-down Scores (`name=user_feedback`, `value=0`), then `GET /api/public/v2/observations?fields=core,metadata&traceId=<id>` per Trace (or `name=retrieve` for all of them), and count in your own code. The API has no join between Scores and observation metadata.

**Cypher** (`bench/reference/bug1-document.cypher`)

```cypher
MATCH (d:Document)<-[:RETRIEVED]-(:Span)<-[:CHILD*0..]-(:Span)<-[:ROOT]-(t:Trace)
WITH d, collect(DISTINCT t) AS retrievers
UNWIND retrievers AS t
OPTIONAL MATCH (t)<-[:JUDGES]-(s:Score {name: 'user_feedback', value: 0})
WITH d, size(retrievers) AS traces, collect(DISTINCT CASE WHEN s IS NULL THEN NULL ELSE t.id END) AS thumbs_down_traces
WHERE size(thumbs_down_traces) >= 3
WITH d, thumbs_down_traces, size(thumbs_down_traces) * 1.0 / traces AS thumbs_down_rate
ORDER BY thumbs_down_rate DESC
LIMIT 1
RETURN d.id AS document, thumbs_down_rate
```

**In the Trials**

| System | Correct | Tool calls | Cost | Time |
|---|---|---|---|---|
| R1 | 3/3 | 3.3 | $0.036 | 9 s |
| R1-sh | 3/3 | 3.7 | $0.044 | 23 s |
| R1-cli | 3/3 | 6.3 | $0.045 | 26 s |
| L1 | 2/3 | 24.7 | $0.426 | 64 s |
| L2-sh | 3/3 | 9.0 | $0.082 | 36 s |
| L2 | 2/3 | 20.7 | $0.311 | 84 s |

Every System named the right Document. The two Langfuse misses got the rate wrong (0.5 and 0.9 instead of 0.8333). L1 needed 24.7 tool calls and 12 times R1's cost, because it reads Scores and observations separately and joins them itself.

**Verdict.** The graph wins. The Document is a node with an edge to every Span that retrieved it, so the question is one pattern; through Langfuse it is a join the agent writes by hand.

> **Screenshot placeholder** `bench/screenshots/bug1-trace-tree.png`: one Bug 1 Trace (refund, thumbs-down) opened, with the `retrieve` Span selected and the three Document ids in its metadata; the attached `user_feedback` Score visible

### Planted Bug 2: Prompt Version v2 makes `search_kb` loop

Question `bug2-traces`: Which Traces call search_kb in a loop?

Expected answer (from the Oracle): `{"traces": ["41870bc726ba78766fd07e1e76b571ae", "8caac4ec16889c3f18a9686b2312af2b", "af05e8119e251039ac2aa9ab7a486fda", "b7a1a8e2c0cc44e9f3f742e8f573b ...}`

**Langfuse UI** (steps written from the Langfuse documentation, to be confirmed in the screenshot pass)

1. In the Traces table, there is no column for how many times a Tool was called, so open Traces one at a time (or filter by Tag `refund` to narrow) and count `search_kb` observations in the tree.
2. Note the Prompt Version on the answering generation (Langfuse's own prompt linking is empty here because the Spans carry the version as an attribute, so it is in the metadata).
3. Repeat for enough Traces to see that the loops sit on one version.

> **Screenshot placeholder** `bench/screenshots/bug2-trace-search-loop.png`: a looping Trace tree with several consecutive `search_kb` observations under the root

**Langfuse public API**

`GET /api/public/v2/observations?name=search_kb&fields=core` returns every `search_kb` Span. Group by `traceId` in your code to find Traces with 4 or more, then fetch each one's answering generation for its metadata.

**Cypher** (`bench/reference/bug2-traces.cypher`)

```cypher
MATCH (t:Trace)-[:ROOT]->(:Span)-[:CHILD*0..]->(:Span)-[:USED_PROMPT]->(v:PromptVersion)
WITH DISTINCT t, v
OPTIONAL MATCH (t)-[:ROOT]->(:Span)-[:CHILD*0..]->(c:Span)-[:CALLED]->(:Tool {name: 'search_kb'})
WITH v, t, count(c) AS searches
WITH v, count(t) AS traces, collect(CASE WHEN searches >= 4 THEN t.id ELSE NULL END) AS looping_traces
WITH v, looping_traces, size(looping_traces) * 1.0 / traces AS looping_rate
ORDER BY looping_rate DESC
LIMIT 1
RETURN looping_traces AS traces
```

**In the Trials**

| System | Correct | Tool calls | Cost | Time |
|---|---|---|---|---|
| R1 | 3/3 | 3.0 | $0.038 | 10 s |
| R1-sh | 3/3 | 6.7 | $0.062 | 27 s |
| R1-cli | 3/3 | 8.3 | $0.058 | 28 s |
| L1 | 3/3 | 9.3 | $0.185 | 25 s |
| L2-sh | 2/3 | 9.3 | $0.085 | 38 s |
| L2 | 1/3 | 14.0 | $0.128 | 45 s |

The three Langfuse CLI misses returned Trace lists that were close but wrong. The follow-up `bug2-rate` is the clearest Langfuse gap in the run: 1 of 9 Langfuse Trials right against 9 of 9 for each Relate System.

**Verdict.** The graph wins on cost and on the follow-up rate. L1 found the Traces as reliably as R1, at 5 times the cost.

### Planted Bug 3: `crm_lookup` timeouts cause retries that inflate cost

Question `bug3-extra-cost`: How much extra cost did that failure add in total?

Expected answer (from the Oracle): `{"extra_cost": 0.88704}`

**Langfuse UI** (steps written from the Langfuse documentation, to be confirmed in the screenshot pass)

1. Filter the Traces table by level `ERROR` (observation level) to find the 13 failed Spans, then open each Trace.
2. In each tree, add up the cost of the failed `crm_lookup` Span's children by hand (two `retry crm_lookup` chains with one generation each, and a `fallback_answer` generation). Langfuse shows a cost per observation and per Trace, but not per subtree.
3. Group by message by eye: timeouts versus connection resets.

> **Screenshot placeholder** `bench/screenshots/bug3-trace-error.png`: a Bug 3 Trace tree with the failed `crm_lookup` observation selected, its ERROR level and status message visible, and its retry and fallback children expanded

**Langfuse public API**

`GET /api/public/v2/observations?level=ERROR&fields=core,usage` for the failed Spans, then `GET /api/public/v2/observations?traceId=<id>&fields=core,usage,basic` per Trace, and walk `parentObservationId` links in your code.

**Cypher** (`bench/reference/bug3-extra-cost.cypher`)

```cypher
MATCH (f:Span)-[:FAILED_WITH]->(e:ErrorSignature)
MATCH (f)-[:CHILD*0..]->(s:Span)
WITH e, f, sum(s.cost) AS span_subtree_cost
WITH e, collect(DISTINCT f.trace_id) AS affected_traces, sum(span_subtree_cost) AS subtree_cost
ORDER BY subtree_cost DESC
LIMIT 1
RETURN subtree_cost AS extra_cost
```

**In the Trials**

| System | Correct | Tool calls | Cost | Time |
|---|---|---|---|---|
| R1 | 3/3 | 2.0 | $0.024 | 6 s |
| R1-sh | 3/3 | 4.7 | $0.050 | 20 s |
| R1-cli | 2/3 | 5.7 | $0.048 | 16 s |
| L1 | 3/3 | 7.0 | $0.092 | 20 s |
| L2-sh | 3/3 | 6.3 | $0.059 | 25 s |
| L2 | 2/3 | 7.0 | $0.088 | 27 s |

**Verdict.** Close. Every System got it, and R1 did it in 2 calls for a quarter of L1's cost. The subtree walk is `CHILD*0..` in Cypher; through Langfuse the agent follows `parentObservationId` itself.

### Planted Bug 4: enterprise Traces are routed to the expensive Model from one Release

Question `bug4-release-environment-segment`: Some Traces are routed to the expensive Model. Where does it come from?

Expected answer (from the Oracle): `{"environment": "production-eu", "release": "2.4.0", "segment": "plan:enterprise"}`

**Langfuse UI** (steps written from the Langfuse documentation, to be confirmed in the screenshot pass)

1. In the Traces table, filter by Model `claude-opus-4` (or look at the Models column), then compare the Release (`version`), Environment and Tags of those 17 Traces.
2. To decide which combination is the culprit and not a decoy, repeat with the Tag `plan:enterprise`, each Environment and each Release, comparing counts.
3. Langfuse dashboards can chart cost by Model and filter by Tag, Release and Environment, but each combination is a separate chart or filter.

> **Screenshot placeholder** `bench/screenshots/bug4-traces-by-model.png`: the Traces table filtered to Model `claude-opus-4` with Release, Environment and Tags columns visible

**Langfuse public API**

`GET /api/public/v2/observations?type=GENERATION&fields=core,model` and `GET /api/public/traces?tags=plan:enterprise&environment=...&version=...`, joined by `traceId` in your code.

**Cypher** (`bench/reference/bug4-release-environment-segment.cypher`)

```cypher
MATCH (t:Trace)-[:ON_RELEASE]->(r:Release), (t)-[:IN_ENVIRONMENT]->(e:Environment), (t)-[:TAGGED]->(g:Tag)
WHERE g.name STARTS WITH 'plan:'
OPTIONAL MATCH (t)-[:ROOT]->(:Span)-[:CHILD*0..]->(:Span)-[:USED_MODEL]->(m:Model {name: 'claude-opus-4'})
WITH r, e, g, t, count(m) > 0 AS expensive
WITH r, e, g, count(t) AS traces, collect(CASE WHEN expensive THEN t.id ELSE NULL END) AS expensive_traces
WHERE size(expensive_traces) >= 3
WITH r, e, g, expensive_traces, size(expensive_traces) * 1.0 / traces AS expensive_share
ORDER BY expensive_share DESC
LIMIT 1
RETURN r.name AS release, e.name AS environment, g.name AS segment
```

**In the Trials**

| System | Correct | Tool calls | Cost | Time |
|---|---|---|---|---|
| R1 | 3/3 | 5.3 | $0.047 | 14 s |
| R1-sh | 3/3 | 4.7 | $0.048 | 19 s |
| R1-cli | 3/3 | 7.0 | $0.054 | 20 s |
| L1 | 3/3 | 16.0 | $0.241 | 46 s |
| L2-sh | 3/3 | 17.0 | $0.125 | 56 s |
| L2 | 3/3 | 19.0 | $0.165 | 57 s |

**Verdict.** A tie on accuracy; the graph wins on effort. Every System found the combination, and the Langfuse Systems took 3 to 4 times the calls and 2.7 to 5 times the cost of R1.

### Planted Bug 5: one Tool reported under both Conventions

Question `bug5-shared-tools`: Which Tools are called from more than one Service?

Expected answer (from the Oracle): `{"tools": ["crm_lookup", "search_kb", "track_shipment"]}`

**Langfuse UI** (steps written from the Langfuse documentation, to be confirmed in the screenshot pass)

1. The Traces and observations tables list Tool Spans by name, but there is no Tool entity and no per-Tool page. Filter observations of type Tool and read the names.
2. To know which Service a Tool belongs to, open an observation and read `resourceAttributes.service.name` in its metadata, for each Tool and each Service.

> **Screenshot placeholder** `bench/screenshots/bug5-tool-observations.png`: the observations table filtered to type Tool, with an observation's metadata showing the `attributes.tool.name` key for one Service and `attributes.gen_ai.tool.name` for the other

**Langfuse public API**

`GET /api/public/v2/observations?type=TOOL&fields=core,metadata`, then group by the Tool name and the Service in metadata in your code. The name is under `attributes.tool.name` for one Service and `attributes.gen_ai.tool.name` for the other.

**Cypher** (`bench/reference/bug5-shared-tools.cypher`)

```cypher
MATCH (sv:Service)<-[:FROM_SERVICE]-(:Trace)-[:ROOT]->(:Span)-[:CHILD*0..]->(:Span)-[:CALLED]->(tool:Tool)
WITH tool, collect(DISTINCT sv.name) AS services
WHERE size(services) > 1
RETURN collect(tool.name) AS tools
```

**In the Trials**

| System | Correct | Tool calls | Cost | Time |
|---|---|---|---|---|
| R1 | 3/3 | 2.0 | $0.023 | 5 s |
| R1-sh | 3/3 | 5.0 | $0.045 | 17 s |
| R1-cli | 3/3 | 5.7 | $0.038 | 18 s |
| L1 | 3/3 | 8.3 | $0.113 | 20 s |
| L2-sh | 2/3 | 3.0 | $0.036 | 214 s |
| L2 | 3/3 | 11.3 | $0.080 | 34 s |

The L2-sh miss is the run's one timeout (600 s).

**Verdict.** The graph wins on effort by having one Tool node per name, whatever attribute it arrived under. The reverse question, `bug5-conventions`, is covered under [Schema Gaps](#schema-gaps).

### Across bugs: Traces hit by more than one Planted Bug

Question `cross-bugs-1-and-2`: Which Traces are hit by both Problem A and Problem B?

Expected answer (from the Oracle): `{"traces": ["8caac4ec16889c3f18a9686b2312af2b", "ba4c42b5cd0b6c9ede4bb0922aa15b49"]}`

**Langfuse UI** (steps written from the Langfuse documentation, to be confirmed in the screenshot pass)

1. Do Bug 1 and Bug 2 as above, writing down the affected Trace ids for each.
2. Intersect the two lists by hand.

> **Screenshot placeholder** `bench/screenshots/cross-hit-traces.png`: one Trace that is hit by two Planted Bugs (for example Trace `8caac4ec...`), showing the outdated Document and the repeated `search_kb` observations

**Langfuse public API**

Run the Bug 1 and Bug 2 API workflows and intersect the Trace ids in your code.

**Cypher** (`bench/reference/cross-bugs-1-and-2.cypher`, which states all four bug definitions and intersects two of them)

```cypher
MATCH (d:Document)<-[:RETRIEVED]-(:Span)<-[:CHILD*0..]-(:Span)<-[:ROOT]-(t:Trace)
WITH d, collect(DISTINCT t) AS retrievers
UNWIND retrievers AS t
OPTIONAL MATCH (t)<-[:JUDGES]-(s:Score {name: 'user_feedback', value: 0})
WITH d, size(retrievers) AS traces, collect(DISTINCT CASE WHEN s IS NULL THEN NULL ELSE t.id END) AS thumbs_down_traces
WHERE size(thumbs_down_traces) >= 3
WITH d, thumbs_down_traces, size(thumbs_down_traces) * 1.0 / traces AS thumbs_down_rate
ORDER BY thumbs_down_rate DESC
LIMIT 1
WITH thumbs_down_traces AS hit_a
MATCH (t:Trace)-[:ROOT]->(:Span)-[:CHILD*0..]->(:Span)-[:USED_PROMPT]->(v:PromptVersion)
WITH DISTINCT hit_a, t, v
OPTIONAL MATCH (t)-[:ROOT]->(:Span)-[:CHILD*0..]->(c:Span)-[:CALLED]->(:Tool {name: 'search_kb'})
WITH hit_a, v, t, count(c) AS searches
WITH hit_a, v, count(t) AS traces, collect(CASE WHEN searches >= 4 THEN t.id ELSE NULL END) AS looping_traces
WITH hit_a, v, looping_traces, size(looping_traces) * 1.0 / traces AS looping_rate
ORDER BY looping_rate DESC
LIMIT 1
WITH hit_a, looping_traces AS hit_b
MATCH (f:Span)-[:FAILED_WITH]->(e:ErrorSignature)
MATCH (f)-[:CHILD*0..]->(s:Span)
WITH hit_a, hit_b, e, f, sum(s.cost) AS span_subtree_cost
WITH hit_a, hit_b, e, collect(DISTINCT f.trace_id) AS affected_traces, sum(span_subtree_cost) AS subtree_cost
ORDER BY subtree_cost DESC
LIMIT 1
WITH hit_a, hit_b, affected_traces AS hit_c
MATCH (t:Trace)-[:ON_RELEASE]->(r:Release), (t)-[:IN_ENVIRONMENT]->(e:Environment), (t)-[:TAGGED]->(g:Tag)
WHERE g.name STARTS WITH 'plan:'
OPTIONAL MATCH (t)-[:ROOT]->(:Span)-[:CHILD*0..]->(:Span)-[:USED_MODEL]->(m:Model {name: 'claude-opus-4'})
WITH hit_a, hit_b, hit_c, r, e, g, t, count(m) > 0 AS expensive
WITH hit_a, hit_b, hit_c, r, e, g, count(t) AS traces, collect(CASE WHEN expensive THEN t.id ELSE NULL END) AS expensive_traces
WHERE size(expensive_traces) >= 3
WITH hit_a, hit_b, hit_c, r, e, g, expensive_traces, size(expensive_traces) * 1.0 / traces AS expensive_share
ORDER BY expensive_share DESC
LIMIT 1
WITH hit_a, hit_b, hit_c, expensive_traces AS hit_d
RETURN [id IN hit_a WHERE id IN hit_b] AS traces
```

**In the Trials**

| System | Correct | Tool calls | Cost | Time |
|---|---|---|---|---|
| R1 | 3/3 | 6.3 | $0.058 | 14 s |
| R1-sh | 3/3 | 7.0 | $0.077 | 28 s |
| R1-cli | 3/3 | 9.7 | $0.071 | 31 s |
| L1 | 3/3 | 23.7 | $0.322 | 60 s |
| L2-sh | 3/3 | 12.7 | $0.120 | 46 s |
| L2 | 1/3 | 18.7 | $0.215 | 65 s |

Both L2 misses ended without a JSON answer. Across the four cross-bug questions, L2 got 5 of 12.

**Verdict.** The graph wins on cost and on the single-command shell. L1 was as accurate, at 5.5 times R1's cost and 4 times the time.

## Single Traces

### Inside one Trace: the path from the root Span to the failed Span

Question `trace-path-to-failed-span`: What is the path from the root Span to the failed Span in Trace 832ddce8977c96b2c2fa8fe406aaee39?

Expected answer (from the Oracle): `{"path": ["support_agent", "crm_lookup"]}`

**Langfuse UI** (steps written from the Langfuse documentation, to be confirmed in the screenshot pass)

1. Search for the Trace id in the Traces table and open it.
2. In the tree view, find the observation with the red ERROR level and read its ancestors up the indentation.

> **Screenshot placeholder** `bench/screenshots/trace-tree-failed-span.png`: a single Trace tree with the failed Span highlighted and its ancestors visible

**Langfuse public API**

`GET /api/public/v2/observations?traceId=<id>&fields=core,basic`, then follow `parentObservationId` from the `ERROR` observation to the root in your code.

**Cypher** (`bench/reference/trace-path-to-failed-span.cypher`)

```cypher
MATCH (:Trace {id: $trace_id})-[:ROOT]->(root:Span)
MATCH path = (root)-[:CHILD*0..]->(:Span)-[:FAILED_WITH]->(:ErrorSignature)
RETURN [span IN nodes(path) WHERE span:Span | span.name] AS path
```

**In the Trials**

| System | Correct | Tool calls | Cost | Time |
|---|---|---|---|---|
| R1 | 3/3 | 2.0 | $0.023 | 7 s |
| R1-sh | 3/3 | 3.7 | $0.040 | 22 s |
| R1-cli | 3/3 | 6.7 | $0.042 | 24 s |
| L1 | 3/3 | 8.0 | $0.065 | 20 s |
| L2-sh | 3/3 | 1.0 | $0.030 | 15 s |
| L2 | 3/3 | 1.3 | $0.025 | 15 s |

**Verdict.** Langfuse's CLI ties or beats the graph here: one command fetches the Trace and the agent reads the path. For a person, the Langfuse trace tree is the better tool.

Inside one Trace, Langfuse is at its strongest. L1 answered all 16 single-Trace questions in every Trial. Before the fix, R1's 5 single-Trace misses all came from the two Schema Gaps.

## Aggregates

### Aggregate: cost per Model

Question `agg-cost-per-model`: What did each of the Models claude-sonnet-4 and claude-opus-4 cost in total?

Expected answer (from the Oracle): `{"claude-opus-4": 1.57692, "claude-sonnet-4": 0.423522}`

**Langfuse UI** (steps written from the Langfuse documentation, to be confirmed in the screenshot pass)

1. Open Dashboards and the Langfuse cost-by-Model chart (or create a custom widget on the observations view with metric total cost, grouped by Model).
2. Read the two totals.

> **Screenshot placeholder** `bench/screenshots/agg-cost-dashboard.png`: the Langfuse dashboard showing cost by Model (claude-sonnet-4 and claude-opus-4)

**Langfuse public API**

`GET /api/public/metrics` with a query on the observations view: metric total cost summed, grouped by the Model name, no filter.

**Cypher** (`bench/reference/agg-cost-per-model.cypher`)

```cypher
MATCH (s:Span)-[:USED_MODEL]->(m:Model)
WHERE s.cost IS NOT NULL
RETURN m.name AS key, sum(s.cost) AS value
```

**In the Trials**

| System | Correct | Tool calls | Cost | Time |
|---|---|---|---|---|
| R1 | 3/3 | 2.0 | $0.021 | 6 s |
| R1-sh | 3/3 | 2.7 | $0.034 | 13 s |
| R1-cli | 3/3 | 2.0 | $0.023 | 15 s |
| L1 | 3/3 | 1.0 | $0.022 | 5 s |
| L2-sh | 2/3 | 5.0 | $0.050 | 20 s |
| L2 | 3/3 | 4.7 | $0.033 | 19 s |

**Verdict.** L1 wins: one tool call, as fast and as cheap as R1. Langfuse has this aggregate built in, and the graph offers nothing extra when there is nothing to follow.

### Aggregate: the five Users with the most Traces

Question `agg-top-users`: Which 5 Users produced the most Traces?

Expected answer (from the Oracle): `{"users": ["cust-1000", "cust-1085", "cust-1391", "cust-1238", "cust-1306"]}`

**Langfuse UI** (steps written from the Langfuse documentation, to be confirmed in the screenshot pass)

1. Open the Users page, which lists each User with its Trace count, and sort by Traces descending.
2. Read the first five; break ties by user id by hand.

> **Screenshot placeholder** `bench/screenshots/agg-users-page.png`: the Users page sorted by Trace count

**Langfuse public API**

`GET /api/public/metrics` with the traces view, dimension `userId`, metric `count`, ordered descending with limit 5.

**Cypher** (`bench/reference/agg-top-users.cypher`)

```cypher
MATCH (t:Trace)-[:FOR_USER]->(u:User)
WITH u, count(t) AS traces
ORDER BY traces DESC, u.id ASC
LIMIT 5
RETURN collect(u.id) AS users
```

**In the Trials**

| System | Correct | Tool calls | Cost | Time |
|---|---|---|---|---|
| R1 | 3/3 | 2.0 | $0.021 | 5 s |
| R1-sh | 3/3 | 3.0 | $0.034 | 14 s |
| R1-cli | 3/3 | 3.3 | $0.029 | 12 s |
| L1 | 3/3 | 2.0 | $0.060 | 7 s |
| L2-sh | 3/3 | 12.0 | $0.082 | 34 s |
| L2 | 3/3 | 14.0 | $0.159 | 46 s |

**Verdict.** A tie on accuracy. L1 matches R1 on calls; the CLI Systems page through Traces and count them.

### Two aggregates every Langfuse System missed

- **`agg-ratings-per-reviewer`** (0 of 9 Langfuse Trials). The Cypher follows `GIVEN_BY` from each Score to a Person. In the Langfuse Round Trip every Score becomes source `API` and its author is lost, so the agents found 15 Scores with no reviewer on them and answered 0 for each reviewer or gave no answer. This is a Round Trip loss, not a Langfuse limitation: Scores entered through Langfuse's own annotation flow should keep their author. The results above are also given without this question.
- **`agg-cost-per-environment`** (0 of 9 Langfuse Trials). The question sums the cost reported on the Spans. All 9 Langfuse answers were the same, 1.428312 and 0.588226 against the expected 1.41888 and 0.581562 (0.7% and 1.1% high). Langfuse computes a cost from its own price table for Spans that report none (see `dev/platforms/README.md`), and its ClickHouse query matches the expected answer only when it keeps the Spans that carry `llm.cost.total`. So the Langfuse totals include those computed costs.

The other 8 aggregates (Traces per Service and per day, average tokens per Model, error counts, average Scores, most-retrieved Document, top Users, cost per Model) are one grouped query in Cypher and one built-in aggregate in Langfuse. Every System got 23 or 24 of 24 Trials on them.

## Similarity

`similar-refund`, `similar-order-status` and `similar-how-to` ask which other Traces on the same day ask the same kind of question as a named one. Langfuse has no semantic search, and the graph has only a full-text index on Span input and output. They are tagged for R2 only (the stretch that adds embeddings) and were not run. The expected answer is the generator's own record of the intent behind each Trace.

## Schema Gaps

A Schema Gap is a question the graph cannot answer because something in the Export was not modelled. The Benchmark found three: two cost R1 single-Trace answers, and one R1 answered only by inference. All three are fixed.

### Fixed: `trace-retrieved-documents-repeated`

Which Documents did Trace bae3a82ce4d7ce652d81855e710dff25 retrieve, best rank first? List a Document once per rank it was returned at.

Expected: `{"documents": ["kb/refund-policy-2024", "kb/returns-faq", "kb/returns-faq"]}`

**Before.** A Span had one `RETRIEVED` relationship per Document, so a Document returned at two ranks kept only one. Every Relate System listed `kb/returns-faq` once: 0 of 9 Trials.

**Fix.** One `RETRIEVED` edge per rank, keyed on `rank`, with `score` on each. After the fix: 9 of 9.

```cypher
MATCH (:Span {trace_id: $trace_id})-[r:RETRIEVED]->(d:Document)
WITH r, d
ORDER BY r.rank
RETURN collect(d.id) AS documents
```

### Fixed: `trace-timeout-milliseconds`

After how many milliseconds did the failed Span in Trace 832ddce8977c96b2c2fa8fe406aaee39 time out?

Expected: `{"timeout_ms": 30000}`

**Before.** Error Signatures drop numbers from the message (so that the same failure groups together), and the raw message was not kept. Relate Systems got 3 of 9. Five of the other six answered `null`, finding no number in the graph; the sixth named the Span's measured duration (33,577 ms), declined to use it and gave no answer.

**Fix.** A failed Span keeps the raw message as `error_message`; the Error Signature is unchanged. After the fix: 9 of 9.

```cypher
MATCH (s:Span {trace_id: $trace_id})-[:FAILED_WITH]->(:ErrorSignature)
RETURN toInteger(split(split(s.error_message, ' after ')[1], ' ms')[0]) AS timeout_ms
```

### Fixed: `bug5-conventions`

Which attribute name does each Service use to report the Tool name?

Expected: `{"support-mobile": "gen_ai.tool.name", "support-web": "tool.name"}`

**Before.** Both attribute names fed one Tool node, so the attribute a Service reports under was not stored. Every Relate System still answered it in all 9 Trials, most likely by inference: the OTel GenAI Service names its Tool Spans `execute_tool <tool>`, which identifies its Convention.

**Fix.** `CALLED` records the attribute that named the Tool. Phoenix adds a derived `tool.name` next to `gen_ai.tool.name`, so `gen_ai.tool.name` takes precedence; the Phoenix and Langfuse Round Trips give the same attributes as the OTLP Sample. After the fix: 3 of 3 on R1.

```cypher
MATCH (sv:Service)<-[:FROM_SERVICE]-(:Trace)-[:ROOT]->(:Span)-[:CHILD*0..]->(:Span)-[c:CALLED]->(:Tool)
RETURN sv.name AS key, head(collect(DISTINCT c.attribute)) AS value
```

## Raw data

`docs/benchmark-data/` holds every Trial record from this run, one JSON object per line. Local paths in denied commands and error reasons are replaced with `<repo>`, `~`, `<tmp>` and `<kit>`; no key or token appears in them.

| File | What it holds | Counted above |
|---|---|---|
| `calibration.jsonl` | Trial 1 for R1, R1-cli, L1 and L2 (55 questions, without `bug1-document`) | R1 and L1 rows only |
| `calibration2.jsonl` | Trial 1 for R1-cli and L2, re-run after their Bash allowlist was fixed | Yes |
| `full.jsonl` | Trials 2 and 3 for R1, R1-cli, L1 and L2 | Yes |
| `sh.jsonl` | Trials 1 to 3 for R1-sh and L2-sh | Yes |
| `gaps-fixed.jsonl`, `gaps-fixed-cli.jsonl` | The first two fixed questions on R1, R1-sh and R1-cli, after their fix | In [After fixing](#after-fixing-the-schema-gaps) only, for R1-sh and R1-cli |
| `r1-all-gaps-fixed.jsonl` | Trials 1 to 3 of every question on R1, on the graph with all three Schema Gaps fixed | In [After fixing](#after-fixing-the-schema-gaps) only |
| `fill-bug1-document.jsonl` | Trial 1 of `bug1-document` for R1 (on the graph before the fix) and L1, run later because calibration skipped that question | Yes |
| `investigate-bug2-rate.jsonl` | Trials 4 and 5 of `bug2-rate` on L1, run with their transcripts kept to find the cause of the repeated wrong answer | No |
| `paired-r1-l1.jsonl` | Trials 1 to 3 of every question on R1 and L1, re-run together on the fixed graph | In [R1 and L1 re-run together](#r1-and-l1-re-run-together) only |
| `l1-rerun-stopped.jsonl` | 82 L1 Trials from a re-run that stopped at its spending cap | No |
| `smoke.jsonl`, `smoke-retry.jsonl` | Runner smoke tests | No |

The R1-cli and L2 rows in `calibration.jsonl` are superseded because their first Bash allowlists were too narrow (L2's did not match the CLI's absolute path and allowed only `GET` commands), so many agents gave up. Each record has the question, System, Trial number, model, outcome and reason, the parsed answer, tool calls, input, output and cache tokens, cost, duration, turns, and any denied commands; from `paired-r1-l1.jsonl` on, every Trial that ran also records its Claude Code version (`n/a` Trials never start Claude Code).

## How to regenerate

```bash
uv run python -m generator          # Sample and Oracle (unchanged by the Benchmark)
uv run python -m bench              # bench/questions.json
uv run pytest tests/test_benchmark_questions.py   # file up to date, and each Cypher returns the expected answer
uv run python -m bench.report       # the tables and figures, from docs/benchmark-data/
```

`scripts/build_sample.py` runs the generator and `bench` together. To rerun the Trials, with Docker running and `relate` on `PATH` (see `bench/README.md`):

```bash
PYTHONPATH=. uv run python dev/platforms/langfuse_trials.py --systems R1 R1-sh R1-cli L1 L2-sh L2 --trials 3 \
  --model claude-sonnet-5-5 --jobs 4 --max-total-usd 80 --out bench/results/my-run
```

## Appendix: ClickHouse SQL (self-hosted only)

Langfuse keeps its data in ClickHouse, and a self-hosted Langfuse can be queried with SQL. It needs a self-hosted Langfuse and database credentials, which a coding agent does not have by default, so SQL is not one of the scored Systems. It is here to show what the same questions take in SQL and to confirm that the data is in Langfuse. `bench/l3_server.py` exposes read-only SQL as an optional System L3, which was not run.

Two things apply to every query:

- Under the pinned Langfuse, OTLP ingestion version 4 writes Spans to the `events_core` table. The older `observations` and `traces` tables stay empty. Scores are in `scores`.
- Langfuse keeps the OpenTelemetry attributes it does not map in `metadata_names` and `metadata_values` (two parallel arrays, keys prefixed `attributes.` or `resourceAttributes.`). A Tool name is under `attributes.tool.name` for one Service and `attributes.gen_ai.tool.name` for the other.

### How the SQL was validated

`dev/platforms/langfuse_sql.py` brings up a disposable Langfuse (the pinned one, with throwaway keys generated in memory and never written), sends the Sample's Traces and Scores, runs every file in `bench/clickhouse/` through the container's own `clickhouse-client`, compares each result with the question's expected answer using `bench/answer.py`, and tears the stack down with its volumes:

```bash
PYTHONPATH=. uv run python dev/platforms/langfuse_sql.py
```

**44 of 45 queries returned the Oracle's answer.** The one difference is `bug3-error-signature`: Langfuse drops the exception type in the Round Trip, so the signature reads `crm_lookup timed out after <n> ms for account <n>` instead of `TimeoutError: crm_lookup timed out after <n> ms for account <n>`. SQL was not written for 8 other answerable questions: `agg-ratings-per-reviewer`, which the Round Trip makes impossible, and `bug1-comments`, `bug3-decoy-failures`, `bug3-release-rule-out`, `bug4-release-rule-out`, `cross-any-problem`, `cross-bugs-3-and-4` and `cross-traces-hit-more-than-once`, which repeat the patterns below.

In SQL, the Planted Bug questions need the retrieval list rebuilt from indexed metadata keys, a hand-written join to `scores`, or a recursive CTE for a subtree, and the cross-bug questions restate every bug as a CTE. Aggregates are one `GROUP BY`. That matches what the agents found through Langfuse's MCP and CLI.

### `bug1-document` (`bench/clickhouse/bug1-document.sql`)

```sql
WITH retrieved AS (
  SELECT DISTINCT trace_id, arrayJoin(arrayMap(t -> t.2, arraySort(t -> toUInt32(extract(t.1, 'documents\\.(\\d+)\\.')), arrayFilter(t -> match(t.1, 'documents\\.\\d+\\.document\\.id$'), arrayZip(metadata_names, metadata_values))))) AS document
  FROM events_core
  WHERE has(metadata_names, 'attributes.retrieval.documents.0.document.id')
),
down AS (SELECT DISTINCT trace_id FROM scores WHERE name = 'user_feedback' AND value = 0),
ranked AS (
  SELECT document, groupArrayIf(trace_id, trace_id IN (SELECT trace_id FROM down)) AS thumbs_down_traces,
         length(thumbs_down_traces) / count() AS thumbs_down_rate
  FROM retrieved GROUP BY document HAVING length(thumbs_down_traces) >= 3
  ORDER BY thumbs_down_rate DESC LIMIT 1
)
SELECT document, thumbs_down_rate FROM ranked
```
### `bug2-traces` (`bench/clickhouse/bug2-traces.sql`)

```sql
WITH searches AS (
  SELECT trace_id, countIf(concat(metadata_values[indexOf(metadata_names, 'attributes.tool.name')], metadata_values[indexOf(metadata_names, 'attributes.gen_ai.tool.name')]) = 'search_kb') AS calls FROM events_core GROUP BY trace_id
),
versioned AS (
  SELECT DISTINCT trace_id, metadata_values[indexOf(metadata_names, 'attributes.prompt.id')] AS prompt, metadata_values[indexOf(metadata_names, 'attributes.llm.prompt_template.version')] AS version
  FROM events_core WHERE metadata_values[indexOf(metadata_names, 'attributes.prompt.id')] != ''
),
ranked AS (
  SELECT prompt, version, groupArrayIf(trace_id, calls >= 4) AS looping_traces,
         length(looping_traces) / count() AS looping_rate
  FROM versioned INNER JOIN searches USING (trace_id)
  GROUP BY prompt, version ORDER BY looping_rate DESC LIMIT 1
)
SELECT looping_traces AS traces FROM ranked
```
### `bug3-extra-cost` (`bench/clickhouse/bug3-extra-cost.sql`)

```sql
WITH RECURSIVE subtree AS (
  SELECT trace_id, span_id AS failed, span_id, total_cost
  FROM events_core WHERE level = 'ERROR'
  UNION ALL
  SELECT c.trace_id, s.failed, c.span_id, c.total_cost
  FROM events_core AS c INNER JOIN subtree AS s ON c.trace_id = s.trace_id AND c.parent_span_id = s.span_id
),
signatures AS (
  SELECT trace_id, span_id AS failed, replaceRegexpAll(status_message, 'cust-\\d+|\\d+', '<n>') AS signature
  FROM events_core WHERE level = 'ERROR'
),
ranked AS (
  SELECT signature, groupUniqArray(trace_id) AS affected_traces, sum(cost) AS subtree_cost
  FROM (
    SELECT s.trace_id AS trace_id, s.signature AS signature, sum(toFloat64(t.total_cost)) AS cost
    FROM signatures AS s INNER JOIN subtree AS t ON s.trace_id = t.trace_id AND s.failed = t.failed
    GROUP BY s.trace_id, s.failed, s.signature
  )
  GROUP BY signature ORDER BY subtree_cost DESC LIMIT 1
)
SELECT subtree_cost AS extra_cost FROM ranked
```
### `bug4-release-environment-segment` (`bench/clickhouse/bug4-release-environment-segment.sql`)

```sql
WITH root AS (
  SELECT trace_id, service_version AS release, environment, arrayFilter(x -> startsWith(x, 'plan:'), tags)[1] AS segment
  FROM events_core WHERE parent_span_id = '' AND segment != ''
),
expensive AS (SELECT DISTINCT trace_id FROM events_core WHERE provided_model_name = 'claude-opus-4'),
ranked AS (
  SELECT release, environment, segment,
         groupArrayIf(trace_id, trace_id IN (SELECT trace_id FROM expensive)) AS expensive_traces,
         length(expensive_traces) / count() AS expensive_share
  FROM root GROUP BY release, environment, segment HAVING length(expensive_traces) >= 3
  ORDER BY expensive_share DESC LIMIT 1
)
SELECT release, environment, segment FROM ranked
```
### `bug5-shared-tools` (`bench/clickhouse/bug5-shared-tools.sql`)

```sql
WITH tools AS (
  SELECT concat(metadata_values[indexOf(metadata_names, 'attributes.tool.name')], metadata_values[indexOf(metadata_names, 'attributes.gen_ai.tool.name')]) AS tool, uniq(service_name) AS services FROM events_core GROUP BY tool HAVING tool != ''
)
SELECT groupArray(tool) AS tools FROM tools WHERE services > 1
```
### `cross-bugs-1-and-2` (`bench/clickhouse/cross-bugs-1-and-2.sql`)

```sql
WITH retrieved AS (
  SELECT DISTINCT trace_id, arrayJoin(arrayMap(t -> t.2, arraySort(t -> toUInt32(extract(t.1, 'documents\\.(\\d+)\\.')), arrayFilter(t -> match(t.1, 'documents\\.\\d+\\.document\\.id$'), arrayZip(metadata_names, metadata_values))))) AS document
  FROM events_core
  WHERE has(metadata_names, 'attributes.retrieval.documents.0.document.id')
),
down AS (SELECT DISTINCT trace_id FROM scores WHERE name = 'user_feedback' AND value = 0),
ranked AS (
  SELECT document, groupArrayIf(trace_id, trace_id IN (SELECT trace_id FROM down)) AS thumbs_down_traces,
         length(thumbs_down_traces) / count() AS thumbs_down_rate
  FROM retrieved GROUP BY document HAVING length(thumbs_down_traces) >= 3
  ORDER BY thumbs_down_rate DESC LIMIT 1
),
searches AS (
  SELECT trace_id, countIf(concat(metadata_values[indexOf(metadata_names, 'attributes.tool.name')], metadata_values[indexOf(metadata_names, 'attributes.gen_ai.tool.name')]) = 'search_kb') AS calls FROM events_core GROUP BY trace_id
),
versioned AS (
  SELECT DISTINCT trace_id, metadata_values[indexOf(metadata_names, 'attributes.prompt.id')] AS prompt, metadata_values[indexOf(metadata_names, 'attributes.llm.prompt_template.version')] AS version
  FROM events_core WHERE metadata_values[indexOf(metadata_names, 'attributes.prompt.id')] != ''
),
looping AS (
  SELECT prompt, version, groupArrayIf(trace_id, calls >= 4) AS looping_traces,
         length(looping_traces) / count() AS looping_rate
  FROM versioned INNER JOIN searches USING (trace_id)
  GROUP BY prompt, version ORDER BY looping_rate DESC LIMIT 1
)
SELECT arrayIntersect((SELECT thumbs_down_traces FROM ranked), (SELECT looping_traces FROM looping)) AS traces
```
### `trace-path-to-failed-span` (`bench/clickhouse/trace-path-to-failed-span.sql`)

```sql
WITH RECURSIVE up AS (
  SELECT span_id, parent_span_id, name, 0 AS depth FROM events_core WHERE trace_id = {trace_id:String} AND level = 'ERROR'
  UNION ALL
  SELECT p.span_id, p.parent_span_id, p.name, up.depth + 1
  FROM events_core AS p INNER JOIN up ON p.span_id = up.parent_span_id WHERE p.trace_id = {trace_id:String}
)
SELECT groupArray(name) AS path FROM (SELECT name FROM up ORDER BY depth DESC)
```
### `agg-cost-per-model` (`bench/clickhouse/agg-cost-per-model.sql`)

```sql
SELECT provided_model_name AS key, sum(toFloat64(total_cost)) AS value
FROM events_core WHERE provided_model_name IN ('claude-sonnet-4', 'claude-opus-4') GROUP BY key
```
### `agg-top-users` (`bench/clickhouse/agg-top-users.sql`)

```sql
SELECT groupArray(user_id) AS users FROM (
  SELECT user_id, count() AS traces FROM events_core WHERE user_id != ''
  GROUP BY user_id ORDER BY traces DESC, user_id ASC LIMIT 5
)
```
### `agg-cost-per-environment` (`bench/clickhouse/agg-cost-per-environment.sql`)

```sql
SELECT environment AS key, sum(toFloat64(total_cost)) AS value
FROM events_core WHERE has(metadata_names, 'attributes.llm.cost.total') GROUP BY key
```
### `bug5-conventions` (`bench/clickhouse/bug5-conventions.sql`)

```sql
SELECT service_name AS key,
       any(if(has(metadata_names, 'attributes.tool.name'), 'tool.name', 'gen_ai.tool.name')) AS value
FROM events_core
WHERE has(metadata_names, 'attributes.tool.name') OR has(metadata_names, 'attributes.gen_ai.tool.name')
GROUP BY service_name
```
### `trace-retrieved-documents-repeated` (`bench/clickhouse/trace-retrieved-documents-repeated.sql`)

```sql
SELECT arrayMap(t -> t.2, arraySort(t -> toUInt32(extract(t.1, 'documents\\.(\\d+)\\.')), arrayFilter(t -> match(t.1, 'documents\\.\\d+\\.document\\.id$'), arrayZip(metadata_names, metadata_values)))) AS documents FROM events_core
WHERE trace_id = {trace_id:String} AND has(metadata_names, 'attributes.retrieval.documents.0.document.id')
```
### `trace-timeout-milliseconds` (`bench/clickhouse/trace-timeout-milliseconds.sql`)

```sql
SELECT toUInt32OrZero(extract(status_message, 'after (\\d+) ms')) AS timeout_ms
FROM events_core WHERE trace_id = {trace_id:String} AND level = 'ERROR'
```
