"""ABB gripper close skill (g_GripIn)."""

from typing import Optional

from pydantic import BaseModel, Field

from ..base import ExecutionContext, Skill, SkillResult
from ..registry import register_skill


class GripperGripInParams(BaseModel):
    """Parameters for ABB g_GripIn command."""

    task_name: str = Field(
        default="T_ROB_R",
        description="ABB task name (for example T_ROB_L or T_ROB_R)",
    )
    hold_force: float = Field(
        default=10.0,
        ge=0.1,
        le=100.0,
        description="Hold force for g_GripIn (RAPID \\holdForce)",
    )
    module_name: str = Field(
        default="GripperModule",
        description="RAPID module name to load (defaults to task-specific GripperModule_L/R)",
    )
    proc_name: str = Field(
        default="g_grip_in_proc",
        description="RAPID procedure name to run (defaults to task-specific g_grip_in_proc_l/r)",
    )
    stop_before: bool = Field(default=True, description="Call rapid_stop_execution before starting")
    unload_after: bool = Field(default=False, description="Unload generated RAPID module after execution")


@register_skill
class GripperGripInSkill(Skill[GripperGripInParams]):
    """Execute ABB g_GripIn for the selected arm task."""

    name = "gripper_grip_in"
    executor_type = "robot"
    description = "Close ABB gripper (g_GripIn) with hold force"

    @classmethod
    def params_schema(cls) -> type[BaseModel]:
        return GripperGripInParams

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

    async def validate(self, params: GripperGripInParams) -> tuple[bool, Optional[str]]:
        params.task_name = self._normalize_task_name(params.task_name)
        if params.task_name not in {"T_ROB_L", "T_ROB_R"}:
            return False, f"task_name must be T_ROB_L or T_ROB_R, got {params.task_name!r}"
        return True, None

    async def execute(
        self, params: GripperGripInParams, context: ExecutionContext
    ) -> SkillResult:
        robot_executor = context.get_executor("robot")
        success, execution_meta = await robot_executor.gripper_grip_in(
            task_name=params.task_name,
            hold_force=params.hold_force,
            module_name=params.module_name,
            proc_name=params.proc_name,
            stop_before=params.stop_before,
            unload_after=params.unload_after,
        )
        if success:
            return SkillResult.ok(
                {
                    "command": "g_GripIn",
                    "task_name": params.task_name,
                    "hold_force": params.hold_force,
                    **execution_meta,
                }
            )
        return SkillResult.fail(
            (
                f"Failed to execute ABB g_GripIn for {params.task_name} "
                f"(hold_force={params.hold_force})"
            ),
            {
                "command": "g_GripIn",
                "task_name": params.task_name,
                "hold_force": params.hold_force,
                **execution_meta,
            },
        )


@register_skill
class GGripInSkill(GripperGripInSkill):
    """Alias that maps directly to RAPID command naming."""

    name = "g_grip_in"
    description = "Close ABB gripper with hold force (RAPID alias)"

