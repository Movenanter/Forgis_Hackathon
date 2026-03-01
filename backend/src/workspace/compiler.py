"""
Flow Compiler — assembles a symbolic task plan into a valid FlowSchema.

This is the final step before handing off to the existing flow engine.
It is intentionally small and deterministic — no LLM, no coordinates, no logic.

Each pick action generates TWO states and a conditional retry loop:
  - "a{i}_pick_{loc}"        approach → open → interact → grip → read_pos
  - "a{i}_pick_{loc}_retry"  retreat (moves back to approach for next attempt)

Transitions from the pick state:
  - conditional  → next action IF {{grip_check.position}} > GRIP_THRESHOLD_MM
  - sequential   → retry state  (fallback when condition is False or unset)
  - sequential   → pick state   (retry loops back)

Supported task plan actions:
    { "action": "pick",    "from": "<location>" }
    { "action": "place",   "to":   "<location>" }
    { "action": "home",    "at":   "<location>" }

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
from flow.schemas import FlowSchema, StateSchema, StepSchema, TransitionSchema
from skills.registry import get_skill

from .primitives import GRIP_THRESHOLD_MM, go_home, pick_pre, pick_retreat, place
from .registry import get_registry


def compile_flow(task_plan: list[dict], flow_id: str = "generated_flow") -> FlowSchema:
    """
    Convert a symbolic task plan into a FlowSchema the flow engine can execute.

    Pick actions automatically include grip verification and a retry loop:
    the robot reads its gripper position after each grip attempt and retries
    if the jaw closed fully on air (position <= GRIP_THRESHOLD_MM).

    Args:
        task_plan: List of action dicts from the LLM planner, e.g.:
                   [{"action": "pick", "from": "right_A"},
                    {"action": "place", "to": "right_B"}]
        flow_id:   Unique ID for the generated flow.

    Returns:
        FlowSchema — validated and ready for FlowManager.start_flow_definition()

    Raises:
        ValueError: If an unknown action is encountered or skill is missing.
        KeyError:   If a referenced location is not in the workspace registry.
    """
    registry = get_registry()
    states: list[StateSchema] = []
    transitions: list[TransitionSchema] = []

    # (primary_state_name, retry_state_name_or_None)
    action_states: list[tuple[str, str | None]] = []

    for i, action in enumerate(task_plan):
        action_type = action.get("action")
        px = f"a{i}"

        if action_type == "pick":
            location = action["from"]
            pick_state = f"{px}_pick_{location}"
            retry_state = f"{px}_pick_{location}_retry"

            pre_steps = pick_pre(location, registry, prefix=f"{px}_{location}")
            retreat_steps = pick_retreat(location, registry, prefix=f"{px}_{location}_retry")

            states.append(StateSchema(
                name=pick_state,
                steps=[StepSchema(**s) for s in pre_steps],
            ))
            states.append(StateSchema(
                name=retry_state,
                steps=[StepSchema(**s) for s in retreat_steps],
            ))
            action_states.append((pick_state, retry_state))

        elif action_type == "place":
            location = action["to"]
            place_state = f"{px}_place_{location}"
            raw_steps = place(location, registry, prefix=f"{px}_{location}")
            states.append(StateSchema(
                name=place_state,
                steps=[StepSchema(**s) for s in raw_steps],
            ))
            action_states.append((place_state, None))

        elif action_type == "home":
            location = action["at"]
            home_state = f"{px}_home_{location}"
            raw_steps = go_home(location, registry, prefix=f"{px}_{location}")
            states.append(StateSchema(
                name=home_state,
                steps=[StepSchema(**s) for s in raw_steps],
            ))
            action_states.append((home_state, None))

        else:
            raise ValueError(
                f"Unknown action '{action_type}' at index {i}. "
                f"Supported: pick, place, home."
            )

    # Validate all skills exist before building the flow
    for state in states:
        for step in state.steps:
            try:
                get_skill(step.skill)
            except KeyError:
                raise ValueError(
                    f"Skill '{step.skill}' not found in registry — check skills are imported"
                )

    # Build transitions
    primary_states = [name for name, _ in action_states]

    for i, (primary_state, retry_state) in enumerate(action_states):
        next_primary = primary_states[i + 1] if i + 1 < len(primary_states) else None

        if retry_state is not None:
            # Pick action: conditional success → next, sequential fallback → retry
            if next_primary:
                transitions.append(TransitionSchema(
                    type="conditional",
                    from_state=primary_state,
                    to_state=next_primary,
                    condition=f"{{{{grip_check.position}}}} > {GRIP_THRESHOLD_MM}",
                ))
            # Miss (or unreadable position) → retreat and retry
            transitions.append(TransitionSchema(
                type="sequential",
                from_state=primary_state,
                to_state=retry_state,
            ))
            # Retreat complete → try pick again
            transitions.append(TransitionSchema(
                type="sequential",
                from_state=retry_state,
                to_state=primary_state,
            ))
        else:
            # Place / home: simple sequential to next action
            if next_primary:
                transitions.append(TransitionSchema(
                    type="sequential",
                    from_state=primary_state,
                    to_state=next_primary,
                ))

    flow = FlowSchema(
        id=flow_id,
        name=f"Generated: {flow_id}",
        initial_state=primary_states[0],
        states=states,
        transitions=transitions,
    )

    valid, error = flow.validate_flow()
    if not valid:
        raise ValueError(f"Compiled flow failed validation: {error}")

    return flow
