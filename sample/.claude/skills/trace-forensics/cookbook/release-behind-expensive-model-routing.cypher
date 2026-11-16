MATCH (t:Trace)-[:ON_RELEASE]->(r:Release), (t)-[:IN_ENVIRONMENT]->(e:Environment), (t)-[:TAGGED]->(g:Tag)
WHERE g.name STARTS WITH 'plan:'
OPTIONAL MATCH (t)-[:ROOT]->(:Span)-[:CHILD*0..]->(:Span)-[:USED_MODEL]->(m:Model {name: 'claude-opus-4'})
WITH r, e, g, t, count(m) > 0 AS expensive
WITH r, e, g, count(t) AS traces, collect(CASE WHEN expensive THEN t.id ELSE NULL END) AS expensive_traces
WHERE size(expensive_traces) >= 3
RETURN r.name AS release, e.name AS environment, g.name AS segment, 'claude-opus-4' AS model, expensive_traces, size(expensive_traces) * 1.0 / traces AS expensive_share
ORDER BY expensive_share DESC
LIMIT 3
