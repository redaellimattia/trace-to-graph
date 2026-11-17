SELECT sum(toFloat64(total_cost)) AS total_cost FROM events_core WHERE trace_id = {trace_id:String}
