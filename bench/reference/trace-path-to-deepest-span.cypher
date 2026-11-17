MATCH (:Trace {id: $trace_id})-[:ROOT]->(root:Span)
MATCH path = (root)-[:CHILD*0..]->(:Span)
WITH path, length(path) AS depth
ORDER BY depth DESC
LIMIT 1
RETURN [span IN nodes(path) | span.name] AS path
