"""LLM-powered task planner for the YuMi dual-arm robot cell.

Converts natural language instructions into FlowSchema objects by calling
OpenAI with a system prompt that describes the robot, its skills,
and the expected output format.
"""

import json
import logging
import os
import uuid
from typing import Union

from openai import AsyncOpenAI

from flow.schemas import FlowSchema
from skills.registry import list_skills

logger = logging.getLogger(__name__)

_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            api_key=os.environ.get("OPENAI_API_KEY"),
        )
    return _client


def describe_skills_for_llm() -> str:
    """Build a structured text catalog of every registered skill.

    Each entry includes the skill name, executor type, description, and
    the JSON Schema of its parameters so the LLM knows exactly what
    fields are required / optional and their constraints.
    """
    skills = list_skills()
    lines: list[str] = []
    for s in skills:
        lines.append(f"### Skill: `{s['name']}`")
        lines.append(f"- executor: {s['executor_type']}")
        lines.append(f"- description: {s['description']}")
        schema = s.get("params_schema", {})
        props = schema.get("properties", {})
        required = set(schema.get("required", []))
        if props:
            lines.append("- parameters:")
            for pname, pdef in props.items():
                req = " (REQUIRED)" if pname in required else ""
                desc = pdef.get("description", "")
                default = pdef.get("default")
                typ = pdef.get("type", pdef.get("anyOf", ""))
                default_str = f", default={json.dumps(default)}" if default is not None else ""
                lines.append(f"    - `{pname}`: {typ}{req} — {desc}{default_str}")
        else:
            lines.append("- parameters: none")
        lines.append("")
    return "\n".join(lines)


SYSTEM_PROMPT = """\
You are a task planner for an ABB YuMi IRB 14000 dual-arm robot cell.
Your job is to convert a natural language goal into a valid FlowSchema JSON
object that the robot's execution engine can run directly.

═══════════════════════════════════════════════════════════
ROBOT CELL
═══════════════════════════════════════════════════════════
- Two arms: right arm (task_name="T_ROB_R") and left arm (task_name="T_ROB_L").
- Each arm has an independent gripper.
- The arms share a linear rail (external_axes[0]).
  Typical rail values: T_ROB_R → negative (e.g. -40 to -135),
                        T_ROB_L → positive (e.g. 40 to 135).
  Unused external axes must be set to 9e9 (9000000000).

═══════════════════════════════════════════════════════════
OUTPUT FORMAT — FlowSchema JSON
═══════════════════════════════════════════════════════════
Return ONLY a single JSON object (no markdown fences, no commentary) that
conforms to this structure:

{
  "id": "<short_snake_case_id>",
  "name": "<Human-readable name>",
  "initial_state": "<name of first state>",
  "loop": false,
  "variables": {},
  "states": [
    {
      "name": "<state_name>",
      "steps": [
        {
          "id": "<unique_step_id>",
          "skill": "<skill_name from catalog>",
          "executor": "robot",
          "params": { ... skill-specific parameters ... },
          "timeout_ms": 60000
        }
      ]
    }
  ],
  "transitions": [
    { "type": "sequential", "from_state": "<state_A>", "to_state": "<state_B>" }
  ]
}

Rules:
1. Every step `skill` MUST be one of the skills listed in the catalog below.
2. Every step `id` must be unique across the entire flow.
3. `initial_state` must match one of the state names.
4. Transitions chain states in execution order. The last state has no outgoing transition.
5. Use `executor` = "robot" for robot skills.
6. For `move_joint`, always provide `target_joints_deg` (6 floats, degrees),
   `task_name`, and `external_axes` (6 floats; unused = 9e9).
7. For gripper skills, always provide `task_name`. Use `stop_before: true` for
   the first gripper command in a sequence, `stop_before: false` for subsequent ones.
8. Group related steps into a single state when they form a logical unit
   (e.g. "pick" = open gripper + move to position + close gripper).
   Use separate states for distinct phases (pick state, place state, home state).

═══════════════════════════════════════════════════════════
PICK / PLACE / HOME PATTERNS
═══════════════════════════════════════════════════════════
A "pick" operation is a state with these steps in order:
  1. gripper_move_to (open gripper, position ~15-20)
  2. move_joint (move arm to the pick location)
  3. gripper_grip_in (close gripper to grasp, hold_force ~5-10)

A "place" operation is a state with these steps in order:
  1. move_joint (move arm to the place location)
  2. gripper_grip_out (open gripper to release)

A "home" operation is a state with one step:
  1. move_joint (move arm to a safe home position)
  Safe home for right arm: target_joints_deg=[10, -100, 30, 0, 75, 0],
                            external_axes=[-40, 9e9, 9e9, 9e9, 9e9, 9e9], task_name="T_ROB_R"
  Safe home for left arm:  target_joints_deg=[-10, -100, 30, 0, 75, 0],
                            external_axes=[40, 9e9, 9e9, 9e9, 9e9, 9e9], task_name="T_ROB_L"

═══════════════════════════════════════════════════════════
REASONING RULES
═══════════════════════════════════════════════════════════
- If the user does not specify which arm, infer from context. Default to the
  right arm (T_ROB_R) when there is no reason to prefer one over the other.
- If the instruction is ambiguous or missing critical information (e.g. no
  target position, unclear destination), respond with a SHORT clarification
  question as plain text (NOT JSON). For example:
  "I need a destination — where should I place the component?"
- If the user asks for something impossible with the current skill set
  (e.g. "swap A and B" requires a temporary holding location), explain the
  limitation in plain text.
- When the user says "go home" or "return to safe position", generate a home
  state using the safe home joint values above.
- For multi-step goals stated as one sentence (e.g. "pick from A, place at B,
  then go home"), decompose into multiple states with sequential transitions.

═══════════════════════════════════════════════════════════
SKILL CATALOG
═══════════════════════════════════════════════════════════
"""


