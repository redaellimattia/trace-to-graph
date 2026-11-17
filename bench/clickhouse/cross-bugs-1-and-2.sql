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
),
searches AS (
  SELECT trace_id, countIf(concat(metadata_values[indexOf(metadata_names, 'attributes.tool.name')], metadata_values[indexOf(metadata_names, 'attributes.gen_ai.tool.name')]) = 'search_kb') AS calls FROM events_core GROUP BY trace_id
),
versioned AS (
  SELECT DISTINCT trace_id, metadata_values[indexOf(metadata_names, 'attributes.prompt.id')] AS prompt, metadata_values[indexOf(metadata_names, 'attributes.llm.prompt_template.version')] AS version
  FROM events_core WHERE metadata_values[indexOf(metadata_names, 'attributes.prompt.id')] != ''
),
looping AS (
  SELECT prompt, version, groupArrayIf(trace_id, calls >= 4) AS looping_traces,
         length(looping_traces) / count() AS looping_rate
  FROM versioned INNER JOIN searches USING (trace_id)
  GROUP BY prompt, version ORDER BY looping_rate DESC LIMIT 1
)
SELECT arrayIntersect((SELECT thumbs_down_traces FROM ranked), (SELECT looping_traces FROM looping)) AS traces
