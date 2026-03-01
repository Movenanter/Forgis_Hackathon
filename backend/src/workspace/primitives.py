"""
Motion Primitives — expand a high-level action into a sequence of skill steps.

Each primitive knows the motion template for that action (approach → interact → retreat)
and calls resolve_pose() to fill in the actual joint angles from the workspace registry.

The output is a list of raw step dicts that StepSchema can be constructed from.
Coordinates come entirely from the registry — never from the caller.

Usage:
    from workspace.primitives import pick, place
    from workspace import get_registry

    steps = pick("right_A", get_registry())
    # → [move_joint(approach), gripper_move_to(open), move_joint(interact),
    #     gripper_grip_in(grip),  move_joint(retreat)]

Grip-verified pick (used by compiler for the retry-loop story):
    pre  = pick_pre("right_A", registry)   # approach → open → interact → grip → read_pos
    miss = pick_retreat("right_A", registry)  # retreat to approach position for retry
"""

from .registry import WorkspaceRegistry

# Minimum gripper jaw opening (mm) required to consider a grip successful.
# ABB Smart Gripper returns ~0 when closed on air, >0 when holding a part.
GRIP_THRESHOLD_MM = 3.0


def _step(step_id: str, skill: str, params: dict, timeout_ms: int = 30000) -> dict:
    """Build a raw step dict compatible with StepSchema."""
    return {
        "id": step_id,
        "skill": skill,
        "executor": "robot",
        "params": params,
        "timeout_ms": timeout_ms,
    }


_ARM_GRIP_SIGNAL = {
    "T_ROB_R": "hand_ActualPosition_R",
    "T_ROB_L": "hand_ActualPosition_L",
}

GRIP_MIN_VALUE = 10.0


def pick(location: str, registry: WorkspaceRegistry, *, prefix: str = "") -> list[dict]:
    """
    Expand a pick action into concrete skill steps with grip verification.

    Template:
        1. move_joint       → approach pose (safe position above target)
        2. gripper_move_to  → open gripper
        3. move_joint       → interact pose (grasp point)
        4. gripper_grip_in  → close gripper on component
        5. read_io_signal   → check hand_ActualPosition >= 10 (grip verify)
        6. move_joint       → retreat pose (move away safely)

    The grip check (step 5) reads the analog signal for the gripper jaw
    position. If the value is below GRIP_MIN_VALUE the step fails,
    indicating nothing was gripped.

    Args:
        location: Registry location name, e.g. "right_A"
        registry: WorkspaceRegistry instance
        prefix:   Optional step ID prefix for uniqueness when same location is used twice
    """
    arm = registry.get_location(location)["arm"]
    p = prefix or f"pick_{location}"
    grip_signal = _ARM_GRIP_SIGNAL.get(arm, "hand_ActualPosition_R")

    return [
        _step(f"{p}_approach", "move_joint",      registry.resolve_pose(location, "approach"), timeout_ms=60000),
        _step(f"{p}_open",     "gripper_move_to", {"position": registry.get_gripper_open_position(), "task_name": arm}, timeout_ms=15000),
        _step(f"{p}_interact", "move_joint",      registry.resolve_pose(location, "interact"),  timeout_ms=60000),
        _step(f"{p}_grip",     "gripper_grip_in", {"hold_force": registry.get_gripper_hold_force(), "task_name": arm}, timeout_ms=15000),
        _step(f"{p}_check",    "read_io_signal",  {"signal_name": grip_signal, "min_value": GRIP_MIN_VALUE}, timeout_ms=10000),
        _step(f"{p}_retreat",  "move_joint",      registry.resolve_pose(location, "retreat"),   timeout_ms=60000),
    ]


def pick_pre(
    location: str,
    registry: WorkspaceRegistry,
    *,
    prefix: str = "",
    grip_check_var: str = "grip_check",
) -> list[dict]:
    """
    First half of a grip-verified pick: approach → open → interact → grip → read_pos.

    The last step (read_gripper_position) stores its result in ``grip_check_var`` so
    that the compiler can add a conditional transition:
        "{{grip_check.position}} > GRIP_THRESHOLD_MM"  → success → place
        sequential fallback                             → miss    → pick_retreat + retry

    The read step uses error_handling="skip" so that a failed RWS read is treated
    as a miss (grip_check variable stays unset → condition evaluates to False).
    """
    arm = registry.get_location(location)["arm"]
    p = prefix or f"pick_{location}"

    read_step = _step(
        f"{p}_readpos",
        "read_gripper_position",
        {"task_name": arm},
        timeout_ms=10000,
    )
    read_step["store_result"] = grip_check_var
    read_step["error_handling"] = {"strategy": "skip"}  # treat read failure as miss

    return [
        _step(f"{p}_approach", "move_joint",          registry.resolve_pose(location, "approach"), timeout_ms=60000),
        _step(f"{p}_open",     "gripper_move_to",     {"position": registry.get_gripper_open_position(), "task_name": arm}, timeout_ms=15000),
        _step(f"{p}_interact", "move_joint",          registry.resolve_pose(location, "interact"),  timeout_ms=60000),
        _step(f"{p}_grip",     "gripper_grip_in",     {"hold_force": registry.get_gripper_hold_force(), "task_name": arm}, timeout_ms=15000),
        read_step,
    ]


def pick_retreat(
    location: str,
    registry: WorkspaceRegistry,
    *,
    prefix: str = "",
) -> list[dict]:
    """
    Recovery retreat for a missed pick: move back to approach position.

    Used as the retry state in the compiler's grip-verification loop.
    The compiler sequences this back to the pick_pre state for another attempt.
    """
    p = prefix or f"pick_{location}_retry"
    return [
        _step(f"{p}_retreat", "move_joint", registry.resolve_pose(location, "retreat"), timeout_ms=60000),
    ]


def place(location: str, registry: WorkspaceRegistry, *, prefix: str = "") -> list[dict]:
    """
    Expand a place action into concrete skill steps.

    Template:
        1. move_joint      → approach pose (safe position above target)
        2. move_joint      → interact pose (release point)
        3. gripper_move_to → open gripper, release component
        4. move_joint      → retreat pose (move away after release)

    Args:
        location: Registry location name, e.g. "right_B"
        registry: WorkspaceRegistry instance
        prefix:   Optional step ID prefix for uniqueness
    """
    arm = registry.get_location(location)["arm"]
    p = prefix or f"place_{location}"

    return [
        _step(f"{p}_approach", "move_joint",      registry.resolve_pose(location, "approach"), timeout_ms=60000),
        _step(f"{p}_interact", "move_joint",      registry.resolve_pose(location, "interact"),  timeout_ms=60000),
        _step(f"{p}_release",  "gripper_move_to", {"position": registry.get_gripper_open_position(), "task_name": arm}, timeout_ms=15000),
        _step(f"{p}_retreat",  "move_joint",      registry.resolve_pose(location, "retreat"),   timeout_ms=60000),
    ]


def go_home(location: str, registry: WorkspaceRegistry, *, prefix: str = "") -> list[dict]:
    """
    Move the arm to its home position (joint-space move).

    Args:
        location: A home-type registry entry, e.g. "right_home" or "left_home"
        registry: WorkspaceRegistry instance
        prefix:   Optional step ID prefix
    """
    p = prefix or f"home_{location}"
    return [
        _step(f"{p}", "move_joint", registry.resolve_pose(location, "home"), timeout_ms=60000),
    ]