EXAMPLE_FLOW = """\

═══════════════════════════════════════════════════════════
EXAMPLE — Right arm gripper test
═══════════════════════════════════════════════════════════
User: "Initialize the right gripper, open it, grip, release, then close it"

{
  "id": "right_gripper_test",
  "name": "Right Gripper Test",
  "initial_state": "test_right_gripper",
  "loop": false,
  "variables": {},
  "states": [
    {
      "name": "test_right_gripper",
      "steps": [
        {"id": "r_init", "skill": "gripper_init", "executor": "robot", "params": {"task_name": "T_ROB_R", "max_speed": 10, "hold_force": 10, "stop_before": true}, "timeout_ms": 60000},
        {"id": "r_open", "skill": "gripper_move_to", "executor": "robot", "params": {"task_name": "T_ROB_R", "position": 20, "stop_before": false}, "timeout_ms": 60000},
        {"id": "r_grip", "skill": "gripper_grip_in", "executor": "robot", "params": {"task_name": "T_ROB_R", "hold_force": 5, "stop_before": false}, "timeout_ms": 60000},
        {"id": "r_release", "skill": "gripper_grip_out", "executor": "robot", "params": {"task_name": "T_ROB_R", "stop_before": false}, "timeout_ms": 60000},
        {"id": "r_close", "skill": "gripper_move_to", "executor": "robot", "params": {"task_name": "T_ROB_R", "position": 10, "stop_before": false}, "timeout_ms": 60000}
      ]
    }
  ],
  "transitions": []
}

═══════════════════════════════════════════════════════════
EXAMPLE — Move right arm to two positions then go home
═══════════════════════════════════════════════════════════
User: "Move the right arm to a safe position, then to the starting position, then go home"

{
  "id": "right_arm_positions",
  "name": "Right Arm Position Sequence",
  "initial_state": "move_to_safe",
  "loop": false,
  "variables": {},
  "states": [
    {
      "name": "move_to_safe",
      "steps": [
        {"id": "step_safe", "skill": "move_joint", "executor": "robot", "params": {"target_joints_deg": [10.0, -100.0, 30.0, 0.0, 75.0, 0.0], "external_axes": [-40.0, 9000000000, 9000000000, 9000000000, 9000000000, 9000000000], "task_name": "T_ROB_R", "speed": "v400", "zone": "fine"}, "timeout_ms": 60000}
      ]
    },
    {
      "name": "move_to_start",
      "steps": [
        {"id": "step_start", "skill": "move_joint", "executor": "robot", "params": {"target_joints_deg": [-12.0, -92.0, 48.0, 55.0, 65.0, 15.0], "external_axes": [-55.0, 9000000000, 9000000000, 9000000000, 9000000000, 9000000000], "task_name": "T_ROB_R", "speed": "v400", "zone": "fine"}, "timeout_ms": 60000}
      ]
    },
    {
      "name": "go_home",
      "steps": [
        {"id": "step_home", "skill": "move_joint", "executor": "robot", "params": {"target_joints_deg": [10.0, -100.0, 30.0, 0.0, 75.0, 0.0], "external_axes": [-40.0, 9000000000, 9000000000, 9000000000, 9000000000, 9000000000], "task_name": "T_ROB_R", "speed": "v400", "zone": "fine"}, "timeout_ms": 60000}
      ]
    }
  ],
  "transitions": [
    {"type": "sequential", "from_state": "move_to_safe", "to_state": "move_to_start"},
    {"type": "sequential", "from_state": "move_to_start", "to_state": "go_home"}
  ]
}
"""


