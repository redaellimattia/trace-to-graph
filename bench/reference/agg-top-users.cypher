MATCH (t:Trace)-[:FOR_USER]->(u:User)
WITH u, count(t) AS traces
ORDER BY traces DESC, u.id ASC
LIMIT 5
RETURN collect(u.id) AS users
