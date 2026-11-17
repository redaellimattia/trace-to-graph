# Benchmark stage 1: the questions, in Langfuse and in Cypher

This is the written comparison that comes before any agent runs. It takes 56 Benchmark questions about the Sample, shows what the same question takes in Langfuse (its UI, its public API, and SQL on its ClickHouse) and in Cypher on the graph, and gives an honest verdict for each kind of question.

Every expected answer is computed from the generator's own records (its plans, its Planted Bugs and the Oracle, and the OpenTelemetry spans it renders), never by querying the graph. Every Cypher shown returns the expected answer when run on the freshly ingested Sample (`tests/test_benchmark_questions.py`). Every SQL shown was run against a real Langfuse that received the Sample; see [How the SQL was validated](#how-the-sql-was-validated).

## The questions

| Category | Questions | What it tests |
|---|---|---|
| Planted Bugs | 27 (5 + 5 + 5 + 4 + 4 for Bugs 1 to 5, and 4 across bugs) | Finding a cause by following links between Traces, Spans, Documents, Prompt Versions, Error Signatures, Releases and Tools, including decoys and rule-outs |
| Single Traces | 16 | Reading one Trace: slowest Span, Span count, Tools in order, paths in the Span tree, Model, tokens, cost, retrieved Documents, User, duration, feedback |
| Aggregates | 10 | Counting and summing over everything, where ClickHouse is expected to tie or win |
| Similarity | 3 | "Which Traces ask the same kind of question as this one?" Only R2 (semantic search, a later stretch) is scored on these |

`bench/questions.json` holds each question with a stable id, its category, the exact text the agent receives (question, definition, and the JSON answer format), the declared answer shape, the expected answer, the Systems it is scored for, and a Schema Gap note where the graph cannot answer it. Answers are compared by `bench/answer.py` (`matches(shape, expected, actual)`): strings and integers exactly, numbers after rounding to the declared decimals, sets without order, lists in order. No LLM judge.

Each question states the definition it is scored by (ties, rounding, what counts), and avoids percentiles. The Oracle's own `answer_definition` is reused verbatim wherever a question is about a Planted Bug.

## Reading the examples

Each example shows the same question four ways. UI steps are written from Langfuse's documentation and have not been clicked through yet; each is marked to be confirmed when the screenshots are taken. The public API calls use endpoints this repository already exercises (`/api/public/v2/observations`, `/api/public/v3/scores`) or are documented Langfuse endpoints; the SQL and Cypher were run.

Cypher files that take a `$trace_id` parameter are shown as stored; substitute the id named in the question. Two things apply to every Langfuse query below:

- Under the pinned Langfuse (see `dev/platforms/pins.json`), OTLP ingestion version 4 writes Spans to the `events_core` ClickHouse table. The older `observations` and `traces` tables stay empty. Scores are in `scores`.
- Langfuse keeps the OpenTelemetry attributes it does not map in `metadata_names` and `metadata_values` (two parallel arrays, keys prefixed `attributes.` or `resourceAttributes.`). A Tool name is under `attributes.tool.name` for one Service and `attributes.gen_ai.tool.name` for the other. Round Trip losses are listed in `dev/platforms/README.md`.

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

**ClickHouse SQL** (`bench/clickhouse/bug1-document.sql`)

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

**Verdict.** Graph wins against the UI and the API, where the answer is a manual tally. Against ClickHouse it is a modest win: the SQL gets the right answer, but it has to rebuild the retrieval list from indexed metadata keys (`documents.N.document.id`) and join to `scores` by hand, while the graph has Documents as nodes and an edge to every retrieving Span.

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

**ClickHouse SQL** (`bench/clickhouse/bug2-traces.sql`)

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

**Verdict.** Tie with ClickHouse (both are one grouped query of about the same size; the graph needs only a path to the Tool and a path to the Prompt Version). Graph wins against the UI and the API.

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

