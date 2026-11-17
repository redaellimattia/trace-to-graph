MATCH (s:Span {trace_id: $trace_id})-[:CALLED]->(t:Tool)
WITH s, t
ORDER BY s.start_time
RETURN collect(t.name) AS tools