def _build_system_prompt() -> str:
    catalog = describe_skills_for_llm()
    return SYSTEM_PROMPT + catalog + EXAMPLE_FLOW


WORKSPACE_SYSTEM_PROMPT = """\
You are a task planner for an ABB YuMi IRB 14000 dual-arm robot cell.

Convert the user's natural language instruction into a JSON array of actions.
Return ONLY a JSON array — no markdown fences, no explanation.

Each element must be exactly one of:
  {{"action": "pick",  "from": "<location_name>"}}
  {{"action": "place", "to":   "<location_name>"}}
  {{"action": "home",  "at":   "<location_name>"}}

Use ONLY the location names listed below. Do not invent new locations.

═══════════════════════════════════════════════════════════
DUAL-ARM WORKSPACE RULES
═══════════════════════════════════════════════════════════
The YuMi IRB 14000 has two independent arms:
  - Right arm (T_ROB_R): can only reach positions prefixed "right_"
  - Left arm  (T_ROB_L): can only reach positions prefixed "left_"

A single arm CANNOT carry an object all the way from a right-side position
to a left-side position in one move. When the source and destination are on
opposite sides, you must find an intermediate position that both arms can
reach and plan a two-arm transfer:
  1. Right arm picks from the source and places at the shared intermediate.
  2. Left arm picks from that same shared intermediate and places at the destination.

Inspect the location descriptions below to identify which position(s) are
reachable by both arms — that is where the transfer must happen.

IMPORTANT: Every "pick" action automatically includes grip verification and retry.
After gripping, the robot reads gripper IO. If no part is detected it retreats
and retries automatically — no extra actions needed. Just output a normal pick.

If the instruction is ambiguous or references a location you cannot map,
respond with a short clarification question as plain text (NOT JSON).

═══════════════════════════════════════════════════════════
AVAILABLE LOCATIONS
═══════════════════════════════════════════════════════════
{registry_description}

═══════════════════════════════════════════════════════════
EXAMPLES
═══════════════════════════════════════════════════════════
User: "pick from A, place at B"
[
  {{"action": "pick",  "from": "right_A"}},
  {{"action": "place", "to":   "right_B"}}
]

User: "move the component from A and go home after"
[
  {{"action": "pick",  "from": "right_A"}},
  {{"action": "place", "to":   "right_B"}},
  {{"action": "home",  "at":   "right_home"}}
]
"""


def _format_task_plan(task_plan: list[dict]) -> str:
    """Format the symbolic task plan as a concise human-readable string."""
    parts = []
    for action in task_plan:
        act = action.get("action", "")
        if act == "pick":
            parts.append(f"Pick from **{action['from']}**")
        elif act == "place":
            parts.append(f"Place at **{action['to']}**")
        elif act == "home":
            parts.append(f"Home ({action['at']})")
    return " → ".join(parts)


