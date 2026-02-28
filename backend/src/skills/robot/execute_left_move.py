"""Execute ABB left-arm RAPID move."""

from typing import Optional

from pydantic import BaseModel

from ..base import ExecutionContext, Skill, SkillResult
from ..registry import register_skill


class LeftMoveParams(BaseModel):
    """No parameters required for fixed left-arm move."""


@register_skill
class LeftMoveSkill(Skill[LeftMoveParams]):
    """Run the left-arm RAPID routine through ABBNode."""

    name = "left_move"
    executor_type = "robot"
    description = "Execute ABB left-arm move"

    @classmethod
    def params_schema(cls) -> type[BaseModel]:
        return LeftMoveParams

    async def validate(self, params: LeftMoveParams) -> tuple[bool, Optional[str]]:
        return True, None

    async def execute(
        self, params: LeftMoveParams, context: ExecutionContext
    ) -> SkillResult:
        robot_executor = context.get_executor("robot")
        success, message = await robot_executor.left_move()
        if success:
            return SkillResult.ok({"message": message})
        return SkillResult.fail(message or "Failed to execute ABB left move")


@register_skill
class ExecuteLeftMoveSkill(LeftMoveSkill):
    """Backward-compatible alias for legacy flow definitions."""

    name = "execute_left_move"
    description = "Execute ABB left-arm move (legacy alias)"
