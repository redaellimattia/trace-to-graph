SELECT countIf(level = 'ERROR') AS failed_spans,
       countIf(level = 'ERROR' AND status_message LIKE '%timed out%') AS timeouts,
       countIf(level = 'ERROR' AND status_message LIKE '%connection reset%') AS resets
FROM events_core
