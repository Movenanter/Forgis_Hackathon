"""Execute ABB dual-arm test skill."""

from typing import Optional

from pydantic import BaseModel

from ..base import ExecutionContext, Skill, SkillResult
from ..registry import register_skill


class TestSkillParams(BaseModel):
    """No parameters required for ABB test skill."""

    pass


@register_skill
class TestSkill(Skill[TestSkillParams]):
    """Run ABB dual-arm RAPID routine through ABBNode."""

    name = "test_skill"
    executor_type = "robot"
    description = "Execute ABB dual-arm test skill"

    @classmethod
    def params_schema(cls) -> type[BaseModel]:
        return TestSkillParams

    async def validate(self, params: TestSkillParams) -> tuple[bool, Optional[str]]:
        return True, None

    async def execute(
        self, params: TestSkillParams, context: ExecutionContext
    ) -> SkillResult:
        robot_executor = context.get_executor("robot")
        success, message = await robot_executor.test_skill()
        if success:
            return SkillResult.ok({"message": message})
        return SkillResult.fail(message or "Failed to execute ABB test skill")


@register_skill
class ExecuteTestMoveSkill(TestSkill):
    """Backward-compatible alias for legacy flow definitions."""

    name = "execute_test_move"
    description = "Execute ABB dual-arm test skill (legacy alias)"
