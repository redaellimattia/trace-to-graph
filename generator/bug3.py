import random
from datetime import timedelta
from typing import Any

from generator.plan import (
    EPOCH,
    FALLBACK_TOKENS,
    RECOVERY_RETRIES,
    RETRY_TOKENS,
    SERVICES,
    TracePlan,
    llm_cost,
)

TIMEOUT_TRACES = 9
TIMEOUTS_ON_LOOPING_TRACES = 2
CONNECTION_RESET_TRACES = 4
CLUSTER_START = EPOCH + timedelta(days=3)
CLUSTER_END = EPOCH + timedelta(days=6)
ERROR_SIGNATURE = "TimeoutError: crm_lookup timed out after <n> ms for account <n>"


class CrmTimeoutCascade:
    id = "3"

    def plant(self, plans: list[TracePlan], rng: random.Random) -> None:
        window = [
            p
            for p in plans
            if p.service.is_openinference
            and p.uses_crm_lookup
            and CLUSTER_START <= p.start < CLUSTER_END
        ]
        looping = [p for p in window if p.search_kb_calls > 1]
        timeouts = rng.sample(looping, min(TIMEOUTS_ON_LOOPING_TRACES, len(looping)))
        rest = [p for p in window if p not in timeouts]
        timeouts += rng.sample(rest, TIMEOUT_TRACES - len(timeouts))
        for plan in timeouts:
            plan.crm_failure = "timeout"
        others = [p for p in plans if p.uses_crm_lookup and p not in timeouts]
        for plan in rng.sample(others, CONNECTION_RESET_TRACES):
            plan.crm_failure = "reset"

    def oracle(self, plans: list[TracePlan]) -> dict[str, Any]:
        affected = [p for p in plans if p.crm_failure == "timeout"]
        model = SERVICES[0].model
        assert all(p.service.model == model for p in affected)
        extra_per_trace = round(
            RECOVERY_RETRIES * llm_cost(model, *RETRY_TOKENS) + llm_cost(model, *FALLBACK_TOKENS), 6
        )
        return {
            "name": "crm_lookup timeouts cause retries and fallbacks that inflate cost",
            "tool": "crm_lookup",
            "error_signature": ERROR_SIGNATURE,
            "affected_traces": sorted(p.trace_id for p in affected),
            "extra_cost_per_trace": extra_per_trace,
            "extra_cost_total": round(extra_per_trace * len(affected), 6),
            "answer_definition": (
                "The Error Signature whose failed Spans have the highest total cost over their "
                "subtrees (the failed Span and its descendants). Affected Traces are the Traces "
                "with a Span failed with that Error Signature. Extra cost is that subtree cost: "
                "a healthy crm_lookup Span has no costed descendants, so the baseline is zero. "
                "It covers two retry Spans, each with one LLM Span, and one fallback LLM Span. "
                "Only OpenInference Traces are affected, because OTel GenAI has no cost attribute. "
                "Other crm_lookup failures with a different Error Signature and no recovery "
                "Spans are decoys."
            ),
        }
