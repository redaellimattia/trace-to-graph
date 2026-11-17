MATCH (s:Span {trace_id: $trace_id})
RETURN count(s) AS span_count
