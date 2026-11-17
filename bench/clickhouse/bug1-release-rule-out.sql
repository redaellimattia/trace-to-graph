WITH retrieved AS (
  SELECT DISTINCT trace_id, arrayJoin(arrayMap(t -> t.2, arraySort(t -> toUInt32(extract(t.1, 'documents\\.(\\d+)\\.')), arrayFilter(t -> match(t.1, 'documents\\.\\d+\\.document\\.id$'), arrayZip(metadata_names, metadata_values))))) AS document
  FROM events_core
  WHERE has(metadata_names, 'attributes.retrieval.documents.0.document.id')
),
down AS (SELECT DISTINCT trace_id FROM scores WHERE name = 'user_feedback' AND value = 0),
ranked AS (
  SELECT document, groupArrayIf(trace_id, trace_id IN (SELECT trace_id FROM down)) AS thumbs_down_traces,
         length(thumbs_down_traces) / count() AS thumbs_down_rate
  FROM retrieved GROUP BY document HAVING length(thumbs_down_traces) >= 3
  ORDER BY thumbs_down_rate DESC LIMIT 1
)
SELECT groupUniqArray(service_version) AS releases
FROM events_core
WHERE parent_span_id = '' AND trace_id IN (SELECT trace_id FROM retrieved WHERE document = (SELECT document FROM ranked))
