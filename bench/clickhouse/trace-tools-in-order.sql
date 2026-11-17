SELECT groupArray(tool) AS tools FROM (
  SELECT concat(metadata_values[indexOf(metadata_names, 'attributes.tool.name')], metadata_values[indexOf(metadata_names, 'attributes.gen_ai.tool.name')]) AS tool FROM events_core WHERE trace_id = {trace_id:String} AND tool != '' ORDER BY start_time
)
