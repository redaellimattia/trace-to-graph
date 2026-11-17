MATCH (s:Span)-[:USED_MODEL]->(m:Model)
WHERE s.cost IS NOT NULL
RETURN m.name AS key, sum(s.cost) AS value
