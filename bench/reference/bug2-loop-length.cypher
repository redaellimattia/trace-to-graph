MATCH (t:Trace)-[:ROOT]->(:Span)-[:CHILD*0..]->(c:Span)-[:CALLED]->(:Tool {name: 'search_kb'})
WITH t, count(c) AS calls
WITH max(calls) AS max_calls, collect(calls) AS all_calls
RETURN max_calls, size([c IN all_calls WHERE c = max_calls]) AS traces_at_max
