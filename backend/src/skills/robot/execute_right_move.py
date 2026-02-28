"""Execute ABB right-arm RAPID move."""

from typing import Optional

from pydantic import BaseModel

from ..base import ExecutionContext, Skill, SkillResult
from ..registry import register_skill


class RightMoveParams(BaseModel):
    """No parameters required for fixed right-arm move."""


@register_skill
class RightMoveSkill(Skill[RightMoveParams]):
    """Run the right-arm RAPID routine through ABBNode."""

    name = "right_move"
    executor_type = "robot"
    description = "Execute ABB right-arm move"

    @classmethod
    def params_schema(cls) -> type[BaseModel]:
        return RightMoveParams

    async def validate(self, params: RightMoveParams) -> tuple[bool, Optional[str]]:
        return True, None

    async def execute(
        self, params: RightMoveParams, context: ExecutionContext
    ) -> SkillResult:
        robot_executor = context.get_executor("robot")
        success, message = await robot_executor.right_move()
        if success:
            return SkillResult.ok({"message": message})
        return SkillResult.fail(message or "Failed to execute ABB right move")


@register_skill
class ExecuteRightMoveSkill(RightMoveSkill):
    """Backward-compatible alias for legacy flow definitions."""

    name = "execute_right_move"
    description = "Execute ABB right-arm move (legacy alias)"
