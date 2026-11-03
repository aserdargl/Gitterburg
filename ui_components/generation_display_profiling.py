"""Connect asynchronous and cached generation results to viewport timing."""

from functools import wraps
from time import perf_counter

from services.generation_display_timing import use_display_timing


def profile_generation_display(*, cached=False):
    """Scope UI profiling to the accepted request without changing its outcome."""
    def decorate(function):
        @wraps(function)
        def measured(self, *args, **kwargs):
            request = args[0] if cached else self.generation_lifecycle.active_request
            if request is None or (not cached and request.generation_id != args[0]):
                return function(self, *args, **kwargs)
            if not cached and self.generation_lifecycle.should_ignore_result(args[0]):
                return function(self, *args, **kwargs)
            return _profile_result(self, function, request, cached, args, kwargs)
        return measured
    return decorate


def _profile_result(owner, function, request, cached, args, kwargs):
    timing = request.display_timing
    timing.ui_received_at = perf_counter()
    timing.mark("ui_received_seconds")
    with use_display_timing(timing):
        try:
            result = function(owner, *args, **kwargs)
        except Exception as error:
            timing.finish(request, None, cached, error)
            raise
        if (cached and result) or (not cached and timing.viewport_available):
            owner._last_generation_display_profile = timing.finish(
                request, owner.current_model, cached,
            )
        elif not cached and timing.error:
            owner._last_generation_display_profile = timing.finish(request, None, cached)
        return result
