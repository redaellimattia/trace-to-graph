# Dev platforms

Real Source Platforms (Langfuse and Phoenix) and an OTel Collector, run locally in Docker. You do not need them to use trace-to-graph. They are here to reproduce two results:

- the Round Trips: the Sample is sent into each platform and exported back into `sample/roundtrips/`, so the Adapters are checked against real platform output;
- the Langfuse side of the Benchmark ([bench/README.md](../../bench/README.md)).

| File | Purpose |
|---|---|
| `pins.json` | The one place the Langfuse version, its compose SHA-256, and the Phoenix and Collector images are pinned |
| `stack.py` | `up` and `down`; fetches Langfuse's official compose file at the pinned tag into `.cache/` (gitignored) and refuses it if the SHA-256 differs |
| `docker-compose.yml`, `collector.yaml` | Phoenix and an OTel Collector with a `file` exporter |
| `langfuse.override.yml` | Binds Langfuse to localhost and drops unneeded host ports |
| `send.py`, `export.py` | OTLP and Scores in, Exports out |
| `roundtrip.py` | The whole Round Trip in one command |
| `langfuse_trials.py` | Runs Benchmark Trials, bringing up and always tearing down a disposable Langfuse for the Langfuse Systems (see `bench/README.md`) |
| `langfuse_sql.py` | Runs the Benchmark's ClickHouse SQL (`bench/clickhouse/`) on a disposable Langfuse holding the Sample; `PYTHONPATH=. uv run python dev/platforms/langfuse_sql.py` |
| `demo_langfuse_pane.py` | Sets up the Langfuse pane of the side-by-side demo ([docs/demo-script.md](../../docs/demo-script.md)): Langfuse's MCP server with read-only tools, the key read from the environment at launch |

## Commands

```bash
uv run python dev/platforms/stack.py up      # keys from the environment
uv run python dev/platforms/stack.py down    # removes volumes too
uv run python dev/platforms/roundtrip.py --disposable
uv run python dev/platforms/roundtrip.py --keep   # keys from the environment; leaves the stack up
```

Everything binds to 127.0.0.1. Phoenix runs with auth off, so it needs no keys.

## Keys

Keys come from environment variables only; no `.env` or credential file is ever written. `up` fails and names the missing variables (never values):
`NEXTAUTH_SECRET`, `SALT`, `ENCRYPTION_KEY`, `POSTGRES_PASSWORD`, `CLICKHOUSE_PASSWORD`, `REDIS_AUTH`, `MINIO_ROOT_PASSWORD`, `LANGFUSE_INIT_PROJECT_PUBLIC_KEY`, `LANGFUSE_INIT_PROJECT_SECRET_KEY`, `LANGFUSE_INIT_USER_PASSWORD`.

`roundtrip.py --disposable` generates throwaway random keys in memory, hands them only to `docker compose` and its own HTTP clients, never prints them, and tears the stack down with its volumes. It is for disposable local stacks only. The Langfuse init identity is synthetic (`maintainer@example.com`, org and project `trace-to-graph`). Before writing any Export, `roundtrip.py` refuses text that contains key-like strings or non-synthetic emails.

## Versions

The pinned Langfuse (see `pins.json`) serves OTLP ingest at `/api/public/otel/v1/traces` (JSON or protobuf, header `x-langfuse-ingestion-version: 4`) and the observations API at `/api/public/v2/observations` (cursor pagination). It has no v2 scores read; scores come from `/api/public/v3/scores` (cursor pagination) and are written with `POST /api/public/scores` (a JSON array).

## Exports and what changed on the way

Committed in `sample/roundtrips/`, with versions and counts in `SUMMARY.json`. Each platform returned every Trace, Span and Score of the Sample, and every parent link matched what was sent (counts in `SUMMARY.json`). The Collector's file output matched the Sample's span ids and parents.

Langfuse (`observations_v2.jsonl`, `scores_v3.jsonl`):
- Ids are unchanged lowercase hex (trace 32, span 16). `parentObservationId` is `null` on roots.
- Times are ISO-8601 with millisecond precision, in `startTime` and `endTime`.
- `input.value` and `output.value` become `input` and `output`, and are absent from `metadata`. Other attributes become `metadata["attributes.<key>"]`, resource attributes `metadata["resourceAttributes.<key>"]`, the scope `metadata["scope.name"]`.
- `tag.tags` becomes the `tags` array, `user.id` becomes `userId` and `gen_ai.conversation.id` becomes `sessionId`, both on root observations only. `service.version` becomes `version`. The original keys also stay in `metadata`.
- Token counts become `usageDetails`, and Langfuse computes `costDetails` and `totalCost` itself from its own model price table. Token attribute values arrive as numbers.
- Observation `type` is Langfuse's own guess (`AGENT`, `GENERATION`, `TOOL`, `RETRIEVER`, `CHAIN`). `level` is `ERROR` for status ERROR.
- Span events are dropped, so the exception type and event message are lost. The Sample's failed Spans also set the OTLP status message to the exception message, and Langfuse keeps that as `statusMessage`.
- Langfuse renames `execute_tool <tool>` Spans to `<tool>`.
- `level` is `DEFAULT` for both OK and UNSET status.
- Scores: `source` becomes `API` for every Score, so `ANNOTATION` and `authorUserId` are lost. `stringValue` is gone and `BOOLEAN` values are real booleans. `timestamp` is the time of sending, not the Sample's. The Trace id is under `subject.id`, not `traceId`.

