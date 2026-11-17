MATCH (d:Document)<-[:RETRIEVED]-(:Span)<-[:CHILD*0..]-(:Span)<-[:ROOT]-(t:Trace)
WITH d, collect(DISTINCT t) AS retrievers
UNWIND retrievers AS t
OPTIONAL MATCH (t)<-[:JUDGES]-(s:Score {name: 'user_feedback', value: 0})
WITH d, size(retrievers) AS traces, collect(DISTINCT CASE WHEN s IS NULL THEN NULL ELSE t.id END) AS thumbs_down_traces
WHERE size(thumbs_down_traces) >= 3
WITH d, thumbs_down_traces, size(thumbs_down_traces) * 1.0 / traces AS thumbs_down_rate
ORDER BY thumbs_down_rate DESC
LIMIT 1
UNWIND thumbs_down_traces AS trace_id
MATCH (:Trace {id: trace_id})<-[:JUDGES]-(s:Score {name: 'user_feedback', value: 0})
WHERE s.comment IS NOT NULL
RETURN collect(DISTINCT s.comment) AS comments
