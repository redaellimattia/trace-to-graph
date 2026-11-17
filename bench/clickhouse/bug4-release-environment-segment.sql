WITH root AS (
  SELECT trace_id, service_version AS release, environment, arrayFilter(x -> startsWith(x, 'plan:'), tags)[1] AS segment
  FROM events_core WHERE parent_span_id = '' AND segment != ''
),
expensive AS (SELECT DISTINCT trace_id FROM events_core WHERE provided_model_name = 'claude-opus-4'),
ranked AS (
  SELECT release, environment, segment,
         groupArrayIf(trace_id, trace_id IN (SELECT trace_id FROM expensive)) AS expensive_traces,
         length(expensive_traces) / count() AS expensive_share
  FROM root GROUP BY release, environment, segment HAVING length(expensive_traces) >= 3
  ORDER BY expensive_share DESC LIMIT 1
)
SELECT release, environment, segment FROM ranked
