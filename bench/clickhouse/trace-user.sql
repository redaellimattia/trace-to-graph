SELECT anyIf(user_id, user_id != '') AS user, anyIf(session_id, session_id != '') AS session
FROM events_core WHERE trace_id = {trace_id:String}
