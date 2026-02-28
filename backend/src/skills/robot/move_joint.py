"""ABB MoveAbsJ skill for joint-space motion."""

from typing import Optional

from pydantic import BaseModel, Field

from ..base import ExecutionContext, Skill, SkillResult
from ..registry import register_skill


class MoveJointParams(BaseModel):
    """Parameters for ABB MoveAbsJ execution."""

    target_joints_deg: list[float] = Field(
        ...,
        min_length=6,
        max_length=6,
        description="Target joints in degrees [j1, j2, j3, j4, j5, j6]",
    )
    external_axes: Optional[list[float]] = Field(
        default=None,
        description=(
            "External axes [e1..e6] for ABB jointtarget. "
            "Leave unset to use task-specific defaults (left/right arm)."
        ),
    )
    task_name: str = Field(
        default="T_ROB_L",
        description="ABB task name (for example T_ROB_L or T_ROB_R)",
    )
    speed: str = Field(default="v400", description="ABB RAPID speed token (for example v100, v400, vmax)")
    zone: str = Field(default="fine", description="ABB RAPID zone token (for example fine, z10)")
    tool: str = Field(default="tool0", description="ABB RAPID tool data")
    wobj: str = Field(default="wobj0", description="ABB RAPID work object")
    module_name: str = Field(default="MyModule", description="RAPID module name to load")
    proc_name: str = Field(default="my_proc", description="RAPID procedure name to run")
    stop_before: bool = Field(default=True, description="Call rapid_stop_execution before starting the move")
    unload_after: bool = Field(default=False, description="Unload generated RAPID module after execution")


@register_skill
class MoveJointSkill(Skill[MoveJointParams]):
    """Execute ABB MoveAbsJ with frontend-configurable RAPID parameters."""

    name = "move_joint"
    executor_type = "robot"
    description = "ABB MoveAbsJ to target joints with configurable task/speed/zone/tool"

    @classmethod
    def params_schema(cls) -> type[BaseModel]:
        return MoveJointParams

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

    async def validate(self, params: MoveJointParams) -> tuple[bool, Optional[str]]:
        params.task_name = self._normalize_task_name(params.task_name)
        if params.task_name not in {"T_ROB_L", "T_ROB_R"}:
            return False, f"task_name must be T_ROB_L or T_ROB_R, got {params.task_name!r}"
        if params.external_axes is not None and len(params.external_axes) != 6:
            return False, "external_axes must contain exactly 6 values when provided"
        for i, joint_deg in enumerate(params.target_joints_deg, start=1):
            if joint_deg < -360.0 or joint_deg > 360.0:
                return False, f"Joint j{i} ({joint_deg} deg) is outside [-360, 360]"
        return True, None

    async def execute(
        self, params: MoveJointParams, context: ExecutionContext
    ) -> SkillResult:
        robot_executor = context.get_executor("robot")
        success = await robot_executor.move_joint(
            target_deg=params.target_joints_deg,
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
                    "command": "MoveAbsJ",
                    "task_name": params.task_name,
                    "target_joints_deg": params.target_joints_deg,
                }
            )
        return SkillResult.fail(
            "Failed to execute ABB MoveAbsJ",
            {
                "command": "MoveAbsJ",
                "task_name": params.task_name,
                "target_joints_deg": params.target_joints_deg,
            },
        )
