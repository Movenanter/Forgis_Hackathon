"""Read current gripper jaw position via RAPID g_GetActualPos()."""

from typing import Optional

from pydantic import BaseModel, Field

from ..base import ExecutionContext, Skill, SkillResult
from ..registry import register_skill


class GripperReadPositionParams(BaseModel):
    """Parameters for reading the current gripper jaw position."""

    task_name: str = Field(
        default="T_ROB_R",
        description="ABB task name (T_ROB_L or T_ROB_R)",
    )


@register_skill
class GripperReadPositionSkill(Skill[GripperReadPositionParams]):
    """Read the current gripper jaw position in mm using g_GetActualPos().

    Returns {"position": <mm>} in store_result so conditional transitions
    can branch on grip success vs. miss:
        condition: "{{grip_check.position}} > 3.0"  → part is held
        fallback sequential                          → missed, retry
    """

    name = "read_gripper_position"
    executor_type = "robot"
    description = (
        "Read current gripper jaw opening in mm (g_GetActualPos). "
        "Use store_result='grip_check' so transitions can check {{grip_check.position}} > threshold."
    )

    @classmethod
    def params_schema(cls) -> type[BaseModel]:
        return GripperReadPositionParams

    async def validate(
        self, params: GripperReadPositionParams
    ) -> tuple[bool, Optional[str]]:
        if params.task_name not in {"T_ROB_L", "T_ROB_R"}:
            return False, f"task_name must be T_ROB_L or T_ROB_R, got {params.task_name!r}"
        return True, None

    async def execute(
        self, params: GripperReadPositionParams, context: ExecutionContext
    ) -> SkillResult:
        robot_executor = context.get_executor("robot")
        success, data = await robot_executor.get_gripper_position(
            task_name=params.task_name
        )
        if success:
            return SkillResult.ok(data)
        return SkillResult.fail(
            data.get("error", "Failed to read gripper position"),
            data,
        )