Phoenix (`spans_otlpv1.json`, `trace_annotations.jsonl`):
- The flat list is wrapped as `{"data": [...], "next_cursor": null}`. Field names are snake_case, and every attribute value object carries all value fields with the unused ones `null`.
- Resource attributes and the scope are absent. `kind` is `SPAN_KIND_INTERNAL`, status is `{code, message}`.
- Start and end times are JSON numbers, and 597 of 675 Spans have a time that lost nanosecond precision as a double (for example `1741548382757999872`).
- Phoenix adds OpenInference attributes derived from GenAI ones (`openinference.span.kind`, `llm.model_name`, `llm.token_count.*`, `llm.provider`, `llm.system`, `tool.name`, `output.mime_type`, `session.id`). The original `gen_ai.*` attributes stay.
- `tag.tags` stays one array attribute, not `tag.tags.N`.
- Events are kept. Scores are trace annotations: `score` is a float, `label` carries the boolean text, `annotator_kind` is `CODE` or `HUMAN`, `identifier` is the original Score id. Timestamps are the time of sending.

The OTLP Adapter reads the Phoenix Export without skipped records. Phoenix's all-fields-with-nulls attribute values needed one fix: null value fields are ignored, so `int_value` and `double_value` are no longer hidden behind a null `string_value`. The added OpenInference attributes change nothing: `openinference.span.kind` and `llm.*` already take precedence in the mapping and agree with the `gen_ai.*` ones, so Models, tokens, cost and Prompts are not double-counted. For Tools, `gen_ai.tool.name` takes precedence over the added `tool.name`, so `CALLED.attribute` keeps the original Convention. Numeric nanosecond timestamps parse as integers; the double precision loss is under a millisecond.

## Screenshots

The Round Trip checks Trace trees and Scores through the API; screenshots have to be taken by hand. Run `roundtrip.py --keep` with keys in the environment to leave the stack up, sign in at http://127.0.0.1:3000 as `maintainer@example.com` with `LANGFUSE_INIT_USER_PASSWORD`, then capture:
1. Langfuse, Traces list filtered to `user_feedback` Scores, with the score column visible.
2. Langfuse, one Trace tree for a Bug 1 Trace (refund with a thumbs-down), showing the nested `invoke_agent`, retrieval, generation and tool spans and the attached Scores.
3. Langfuse, one Bug 3 Trace with the `crm_lookup` ERROR observation.
4. Phoenix, the same Traces in the span tree view, with annotations visible.
5. For the Benchmark write-up (`docs/benchmark.md` names each file and where it is used):
   - `bug1-traces-filtered`: Langfuse Traces table filtered to `user_feedback` = 0, Scores column and filter sidebar visible.
   - `bug1-trace-tree`: one Bug 1 Trace with the `retrieve` Span selected, its three Document ids and the attached `user_feedback` Score.
   - `bug2-trace-search-loop`: a looping Trace tree with several consecutive `search_kb` observations.
   - `bug3-trace-error`: a Bug 3 Trace with the failed `crm_lookup` observation selected, ERROR level and status message visible, retry and fallback children expanded.
   - `bug4-traces-by-model`: Traces table filtered to Model `claude-opus-4`, with Release, Environment and Tags columns.
   - `bug5-tool-observations`: observations filtered to type Tool, one observation's metadata showing `attributes.tool.name` and another's `attributes.gen_ai.tool.name`.
   - `cross-hit-traces`: a Trace hit by two Planted Bugs (for example `8caac4ec16889c3f18a9686b2312af2b`).
   - `trace-tree-failed-span`: a single Trace tree with the failed Span highlighted.
   - `agg-cost-dashboard`: the dashboard showing cost by Model.
   - `agg-users-page`: the Users page sorted by Trace count.
6. Save under `bench/screenshots/` for the Benchmark write-up.

## Langfuse Adapter: known gaps against OTLP

The equivalence test (`tests/test_langfuse_equivalence.py`) ingests the Langfuse Round Trip and the OTLP Sample and finds the same graph except for:
- Person and GIVEN_BY: `authorUserId` is null after the round trip. The Adapter maps it when an Export carries it.
- Score `source`, `timestamp` and `string_value`.
- Error Signature `kind` and name: the exception type is lost, so the kind is `Error`. The message and FAILED_WITH edges match.
- Span `status`: only `ERROR` survives. OK and UNSET both read as UNSET.
- Times: millisecond precision.
- Names of `execute_tool` Spans.

## Phoenix: known gaps against OTLP

The equivalence test (`tests/test_phoenix_equivalence.py`) ingests the Phoenix Round Trip (`spans_otlpv1.json` with `trace_annotations.jsonl` as `--scores`) and the OTLP Sample and finds the same graph except for:
- Service, Environment, Release and their edges: resource attributes are absent.
- Times: nanoseconds lost as doubles, within 1 ms.
- Scores come through as trace annotations: `identifier` is the Score id, `result.score` the value, `result.label` the string value (`BOOLEAN` when it reads `True` or `False`, else `NUMERIC`), `result.explanation` the comment. `source` reads `API`, the original `timestamp` is lost, and Person and GIVEN_BY appear only when `user_id` is set (null here).
