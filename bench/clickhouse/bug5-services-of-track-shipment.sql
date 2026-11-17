SELECT service_name AS key, count() AS value
FROM events_core WHERE concat(metadata_values[indexOf(metadata_names, 'attributes.tool.name')], metadata_values[indexOf(metadata_names, 'attributes.gen_ai.tool.name')]) = 'track_shipment' GROUP BY service_name
