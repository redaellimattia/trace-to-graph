MATCH (s:Score {name: 'answer_quality'})-[:GIVEN_BY]->(p:Person)
RETURN p.id AS key, count(s) AS value
