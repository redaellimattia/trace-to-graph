MATCH (:Service {name: 'support-mobile'})<-[:FROM_SERVICE]-(t:Trace)
OPTIONAL MATCH (t)-[:ROOT]->(:Span)-[:CHILD*0..]->(c:Span)-[:CALLED]->(:Tool {name: 'search_kb'})
WITH t, count(c) AS searches
RETURN sum(CASE WHEN searches >= 4 THEN 1 ELSE 0 END) AS looping_traces
