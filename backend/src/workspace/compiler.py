"""
Flow Compiler — assembles a symbolic task plan into a valid FlowSchema.

This is the final step before handing off to the existing flow engine.
It is intentionally small and deterministic — no LLM, no coordinates, no logic.
It just flattens the expanded primitive steps into a FlowSchema.

Supported task plan actions:
    { "action": "pick",    "from": "<location>" }
    { "action": "place",   "to":   "<location>" }
    { "action": "home",    "at":   "<location>" }   e.g. "right_home"

Usage:
    from workspace.compiler import compile_flow

    task_plan = [
        {"action": "pick",  "from": "right_A"},
        {"action": "place", "to":   "right_B"},
    ]
    flow = compile_flow(task_plan, flow_id="pick_and_place")
    # → FlowSchema ready to pass to FlowManager.start_flow_definition(flow)
"""

import skills.robot  # noqa: F401 — triggers @register_skill decorators
from flow.schemas import FlowSchema, StateSchema, StepSchema
from skills.registry import get_skill

from .primitives import go_home, pick, place
from .registry import get_registry


def compile_flow(task_plan: list[dict], flow_id: str = "generated_flow") -> FlowSchema:
    """
    Convert a symbolic task plan into a FlowSchema the flow engine can execute.

    Args:
        task_plan: List of action dicts from the LLM planner, e.g.:
                   [{"action": "pick", "from": "right_A"},
                    {"action": "place", "to": "right_B"}]
        flow_id:   Unique ID for the generated flow.

    Returns:
        FlowSchema — validated and ready for FlowManager.start_flow_definition()

    Raises:
        ValueError: If an unknown action is encountered.
        KeyError:   If a referenced location is not in the workspace registry.
    """
    registry = get_registry()
    raw_steps: list[dict] = []

    for i, action in enumerate(task_plan):
        action_type = action.get("action")
        prefix = f"a{i}"  # unique prefix per action — prevents step ID collisions

        if action_type == "pick":
            raw_steps.extend(pick(action["from"], registry, prefix=f"{prefix}_pick_{action['from']}"))

        elif action_type == "place":
            raw_steps.extend(place(action["to"], registry, prefix=f"{prefix}_place_{action['to']}"))

        elif action_type == "home":
            raw_steps.extend(go_home(action["at"], registry, prefix=f"{prefix}_home_{action['at']}"))

        else:
            raise ValueError(
                f"Unknown action '{action_type}' at index {i}. "
                f"Supported: pick, place, home."
            )

    for s in raw_steps:
        try:
            get_skill(s["skill"])
        except KeyError:
            raise ValueError(f"Skill '{s['skill']}' not found in registry — check skills are imported")

    steps = [StepSchema(**s) for s in raw_steps]

    flow = FlowSchema(
        id=flow_id,
        name=f"Generated: {flow_id}",
        initial_state="run",
        states=[StateSchema(name="run", steps=steps)],
        transitions=[],
    )

    valid, error = flow.validate_flow()
    if not valid:
        raise ValueError(f"Compiled flow failed validation: {error}")

    return flow
