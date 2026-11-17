SELECT arrayMap(t -> t.2, arraySort(t -> toUInt32(extract(t.1, 'documents\\.(\\d+)\\.')), arrayFilter(t -> match(t.1, 'documents\\.\\d+\\.document\\.id$'), arrayZip(metadata_names, metadata_values)))) AS documents FROM events_core
WHERE trace_id = {trace_id:String} AND has(metadata_names, 'attributes.retrieval.documents.0.document.id')
