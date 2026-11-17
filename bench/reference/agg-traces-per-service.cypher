MATCH (t:Trace)-[:FROM_SERVICE]->(s:Service)
RETURN s.name AS key, count(t) AS value
