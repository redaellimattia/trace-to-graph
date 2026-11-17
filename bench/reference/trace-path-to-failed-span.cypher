MATCH (:Trace {id: $trace_id})-[:ROOT]->(root:Span)
MATCH path = (root)-[:CHILD*0..]->(:Span)-[:FAILED_WITH]->(:ErrorSignature)
RETURN [span IN nodes(path) WHERE span:Span | span.name] AS path
