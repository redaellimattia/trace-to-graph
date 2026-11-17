SELECT sum(usage_details['input']) AS input_tokens, sum(usage_details['output']) AS output_tokens FROM events_core WHERE trace_id = {trace_id:String}
