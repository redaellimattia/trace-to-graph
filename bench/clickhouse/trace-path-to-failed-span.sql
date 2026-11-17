WITH RECURSIVE up AS (
  SELECT span_id, parent_span_id, name, 0 AS depth FROM events_core WHERE trace_id = {trace_id:String} AND level = 'ERROR'
  UNION ALL
  SELECT p.span_id, p.parent_span_id, p.name, up.depth + 1
  FROM events_core AS p INNER JOIN up ON p.span_id = up.parent_span_id WHERE p.trace_id = {trace_id:String}
)
SELECT groupArray(name) AS path FROM (SELECT name FROM up ORDER BY depth DESC)
