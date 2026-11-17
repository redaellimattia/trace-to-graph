SELECT provided_model_name AS key, avg(usage_details['input'] + usage_details['output']) AS value
FROM events_core WHERE provided_model_name != '' GROUP BY key
