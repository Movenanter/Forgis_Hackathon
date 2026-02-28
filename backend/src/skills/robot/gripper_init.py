"""ABB gripper initialization skill (g_init)."""

from typing import Optional

from pydantic import BaseModel, Field

from ..base import ExecutionContext, Skill, SkillResult
from ..registry import register_skill


class GripperInitParams(BaseModel):
    """Parameters for ABB g_init command."""

    task_name: str = Field(
        default="T_ROB_R",
        description="ABB task name (for example T_ROB_L or T_ROB_R)",
    )
    max_speed: float = Field(
        default=10.0,
        ge=0.1,
        le=100.0,
        description="g_init max speed (RAPID \\maxSpd)",
    )
    hold_force: float = Field(
        default=10.0,
        ge=0.1,
        le=100.0,
        description="g_init hold force (RAPID \\holdForce)",
    )
    module_name: str = Field(
        default="GripperModule",
        description="RAPID module name to load (defaults to task-specific GripperModule_L/R)",
    )
    proc_name: str = Field(
        default="g_init_proc",
        description="RAPID procedure name to run (defaults to task-specific g_init_proc_l/r)",
    )
    stop_before: bool = Field(default=True, description="Call rapid_stop_execution before starting")
    unload_after: bool = Field(default=False, description="Unload generated RAPID module after execution")


@register_skill
class GripperInitSkill(Skill[GripperInitParams]):
    """Execute ABB g_init for the selected arm task."""

    name = "gripper_init"
    executor_type = "robot"
    description = "Initialize ABB gripper (g_init) with speed/force settings"

    @classmethod
    def params_schema(cls) -> type[BaseModel]:
        return GripperInitParams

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

    async def validate(self, params: GripperInitParams) -> tuple[bool, Optional[str]]:
        params.task_name = self._normalize_task_name(params.task_name)
        if params.task_name not in {"T_ROB_L", "T_ROB_R"}:
            return False, f"task_name must be T_ROB_L or T_ROB_R, got {params.task_name!r}"
        return True, None

    async def execute(
        self, params: GripperInitParams, context: ExecutionContext
    ) -> SkillResult:
        robot_executor = context.get_executor("robot")
        success, execution_meta = await robot_executor.gripper_init(
            task_name=params.task_name,
            max_speed=params.max_speed,
            hold_force=params.hold_force,
            module_name=params.module_name,
            proc_name=params.proc_name,
            stop_before=params.stop_before,
            unload_after=params.unload_after,
        )
        if success:
            return SkillResult.ok(
                {
                    "command": "g_init",
                    "task_name": params.task_name,
                    "max_speed": params.max_speed,
                    "hold_force": params.hold_force,
                    **execution_meta,
                }
            )
        return SkillResult.fail(
            (
                f"Failed to execute ABB g_init for {params.task_name} "
                f"(max_speed={params.max_speed}, hold_force={params.hold_force})"
            ),
            {
                "command": "g_init",
                "task_name": params.task_name,
                "max_speed": params.max_speed,
                "hold_force": params.hold_force,
                **execution_meta,
            },
        )


@register_skill
class GInitSkill(GripperInitSkill):
    """Alias that maps directly to RAPID command naming."""

    name = "g_init"
    description = "Initialize ABB gripper (RAPID alias)"

