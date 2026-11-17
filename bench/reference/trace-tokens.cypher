MATCH (s:Span {trace_id: $trace_id})
RETURN sum(s.input_tokens) AS input_tokens, sum(s.output_tokens) AS output_tokens
