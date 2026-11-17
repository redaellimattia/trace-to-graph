MATCH (s:Score)
RETURN s.name AS key, avg(s.value) AS value
