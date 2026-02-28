"""QualityControl skill for checking label readability using GPT-4V."""

from typing import Optional

from pydantic import BaseModel, Field

from ..base import ExecutionContext, Skill, SkillResult
from ..registry import register_skill


class QualityControlParams(BaseModel):
    """Parameters for the quality_control skill."""

    prompt: str = Field(
        default="Check if there is a readable product label visible in the image. Return ONLY 'READABLE' if a label is clearly visible and readable, or 'NOT_READABLE' if the label is missing, damaged, obscured, or unreadable.",
        min_length=1,
        description="Instruction prompt for GPT-4V (what to check)",
    )
    use_bbox: bool = Field(
        default=False,
        description="If True, crop to last detected bounding box before sending to GPT-4V",
    )
    crop_margin: float = Field(
        default=0.1,
        ge=0.0,
        le=0.5,
        description="Margin around bbox as fraction of bbox size (only if use_bbox=True)",
    )


@register_skill
class QualityControlSkill(Skill[QualityControlParams]):
    """Check label readability using GPT-4V (OpenAI Vision)."""

    name = "quality_control"
    executor_type = "camera"
    description = "Use GPT-4V to check if a product label is readable"

    @classmethod
    def params_schema(cls) -> type[BaseModel]:
        return QualityControlParams

    async def validate(self, params: QualityControlParams) -> tuple[bool, Optional[str]]:
        return True, None

    async def execute(
        self, params: QualityControlParams, context: ExecutionContext
    ) -> SkillResult:
        camera_executor = context.get_executor("camera")

        if not camera_executor.is_ready():
            return SkillResult.fail("Camera not connected")

        # Check if we have a bbox to crop to (if requested)
        if params.use_bbox and camera_executor.get_last_bbox() is None:
            return SkillResult.fail(
                "use_bbox=True but no previous detection available. "
                "Run get_bounding_box first or set use_bbox=False."
            )

        result = await camera_executor.check_quality(
            prompt=params.prompt,
            use_bbox=params.use_bbox,
            crop_margin=params.crop_margin,
        )

        if result["success"]:
            return SkillResult.ok({
                "readable": result["readable"],
                "raw_response": result.get("raw_response", ""),
            })
        else:
            return SkillResult.fail(
                result.get("error", "Failed to check quality"),
                {"readable": False},
            )
