import random
from typing import Any

from generator.plan import ENTERPRISE_TAG, ENVIRONMENTS, RELEASE_CHANGE, SERVICES, TracePlan

EXPENSIVE_MODEL = "claude-opus-4"
BUGGY_RELEASE = SERVICES[0].releases[1]
BUGGY_ENVIRONMENT = ENVIRONMENTS[0]
SIBLING_EXPENSIVE_TRACES = 4
SCATTERED_EXPENSIVE_TRACES = 4
MIN_EXPENSIVE_TRACES = 3


def _in_buggy_release(plan: TracePlan) -> bool:
    return (
        plan.service.is_openinference
        and ENTERPRISE_TAG in plan.tags
        and plan.release == BUGGY_RELEASE
    )


def _in_segment(plan: TracePlan) -> bool:
    return _in_buggy_release(plan) and plan.environment == BUGGY_ENVIRONMENT


def _is_sibling_environment(plan: TracePlan) -> bool:
    return _in_buggy_release(plan) and plan.environment != BUGGY_ENVIRONMENT


class ExpensiveModelRouting:
    id = "4"

    def plant(self, plans: list[TracePlan], rng: random.Random) -> None:
        for plan in plans:
            if _in_segment(plan):
                plan.model = EXPENSIVE_MODEL
        elsewhere = [p for p in plans if p.service.is_openinference and not _in_segment(p)]
        sibling = [p for p in elsewhere if _is_sibling_environment(p)]
        decoys = rng.sample(sibling, SIBLING_EXPENSIVE_TRACES)
        rest = [p for p in elsewhere if p not in decoys]
        decoys += rng.sample(rest, SCATTERED_EXPENSIVE_TRACES)
        for plan in decoys:
            plan.model = EXPENSIVE_MODEL

    def oracle(self, plans: list[TracePlan]) -> dict[str, Any]:
        return {
            "name": "Enterprise Traces are routed to the expensive Model from one Release",
            "segment": ENTERPRISE_TAG,
            "release": BUGGY_RELEASE,
            "environment": BUGGY_ENVIRONMENT,
            "model": EXPENSIVE_MODEL,
            "release_change": RELEASE_CHANGE.isoformat(),
            "affected_traces": sorted(p.trace_id for p in plans if _in_segment(p)),
            "min_expensive_traces": MIN_EXPENSIVE_TRACES,
            "answer_definition": (
                "Among combinations of Release, Environment and plan Tag with at least 3 Traces "
                "on the expensive Model, the one with the highest share of its Traces on that "
                "Model. Affected Traces are the Traces of that combination on the expensive "
                "Model. Only the OpenInference Service carries plan Tags. Expensive-Model Traces "
                "in other combinations are legitimate decoys, never a whole combination."
            ),
        }
