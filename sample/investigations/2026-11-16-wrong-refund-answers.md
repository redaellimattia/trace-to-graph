# Why are refund answers wrong?

## Answer

Refund answers are wrong when the `retrieve` Span ranks the outdated Document `kb/refund-policy-2023` first. That Document says refunds are allowed within 60 days, but the current `kb/refund-policy-2024` says 30. All 12 Traces that retrieved the 2023 Document answered "60 days", and 10 of them got a thumbs-down: `0a35c94e`, `324e219f`, `37db066e`, `6ccf1177`, `80f18beb`, `8caac4ec`, `ba4c42b5`, `d6853cba`, `e5938f43`, `fa94ff91`. Release and Model do not explain it: the stale Document appears on both releases and with both Models at about the same rate.

## Evidence

| Document at rank 1 | Traces | With feedback | Thumbs-down | Thumbs-down rate | Answer says |
|---|---|---|---|---|---|
| `kb/refund-policy-2023` ("60 days") | 12 | 12 | 10 | 83% | 60 days in 12 of 12 |
| `kb/refund-policy-2024` ("30 days") | 23 | 13 | 2 | 15% | 30 days in 23 of 23 |

- No Trace retrieved both refund Documents. Each refund Trace saw exactly one version, always at rank 1. The 2023 retrieval scores were 0.900 to 0.919.
- Baseline: 18 of the 71 Traces with feedback got a thumbs-down, out of 100 Traces in total. The 2023 Document alone accounts for 10 of those 18.
- All 12 stale answers read "According to our policy: Refund policy (2023): purchases can be refunded within 60 days." The agent repeated the retrieved text exactly, so the problem is what was retrieved, not how the LLM used it.
- The stale Document shows up the same way across releases and Models: release 1.8.1 / gpt-4o-mini had 7 stale of 20 refund Traces, and release 2.3.0 / claude-sonnet-4 had 5 stale of 15.
- In the Cookbook ranking, the next Documents are `kb/returns-faq` at a 29% thumbs-down rate and `kb/account-setup` at 25%. Both are near the baseline, and the returns-faq figure includes the stale-refund Traces.

## Diagram

```mermaid
flowchart LR
  SC1(["Score user_feedback=0"]) -->|JUDGES| T1["Trace 0a35c94e"]
  T1 -->|ROOT| S1("Span support_agent")
  S1 -->|CHILD| S2("Span retrieve")
  S2 -->|RETRIEVED| D1[("kb/refund-policy-2023")]
  SC2(["Score user_feedback=0"]) -->|JUDGES| T2["Trace 324e219f"]
  T2 -->|ROOT| S3("Span support_agent")
  S3 -->|CHILD| S4("Span retrieve")
  S4 -->|RETRIEVED| D1
  SCX(["+8 more thumbs-down Scores"]) -->|JUDGES| TX["+8 more Traces"]
  TX -->|ROOT| SX("+8 more Spans")
  SX -->|RETRIEVED| D1
  style D1 fill:#fdd,stroke:#c00
```

## Cypher

Cookbook `document-behind-thumbs-down.cypher`: Documents ranked by thumbs-down rate.

```cypher
MATCH (d:Document)<-[:RETRIEVED]-(:Span)<-[:CHILD*0..]-(:Span)<-[:ROOT]-(t:Trace)
WITH d, collect(DISTINCT t) AS retrievers
UNWIND retrievers AS t
OPTIONAL MATCH (t)<-[:JUDGES]-(s:Score {name: 'user_feedback', value: 0})
WITH d, size(retrievers) AS traces, collect(DISTINCT CASE WHEN s IS NULL THEN NULL ELSE t.id END) AS thumbs_down_traces
WHERE size(thumbs_down_traces) >= 3
RETURN d.id AS document, thumbs_down_traces, size(thumbs_down_traces) * 1.0 / traces AS thumbs_down_rate
ORDER BY thumbs_down_rate DESC
LIMIT 3
```

Content of each Document, to see the 60-day and 30-day conflict.

