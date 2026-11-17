SELECT toString(toDate(start_time)) AS key, count() AS value FROM events_core WHERE parent_span_id = '' GROUP BY key
