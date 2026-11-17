MATCH (s:Span)-[:USED_MODEL]->(m:Model)
RETURN m.name AS key, avg(s.input_tokens + s.output_tokens) AS value
