SELECT groupUniqArrayIf(provided_model_name, provided_model_name != '') AS models FROM events_core WHERE trace_id = {trace_id:String}
