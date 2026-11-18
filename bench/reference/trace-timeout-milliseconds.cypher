MATCH (s:Span {trace_id: $trace_id})-[:FAILED_WITH]->(:ErrorSignature)
RETURN toInteger(split(split(s.error_message, ' after ')[1], ' ms')[0]) AS timeout_ms
