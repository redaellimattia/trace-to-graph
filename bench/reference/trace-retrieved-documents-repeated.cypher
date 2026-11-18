MATCH (:Span {trace_id: $trace_id})-[r:RETRIEVED]->(d:Document)
WITH r, d
ORDER BY r.rank
RETURN collect(d.id) AS documents
