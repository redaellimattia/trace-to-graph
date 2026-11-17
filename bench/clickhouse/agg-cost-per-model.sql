SELECT provided_model_name AS key, sum(toFloat64(total_cost)) AS value
FROM events_core WHERE provided_model_name IN ('claude-sonnet-4', 'claude-opus-4') GROUP BY key
