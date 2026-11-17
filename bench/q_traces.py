import re
from collections.abc import Callable

from generator.plan import CURRENT_REFUND_POLICY, OUTDATED_REFUND_POLICY

from bench.facts import (
    Facts,
    TraceFacts,
    cost_of,
    duration_ms,
    input_tokens_of,
    is_failed,
    output_tokens_of,
)
from bench.question import INTEGER, LIST, SET, STRING, Question, number

TIMEOUT_MS = re.compile(r"timed out after (\d+) ms")


def _first(facts: Facts, rule: Callable[[TraceFacts], bool]) -> TraceFacts:
    return next(trace for trace in facts.traces if rule(trace))


def _retrieved_documents(trace: TraceFacts) -> list[str]:
    spans = [
        span
        for span in trace.spans
        if "retrieval.documents.0.document.id" in (span.attributes or {})
    ]
    assert len(spans) == 1
    attributes = spans[0].attributes or {}
    ranks = sorted(int(key.split(".")[2]) for key in attributes if key.endswith(".document.id"))
    return [str(attributes[f"retrieval.documents.{rank}.document.id"]) for rank in ranks]


def _timeout_ms(trace: TraceFacts) -> int:
    failed = [event for span in trace.spans for event in span.events if event.name == "exception"]
    message = str((failed[0].attributes or {})["exception.message"])
    found = TIMEOUT_MS.search(message)
    assert found
    return int(found.group(1))


