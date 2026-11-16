import json
from datetime import datetime, timedelta
from pathlib import Path

from generator.bug1 import OutdatedRefundPolicy
from generator.bug2 import SearchLoopUnderPromptV2
from generator.bug3 import CrmTimeoutCascade
from generator.bug4 import ExpensiveModelRouting
from generator.bug5 import OneToolUnderTwoConventions
from generator.otlp_json import trace_document
from generator.plan import (
    FEEDBACK_SCORE,
    REVIEW_SCORE,
    THUMBS_DOWN,
    THUMBS_UP,
    PlantedBug,
    TracePlan,
    plan_traces,
)
from generator.spans import SCOPE, Renderer

DEFAULT_SEED = 20250303
TRACES_FILE = "traces.jsonl"
SCORES_FILE = "scores.json"


def planted_bugs() -> list[PlantedBug]:
    return [
        OutdatedRefundPolicy(),
        SearchLoopUnderPromptV2(),
        CrmTimeoutCascade(),
        ExpensiveModelRouting(),
        OneToolUnderTwoConventions(),
    ]


def generate(seed: int, sample_dir: Path, oracle_path: Path) -> None:
    bugs = planted_bugs()
    plans = plan_traces(seed, bugs)
    renderer = Renderer(seed, plans)
    lines = []
    for plan in plans:
        resource, spans = renderer.render(plan)
        lines.append(json.dumps(trace_document(resource, SCOPE, spans)))
    sample_dir.mkdir(parents=True, exist_ok=True)
    (sample_dir / TRACES_FILE).write_text("\n".join(lines) + "\n")
    _write_json(sample_dir / SCORES_FILE, _scores(plans))
    oracle = {"seed": seed, "planted_bugs": {bug.id: bug.oracle(plans) for bug in bugs}}
    oracle_path.parent.mkdir(parents=True, exist_ok=True)
    _write_json(oracle_path, oracle)


def _scores(plans: list[TracePlan]) -> list[dict[str, object]]:
    rated = [plan for plan in plans if plan.feedback is not None]
    feedback = [
        {
            "id": f"score-{number:03d}",
            "name": FEEDBACK_SCORE,
            "value": THUMBS_DOWN if plan.thumbs_down else THUMBS_UP,
            "stringValue": "False" if plan.thumbs_down else "True",
            "dataType": "BOOLEAN",
            "source": "API",
            "traceId": plan.trace_id,
            "comment": plan.feedback.comment if plan.feedback else None,
            "timestamp": _iso(plan.start + timedelta(minutes=5 + plan.order % 25)),
        }
        for number, plan in enumerate(rated, start=1)
    ]
    reviewed = [plan for plan in plans if plan.reviewer is not None]
    reviews = [
        {
            "id": f"review-{number:03d}",
            "name": REVIEW_SCORE,
            "value": plan.review_rating,
            "dataType": "NUMERIC",
            "source": "ANNOTATION",
            "traceId": plan.trace_id,
            "authorUserId": plan.reviewer,
            "timestamp": _iso(plan.start + timedelta(hours=1 + plan.order % 12)),
        }
        for number, plan in enumerate(reviewed, start=1)
    ]
    return feedback + reviews


def _iso(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _write_json(path: Path, document: object) -> None:
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")
