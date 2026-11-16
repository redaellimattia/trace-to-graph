import random
from typing import Any

from generator.plan import SERVICES, TracePlan

SHARED_TOOL = "track_shipment"


class OneToolUnderTwoConventions:
    id = "5"

    def plant(self, plans: list[TracePlan], rng: random.Random) -> None:
        pass

    def oracle(self, plans: list[TracePlan]) -> dict[str, Any]:
        services: dict[str, set[str]] = {}
        for plan in plans:
            for tool in plan.tools:
                services.setdefault(tool, set()).add(plan.service.name)
        shared = {tool: sorted(names) for tool, names in sorted(services.items()) if len(names) > 1}
        return {
            "name": "One Tool is reported under both Conventions",
            "tool": SHARED_TOOL,
            "conventions": {s.name: s.convention for s in SERVICES},
            "shared_tools": shared,
            "answer_definition": (
                "The Tools called from more than one Service, each with the Services that call it. "
                "Each Service uses one Convention, so a Tool shared by both Services is one Tool "
                "node fed by tool.name and gen_ai.tool.name. Tools called from a single Service "
                "are decoys."
            ),
        }
