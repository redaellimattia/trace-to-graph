SELECT dateDiff('millisecond', start_time, end_time) AS duration_ms
FROM events_core WHERE trace_id = {trace_id:String} AND parent_span_id = ''
