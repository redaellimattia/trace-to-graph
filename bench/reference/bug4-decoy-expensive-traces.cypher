MATCH (t:Trace)-[:ROOT]->(:Span)-[:CHILD*0..]->(:Span)-[:USED_MODEL]->(:Model {name: 'claude-opus-4'})
WITH DISTINCT t
MATCH (t)-[:ROOT]->(:Span)-[:CHILD*0..]->(s:Span)
RETURN count(DISTINCT t) AS traces, sum(s.cost) AS total_cost
