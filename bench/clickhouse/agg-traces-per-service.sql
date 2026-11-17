SELECT service_name AS key, uniq(trace_id) AS value FROM events_core GROUP BY key
