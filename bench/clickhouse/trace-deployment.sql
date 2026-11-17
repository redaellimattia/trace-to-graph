SELECT any(service_name) AS service, any(service_version) AS release, any(environment) AS environment
FROM events_core WHERE trace_id = {trace_id:String}
