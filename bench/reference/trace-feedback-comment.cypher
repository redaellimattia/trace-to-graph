MATCH (:Trace {id: $trace_id})<-[:JUDGES]-(s:Score {name: 'user_feedback'})
RETURN s.value AS value, s.comment AS comment
