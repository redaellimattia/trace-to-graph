MATCH (sv:Service)<-[:FROM_SERVICE]-(:Trace)-[:ROOT]->(:Span)-[:CHILD*0..]->(:Span)-[:CALLED]->(tool:Tool)
WITH tool, collect(DISTINCT sv.name) AS services
WHERE size(services) > 1
RETURN tool.name AS tool, services
ORDER BY tool
