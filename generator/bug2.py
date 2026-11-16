import random
from typing import Any

from generator.plan import OUTDATED_REFUND_POLICY, PROMPT_NAME, TracePlan

LOOPING_PROMPT_VERSION = "v2"
LOOP_THRESHOLD = 4
LOOPING_TRACES = 8
LOOPING_ON_STALE_RETRIEVAL = 3


class SearchLoopUnderPromptV2:
    id = "2"

    def plant(self, plans: list[TracePlan], rng: random.Random) -> None:
        instrumented = [p for p in plans if p.service.is_openinference]
        for plan in rng.sample(instrumented, len(instrumented) // 2):
            plan.prompt_version = LOOPING_PROMPT_VERSION
        candidates = [
            p
            for p in instrumented
            if p.prompt_version == LOOPING_PROMPT_VERSION and p.uses_search_kb
        ]
        stale = [p for p in candidates if OUTDATED_REFUND_POLICY in p.documents]
        rest = [p for p in candidates if p not in stale]
        looping = rng.sample(stale, min(LOOPING_ON_STALE_RETRIEVAL, len(stale)))
        looping += rng.sample(rest, LOOPING_TRACES - len(looping))
        for plan in looping:
            plan.search_kb_calls = rng.randint(LOOP_THRESHOLD, LOOP_THRESHOLD + 2)

    def oracle(self, plans: list[TracePlan]) -> dict[str, Any]:
        affected = sorted(p.trace_id for p in plans if p.search_kb_calls >= LOOP_THRESHOLD)
        return {
            "name": "Prompt Version v2 makes search_kb loop",
            "prompt": PROMPT_NAME,
            "prompt_version": LOOPING_PROMPT_VERSION,
            "affected_traces": affected,
            "loop_threshold": LOOP_THRESHOLD,
            "answer_definition": (
                "Among Prompt Versions, the one with the highest share of its Traces that contain "
                "4 or more search_kb Spans. Affected Traces are the Traces of that Prompt Version "
                "with 4 or more search_kb Spans, always consecutive under the root Span. Only the "
                "OpenInference Service carries Prompt Versions, because OTel GenAI has no "
                "attribute for the version, so OTel GenAI Traces are outside this bug."
            ),
        }
