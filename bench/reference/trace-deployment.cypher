MATCH (:Trace {id: $trace_id})-[:FROM_SERVICE]->(sv:Service)
MATCH (:Trace {id: $trace_id})-[:ON_RELEASE]->(r:Release)
MATCH (:Trace {id: $trace_id})-[:IN_ENVIRONMENT]->(e:Environment)
RETURN sv.name AS service, r.name AS release, e.name AS environment
