SELECT uniq(trace_id) AS traces,
       uniqIf(trace_id, trace_id IN (SELECT trace_id FROM scores WHERE name = 'user_feedback' AND value = 0)) AS thumbs_down_traces
FROM events_core
WHERE arrayExists(v -> v = 'kb/refund-policy-2024', arrayMap(t -> t.2, arraySort(t -> toUInt32(extract(t.1, 'documents\\.(\\d+)\\.')), arrayFilter(t -> match(t.1, 'documents\\.\\d+\\.document\\.id$'), arrayZip(metadata_names, metadata_values)))))
