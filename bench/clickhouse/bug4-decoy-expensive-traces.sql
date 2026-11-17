SELECT uniq(trace_id) AS traces, sum(toFloat64(total_cost)) AS total_cost
FROM events_core
WHERE trace_id IN (SELECT trace_id FROM events_core WHERE provided_model_name = 'claude-opus-4')
