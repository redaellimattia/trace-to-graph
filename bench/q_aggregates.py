from collections import Counter, defaultdict

from generator.plan import ENVIRONMENTS, FEEDBACK_SCORE, REVIEW_SCORE, REVIEWERS, SERVICES

from bench.facts import Facts, cost_of, input_tokens_of, is_failed, model_of, output_tokens_of
from bench.question import INTEGER, LIST, STRING, Question, number

COSTED_MODELS = ("claude-sonnet-4", "claude-opus-4")
ALL_MODELS = ("claude-sonnet-4", "claude-opus-4", "gpt-4o-mini")
TOP_USERS = 5
PER_KEY_NOTE = "Report one key per name listed in the question."


def _mean_to(values: list[float], decimals: int) -> float:
    mean = sum(values) / len(values)
    scaled = mean * 10**decimals
    assert abs(scaled - int(scaled) - 0.5) > 1e-6, "mean sits on a rounding boundary"
    return round(mean, decimals)


def aggregate_questions(facts: Facts) -> list[Question]:
    traces = facts.traces
    cost_by_model: defaultdict[str, float] = defaultdict(float)
    tokens_by_model: defaultdict[str, list[float]] = defaultdict(list)
    for trace in traces:
        for span in trace.llm_spans:
            model = model_of(span) or ""
            cost_by_model[model] += cost_of(span)
            tokens_by_model[model].append(input_tokens_of(span) + output_tokens_of(span))
    cost_by_environment = {
        name: round(
            sum(cost_of(s) for t in traces if t.plan.environment == name for s in t.spans), 6
        )
        for name in ENVIRONMENTS
    }
    failed = [span for trace in traces for span in trace.spans if is_failed(span)]
    timeouts = [s for s in failed if "timed out" in (s.status.description or "")]
    resets = [s for s in failed if "connection reset" in (s.status.description or "")]
    assert len(timeouts) + len(resets) == len(failed)
    per_user = Counter(trace.plan.user for trace in traces)
    ranked = sorted(per_user, key=lambda user: (-per_user[user], user))
    assert per_user[ranked[TOP_USERS - 1]] > per_user[ranked[TOP_USERS]]
    scores = _scores(facts)
    retrievers = Counter(doc for trace in traces for doc in set(trace.plan.documents))
    ranked_documents = retrievers.most_common()
    assert ranked_documents[0][1] > ranked_documents[1][1]
    reviews = [t.plan for t in traces if t.plan.reviewer]
    return [
        Question(
            id="agg-cost-per-model",
            category="aggregate",
            question="What did each of the Models claude-sonnet-4 and claude-opus-4 cost in total?",
            definition=(
                "Sum of the cost reported on Spans that use the Model, over all Traces, in the "
                f"unit the Spans report, rounded to 6 decimals. {PER_KEY_NOTE}"
            ),
            shape={name: number(6) for name in COSTED_MODELS},
            expected={name: round(cost_by_model[name], 6) for name in COSTED_MODELS},
        ),
        Question(
            id="agg-traces-per-service",
            category="aggregate",
            question="How many Traces did each Service produce?",
            definition=f"Traces counted by the service name of their producer. {PER_KEY_NOTE}",
            shape={s.name: INTEGER for s in SERVICES},
            expected={
                s.name: sum(1 for t in traces if t.plan.service.name == s.name) for s in SERVICES
            },
        ),
        Question(
            id="agg-traces-per-day",
            category="aggregate",
            question="How many Traces started on each day from 2025-03-03 to 2025-03-09?",
            definition=(
                "A Trace belongs to the UTC calendar day on which its root Span starts. "
                f"Use the day as the key, formatted YYYY-MM-DD. {PER_KEY_NOTE}"
            ),
            shape={day: INTEGER for day in sorted({t.day for t in traces})},
            expected=dict(sorted(Counter(t.day for t in traces).items())),
        ),
        Question(
            id="agg-average-tokens-per-model",
            category="aggregate",
            question=(
                "What is the average number of tokens per LLM call for each Model "
                "(claude-sonnet-4, claude-opus-4 and gpt-4o-mini)?"
            ),
            definition=(
                "For every Span that uses the Model: input plus output tokens. Arithmetic mean "
                f"over those Spans, rounded to 1 decimal. {PER_KEY_NOTE}"
            ),
            shape={name: number(1) for name in ALL_MODELS},
            expected={name: _mean_to(tokens_by_model[name], 1) for name in ALL_MODELS},
        ),
        Question(
            id="agg-error-counts",
            category="aggregate",
            question=(
                "How many Spans failed, and how many of those failed with a timeout or a reset?"
            ),
            definition=(
                "A failed Span has error status. Timeout failures have a message containing "
                "'timed out'; reset failures have a message containing 'connection reset'. "
                "Every failed Span is exactly one of the two."
            ),
            shape={"failed_spans": INTEGER, "timeouts": INTEGER, "resets": INTEGER},
            expected={
                "failed_spans": len(failed),
                "timeouts": len(timeouts),
                "resets": len(resets),
            },
        ),
        Question(
            id="agg-top-users",
            category="aggregate",
            question=f"Which {TOP_USERS} Users produced the most Traces?",
            definition=(
                "Users ordered by Trace count, highest first; users with equal counts are ordered "
                f"by user id ascending (string order). Report the first {TOP_USERS} user ids."
            ),
            shape={"users": LIST},
            expected={"users": ranked[:TOP_USERS]},
        ),
        Question(
            id="agg-average-scores",
            category="aggregate",
            question=(
                "What is the average value of the answer_quality Scores and of the "
                "user_feedback Scores?"
            ),
            definition=(
                "Arithmetic mean of the Score values per Score name. answer_quality is a rating "
                "from 1 to 5, user_feedback is 1 for thumbs-up and 0 for thumbs-down. "
                "Rounded to 3 decimals."
            ),
            shape={"answer_quality": number(3), "user_feedback": number(3)},
            expected={
                "answer_quality": _mean_to(scores[REVIEW_SCORE], 3),
                "user_feedback": _mean_to(scores[FEEDBACK_SCORE], 3),
            },
        ),
        Question(
            id="agg-cost-per-environment",
            category="aggregate",
            question="What did the Traces of each Environment cost in total?",
            definition=(
                "Sum of the cost reported on every Span of the Environment's Traces, in the "
                f"unit the Spans report, rounded to 6 decimals. {PER_KEY_NOTE}"
            ),
            shape={name: number(6) for name in ENVIRONMENTS},
            expected=cost_by_environment,
        ),
        Question(
            id="agg-most-retrieved-document",
            category="aggregate",
            question="Which Document is retrieved by the most Traces, and by how many?",
            definition=(
                "Traces that retrieve the Document at least once, counted once each. "
                "There is a single highest Document."
            ),
            shape={"document": STRING, "traces": INTEGER},
            expected={"document": ranked_documents[0][0], "traces": ranked_documents[0][1]},
        ),
        Question(
            id="agg-ratings-per-reviewer",
            category="aggregate",
            question="How many answer_quality Scores did each reviewer give?",
            definition=(
                "Scores named answer_quality counted by the person who gave them. "
                f"Reviewers: reviewer-ana, reviewer-ben, reviewer-chloe. {PER_KEY_NOTE}"
            ),
            shape={name: INTEGER for name in REVIEWERS},
            expected={name: sum(1 for p in reviews if p.reviewer == name) for name in REVIEWERS},
        ),
    ]


def _scores(facts: Facts) -> dict[str, list[float]]:
    found: defaultdict[str, list[float]] = defaultdict(list)
    for trace in facts.traces:
        plan = trace.plan
        if plan.feedback is not None:
            found[FEEDBACK_SCORE].append(0 if plan.thumbs_down else 1)
        if plan.reviewer is not None:
            found[REVIEW_SCORE].append(plan.review_rating)
    return found
