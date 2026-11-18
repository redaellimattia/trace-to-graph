MATCH (sv:Service)<-[:FROM_SERVICE]-(:Trace)-[:ROOT]->(:Span)-[:CHILD*0..]->(:Span)-[c:CALLED]->(:Tool)
RETURN sv.name AS key, head(collect(DISTINCT c.attribute)) AS value
