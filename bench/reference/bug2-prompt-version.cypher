MATCH (t:Trace)-[:ROOT]->(:Span)-[:CHILD*0..]->(:Span)-[:USED_PROMPT]->(v:PromptVersion)
WITH DISTINCT t, v
OPTIONAL MATCH (t)-[:ROOT]->(:Span)-[:CHILD*0..]->(c:Span)-[:CALLED]->(:Tool {name: 'search_kb'})
WITH v, t, count(c) AS searches
WITH v, count(t) AS traces, collect(CASE WHEN searches >= 4 THEN t.id ELSE NULL END) AS looping_traces
WITH v, looping_traces, size(looping_traces) * 1.0 / traces AS looping_rate
ORDER BY looping_rate DESC
LIMIT 1
RETURN v.prompt AS prompt, v.version AS prompt_version
