WITH retrieved AS (
  SELECT DISTINCT trace_id, arrayJoin(arrayMap(t -> t.2, arraySort(t -> toUInt32(extract(t.1, 'documents\\.(\\d+)\\.')), arrayFilter(t -> match(t.1, 'documents\\.\\d+\\.document\\.id$'), arrayZip(metadata_names, metadata_values))))) AS document FROM events_core
  WHERE has(metadata_names, 'attributes.retrieval.documents.0.document.id')
)
SELECT document, uniq(trace_id) AS traces FROM retrieved GROUP BY document ORDER BY traces DESC LIMIT 1
