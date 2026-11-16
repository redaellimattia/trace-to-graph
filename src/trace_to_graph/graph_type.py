from trace_to_graph.graph import Statement

GRAPH_TYPE = Statement(
    """ALTER CURRENT GRAPH TYPE SET {
  (:Trace => {id STRING}),
  (:Span => {
    trace_id STRING, span_id STRING, name STRING, kind STRING,
    start_time STRING, end_time STRING, duration_ms FLOAT, status STRING,
    input STRING, output STRING, input_tokens INTEGER, output_tokens INTEGER, cost FLOAT
  }),
  (:Tool => {name STRING}),
  (:Model => {name STRING}),
  (:Provider => {name STRING}),
  (:Trace)-[:ROOT]->(:Span),
  (:Span)-[:CHILD]->(:Span),
  (:Span)-[:CALLED]->(:Tool),
  (:Span)-[:USED_MODEL]->(:Model),
  (:Model)-[:FROM_PROVIDER]->(:Provider),
  CONSTRAINT trace_key FOR (t:Trace) REQUIRE t.id IS KEY,
  CONSTRAINT span_key FOR (s:Span) REQUIRE (s.trace_id, s.span_id) IS KEY,
  CONSTRAINT tool_key FOR (t:Tool) REQUIRE t.name IS KEY,
  CONSTRAINT model_key FOR (m:Model) REQUIRE m.name IS KEY,
  CONSTRAINT provider_key FOR (p:Provider) REQUIRE p.name IS KEY
}""",
    {},
)
