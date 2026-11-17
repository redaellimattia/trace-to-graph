MATCH (:Trace {id: $trace_id})-[:ROOT]->(root:Span)
RETURN root.duration_ms AS duration_ms
