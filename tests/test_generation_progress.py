from __future__ import annotations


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


def test_fake_ninety_five_percent_timer_cannot_return():
    from unittest.mock import Mock
    from services.generation_progress import GenerationProgress
    from ui_components.main_window_layout import MainWindowLayoutMixin

    host = MainWindowLayoutMixin()
    host.spinner = Mock()
    host.status = Mock()
    host._active_generation_progress = Mock(
        return_value=GenerationProgress("field", 42)
    )
    for _ in range(5):
        host._update_generation_progress()
    assert host.spinner.setValue.call_count == 5
    assert all(call.args == (42,) for call in host.spinner.setValue.call_args_list)
    host.status.setText.assert_called_with("field...")


def test_mode_off_does_not_request_partial_mesh_rendering():
    from unittest.mock import Mock
    from services.generation_worker import ModelGenerationWorker
    from services.result import Result
    from test_generation_dispatcher import make_request
    from PySide6.QtCore import QCoreApplication, QEvent

    generator = Mock()
    model = object()
    generator.generate.return_value = Result.ok(model)
    worker = ModelGenerationWorker(make_request(), generator, Mock())
    finished = []
    worker.finished.connect(lambda *args: finished.append(args))
    worker.run()
    assert len(finished) == 1 and finished[0][-1] is model
    assert generator.generate.call_args.args[-1] is None, (
        "Mode off must preserve the existing generation callback"
    )
    signals = [
        worker.metaObject().method(i).name().data().decode()
        for i in range(
            worker.metaObject().methodOffset(), worker.metaObject().methodCount()
        )
    ]
    assert "mesh_chunk_ready" in signals
    worker.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
