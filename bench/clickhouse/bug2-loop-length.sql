WITH searches AS (
  SELECT trace_id, countIf(concat(metadata_values[indexOf(metadata_names, 'attributes.tool.name')], metadata_values[indexOf(metadata_names, 'attributes.gen_ai.tool.name')]) = 'search_kb') AS calls FROM events_core GROUP BY trace_id
),
versioned AS (
  SELECT DISTINCT trace_id, metadata_values[indexOf(metadata_names, 'attributes.prompt.id')] AS prompt, metadata_values[indexOf(metadata_names, 'attributes.llm.prompt_template.version')] AS version
  FROM events_core WHERE metadata_values[indexOf(metadata_names, 'attributes.prompt.id')] != ''
),
ranked AS (
  SELECT prompt, version, groupArrayIf(trace_id, calls >= 4) AS looping_traces,
         length(looping_traces) / count() AS looping_rate
  FROM versioned INNER JOIN searches USING (trace_id)
  GROUP BY prompt, version ORDER BY looping_rate DESC LIMIT 1
)
SELECT max(calls) AS max_calls, countIf(calls = (SELECT max(calls) FROM searches)) AS traces_at_max FROM searches
