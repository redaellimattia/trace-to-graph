SELECT metadata_values[indexOf(metadata_names, 'attributes.prompt.id')] AS prompt, metadata_values[indexOf(metadata_names, 'attributes.llm.prompt_template.version')] AS prompt_version
FROM events_core WHERE trace_id = {trace_id:String} AND metadata_values[indexOf(metadata_names, 'attributes.prompt.id')] != ''