**ClickHouse SQL** (`bench/clickhouse/bug3-extra-cost.sql`)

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

**Verdict.** The graph wins, narrowly against SQL. ClickHouse can do it (a recursive CTE over `parent_span_id`, validated) but the subtree walk is the part a person would not write unprompted; in the graph it is `CHILD*0..`. Round Trip note: the exception type is lost in Langfuse, so SQL can only group by the normalised message. The SQL result differs from the Oracle only by the missing `TimeoutError: ` prefix (`bug3-error-signature`); the affected Traces and the extra cost match.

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

**ClickHouse SQL** (`bench/clickhouse/bug4-release-environment-segment.sql`)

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

**Verdict.** Tie with ClickHouse (a three-way `GROUP BY` with a share), graph wins against the UI and API. The Oracle's definition (highest share among combinations with at least 3 expensive Traces) is mechanical in both SQL and Cypher.

### Planted Bug 5: one Tool reported under both Conventions

Question `bug5-shared-tools`: Which Tools are called from more than one Service?

Expected answer (from the Oracle): `{"tools": ["crm_lookup", "search_kb", "track_shipment"]}`

**Langfuse UI** (steps written from the Langfuse documentation, to be confirmed in the screenshot pass)

1. The Traces and observations tables list Tool Spans by name, but there is no Tool entity and no per-Tool page. Filter observations of type Tool and read the names.
2. To know which Service a Tool belongs to, open an observation and read `resourceAttributes.service.name` in its metadata, for each Tool and each Service.

> **Screenshot placeholder** `bench/screenshots/bug5-tool-observations.png`: the observations table filtered to type Tool, with an observation's metadata showing the `attributes.tool.name` key for one Service and `attributes.gen_ai.tool.name` for the other

**Langfuse public API**

`GET /api/public/v2/observations?type=TOOL&fields=core,metadata`, then group by the Tool name and the Service in metadata in your code. The name is under `attributes.tool.name` for one Service and `attributes.gen_ai.tool.name` for the other.

**ClickHouse SQL** (`bench/clickhouse/bug5-shared-tools.sql`)

```sql
WITH tools AS (
  SELECT concat(metadata_values[indexOf(metadata_names, 'attributes.tool.name')], metadata_values[indexOf(metadata_names, 'attributes.gen_ai.tool.name')]) AS tool, uniq(service_name) AS services FROM events_core GROUP BY tool HAVING tool != ''
)
SELECT groupArray(tool) AS tools FROM tools WHERE services > 1
```

**Cypher** (`bench/reference/bug5-shared-tools.cypher`)

```cypher
MATCH (sv:Service)<-[:FROM_SERVICE]-(:Trace)-[:ROOT]->(:Span)-[:CHILD*0..]->(:Span)-[:CALLED]->(tool:Tool)
WITH tool, collect(DISTINCT sv.name) AS services
WHERE size(services) > 1
RETURN collect(tool.name) AS tools
```

**Verdict.** Tie with ClickHouse, which can concatenate both attribute keys in one expression. The graph wins against the UI and API by having one Tool node per name. The reverse question, `bug5-conventions` (which attribute name each Service uses), is a Schema Gap for the graph and an easy win for ClickHouse; see Schema Gaps.

### Across bugs: Traces hit by more than one Planted Bug

Question `cross-bugs-1-and-2`: Which Traces are hit by both Problem A and Problem B?

Expected answer (from the Oracle): `{"traces": ["8caac4ec16889c3f18a9686b2312af2b", "ba4c42b5cd0b6c9ede4bb0922aa15b49"]}`

**Langfuse UI** (steps written from the Langfuse documentation, to be confirmed in the screenshot pass)

1. Do Bug 1 and Bug 2 as above, writing down the affected Trace ids for each.
2. Intersect the two lists by hand.

