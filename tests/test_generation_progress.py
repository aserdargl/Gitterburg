from __future__ import annotations

from pathlib import Path

from services.generation_progress import GenerationProgressReporter


def test_streamed_bricks_report_real_monotonic_percentages() -> None:
    """Partition counters must drive progress instead of a timer simulation."""
    reporter = GenerationProgressReporter()
    reporter.set_stage("stream mesh brick 1/10")
    first = reporter.current_progress()
    reporter.set_stage("stream mesh brick 8/10")
    later = reporter.current_progress()

    assert first.percent == 36
    assert later.percent == 78
    assert later.percent > first.percent


def test_finalization_stages_explain_work_after_mesh_generation() -> None:
    """Late pipeline work must remain visible instead of appearing stuck."""
    reporter = GenerationProgressReporter()
    expected = {
        "final model assembly": 92,
        "surface mesh finalization": 94,
        "volume mesh generation": 94,
        "completed": 100,
    }

    for stage, percent in expected.items():
        reporter.set_stage(stage)
        assert reporter.current_progress().percent == percent


def test_fake_ninety_five_percent_timer_cannot_return() -> None:
    """The old timer-driven 95 percent plateau must remain deleted."""
    source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")

    assert "_simulate_progress" not in source
    assert "if val < 95" not in source
    assert "_update_generation_progress" in source


def test_partial_mesh_rendering_cannot_return() -> None:
    """Chunk progress may update text but must never feed viewport geometry."""
    worker = Path("services/generation_worker.py").read_text(encoding="utf-8")
    render = Path("ui_components/render_camera_scene_mixin.py").read_text(
        encoding="utf-8",
    )

    assert "mesh_chunk_ready" not in worker
    assert "append_live_mesh_chunk" not in render
