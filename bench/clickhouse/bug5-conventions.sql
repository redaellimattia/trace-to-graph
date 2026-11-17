SELECT service_name AS key,
       any(if(has(metadata_names, 'attributes.tool.name'), 'tool.name', 'gen_ai.tool.name')) AS value
FROM events_core
WHERE has(metadata_names, 'attributes.tool.name') OR has(metadata_names, 'attributes.gen_ai.tool.name')
GROUP BY service_name
