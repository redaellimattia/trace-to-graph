# trace-to-graph

Turns exported agent traces into one connected graph so a coding agent can answer why an agent behaved the way it did, across every trace rather than one at a time.

## Traces

**Trace**:
One end-to-end execution of the observed agent, from the incoming request to the final answer.
_Avoid_: run, execution, conversation

**Span**:
One timed step inside a Trace, such as an LLM call, a tool call or a retrieval. Spans form a tree under the Trace.
_Avoid_: observation, event, step

**Session**:
A group of Traces that belong to the same ongoing interaction, as reported by the source platform.
_Avoid_: conversation, thread

**Score**:
A judgement attached to a Trace or Span, from a human, a user or an evaluator.
_Avoid_: feedback, rating, eval result

## Sources

**Export**:
A file of Traces taken out of an observability or eval platform, or written by an OTel Collector.
_Avoid_: dump, backup

**Source Platform**:
The tool an Export came from, such as Langfuse, Phoenix or Braintrust.
_Avoid_: provider, vendor, backend

**Convention**:
A published vocabulary of span attribute names, such as OpenInference or OTel GenAI.
_Avoid_: schema, standard, semconv

**Adapter**:
The part that reads one Export format and turns each of its records into a Span Record.
_Avoid_: importer, parser, connector

**Span Record**:
The single platform-independent shape every Adapter produces, and the only input the graph is built from.
_Avoid_: normalized span, canonical span

## The graph

**Shared Entity**:
A value that recurs across Traces, such as a Tool, Model, Document or User, kept as one node that every Trace using it points to.
_Avoid_: dimension, lookup, tag (Tag is itself one kind of Shared Entity)

**User**:
An end user of the observed agent.
_Avoid_: customer, person, account

**Person**:
Someone on the team operating the observed agent, such as a reviewer who scored Traces or the author of a Prompt Version.
_Avoid_: user, annotator, author

**Prompt** / **Prompt Version**:
A named prompt and one specific revision of it. A Span uses a Prompt Version, never a Prompt directly.
_Avoid_: template

**Error Signature**:
An error reduced to its kind and message with ids and numbers removed, so equivalent failures share one node.
_Avoid_: exception, error type

**Schema Gap**:
A question that the graph cannot answer because something in the Export was not modelled; fixed by adding to the graph, not by working around it in the query.
_Avoid_: missing feature, limitation

## Investigating

**Investigation**:
One question asked about the graph and the work a coding agent does to answer it.
_Avoid_: query, analysis

**Investigation Report**:
The written result of an Investigation: the answer, the queries that produced it and a diagram of the relevant part of the graph.
_Avoid_: answer file, output

**Cookbook**:
The curated set of reference queries that ship with the forensics skill, one per kind of question.
_Avoid_: query library, examples

## Evaluating

**Sample**:
The committed synthetic dataset of Traces, in each supported Export format and as a prebuilt graph.
_Avoid_: fixture, demo data, seed data

**Planted Bug**:
A deliberate fault built into the Sample so that some questions have a known correct answer.
_Avoid_: scenario, injected failure

**Oracle**:
The record of Planted Bugs kept by the generator, from which every Benchmark answer is computed without querying the graph.
_Avoid_: ground truth, answer key

**Benchmark**:
The fixed set of questions asked of every System, scored against the Oracle.
_Avoid_: eval, test suite

**System**:
One way of answering Benchmark questions: a store plus the tools a coding agent may use against it.
_Avoid_: arm, variant, backend

**Trial**:
One attempt by one System at one Benchmark question.
_Avoid_: run, attempt, sample

**Round Trip**:
Sending the same Sample Traces into a real Source Platform and exporting them back out, to prove an Adapter against real output.
_Avoid_: re-export, replay
