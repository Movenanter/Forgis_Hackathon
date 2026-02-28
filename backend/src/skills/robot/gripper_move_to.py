"""ABB gripper move skill (g_MoveTo)."""

from typing import Optional

from pydantic import BaseModel, Field

from ..base import ExecutionContext, Skill, SkillResult
from ..registry import register_skill


class GripperMoveToParams(BaseModel):
    """Parameters for ABB g_MoveTo command."""

    position: float = Field(
        default=8.0,
        ge=0.0,
        le=30.0,
        description="Target gripper opening for g_MoveTo (GRIPPER_OPEN default is 8)",
    )
    task_name: str = Field(
        default="T_ROB_R",
        description="ABB task name (for example T_ROB_L or T_ROB_R)",
    )
    module_name: str = Field(
        default="GripperModule",
        description="RAPID module name to load (defaults to task-specific GripperModule_L/R)",
    )
    proc_name: str = Field(
        default="g_move_to_proc",
        description="RAPID procedure name to run (defaults to task-specific g_move_to_proc_l/r)",
    )
    stop_before: bool = Field(default=True, description="Call rapid_stop_execution before starting")
    unload_after: bool = Field(default=False, description="Unload generated RAPID module after execution")


@register_skill
class GripperMoveToSkill(Skill[GripperMoveToParams]):
    """Execute ABB g_MoveTo for the selected arm task."""

    name = "gripper_move_to"
    executor_type = "robot"
    description = "Move ABB gripper to target opening (g_MoveTo)"

    @classmethod
    def params_schema(cls) -> type[BaseModel]:
        return GripperMoveToParams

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

    async def validate(self, params: GripperMoveToParams) -> tuple[bool, Optional[str]]:
        params.task_name = self._normalize_task_name(params.task_name)
        if params.task_name not in {"T_ROB_L", "T_ROB_R"}:
            return False, f"task_name must be T_ROB_L or T_ROB_R, got {params.task_name!r}"
        return True, None

    async def execute(
        self, params: GripperMoveToParams, context: ExecutionContext
    ) -> SkillResult:
        robot_executor = context.get_executor("robot")
        success, execution_meta = await robot_executor.gripper_move_to(
            position=params.position,
            task_name=params.task_name,
            module_name=params.module_name,
            proc_name=params.proc_name,
            stop_before=params.stop_before,
            unload_after=params.unload_after,
        )
        if success:
            return SkillResult.ok(
                {
                    "command": "g_MoveTo",
                    "task_name": params.task_name,
                    "position": params.position,
                    **execution_meta,
                }
            )
        return SkillResult.fail(
            f"Failed to execute ABB g_MoveTo for {params.task_name} (position={params.position})",
            {
                "command": "g_MoveTo",
                "task_name": params.task_name,
                "position": params.position,
                **execution_meta,
            },
        )


@register_skill
class GMoveToSkill(GripperMoveToSkill):
    """Alias that maps directly to RAPID command naming."""

    name = "g_move_to"
    description = "Move ABB gripper to target opening (RAPID alias)"