def single_trace_questions(facts: Facts) -> list[Question]:
    timeout = _first(facts, lambda t: t.plan.crm_failure == "timeout")
    looping = _first(
        facts, lambda t: t.plan.search_kb_calls >= 4 and len(set(t.tools_in_order)) > 2
    )
    repeated = _first(facts, lambda t: len(set(t.plan.documents)) < len(t.plan.documents))
    expensive = _first(
        facts, lambda t: t.plan.model == "claude-opus-4" and t.plan.service.is_openinference
    )
    stale = _first(
        facts,
        lambda t: (
            OUTDATED_REFUND_POLICY in t.plan.documents
            and t.plan.thumbs_down
            and t.plan.search_kb_calls == 1
            and len(set(t.plan.documents)) == len(t.plan.documents)
        ),
    )
    plain = _first(
        facts,
        lambda t: (
            t.plan.service.is_openinference
            and t.plan.crm_failure is None
            and t.plan.search_kb_calls == 1
            and t.plan.model == "claude-sonnet-4"
            and CURRENT_REFUND_POLICY in t.plan.documents
        ),
    )
    versioned = _first(
        facts, lambda t: t.plan.prompt_version == "v2" and t.plan.search_kb_calls < 4
    )
    deepest = max(len(timeout.path_to(span)) for span in timeout.spans)
    deepest_paths = {
        tuple(s.name for s in timeout.path_to(span))
        for span in timeout.spans
        if len(timeout.path_to(span)) == deepest
    }
    assert len(deepest_paths) == 1
    failed = [span for span in timeout.spans if is_failed(span)]
    assert len(failed) == 1
    non_root = sorted(
        (span for span in timeout.spans if span.parent is not None),
        key=duration_ms,
        reverse=True,
    )
    assert duration_ms(non_root[0]) > duration_ms(non_root[1])
    feedback = stale.plan.feedback
    assert feedback is not None and feedback.comment is not None
    prompt = (versioned.root.attributes or {})["session.id"]
    assert prompt
    llm_spans = versioned.llm_spans
    answer_span = next(
        s for s in llm_spans if "llm.prompt_template.version" in (s.attributes or {})
    )
    return [
        Question(
            id="trace-slowest-span",
            category="single_trace",
            question=f"Which Span took the longest in Trace {timeout.trace_id}?",
            definition=(
                "Longest Span duration in milliseconds, end minus start, excluding the root Span "
                "(the Span with no parent). Report the Span's name and its duration as a whole "
                "number of milliseconds."
            ),
            shape={"span_name": STRING, "duration_ms": INTEGER},
            expected={
                "span_name": non_root[0].name,
                "duration_ms": duration_ms(non_root[0]),
            },
            parameters={"trace_id": timeout.trace_id},
        ),
        Question(
            id="trace-span-count",
            category="single_trace",
            question=f"How many Spans does Trace {looping.trace_id} contain?",
            definition="Every Span of the Trace, including the root Span.",
            shape={"span_count": INTEGER},
            expected={"span_count": looping.span_count},
            parameters={"trace_id": looping.trace_id},
        ),
        Question(
            id="trace-tools-in-order",
            category="single_trace",
            question=f"Which Tools did Trace {looping.trace_id} call, in order?",
            definition=(
                "One entry per Span that calls a Tool, ordered by Span start time, earliest "
                "first. A Tool called several times appears several times."
            ),
            shape={"tools": LIST},
            expected={"tools": looping.tools_in_order},
            parameters={"trace_id": looping.trace_id},
        ),
        Question(
            id="trace-path-to-failed-span",
            category="single_trace",
            question=(
                f"What is the path from the root Span to the failed Span in Trace "
                f"{timeout.trace_id}?"
            ),
            definition=(
                "Span names from the root Span down to the one Span with error status, root first, "
                "following parent links. The Trace has exactly one failed Span."
            ),
            shape={"path": LIST},
            expected={"path": [s.name for s in timeout.path_to(failed[0])]},
            parameters={"trace_id": timeout.trace_id},
        ),
        Question(
            id="trace-path-to-deepest-span",
            category="single_trace",
            question=(
                f"What is the path from the root Span to the deepest Span in Trace "
                f"{timeout.trace_id}?"
            ),
            definition=(
                "Span names from the root Span down to a Span with the most ancestors, root first. "
                "All deepest Spans of this Trace share the same sequence of names."
            ),
            shape={"path": LIST},
            expected={"path": list(next(iter(deepest_paths)))},
            parameters={"trace_id": timeout.trace_id},
        ),
        Question(
            id="trace-model",
            category="single_trace",
            question=f"Which Model did Trace {expensive.trace_id} use?",
            definition="Every distinct Model name used by any Span of the Trace.",
            shape={"models": SET},
            expected={"models": sorted(expensive.models)},
            parameters={"trace_id": expensive.trace_id},
        ),
        Question(
            id="trace-tokens",
            category="single_trace",
            question=f"How many input and output tokens did Trace {plain.trace_id} use?",
            definition=(
                "Sum of input tokens and sum of output tokens over every Span of the Trace "
                "that reports them."
            ),
            shape={"input_tokens": INTEGER, "output_tokens": INTEGER},
            expected={
                "input_tokens": sum(input_tokens_of(s) for s in plain.spans),
                "output_tokens": sum(output_tokens_of(s) for s in plain.spans),
            },
            parameters={"trace_id": plain.trace_id},
        ),
        Question(
            id="trace-cost",
            category="single_trace",
            question=f"What did Trace {expensive.trace_id} cost?",
            definition=(
                "Sum of the cost reported on the Trace's Spans, in the unit the Spans report, "
                "rounded to 6 decimals. Spans that report no cost count as zero."
            ),
            shape={"total_cost": number(6)},
            expected={"total_cost": round(sum(cost_of(s) for s in expensive.spans), 6)},
            parameters={"trace_id": expensive.trace_id},
        ),
        Question(
            id="trace-retrieved-documents",
            category="single_trace",
            question=f"Which Documents did Trace {stale.trace_id} retrieve, best rank first?",
            definition=(
                "Document ids of its retrieval Span, best rank first. The Trace has "
                "exactly one retrieval Span."
            ),
            shape={"documents": LIST},
            expected={"documents": _retrieved_documents(stale)},
            parameters={"trace_id": stale.trace_id},
        ),
        Question(
            id="trace-retrieved-documents-repeated",
            category="single_trace",
            question=(
                f"Which Documents did Trace {repeated.trace_id} retrieve, best rank first? "
                "List a Document once per rank it was returned at."
            ),
            definition=(
                "Document ids of its retrieval Span, best rank first. The Trace has "
                "exactly one retrieval Span, and one Document is returned at two ranks."
            ),
            shape={"documents": LIST},
            expected={"documents": _retrieved_documents(repeated)},
            schema_gap=(
                "A Span has one RETRIEVED relationship per Document, so a Document returned at "
                "two ranks keeps only the last rank."
            ),
            parameters={"trace_id": repeated.trace_id},
        ),
        Question(
            id="trace-user",
            category="single_trace",
            question=f"Which User and Session does Trace {plain.trace_id} belong to?",
            definition="The user id and the session id recorded on the Trace's root Span.",
            shape={"user": STRING, "session": STRING},
            expected={"user": plain.plan.user, "session": plain.plan.session},
            parameters={"trace_id": plain.trace_id},
        ),
        Question(
            id="trace-duration",
            category="single_trace",
            question=f"How long did Trace {plain.trace_id} take?",
            definition=(
                "Duration of the root Span (the Span with no parent) in whole milliseconds, "
                "end minus start."
            ),
            shape={"duration_ms": INTEGER},
            expected={"duration_ms": plain.duration_ms},
            parameters={"trace_id": plain.trace_id},
        ),
        Question(
            id="trace-feedback-comment",
            category="single_trace",
            question=f"What feedback did the user leave on Trace {stale.trace_id}?",
            definition=(
                "The value and the comment of the Score named user_feedback attached to the "
                "Trace. The value is 0 for thumbs-down and 1 for thumbs-up."
            ),
            shape={"value": INTEGER, "comment": STRING},
            expected={"value": 0, "comment": feedback.comment},
            parameters={"trace_id": stale.trace_id},
        ),
        Question(
            id="trace-deployment",
            category="single_trace",
            question=f"Which Service, Release and Environment produced Trace {timeout.trace_id}?",
            definition=(
                "The service name, the service version and the deployment environment of the "
                "Trace's producer."
            ),
            shape={"service": STRING, "release": STRING, "environment": STRING},
            expected={
                "service": timeout.plan.service.name,
                "release": timeout.plan.release,
                "environment": timeout.plan.environment,
            },
            parameters={"trace_id": timeout.trace_id},
        ),
        Question(
            id="trace-prompt-version",
            category="single_trace",
            question=f"Which Prompt and Prompt Version did Trace {versioned.trace_id} use?",
            definition="The prompt name and the prompt version recorded on its answering LLM Span.",
            shape={"prompt": STRING, "prompt_version": STRING},
            expected={
                "prompt": str((answer_span.attributes or {})["prompt.id"]),
                "prompt_version": str(
                    (answer_span.attributes or {})["llm.prompt_template.version"]
                ),
            },
            parameters={"trace_id": versioned.trace_id},
        ),
        Question(
            id="trace-timeout-milliseconds",
            category="single_trace",
            question=(
                f"After how many milliseconds did the failed Span in Trace {timeout.trace_id} "
                "time out?"
            ),
            definition=(
                "The number of milliseconds stated in the failed Span's error message, "
                "not the Span's measured duration."
            ),
            shape={"timeout_ms": INTEGER},
            expected={"timeout_ms": _timeout_ms(timeout)},
            schema_gap=(
                "Error Signatures drop numbers from the message, so the stated timeout "
                "is not in the graph."
            ),
            parameters={"trace_id": timeout.trace_id},
        ),
    ]
