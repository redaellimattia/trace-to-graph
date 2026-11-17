MATCH (:Span)-[:FAILED_WITH]->(e:ErrorSignature)
RETURN count(*) AS failed_spans,
  sum(CASE WHEN e.message CONTAINS 'timed out' THEN 1 ELSE 0 END) AS timeouts,
  sum(CASE WHEN e.message CONTAINS 'connection reset' THEN 1 ELSE 0 END) AS resets
