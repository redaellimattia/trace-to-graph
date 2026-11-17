WITH RECURSIVE subtree AS (
  SELECT trace_id, span_id AS failed, span_id, total_cost
  FROM events_core WHERE level = 'ERROR'
  UNION ALL
  SELECT c.trace_id, s.failed, c.span_id, c.total_cost
  FROM events_core AS c INNER JOIN subtree AS s ON c.trace_id = s.trace_id AND c.parent_span_id = s.span_id
),
signatures AS (
  SELECT trace_id, span_id AS failed, replaceRegexpAll(status_message, 'cust-\\d+|\\d+', '<n>') AS signature
  FROM events_core WHERE level = 'ERROR'
),
ranked AS (
  SELECT signature, groupUniqArray(trace_id) AS affected_traces, sum(cost) AS subtree_cost
  FROM (
    SELECT s.trace_id AS trace_id, s.signature AS signature, sum(toFloat64(t.total_cost)) AS cost
    FROM signatures AS s INNER JOIN subtree AS t ON s.trace_id = t.trace_id AND s.failed = t.failed
    GROUP BY s.trace_id, s.failed, s.signature
  )
  GROUP BY signature ORDER BY subtree_cost DESC LIMIT 1
)
SELECT signature AS error_signature FROM ranked