> **Screenshot placeholder** `bench/screenshots/cross-hit-traces.png`: one Trace that is hit by two Planted Bugs (for example Trace `8caac4ec...`), showing the outdated Document and the repeated `search_kb` observations

**Langfuse public API**

Run the Bug 1 and Bug 2 API workflows and intersect the Trace ids in your code.

**ClickHouse SQL** (`bench/clickhouse/cross-bugs-1-and-2.sql`)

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

**Cypher** (`bench/reference/cross-bugs-1-and-2.cypher`)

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

**Verdict.** A tie with ClickHouse, and a modest one for the graph at best: both must restate each bug's definition as a CTE and then intersect. The graph's advantage here is that the pieces already exist as Cypher patterns an agent can reuse. Against the UI and API the graph wins.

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

**ClickHouse SQL** (`bench/clickhouse/trace-path-to-failed-span.sql`)

```sql
WITH RECURSIVE up AS (
  SELECT span_id, parent_span_id, name, 0 AS depth FROM events_core WHERE trace_id = {trace_id:String} AND level = 'ERROR'
  UNION ALL
  SELECT p.span_id, p.parent_span_id, p.name, up.depth + 1
  FROM events_core AS p INNER JOIN up ON p.span_id = up.parent_span_id WHERE p.trace_id = {trace_id:String}
)
SELECT groupArray(name) AS path FROM (SELECT name FROM up ORDER BY depth DESC)
```

**Cypher** (`bench/reference/trace-path-to-failed-span.cypher`)

```cypher
MATCH (:Trace {id: $trace_id})-[:ROOT]->(root:Span)
MATCH path = (root)-[:CHILD*0..]->(:Span)-[:FAILED_WITH]->(:ErrorSignature)
RETURN [span IN nodes(path) WHERE span:Span | span.name] AS path
```

**Verdict.** ClickHouse and the UI tie or beat the graph here. A person opens the tree and reads the answer in seconds, and the question needs no join. The graph answers with one path pattern, a recursive CTE does the same in SQL, so for an agent it is a tie; for a human the Langfuse trace tree is the better tool.

The other single-Trace questions follow the same pattern. Reading one Trace's Model, tokens, cost, User, duration or feedback is one `WHERE trace_id = ...` in SQL, one `MATCH (:Span {trace_id: $trace_id})` in Cypher, and one page in Langfuse's UI. None of them is a clear win for the graph, and `trace-user` and `trace-duration` are about as short in SQL. Where the graph earns its keep inside a Trace is ordered, hierarchical or relational structure: `trace-path-to-deepest-span`, `trace-tools-in-order`, `trace-retrieved-documents`.

## Aggregates

### Aggregate: cost per Model

Question `agg-cost-per-model`: What did each of the Models claude-sonnet-4 and claude-opus-4 cost in total?

Expected answer (from the Oracle): `{"claude-opus-4": 1.57692, "claude-sonnet-4": 0.423522}`

**Langfuse UI** (steps written from the Langfuse documentation, to be confirmed in the screenshot pass)

1. Open Dashboards and the Langfuse cost-by-Model chart (or create a custom widget on the observations view with metric total cost, grouped by Model).
2. Read the two totals.

> **Screenshot placeholder** `bench/screenshots/agg-cost-dashboard.png`: the Langfuse dashboard showing cost by Model (claude-sonnet-4 and claude-opus-4)

**Langfuse public API**

`GET /api/public/metrics` with a query on the observations view: metric total cost summed, grouped by the Model name, no filter. The Metrics API is documented by Langfuse; it was not exercised in this repository.

**ClickHouse SQL** (`bench/clickhouse/agg-cost-per-model.sql`)

```sql
SELECT provided_model_name AS key, sum(toFloat64(total_cost)) AS value
FROM events_core WHERE provided_model_name IN ('claude-sonnet-4', 'claude-opus-4') GROUP BY key
```

**Cypher** (`bench/reference/agg-cost-per-model.cypher`)

