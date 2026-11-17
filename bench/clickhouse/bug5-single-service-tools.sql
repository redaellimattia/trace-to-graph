WITH tools AS (
  SELECT concat(metadata_values[indexOf(metadata_names, 'attributes.tool.name')], metadata_values[indexOf(metadata_names, 'attributes.gen_ai.tool.name')]) AS tool, uniq(service_name) AS services FROM events_core GROUP BY tool HAVING tool != ''
)
SELECT groupArray(tool) AS tools FROM tools WHERE services = 1