async def plan_workspace(prompt: str) -> Union[tuple[FlowSchema, str], str]:
    """Convert a natural language instruction into a FlowSchema via the workspace registry.

    The LLM outputs a symbolic task plan (location names only), which is then
    passed to compile_flow() to fill in actual joint angles from the registry.

    Returns (FlowSchema, action_plan_str) on success, or a plain-text string
    for clarification/errors.
    """
    from workspace.compiler import compile_flow
    from workspace.registry import get_registry

    registry = get_registry()
    system = WORKSPACE_SYSTEM_PROMPT.format(
        registry_description=registry.describe_for_llm()
    )

    client = _get_client()
    model = os.environ.get("OPENAI_MODEL", "gpt-4o")

    logger.info("LLM workspace planner: sending prompt to %s: %r", model, prompt)

    response = await client.chat.completions.create(
        model=model,
        temperature=0.1,
        top_p=0.1,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
    )

    content = response.choices[0].message.content or ""
    logger.info("LLM workspace planner: raw response length=%d", len(content))
    logger.debug("LLM workspace planner: raw response: %s", content[:500])

    parsed = _extract_json(content)
    if parsed is None:
        # LLM returned plain text — clarification question or unsupported request
        return content.strip()

    if not isinstance(parsed, list):
        return "I could not understand the task plan format. Please rephrase your request."

    try:
        flow = compile_flow(parsed, flow_id=f"ws_{uuid.uuid4().hex[:8]}")
    except (ValueError, KeyError) as exc:
        logger.warning("LLM workspace planner: compile_flow failed: %s", exc)
        return f"I generated a plan but it could not be compiled: {exc}"

    logger.info(
        "LLM workspace planner: compiled flow %r with %d steps",
        flow.id,
        sum(len(s.steps) for s in flow.states),
    )
    action_plan = _format_task_plan(parsed)
    return flow, action_plan


def _extract_json(text: str) -> dict | None:
    """Try to parse JSON from the LLM response, handling markdown fences."""
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.split("\n")
        start = 1
        end = len(lines)
        for i in range(1, len(lines)):
            if lines[i].strip() == "```":
                end = i
                break
        stripped = "\n".join(lines[start:end]).strip()

    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        return None


async def plan(prompt: str) -> Union[FlowSchema, str]:
    """Convert a natural language instruction into a FlowSchema.

    Returns a FlowSchema on success, or a plain-text string when the LLM
    asks a clarification question or reports an impossibility.
    """
    system = _build_system_prompt()
    client = _get_client()
    model = os.environ.get("OPENAI_MODEL", "gpt-4o")

    logger.info("LLM planner: sending prompt to %s: %r", model, prompt)

    response = await client.chat.completions.create(
        model=model,
        temperature=0.1,
        top_p=0.1,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
    )

    content = response.choices[0].message.content or ""
    logger.info("LLM planner: raw response length=%d", len(content))
    logger.debug("LLM planner: raw response: %s", content[:2000])

    parsed = _extract_json(content)
    if parsed is None:
        # LLM returned plain text (clarification question or error explanation)
        return content.strip()

    if "id" not in parsed:
        parsed["id"] = f"llm_flow_{uuid.uuid4().hex[:8]}"

    try:
        flow = FlowSchema.model_validate(parsed)
    except Exception as exc:
        logger.warning("LLM planner: FlowSchema validation failed: %s", exc)
        return f"I generated a plan but it had a structural error: {exc}. Please try rephrasing your request."

    valid, error = flow.validate_flow()
    if not valid:
        logger.warning("LLM planner: flow validation failed: %s", error)
        return f"I generated a plan but it failed validation: {error}. Please try rephrasing your request."

    logger.info(
        "LLM planner: successfully generated flow %r with %d states",
        flow.id,
        len(flow.states),
    )
    return flow
