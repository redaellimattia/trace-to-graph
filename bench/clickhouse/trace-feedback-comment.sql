SELECT toInt64(value) AS value, comment FROM scores WHERE trace_id = {trace_id:String} AND name = 'user_feedback'
