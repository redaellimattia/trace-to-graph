from trace_to_graph.graph import Statement

GRAPH_TYPE = Statement(
    """ALTER CURRENT GRAPH TYPE SET {
  (:Trace => {id STRING}),
  (:Span => {
    trace_id STRING, span_id STRING, name STRING, kind STRING,
    start_time STRING, end_time STRING, duration_ms FLOAT, status STRING,
    input STRING, output STRING, input_tokens INTEGER, output_tokens INTEGER, cost FLOAT,
    error_message STRING
  }),
  (:Tool => {name STRING}),
  (:Model => {name STRING}),
  (:Provider => {name STRING}),
  (:User => {id STRING}),
  (:Session => {id STRING}),
  (:Service => {name STRING}),
  (:Environment => {name STRING}),
  (:Release => {name STRING}),
  (:Agent => {name STRING}),
  (:Tag => {name STRING}),
  (:Document => {id STRING, content STRING}),
  (:ErrorSignature => {name STRING, kind STRING, message STRING}),
  (:Prompt => {name STRING}),
  (:PromptVersion => {prompt STRING, version STRING}),
  (:Score => {
    id STRING, name STRING, value FLOAT, string_value STRING, data_type STRING,
    source STRING, comment STRING, timestamp STRING
  }),
  (:Person => {id STRING}),
  (:Trace)-[:ROOT]->(:Span),
  (:Score)-[:GIVEN_BY]->(:Person),
  (:Score)-[:JUDGES]->(),
  (:Span)-[:CHILD]->(:Span),
  (:Span)-[:CALLED => {attribute STRING}]->(:Tool),
  (:Span)-[:USED_MODEL]->(:Model),
  (:Model)-[:FROM_PROVIDER]->(:Provider),
  (:Span)-[:BY_AGENT]->(:Agent),
  (:Trace)-[:TAGGED]->(:Tag),
  (:Span)-[:FAILED_WITH]->(:ErrorSignature),
  (:Span)-[:USED_PROMPT]->(:PromptVersion),
  (:PromptVersion)-[:VERSION_OF]->(:Prompt),
  (:Span)-[:RETRIEVED => {rank INTEGER, score FLOAT}]->(:Document),
  (:Trace)-[:FOR_USER]->(:User),
  (:Trace)-[:IN_SESSION]->(:Session),
  (:Trace)-[:FROM_SERVICE]->(:Service),
  (:Trace)-[:IN_ENVIRONMENT]->(:Environment),
  (:Trace)-[:ON_RELEASE]->(:Release),
  CONSTRAINT trace_key FOR (t:Trace) REQUIRE t.id IS KEY,
  CONSTRAINT span_key FOR (s:Span) REQUIRE (s.trace_id, s.span_id) IS KEY,
  CONSTRAINT tool_key FOR (t:Tool) REQUIRE t.name IS KEY,
  CONSTRAINT model_key FOR (m:Model) REQUIRE m.name IS KEY,
  CONSTRAINT provider_key FOR (p:Provider) REQUIRE p.name IS KEY,
  CONSTRAINT user_key FOR (u:User) REQUIRE u.id IS KEY,
  CONSTRAINT agent_key FOR (a:Agent) REQUIRE a.name IS KEY,
  CONSTRAINT tag_key FOR (g:Tag) REQUIRE g.name IS KEY,
  CONSTRAINT service_key FOR (s:Service) REQUIRE s.name IS KEY,
  CONSTRAINT environment_key FOR (e:Environment) REQUIRE e.name IS KEY,
  CONSTRAINT release_key FOR (r:Release) REQUIRE r.name IS KEY,
  CONSTRAINT document_key FOR (d:Document) REQUIRE d.id IS KEY,
  CONSTRAINT error_signature_key FOR (e:ErrorSignature) REQUIRE e.name IS KEY,
  CONSTRAINT prompt_key FOR (p:Prompt) REQUIRE p.name IS KEY,
  CONSTRAINT prompt_version_key FOR (v:PromptVersion) REQUIRE (v.prompt, v.version) IS KEY,
  CONSTRAINT person_key FOR (p:Person) REQUIRE p.id IS KEY,
  CONSTRAINT score_key FOR (s:Score) REQUIRE s.id IS KEY,
  CONSTRAINT session_key FOR (s:Session) REQUIRE s.id IS KEY
}""",
    {},
)

SPAN_TEXT_INDEX = Statement(
    "CREATE FULLTEXT INDEX span_text IF NOT EXISTS FOR (s:Span) ON EACH [s.input, s.output]", {}
)