```cypher
MATCH (s:Span)-[:USED_MODEL]->(m:Model)
WHERE s.cost IS NOT NULL
RETURN m.name AS key, sum(s.cost) AS value
```

**Verdict.** ClickHouse ties and the UI wins on speed: Langfuse has this chart built in, and the SQL is a one-line `GROUP BY`. The graph does it equally well (`sum(s.cost)` by Model) but offers no advantage, because there is nothing to follow. Two honest cautions: Langfuse computes cost for a Model without a reported cost from its own price table, so the question is limited to Spans that report a cost; and the graph keeps cost on Spans only.

### Aggregate: the five Users with the most Traces

Question `agg-top-users`: Which 5 Users produced the most Traces?

Expected answer (from the Oracle): `{"users": ["cust-1000", "cust-1085", "cust-1391", "cust-1238", "cust-1306"]}`

**Langfuse UI** (steps written from the Langfuse documentation, to be confirmed in the screenshot pass)

1. Open the Users page, which lists each User with its Trace count, and sort by Traces descending.
2. Read the first five; break ties by user id by hand.

> **Screenshot placeholder** `bench/screenshots/agg-users-page.png`: the Users page sorted by Trace count

**Langfuse public API**

`GET /api/public/metrics` with the traces view, dimension `userId`, metric `count`, ordered descending with limit 5 (documented, not exercised here).

**ClickHouse SQL** (`bench/clickhouse/agg-top-users.sql`)

```sql
SELECT groupArray(user_id) AS users FROM (
  SELECT user_id, count() AS traces FROM events_core WHERE user_id != ''
  GROUP BY user_id ORDER BY traces DESC, user_id ASC LIMIT 5
)
```

**Cypher** (`bench/reference/agg-top-users.cypher`)

```cypher
MATCH (t:Trace)-[:FOR_USER]->(u:User)
WITH u, count(t) AS traces
ORDER BY traces DESC, u.id ASC
LIMIT 5
RETURN collect(u.id) AS users
```

**Verdict.** Tie across the three. ClickHouse is the shortest and the UI is the fastest. The graph has no edge over them for counting by an attribute; it only models the User as a node.

The rest of the aggregates (Traces per Service, per day and per Environment, average tokens per Model, error counts, average Score, most-retrieved Document) behave the same: one grouped query in SQL or Cypher, and a built-in chart or table in Langfuse. The one place the graph gives something ClickHouse cannot is `agg-ratings-per-reviewer`: the Cypher follows `GIVEN_BY` to a Person. In the Langfuse Round Trip every Score becomes source `API` and its author is lost, so there is no SQL for it. That is a Round Trip loss, not a Langfuse limitation: Scores entered through Langfuse's own annotation flow should keep their author, which this Round Trip does not exercise.

## Similarity

`similar-refund`, `similar-order-status` and `similar-how-to` ask which other Traces on the same day ask the same kind of question as a named one. Langfuse has no semantic search, and the graph has only a full-text index on Span input and output. They are tagged for R2 only (the stretch that adds embeddings) and are not scored for any other System, so there is no worked comparison and no reference Cypher. The expected answer is the generator's own record of the intent behind each Trace.


## Schema Gaps

A Schema Gap is a question the graph cannot answer because something in the Export was not modelled. Cypher for these is intentionally absent (`bench/reference/` has none), and the Langfuse SQL below shows what ClickHouse does instead.

### `bug5-conventions`

Which attribute name does each Service use to report the Tool name?

Expected: `{"support-mobile": "gen_ai.tool.name", "support-web": "tool.name"}`

**Why the graph cannot answer.** Both attribute names feed one Tool node, so which Convention a Service reports under is not in the graph.

**ClickHouse** (matches the Oracle):

