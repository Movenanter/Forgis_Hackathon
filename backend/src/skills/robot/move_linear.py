"""ABB MoveL skill for Cartesian linear motion."""

from typing import Optional

from pydantic import BaseModel, Field

from ..base import ExecutionContext, Skill, SkillResult
from ..registry import register_skill


class MoveLinearParams(BaseModel):
    """Parameters for ABB MoveL execution."""

    position_mm: list[float] = Field(
        ...,
        min_length=3,
        max_length=3,
        description="Target position [x, y, z] in millimeters",
    )
    orientation_quat: list[float] = Field(
        ...,
        min_length=4,
        max_length=4,
        description="Target quaternion [q1, q2, q3, q4]",
    )
    confdata: list[float] = Field(
        default_factory=lambda: [0.0, 0.0, 0.0, 0.0],
        min_length=4,
        max_length=4,
        description="ABB confdata [cf1, cf4, cf6, cfx]",
    )
    external_axes: Optional[list[float]] = Field(
        default=None,
        description=(
            "External axes [e1..e6] for ABB robtarget. "
            "Leave unset to use task-specific defaults (left/right arm)."
        ),
    )
    task_name: str = Field(
        default="T_ROB_L",
        description="ABB task name (for example T_ROB_L or T_ROB_R)",
    )
    speed: str = Field(default="v200", description="ABB RAPID speed token (for example v100, v200, vmax)")
    zone: str = Field(default="fine", description="ABB RAPID zone token (for example fine, z10)")
    tool: str = Field(default="tool0", description="ABB RAPID tool data")
    wobj: str = Field(default="wobj0", description="ABB RAPID work object")
    module_name: str = Field(default="MyModule", description="RAPID module name to load")
    proc_name: str = Field(default="my_proc", description="RAPID procedure name to run")
    stop_before: bool = Field(default=True, description="Call rapid_stop_execution before starting the move")
    unload_after: bool = Field(default=False, description="Unload generated RAPID module after execution")


@register_skill
class MoveLinearSkill(Skill[MoveLinearParams]):
    """Execute ABB MoveL with frontend-configurable RAPID parameters."""

    name = "move_linear"
    executor_type = "robot"
    description = "ABB MoveL to target position/quaternion with configurable task/speed/zone/tool"

    @classmethod
    def params_schema(cls) -> type[BaseModel]:
        return MoveLinearParams

    @staticmethod
    def _normalize_task_name(task_name: str) -> str:
        value = task_name.strip().upper()
        aliases = {
            "LEFT": "T_ROB_L",
            "RIGHT": "T_ROB_R",
            "L": "T_ROB_L",
            "R": "T_ROB_R",
        }
        return aliases.get(value, value)

    async def validate(self, params: MoveLinearParams) -> tuple[bool, Optional[str]]:
        params.task_name = self._normalize_task_name(params.task_name)
        if params.task_name not in {"T_ROB_L", "T_ROB_R"}:
            return False, f"task_name must be T_ROB_L or T_ROB_R, got {params.task_name!r}"
        if params.external_axes is not None and len(params.external_axes) != 6:
            return False, "external_axes must contain exactly 6 values when provided"
        quat_norm = sum(value * value for value in params.orientation_quat)
        if quat_norm < 1e-8:
            return False, "orientation_quat cannot be all zeros"
        return True, None

    async def execute(
        self, params: MoveLinearParams, context: ExecutionContext
    ) -> SkillResult:
        robot_executor = context.get_executor("robot")
        success = await robot_executor.move_linear(
            position_mm=params.position_mm,
            orientation_quat=params.orientation_quat,
            confdata=params.confdata,
            external_axes=params.external_axes,
            task_name=params.task_name,
            speed=params.speed,
            zone=params.zone,
            tool=params.tool,
            wobj=params.wobj,
            module_name=params.module_name,
            proc_name=params.proc_name,
            stop_before=params.stop_before,
            unload_after=params.unload_after,
        )

        if success:
            return SkillResult.ok(
                {
                    "command": "MoveL",
                    "task_name": params.task_name,
                    "position_mm": params.position_mm,
                    "orientation_quat": params.orientation_quat,
                }
            )
        return SkillResult.fail(
            "Failed to execute ABB MoveL",
            {
                "command": "MoveL",
                "task_name": params.task_name,
                "position_mm": params.position_mm,
                "orientation_quat": params.orientation_quat,
            },
        )
