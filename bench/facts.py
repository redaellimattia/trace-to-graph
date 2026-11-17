from dataclasses import dataclass
from functools import cached_property
from typing import Any

from generator.generate import DEFAULT_SEED, planted_bugs
from generator.plan import PlantedBug, TracePlan, plan_traces
from generator.spans import Renderer
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.trace import StatusCode

NANOS_PER_MILLI = 1_000_000
TOOL_KEYS = ("tool.name", "gen_ai.tool.name")
MODEL_KEYS = ("llm.model_name", "gen_ai.request.model")
INPUT_TOKEN_KEYS = ("llm.token_count.prompt", "gen_ai.usage.input_tokens")
OUTPUT_TOKEN_KEYS = ("llm.token_count.completion", "gen_ai.usage.output_tokens")


def _first(span: ReadableSpan, keys: tuple[str, ...]) -> Any:
    attributes = span.attributes or {}
    return next((attributes[key] for key in keys if key in attributes), None)


def input_tokens_of(span: ReadableSpan) -> int:
    return _first(span, INPUT_TOKEN_KEYS) or 0


def output_tokens_of(span: ReadableSpan) -> int:
    return _first(span, OUTPUT_TOKEN_KEYS) or 0


def cost_of(span: ReadableSpan) -> float:
    cost = (span.attributes or {}).get("llm.cost.total", 0.0)
    return float(cost) if isinstance(cost, int | float) else 0.0


def duration_ms(span: ReadableSpan) -> int:
    assert span.start_time is not None and span.end_time is not None
    return (span.end_time - span.start_time) // NANOS_PER_MILLI


def tool_of(span: ReadableSpan) -> str | None:
    return _first(span, TOOL_KEYS)


def model_of(span: ReadableSpan) -> str | None:
    return _first(span, MODEL_KEYS)


def is_failed(span: ReadableSpan) -> bool:
    return span.status.status_code == StatusCode.ERROR


@dataclass(frozen=True)
class TraceFacts:
    plan: TracePlan
    spans: tuple[ReadableSpan, ...]

    @property
    def trace_id(self) -> str:
        return self.plan.trace_id

    @property
    def day(self) -> str:
        return f"{self.plan.start:%Y-%m-%d}"

    @cached_property
    def root(self) -> ReadableSpan:
        return next(span for span in self.spans if span.parent is None)

    @cached_property
    def by_id(self) -> dict[int, ReadableSpan]:
        contexts = [(span.context, span) for span in self.spans]
        return {context.span_id: span for context, span in contexts if context is not None}

    @property
    def span_count(self) -> int:
        return len(self.spans)

    @property
    def duration_ms(self) -> int:
        return duration_ms(self.root)

    @property
    def tool_spans(self) -> list[ReadableSpan]:
        called = [span for span in self.spans if tool_of(span)]
        return sorted(called, key=lambda span: span.start_time or 0)

    @property
    def tools_in_order(self) -> list[str]:
        return [tool_of(span) or "" for span in self.tool_spans]

    @property
    def llm_spans(self) -> list[ReadableSpan]:
        return [span for span in self.spans if model_of(span)]

    @property
    def models(self) -> set[str]:
        return {model_of(span) or "" for span in self.llm_spans}

    @property
    def input_tokens(self) -> int:
        return sum(input_tokens_of(span) for span in self.llm_spans)

    @property
    def output_tokens(self) -> int:
        return sum(output_tokens_of(span) for span in self.llm_spans)

    @property
    def cost(self) -> float:
        return sum(cost_of(span) for span in self.llm_spans)

    def path_to(self, span: ReadableSpan) -> list[ReadableSpan]:
        path = [span]
        while (parent := path[-1].parent) is not None:
            path.append(self.by_id[parent.span_id])
        return path[::-1]


@dataclass(frozen=True)
class Facts:
    traces: tuple[TraceFacts, ...]
    oracle: dict[str, dict[str, Any]]

    def trace(self, trace_id: str) -> TraceFacts:
        return next(t for t in self.traces if t.trace_id == trace_id)


def build_facts(seed: int = DEFAULT_SEED) -> Facts:
    bugs: list[PlantedBug] = planted_bugs()
    plans = plan_traces(seed, bugs)
    renderer = Renderer(seed, plans)
    traces = tuple(TraceFacts(plan, tuple(renderer.render(plan)[1])) for plan in plans)
    return Facts(traces, {bug.id: bug.oracle(plans) for bug in bugs})
