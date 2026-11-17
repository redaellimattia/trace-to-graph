MATCH (s:Span {trace_id: $trace_id})
RETURN sum(s.cost) AS total_cost
