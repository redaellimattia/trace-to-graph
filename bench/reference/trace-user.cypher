MATCH (:Trace {id: $trace_id})-[:FOR_USER]->(u:User)
MATCH (:Trace {id: $trace_id})-[:IN_SESSION]->(session:Session)
RETURN u.id AS user, session.id AS session
