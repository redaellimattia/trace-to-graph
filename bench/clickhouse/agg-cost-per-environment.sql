SELECT environment AS key, sum(toFloat64(total_cost)) AS value
FROM events_core WHERE has(metadata_names, 'attributes.llm.cost.total') GROUP BY key
