MATCH (d:Document)<-[:RETRIEVED]-(:Span)<-[:CHILD*0..]-(:Span)<-[:ROOT]-(t:Trace)
WITH d, count(DISTINCT t) AS traces
ORDER BY traces DESC
LIMIT 1
RETURN d.id AS document, traces
