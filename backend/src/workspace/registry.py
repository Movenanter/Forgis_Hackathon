"""
Workspace Registry — maps named cell locations to robot skill parameters.

The only file you need to edit for calibration is:
    backend/src/data/workspace/workspace_registry.json

Usage:
    from workspace import get_registry

    reg = get_registry()
    params = reg.resolve_pose("right_A", "interact")
    # → {"position_mm": [...], "orientation_quat": [...], "task_name": "T_ROB_R", ...}
"""

import json
from pathlib import Path

_REGISTRY_PATH = Path(__file__).parent.parent / "data" / "workspace" / "workspace_registry.json"


class WorkspaceRegistry:
    def __init__(self, path: Path = _REGISTRY_PATH):
        with open(path, "r") as f:
            data = json.load(f)
        self._locations: dict = data["locations"]
        self._gripper: dict = data.get("gripper_config", {})

    def list_locations(self) -> list[str]:
        """All location names defined in the registry."""
        return list(self._locations.keys())

    def get_location(self, name: str) -> dict:
        if name not in self._locations:
            raise KeyError(f"Location '{name}' not found. Known: {self.list_locations()}")
        return self._locations[name]

    def resolve_pose(self, location_name: str, pose_name: str) -> dict:
        """
        Resolve (location, pose) → concrete skill params dict.

        For linear poses returns params ready for move_linear:
            position_mm, orientation_quat, confdata, task_name, speed, zone

        For joint poses returns params ready for move_joint:
            target_joints_deg, external_axes, task_name, speed, zone
        """
        loc = self.get_location(location_name)
        poses = loc["poses"]
        if pose_name not in poses:
            raise KeyError(
                f"Pose '{pose_name}' not found in '{location_name}'. "
                f"Available: {list(poses.keys())}"
            )
        pose = poses[pose_name]
        if "arm" not in loc:
            raise KeyError(f"Location '{location_name}' is missing required 'arm' field (T_ROB_L or T_ROB_R)")
        arm = loc["arm"]

        if pose["motion_type"] == "linear":
            params = {
                "position_mm": pose["position_mm"],
                "orientation_quat": pose["orientation_quat"],
                "task_name": arm,
                "speed": pose.get("speed", "v200"),
                "zone": pose.get("zone", "fine"),
            }
            if "confdata" in pose:
                params["confdata"] = pose["confdata"]
            return params

        if pose["motion_type"] == "joint":
            params = {
                "target_joints_deg": pose["target_joints_deg"],
                "task_name": arm,
                "speed": pose.get("speed", "v400"),
                "zone": pose.get("zone", "fine"),
            }
            if "external_axes" in pose:
                params["external_axes"] = pose["external_axes"]
            return params

        raise ValueError(f"Unknown motion_type in {location_name}.{pose_name}")

    def get_gripper_open_position(self) -> float:
        return self._gripper.get("open_position", 20.0)

    def get_gripper_hold_force(self) -> float:
        return self._gripper.get("hold_force", 10.0)

    def describe_for_llm(self) -> str:
        """Plain-text workspace description for injection into the LLM system prompt."""
        lines = ["Available locations in the robot cell:"]
        for name, loc in self._locations.items():
            poses = list(loc["poses"].keys())
            lines.append(
                f"  - {name} ({loc.get('type', '?')}, arm={loc.get('arm', '?')}): "
                f"{loc.get('description', '')} | poses: {', '.join(poses)}"
            )
        return "\n".join(lines)


_registry: WorkspaceRegistry | None = None


def get_registry() -> WorkspaceRegistry:
    """Singleton — loaded once on first call."""
    global _registry
    if _registry is None:
        _registry = WorkspaceRegistry()
    return _registry
