"""Cancellation of model calls belonging to a specific video stage claim."""

from collections.abc import Callable
from contextvars import ContextVar

# These steps can be replayed from their input without losing a media order ID.
INTERRUPTIBLE_STAGES = {
    "ugc_plan",
    "script",
    "reference_plan",
    "reference_photo_search",
    "storyboard",
    "reference_analysis",
    "reel_plan",
    "reel_select",
    "reel_motion_score",
}
claim_active: ContextVar[Callable[[], bool] | None] = ContextVar(
    "video_claim_active", default=None
)
