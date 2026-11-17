MATCH (:Trace {id: $trace_id})-[:ROOT]->(:Span)-[:CHILD*1..]->(s:Span)
RETURN s.name AS span_name, s.duration_ms AS duration_ms
ORDER BY s.duration_ms DESC
LIMIT 1
