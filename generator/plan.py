import random
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

EPOCH = datetime(2025, 3, 3, tzinfo=UTC)
DAYS = 7
TRACES = 100
USERS = [f"cust-{1000 + 17 * n}" for n in range(24)]
FEEDBACK_SCORE = "user_feedback"
REVIEW_SCORE = "answer_quality"
REVIEWERS = ("reviewer-ana", "reviewer-ben", "reviewer-chloe")
REVIEWED_TRACES = 15
THUMBS_DOWN, THUMBS_UP = 0, 1

CURRENT_REFUND_POLICY = "kb/refund-policy-2024"
OUTDATED_REFUND_POLICY = "kb/refund-policy-2023"

DOCUMENTS = {
    CURRENT_REFUND_POLICY: "Refund policy (2024): purchases can be refunded within 30 days.",
    OUTDATED_REFUND_POLICY: "Refund policy (2023): purchases can be refunded within 60 days.",
    "kb/returns-faq": "Returns FAQ: print the prepaid label and drop the parcel at any depot.",
    "kb/shipping-times": "Shipping times: standard delivery takes 3 to 5 working days.",
    "kb/account-setup": "Account setup: verify your email, then add a payment method.",
    "kb/billing-cycles": "Billing cycles: invoices are issued on the first of each month.",
    "kb/warranty-terms": "Warranty terms: hardware is covered for 24 months from delivery.",
}
GENERAL_DOCUMENTS = [d for d in DOCUMENTS if "refund-policy" not in d]


PRICE_PER_TOKEN = {"claude-sonnet-4": 0.000006, "gpt-4o-mini": 0.0000004}
CRM_TIMEOUT_SECONDS = 30
RECOVERY_RETRIES = 2
RETRY_TOKENS = (700, 90)
FALLBACK_TOKENS = (2400, 500)
RETRY_REPLY = "Retrying the account lookup."
FALLBACK_REPLY = "The account system is unavailable, so I will answer from general policy."
PROMPT_NAME = "support-answer"
TOOLS = {
    "refund": ("search_kb", "crm_lookup", "issue_refund"),
    "order_status": ("crm_lookup",),
    "how_to": ("search_kb",),
}


def crm_timeout_message(account: str) -> str:
    return f"crm_lookup timed out after {CRM_TIMEOUT_SECONDS * 1000} ms for account {account}"


def llm_cost(model: str, tokens_in: int, tokens_out: int) -> float:
    return round((tokens_in + tokens_out) * PRICE_PER_TOKEN[model], 6)


@dataclass(frozen=True)
class ServiceProfile:
    name: str
    version: str
    convention: str
    environment: str
    model: str
    provider: str

    @property
    def is_openinference(self) -> bool:
        return self.convention == "openinference"


SERVICES = (
    ServiceProfile(
        "support-web", "2.3.0", "openinference", "production", "claude-sonnet-4", "anthropic"
    ),
    ServiceProfile("support-mobile", "1.8.1", "genai", "production", "gpt-4o-mini", "openai"),
)


@dataclass
class Feedback:
    thumbs_up: bool
    comment: str | None = None


@dataclass
class TracePlan:
    trace_id: str
    service: ServiceProfile
    user: str
    intent: str
    start: datetime
    order: int
    documents: list[str] = field(default_factory=list)
    feedback: Feedback | None = None
    prompt_version: str = "v1"
    search_kb_calls: int = 1
    crm_failure: str | None = None
    reviewer: str | None = None
    review_rating: int = 0

    @property
    def session(self) -> str:
        return f"sess-{self.user}-{self.start:%m%d}"

    @property
    def uses_search_kb(self) -> bool:
        return "search_kb" in TOOLS[self.intent]

    @property
    def uses_crm_lookup(self) -> bool:
        return "crm_lookup" in TOOLS[self.intent]

    @property
    def thumbs_down(self) -> bool:
        return self.feedback is not None and not self.feedback.thumbs_up


class PlantedBug(Protocol):
    id: str

    def plant(self, plans: list[TracePlan], rng: random.Random) -> None: ...

    def oracle(self, plans: list[TracePlan]) -> dict[str, Any]: ...


def plan_traces(seed: int, bugs: list[PlantedBug]) -> list[TracePlan]:
    rng = random.Random(f"{seed}-plan")
    starts = sorted(
        EPOCH + timedelta(days=rng.randrange(DAYS), seconds=rng.randrange(8 * 3600, 20 * 3600))
        for _ in range(TRACES)
    )
    plans = [_base_plan(n, start, rng) for n, start in enumerate(starts)]
    _scatter_unrelated_thumbs_down(plans, rng)
    for bug in bugs:
        bug.plant(plans, rng)
    _assign_reviews(plans, random.Random(f"{seed}-review"))
    return plans


def _base_plan(order: int, start: datetime, rng: random.Random) -> TracePlan:
    intent = rng.choices(["refund", "order_status", "how_to"], weights=[40, 30, 30])[0]
    plan = TracePlan(
        trace_id=f"{rng.getrandbits(128):032x}",
        service=rng.choice(SERVICES),
        user=rng.choice(USERS),
        intent=intent,
        start=start,
        order=order,
    )
    if intent == "refund":
        plan.documents = [CURRENT_REFUND_POLICY, "kb/returns-faq", rng.choice(GENERAL_DOCUMENTS)]
    elif intent == "how_to":
        plan.documents = rng.sample(GENERAL_DOCUMENTS, 3)
    if rng.random() < 0.6:
        plan.feedback = Feedback(thumbs_up=True)
    return plan


UNRELATED_THUMBS_DOWN = 8
UNRELATED_COMMENTS = ("too slow", "answer was generic", "did not address my question")


def _scatter_unrelated_thumbs_down(plans: list[TracePlan], rng: random.Random) -> None:
    for plan in rng.sample(plans, UNRELATED_THUMBS_DOWN):
        plan.feedback = Feedback(thumbs_up=False, comment=rng.choice(UNRELATED_COMMENTS))


def _assign_reviews(plans: list[TracePlan], rng: random.Random) -> None:
    for plan in rng.sample(plans, REVIEWED_TRACES):
        plan.reviewer = rng.choice(REVIEWERS)
        plan.review_rating = rng.randint(1, 5)
