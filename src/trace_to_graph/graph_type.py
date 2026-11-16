from trace_to_graph.graph import Statement

GRAPH_TYPE = Statement(
    """ALTER CURRENT GRAPH TYPE SET {
  (:Trace => {id STRING}),
  (:Span => {
    trace_id STRING, span_id STRING, name STRING, kind STRING,
    start_time STRING, end_time STRING, duration_ms FLOAT, status STRING,
    input STRING, output STRING
  }),
  (:Tool => {name STRING}),
  (:Trace)-[:ROOT]->(:Span),
  (:Span)-[:CHILD]->(:Span),
  (:Span)-[:CALLED]->(:Tool),
  CONSTRAINT trace_key FOR (t:Trace) REQUIRE t.id IS KEY,
  CONSTRAINT span_key FOR (s:Span) REQUIRE (s.trace_id, s.span_id) IS KEY,
  CONSTRAINT tool_key FOR (t:Tool) REQUIRE t.name IS KEY
}""",
    {},
)
