MATCH (:Span {trace_id: $trace_id})-[:USED_MODEL]->(m:Model)
RETURN collect(DISTINCT m.name) AS models
