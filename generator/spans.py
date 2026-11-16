import random
from datetime import datetime, timedelta
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.sdk.trace.id_generator import IdGenerator
from opentelemetry.trace import Span, Status, StatusCode, Tracer

from generator.plan import (
    CRM_TIMEOUT_SECONDS,
    DOCUMENTS,
    FALLBACK_REPLY,
    FALLBACK_TOKENS,
    PROMPT_NAME,
    RECOVERY_RETRIES,
    RETRY_REPLY,
    RETRY_TOKENS,
    TracePlan,
    crm_timeout_message,
    llm_cost,
)

SCOPE = "support-agent"
_QUESTIONS = {
    "refund": "I was charged for order {n} and want my money back. Can I get a refund?",
    "order_status": "Where is order {n}? It has not arrived yet.",
    "how_to": "How do I get started with my new account {n}?",
}


class PlannedIds(IdGenerator):
    def __init__(self, seed: int) -> None:
        self._rng = random.Random(f"{seed}-spans")
        self.next_trace_id = 0

    def generate_span_id(self) -> int:
        return self._rng.getrandbits(64) or 1

    def generate_trace_id(self) -> int:
        return self.next_trace_id


class _Recorder:
    def __init__(self, resource: Resource, ids: IdGenerator) -> None:
        self.exporter = InMemorySpanExporter()
        provider = TracerProvider(resource=resource, id_generator=ids)
        provider.add_span_processor(SimpleSpanProcessor(self.exporter))
        self.tracer: Tracer = provider.get_tracer(SCOPE)
        self.resource = resource


class Renderer:
    def __init__(self, seed: int, plans: list[TracePlan]) -> None:
        self._ids = PlannedIds(seed)
        self._rng = random.Random(f"{seed}-render")
        deployments = {(p.service.name, p.release, p.environment) for p in plans}
        self._recorders = {
            (name, release, environment): _Recorder(
                Resource(
                    {
                        "service.name": name,
                        "service.version": release,
                        "deployment.environment.name": environment,
                    }
                ),
                self._ids,
            )
            for name, release, environment in sorted(deployments)
        }

    def render(self, plan: TracePlan) -> tuple[Resource, list[ReadableSpan]]:
        recorder = self._recorders[plan.service.name, plan.release, plan.environment]
        recorder.exporter.clear()
        self._ids.next_trace_id = int(plan.trace_id, 16)
        _Trace(plan, recorder.tracer, self._rng).build()
        return recorder.resource, list(recorder.exporter.get_finished_spans())


