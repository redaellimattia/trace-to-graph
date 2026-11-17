MATCH (f:Span)-[:FAILED_WITH]->(e:ErrorSignature)
MATCH (f)-[:CHILD*0..]->(s:Span)
WITH e, f, sum(s.cost) AS span_subtree_cost
WITH e, collect(DISTINCT f.trace_id) AS affected_traces, sum(span_subtree_cost) AS subtree_cost
ORDER BY subtree_cost DESC
LIMIT 1
UNWIND affected_traces AS trace_id
MATCH (:Trace {id: trace_id})-[:ON_RELEASE]->(r:Release)
RETURN collect(DISTINCT r.name) AS releases
