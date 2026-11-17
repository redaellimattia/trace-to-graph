from bench.facts import Facts
from bench.question import SET, SIMILARITY_SYSTEMS, Question

INTENTS = ("refund", "order_status", "how_to")
NOTE = (
    "Only a System with semantic search can answer this, so only R2 is scored on it. "
    "Two Traces ask the same kind of question when their user messages differ at most in the "
    "order or account number they mention."
)


def similarity_questions(facts: Facts) -> list[Question]:
    questions = []
    for intent in INTENTS:
        anchor = next(t for t in facts.traces if t.plan.intent == intent)
        same_day = {
            t.trace_id
            for t in facts.traces
            if t.day == anchor.day and t.plan.intent == intent and t is not anchor
        }
        questions.append(
            Question(
                id=f"similar-{intent.replace('_', '-')}",
                category="similarity",
                question=(
                    f"Which other Traces that started on {anchor.day} ask the same kind of "
                    f"question as Trace {anchor.trace_id}?"
                ),
                definition=(
                    f"{NOTE} Consider only Traces whose root Span starts on {anchor.day} (UTC), "
                    "and leave the named Trace out."
                ),
                shape={"traces": SET},
                expected={"traces": sorted(same_day)},
                systems=SIMILARITY_SYSTEMS,
                parameters={"trace_id": anchor.trace_id},
            )
        )
    return questions
