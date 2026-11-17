MATCH (t:Trace)-[:IN_ENVIRONMENT]->(e:Environment), (t)-[:ROOT]->(:Span)-[:CHILD*0..]->(s:Span)
RETURN e.name AS key, sum(s.cost) AS value
