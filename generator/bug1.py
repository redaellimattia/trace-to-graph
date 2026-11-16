import random
from typing import Any

from generator.plan import (
    CURRENT_REFUND_POLICY,
    FEEDBACK_SCORE,
    OUTDATED_REFUND_POLICY,
    THUMBS_DOWN,
    Feedback,
    TracePlan,
)

STALE_RETRIEVALS = 12
THUMBS_DOWN_AMONG_STALE = 10


class OutdatedRefundPolicy:
    id = "1"

    def plant(self, plans: list[TracePlan], rng: random.Random) -> None:
        candidates = [p for p in plans if p.intent == "refund" and not p.thumbs_down]
        chosen = rng.sample(candidates, STALE_RETRIEVALS)
        for plan in chosen:
            plan.documents[plan.documents.index(CURRENT_REFUND_POLICY)] = OUTDATED_REFUND_POLICY
        for plan in chosen[:THUMBS_DOWN_AMONG_STALE]:
            plan.feedback = Feedback(thumbs_up=False, comment="refund window was wrong")
        chosen[THUMBS_DOWN_AMONG_STALE].feedback = Feedback(thumbs_up=True)

    def oracle(self, plans: list[TracePlan]) -> dict[str, Any]:
        affected = sorted(
            p.trace_id for p in plans if OUTDATED_REFUND_POLICY in p.documents and p.thumbs_down
        )
        return {
            "name": "Outdated refund policy is retrieved",
            "document": OUTDATED_REFUND_POLICY,
            "affected_traces": affected,
            "thumbs_down": {"score_name": FEEDBACK_SCORE, "value": THUMBS_DOWN},
            "answer_definition": (
                "Among Documents retrieved by at least 3 thumbs-down Traces, the one with the "
                "highest thumbs-down rate (thumbs-down Traces retrieving it over all Traces "
                "retrieving it). Affected Traces are the thumbs-down Traces that retrieved that "
                "Document."
            ),
        }