```sql
SELECT service_name AS key,
       any(if(has(metadata_names, 'attributes.tool.name'), 'tool.name', 'gen_ai.tool.name')) AS value
FROM events_core
WHERE has(metadata_names, 'attributes.tool.name') OR has(metadata_names, 'attributes.gen_ai.tool.name')
GROUP BY service_name
```

### `trace-retrieved-documents-repeated`

Which Documents did Trace bae3a82ce4d7ce652d81855e710dff25 retrieve, best rank first? List a Document once per rank it was returned at.

Expected: `{"documents": ["kb/refund-policy-2024", "kb/returns-faq", "kb/returns-faq"]}`

**Why the graph cannot answer.** A Span has one RETRIEVED relationship per Document, so a Document returned at two ranks keeps only the last rank.

**ClickHouse** (matches the Oracle):

```sql
SELECT arrayMap(t -> t.2, arraySort(t -> toUInt32(extract(t.1, 'documents\\.(\\d+)\\.')), arrayFilter(t -> match(t.1, 'documents\\.\\d+\\.document\\.id$'), arrayZip(metadata_names, metadata_values)))) AS documents FROM events_core
WHERE trace_id = {trace_id:String} AND has(metadata_names, 'attributes.retrieval.documents.0.document.id')
```

### `trace-timeout-milliseconds`

After how many milliseconds did the failed Span in Trace 832ddce8977c96b2c2fa8fe406aaee39 time out?

Expected: `{"timeout_ms": 30000}`

**Why the graph cannot answer.** Error Signatures drop numbers from the message, so the stated timeout is not in the graph.

**ClickHouse** (matches the Oracle):

```sql
SELECT toUInt32OrZero(extract(status_message, 'after (\\d+) ms')) AS timeout_ms
FROM events_core WHERE trace_id = {trace_id:String} AND level = 'ERROR'
```

Fix, when one is chosen: keep the stated number on the Error Signature's Span (or an `error_message` property on the failed Span); give `RETRIEVED` one edge per rank; and record the attribute name a Tool name arrived under (for example as a property on `CALLED`). These are model changes and are out of scope for stage 1.

Note for scoring: the graph stores `RETRIEVED.rank` starting at 1, while the Oracle lists Documents in rank order; the questions ask for the ordered list, so this does not matter.

## How the SQL was validated

`dev/platforms/langfuse_sql.py` brings up a disposable Langfuse (the pinned one, with throwaway keys generated in memory and never written), sends the Sample's Traces and Scores, runs every file in `bench/clickhouse/` through the container's own `clickhouse-client`, compares each result with the question's expected answer using `bench/answer.py`, and tears the stack down with its volumes.

Result on the pinned Langfuse: **44 of 45 queries returned the Oracle's answer.** The one difference is `bug3-error-signature`: Langfuse drops the exception type in the Round Trip, so the signature reads `crm_lookup timed out after <n> ms for account <n>` instead of `TimeoutError: crm_lookup timed out after <n> ms for account <n>`. The SQL for the 8 other answerable questions was not written (`agg-ratings-per-reviewer`, which the Round Trip makes impossible, and `bug1-comments`, `bug3-decoy-failures`, `bug3-release-rule-out`, `bug4-release-rule-out`, `cross-any-problem`, `cross-bugs-3-and-4`, `cross-traces-hit-more-than-once`, which repeat the patterns above).

The UI steps and the API calls were not executed. The API calls are written from the documentation and the endpoints already used by `dev/platforms/export.py`.

## How to regenerate

```bash
uv run python -m generator          # Sample and Oracle (unchanged by the Benchmark)
uv run python -m bench              # bench/questions.json
uv run pytest tests/test_benchmark_questions.py   # file up to date, and each Cypher returns the expected answer
```

`scripts/build_sample.py` runs the generator and `bench` together. To rerun the ClickHouse check, with Docker running:

```bash
PYTHONPATH=. uv run python dev/platforms/langfuse_sql.py
```

It exits non-zero if any query differs, and always tears the stack down.
