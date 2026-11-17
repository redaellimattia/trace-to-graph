SELECT toUInt32OrZero(extract(status_message, 'after (\\d+) ms')) AS timeout_ms
FROM events_core WHERE trace_id = {trace_id:String} AND level = 'ERROR'
