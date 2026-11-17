WITH RECURSIVE down AS (
  SELECT span_id, [name] AS path FROM events_core WHERE trace_id = {trace_id:String} AND parent_span_id = ''
  UNION ALL
  SELECT c.span_id, arrayPushBack(down.path, c.name)
  FROM events_core AS c INNER JOIN down ON c.parent_span_id = down.span_id WHERE c.trace_id = {trace_id:String}
)
SELECT path FROM down ORDER BY length(path) DESC LIMIT 1
