MATCH (:Span {trace_id: $trace_id})-[:USED_PROMPT]->(v:PromptVersion)
RETURN v.prompt AS prompt, v.version AS prompt_version
