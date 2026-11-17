MATCH (:Trace)-[:ROOT]->(root:Span)
RETURN substring(root.start_time, 0, 10) AS key, count(*) AS value
