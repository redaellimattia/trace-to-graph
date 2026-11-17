MATCH (:Document {id: 'kb/refund-policy-2024'})<-[:RETRIEVED]-(:Span)<-[:CHILD*0..]-(:Span)<-[:ROOT]-(t:Trace)
WITH DISTINCT t
OPTIONAL MATCH (t)<-[:JUDGES]-(s:Score {name: 'user_feedback', value: 0})
RETURN count(DISTINCT t) AS traces, count(DISTINCT s) AS thumbs_down_traces
