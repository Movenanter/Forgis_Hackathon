"""Read any named IO signal from the ABB controller."""

from typing import Optional

from pydantic import BaseModel, Field

from ..base import ExecutionContext, Skill, SkillResult
from ..registry import register_skill


class ReadIOSignalParams(BaseModel):
    signal_name: str = Field(
        ...,
        description="Controller signal name, e.g. 'hand_ActualPosition_R'",
    )
    min_value: Optional[float] = Field(
        default=None,
        description="If set, the skill FAILs when the signal value is below this threshold",
    )


@register_skill
class ReadIOSignalSkill(Skill[ReadIOSignalParams]):
    """Read a named IO signal and optionally assert a minimum value.

    Use store_result to capture the value for downstream decisions.
    With min_value set, the step fails if the reading is below the
    threshold — useful for grip verification (hand_ActualPosition_R < 10
    means nothing was gripped).
    """

    name = "read_io_signal"
    executor_type = "robot"
    description = (
        "Read a named IO signal (analog or digital) from the controller. "
        "Set min_value to fail when the reading is too low (e.g. grip check)."
    )

    @classmethod
    def params_schema(cls) -> type[BaseModel]:
        return ReadIOSignalParams

    async def validate(
        self, params: ReadIOSignalParams
    ) -> tuple[bool, Optional[str]]:
        if not params.signal_name:
            return False, "signal_name must not be empty"
        return True, None

    async def execute(
        self, params: ReadIOSignalParams, context: ExecutionContext
    ) -> SkillResult:
        robot_executor = context.get_executor("robot")
        success, data = await robot_executor.read_signal_value(params.signal_name)

        if not success:
            return SkillResult.fail(
                data.get("error", f"Failed to read signal '{params.signal_name}'"),
                data,
            )

        value = data["value"]

        if params.min_value is not None and value < params.min_value:
            return SkillResult.fail(
                f"Signal '{params.signal_name}' = {value} is below threshold {params.min_value} — grip check failed",
                {"signal": params.signal_name, "value": value, "min_value": params.min_value},
            )

        return SkillResult.ok(
            {"signal": params.signal_name, "value": value},
        )