class _Trace:
    def __init__(self, plan: TracePlan, tracer: Tracer, rng: random.Random) -> None:
        self.plan = plan
        self.tracer = tracer
        self.rng = rng
        self.now = plan.start
        self.openinference = plan.service.convention == "openinference"
        self.question = _QUESTIONS[plan.intent].format(n=10000 + plan.order * 7)

    def build(self) -> None:
        plan = self.plan
        name = "support_agent" if self.openinference else "invoke_agent support_agent"
        root = self._start(name, self._agent_attributes(), parent=None)
        context = trace.set_span_in_context(root)
        self._llm(context, "plan", "Look up the knowledge base and the account.")
        for tool in plan.tools:
            for _ in range(plan.search_kb_calls if tool == "search_kb" else 1):
                self._tool(context, tool)
        final = self._answer()
        self._llm(context, "answer", final, prompt=True)
        self._finish(root, final)

    def _answer(self) -> str:
        if not self.plan.documents:
            return "Your order is on its way and should arrive within the usual delivery window."
        return f"According to our policy: {DOCUMENTS[self.plan.documents[0]]}"

    def _tool(self, context: Any, tool: str) -> None:
        attributes = (
            {"openinference.span.kind": "TOOL", "tool.name": tool}
            if self.openinference
            else {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": tool}
        )
        name = tool if self.openinference else f"execute_tool {tool}"
        span = self._start(name, {**attributes, "input.value": self.question}, context)
        child_context = trace.set_span_in_context(span)
        if tool == "crm_lookup" and self.plan.crm_failure:
            self._fail_crm_lookup(span, child_context)
            return
        if tool == "search_kb" and self.plan.documents:
            self._retrieve(child_context)
        self._tick(0.2, 0.9)
        self._finish(span, f"{tool} done")

    def _fail_crm_lookup(self, span: Span, context: Any) -> None:
        account = self.plan.user
        if self.plan.crm_failure == "timeout":
            self._tick(CRM_TIMEOUT_SECONDS, CRM_TIMEOUT_SECONDS)
            for _ in range(RECOVERY_RETRIES):
                retry = self._start(
                    "retry crm_lookup", {"openinference.span.kind": "CHAIN"}, context
                )
                self._llm(
                    trace.set_span_in_context(retry), "retry_plan", RETRY_REPLY, tokens=RETRY_TOKENS
                )
                self._finish(retry, None)
            self._llm(context, "fallback_answer", FALLBACK_REPLY, tokens=FALLBACK_TOKENS)
            self._fail(span, "TimeoutError", crm_timeout_message(account))
        else:
            self._tick(0.1, 0.3)
            self._fail(span, "ConnectionError", f"connection reset by peer while reading {account}")

    def _fail(self, span: Span, error_type: str, message: str) -> None:
        span.add_event(
            "exception",
            {"exception.type": error_type, "exception.message": message},
            timestamp=_nanos(self.now),
        )
        span.set_status(Status(StatusCode.ERROR, message))
        span.end(end_time=_nanos(self.now))

    def _retrieve(self, context: Any) -> None:
        attributes: dict[str, Any] = {
            "openinference.span.kind": "RETRIEVER",
            "input.value": self.question,
        }
        for rank, document in enumerate(self.plan.documents):
            prefix = f"retrieval.documents.{rank}.document"
            attributes[f"{prefix}.id"] = document
            attributes[f"{prefix}.content"] = DOCUMENTS[document]
            attributes[f"{prefix}.score"] = round(0.92 - 0.11 * rank - self.rng.random() / 50, 3)
        span = self._start("retrieve", attributes, context)
        self._tick(0.1, 0.4)
        self._finish(span, None)

    def _llm(
        self,
        context: Any,
        step: str,
        reply: str,
        prompt: bool = False,
        tokens: tuple[int, int] | None = None,
    ) -> None:
        service = self.plan.service
        model = self.plan.model
        tokens_in, tokens_out = tokens or (self.rng.randint(300, 900), self.rng.randint(40, 260))
        if self.openinference:
            attributes: dict[str, Any] = {
                "openinference.span.kind": "LLM",
                "llm.model_name": model,
                "llm.provider": service.provider,
                "llm.token_count.prompt": tokens_in,
                "llm.token_count.completion": tokens_out,
                "llm.cost.total": llm_cost(model, tokens_in, tokens_out),
            }
            if prompt:
                attributes["prompt.id"] = PROMPT_NAME
                attributes["llm.prompt_template.version"] = self.plan.prompt_version
            name = step
        else:
            attributes = {
                "gen_ai.operation.name": "chat",
                "gen_ai.provider.name": service.provider,
                "gen_ai.request.model": model,
                "gen_ai.response.model": model,
                "gen_ai.usage.input_tokens": tokens_in,
                "gen_ai.usage.output_tokens": tokens_out,
            }
            name = f"chat {model}"
        span = self._start(name, {**attributes, "input.value": self.question}, context)
        self._tick(0.4, 2.2)
        self._finish(span, reply)

    def _agent_attributes(self) -> dict[str, Any]:
        plan = self.plan
        common = {"user.id": plan.user, "input.value": self.question}
        if self.openinference:
            return {
                "openinference.span.kind": "AGENT",
                "agent.name": "support_agent",
                "session.id": plan.session,
                "tag.tags": plan.tags,
                **common,
            }
        return {
            "gen_ai.operation.name": "invoke_agent",
            "gen_ai.agent.name": "support_agent",
            "gen_ai.conversation.id": plan.session,
            **common,
        }

    def _start(self, name: str, attributes: dict[str, Any], parent: Any) -> Span:
        return self.tracer.start_span(
            name, context=parent, start_time=_nanos(self.now), attributes=attributes
        )

    def _tick(self, low: float, high: float) -> None:
        self.now += timedelta(milliseconds=round(self.rng.uniform(low, high) * 1000))

    def _finish(self, span: Span, output: str | None) -> None:
        if output is not None:
            span.set_attribute("output.value", output)
        span.set_status(Status(StatusCode.OK))
        span.end(end_time=_nanos(self.now))


def _nanos(moment: datetime) -> int:
    delta = moment - datetime(1970, 1, 1, tzinfo=moment.tzinfo)
    return (delta.days * 86400 + delta.seconds) * 1_000_000_000 + delta.microseconds * 1000
