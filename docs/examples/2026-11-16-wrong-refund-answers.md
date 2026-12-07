# Why are refund answers wrong?

## Answer

The `retrieve` Span ranks the outdated Document `kb/refund-policy-2023` ("refunded within 60 days") first in 12 Traces, and the agent quotes it word for word. In every one of those 12 Traces the answer gives the 60-day window, while the current `kb/refund-policy-2024` says 30 days. 10 of the 12 Traces got a thumbs-down, all with the comment "refund window was wrong". The 23 Traces that retrieved only the 2024 policy all answered "30 days" and got 2 thumbs-down. The problem shows up on all four Releases (1.8.1, 1.9.0, 2.3.0, 2.4.0), so no single Release introduced it. The 10 thumbs-down Traces are `d6853cba`, `e5938f43`, `324e219f`, `37db066e`, `80f18beb`, `8caac4ec`, `ba4c42b5`, `0a35c94e`, `fa94ff91` and `6ccf1177`.

## Evidence

Thumbs-down rate per retrieved Document (top rows):

| Document | Traces | Thumbs-down | Rate |
|---|---|---|---|
| kb/refund-policy-2023 | 12 | 10 | 83% |
| kb/returns-faq | 58 | 17 | 29% |
| kb/account-setup | 28 | 7 | 25% |
| kb/billing-cycles | 38 | 7 | 18% |
| kb/refund-policy-2024 | 23 | 2 | 9% |

Refund Traces, grouped by which policy Document was retrieved:

| Retrieved | Traces | Thumbs-down | Thumbs-up | Answer says "60 days" | Answer says "30 days" | Rank of 2023 doc |
|---|---|---|---|---|---|---|
| 2023 only | 12 | 10 | 2 | 12 | 0 | 1 |
| 2024 only | 23 | 2 | 11 | 0 | 23 | n/a |

No Trace retrieved both versions. Release split of 2023-policy Traces: 1.8.1 = 3, 1.9.0 = 4, 2.3.0 = 2, 2.4.0 = 3.

Example Trace `0a35c94e`: the user asks "I was charged for order 10210 and want my money back. Can I get a refund?" The `retrieve` Span returns `kb/refund-policy-2023` at rank 1, and the agent answers "According to our policy: Refund policy (2023): purchases can be refunded within 60 days." The Score comment is "refund window was wrong".

## Diagram

```mermaid
flowchart LR
  SC1(["Score user_feedback=0"]) -->|JUDGES| T1["Trace 0a35c94e"]
  T1 -->|ROOT| S1("Span invoke_agent support_agent")
  S1 -->|CHILD| S2("Span retrieve")
  S2 -->|RETRIEVED rank 1| D1[("kb/refund-policy-2023")]
  SC2(["Score user_feedback=0"]) -->|JUDGES| T2["Trace d6853cba"]
  T2 -->|ROOT| S3("Span invoke_agent support_agent")
  S3 -->|CHILD| S4("Span retrieve")
  S4 -->|RETRIEVED rank 1| D1
  X["+8 more thumbs-down Traces"] -.->|RETRIEVED| D1
  T3["23 Traces with 2024 policy"] -.->|RETRIEVED| D2[("kb/refund-policy-2024")]
  style D1 fill:#fdd,stroke:#c00
```

## Cypher

Cookbook `document-behind-thumbs-down.cypher`: find the Documents with the highest thumbs-down rate.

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

Count Traces and thumbs-down for every Document, with its content.

```cypher
MATCH (d:Document)<-[r:RETRIEVED]-(:Span)<-[:CHILD*0..]-(:Span)<-[:ROOT]-(t:Trace)
OPTIONAL MATCH (t)<-[:JUDGES]-(s:Score {name: 'user_feedback', value: 0})
WITH d, count(DISTINCT t) AS traces, count(DISTINCT CASE WHEN s IS NULL THEN NULL ELSE t END) AS thumbs_down
RETURN d.id AS document, traces, thumbs_down, substring(d.content, 0, 160) AS content
ORDER BY thumbs_down DESC
```

Compare feedback and the refund window in the answer, 2023 policy against 2024 policy.

```cypher
MATCH (t:Trace)-[:ROOT]->(root:Span)-[:CHILD*0..]->(s:Span)-[r:RETRIEVED]->(d:Document)
WHERE d.id STARTS WITH 'kb/refund-policy'
OPTIONAL MATCH (t)<-[:JUDGES]-(sc:Score {name: 'user_feedback'})
WITH t, root, collect(DISTINCT d.id) AS policies, min(CASE WHEN d.id = 'kb/refund-policy-2023' THEN r.rank END) AS rank_2023, collect(DISTINCT sc.value) AS feedback
WITH t, root, CASE WHEN 'kb/refund-policy-2023' IN policies AND 'kb/refund-policy-2024' IN policies THEN 'both' WHEN 'kb/refund-policy-2023' IN policies THEN '2023 only' ELSE '2024 only' END AS retrieved, rank_2023, feedback
RETURN retrieved, count(*) AS traces,
  sum(CASE WHEN 0.0 IN feedback THEN 1 ELSE 0 END) AS thumbs_down,
  sum(CASE WHEN 1.0 IN feedback THEN 1 ELSE 0 END) AS thumbs_up,
  sum(CASE WHEN root.output CONTAINS '60 days' THEN 1 ELSE 0 END) AS says_60_days,
  sum(CASE WHEN root.output CONTAINS '30 days' THEN 1 ELSE 0 END) AS says_30_days,
  collect(DISTINCT rank_2023) AS ranks_2023
ORDER BY retrieved
```

Split policy retrievals by Release, to rule out a single bad Release.

```cypher
MATCH (t:Trace)-[:ROOT]->(root:Span)-[:CHILD*0..]->(s:Span)-[r:RETRIEVED]->(d:Document)
WHERE d.id STARTS WITH 'kb/refund-policy'
OPTIONAL MATCH (t)-[:ON_RELEASE]->(rel:Release)
RETURN d.id AS document, rel.name AS release, s.name AS retriever_span, r.rank AS rank, count(DISTINCT t) AS traces
ORDER BY document, release
```

List the feedback comments on thumbs-down Traces that retrieved the 2023 policy.

```cypher
MATCH (t:Trace)-[:ROOT]->(:Span)-[:CHILD*0..]->(:Span)-[:RETRIEVED]->(:Document {id: 'kb/refund-policy-2023'})
MATCH (t)<-[:JUDGES]-(sc:Score {name: 'user_feedback', value: 0})
RETURN sc.comment AS comment, count(DISTINCT t) AS traces
```

## Schema Gaps

The graph shows which policy Document caused the wrong answers. It cannot show why the retriever picked the 2023 version over the 2024 one for these 12 queries. `Document` has no validity date or status property, and there is no `(Document)-[:SUPERSEDED_BY]->(Document)` relationship. The `retrieve` Span's index or filter configuration is not modelled either. Related fact the graph does show: the 2023 Document is still in the retrievable corpus, and it ranks first whenever it is returned.
