"""Optional display lifecycle, isolated from export mesh accumulation."""

from services.periodic_display_geometry import build_periodic_display
from services.periodic_surface_error import measure_periodic_error
from services.streamed_generation_settings import streamed_generation_enabled
from services.periodic_display_policy import model_geometry_signature
from services.generation_progress_constants import GENERATION_PREVIEW_VERIFICATION_STAGE


def prepare_periodic_display(mode, values, plan, threshold, reporter):
    """Publish a provisional whole-model preview only while Parcali is on."""
    if not streamed_generation_enabled():
        return None
    display = build_periodic_display(mode, values, plan, threshold)
    if display is not None and reporter is not None:
        reporter(display)
    return display


def finish_periodic_display(display, model, stage_reporter, cancel_check):
    """Retain candidates only after the sampled one-grid-spacing check passes."""
    if display is None:
        return
    if stage_reporter is not None:
        stage_reporter(GENERATION_PREVIEW_VERIFICATION_STAGE)
    display.error = measure_periodic_error(display, model, cancel_check=cancel_check)
    model.profile["periodic_display_error"] = display.error
    if display.error["accepted"]:
        display.model_signature = model_geometry_signature(model)
        model.periodic_display = display
