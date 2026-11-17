MATCH (sv:Service)<-[:FROM_SERVICE]-(:Trace)-[:ROOT]->(:Span)-[:CHILD*0..]->(c:Span)-[:CALLED]->(:Tool {name: 'track_shipment'})
RETURN sv.name AS key, count(c) AS value
