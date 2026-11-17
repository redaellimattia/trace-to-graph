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
UNWIND hit_a + hit_b + hit_c + hit_d AS id
WITH id, count(*) AS problems
WHERE problems > 1
RETURN collect(id) AS traces