```cypher
MATCH (d:Document) RETURN d.id AS id, substring(d.content, 0, 200) AS content
```

Thumbs-down rate and retrieval rank for the 2023 and 2024 refund Documents.

```cypher
MATCH (t:Trace)-[:ROOT]->(:Span)-[:CHILD*0..]->(s:Span)-[r:RETRIEVED]->(d:Document)
WHERE d.id STARTS WITH 'kb/refund-policy'
WITH d.id AS doc, t, min(r.rank) AS best_rank
OPTIONAL MATCH (t)<-[:JUDGES]-(sc:Score {name: 'user_feedback'})
WITH doc, t, best_rank, max(CASE WHEN sc.value = 0 THEN 1 ELSE 0 END) AS down, count(sc) AS scored
RETURN doc, count(t) AS traces, sum(down) AS thumbs_down, sum(CASE WHEN scored > 0 THEN 1 ELSE 0 END) AS with_feedback, collect(DISTINCT best_rank) AS ranks
ORDER BY doc
```

Checks that the answer text follows the retrieved Document, split by feedback.

```cypher
MATCH (t:Trace)-[:ROOT]->(root:Span)-[:CHILD*0..]->(s:Span)-[:RETRIEVED]->(d:Document)
WHERE d.id STARTS WITH 'kb/refund-policy'
WITH t, root, collect(DISTINCT d.id) AS docs
OPTIONAL MATCH (t)<-[:JUDGES]-(sc:Score {name: 'user_feedback'})
RETURN docs, root.name AS root_span, sc.value AS feedback,
  CASE WHEN root.output CONTAINS '60 days' THEN '60' WHEN root.output CONTAINS '30 days' THEN '30' ELSE 'other' END AS answer_days,
  count(t) AS traces
ORDER BY traces DESC
```

Every Trace that retrieved the stale Document, with rank, score, feedback and answer.

```cypher
MATCH (t:Trace)-[:ROOT]->(:Span)-[:CHILD*0..]->(s:Span)-[r:RETRIEVED]->(d:Document {id: 'kb/refund-policy-2023'})
MATCH (t)-[:ROOT]->(root:Span)
OPTIONAL MATCH (t)<-[:JUDGES]-(sc:Score {name: 'user_feedback'})
RETURN t.id AS trace, s.name AS retriever_span, r.rank AS rank, r.score AS score, sc.value AS feedback, substring(root.output, 0, 120) AS answer
ORDER BY feedback, trace
```

Rules out Release and Model as the cause.

```cypher
MATCH (t:Trace)-[:ROOT]->(:Span)-[:CHILD*0..]->(s:Span)-[:RETRIEVED]->(d:Document)
WHERE d.id STARTS WITH 'kb/refund-policy'
WITH DISTINCT t, d.id AS doc
OPTIONAL MATCH (t)-[:ON_RELEASE]->(r:Release)
OPTIONAL MATCH (t)-[:ROOT]->(:Span)-[:CHILD*0..]->(:Span)-[:USED_MODEL]->(m:Model)
RETURN doc, r.name AS release, collect(DISTINCT m.name) AS models, count(DISTINCT t) AS traces
ORDER BY doc, release
```

Baseline feedback across all Traces.

```cypher
MATCH (t:Trace)
OPTIONAL MATCH (t)<-[:JUDGES]-(sc:Score {name: 'user_feedback'})
RETURN count(DISTINCT t) AS traces, count(DISTINCT CASE WHEN sc IS NOT NULL THEN t END) AS with_feedback, count(DISTINCT CASE WHEN sc.value = 0 THEN t END) AS thumbs_down
```

## Schema Gaps

The graph shows that the stale Document is retrieved, but not why the retriever picks it over the 2024 version. There is no index or Document version metadata: no `Document.valid_from`/`superseded` property and no `(Document)-[:SUPERSEDED_BY]->(Document)`. The retrieval query text is also not stored on `RETRIEVED`. The fix is outside the graph: remove or deprecate `kb/refund-policy-2023` in the knowledge base index.
