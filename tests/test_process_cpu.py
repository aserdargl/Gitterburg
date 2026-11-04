"""Busy-core measurement and its place in the Chunked Mode readout."""

from services.process_cpu import CpuUsageSampler, logical_cpu_count
from services.process_memory import (
    format_generation_measurements, format_generation_measurements_compact, format_generation_measurements_tiny,
)


class _Clock:
    def __init__(self):
        self.value = 0.0

    def __call__(self):
        return self.value


def test_busy_cores_are_cpu_time_over_wall_time():
    cpu, wall = _Clock(), _Clock()
    sampler = CpuUsageSampler(cpu, wall, cpu_count=32)
    cpu.value, wall.value = 4.0, 0.5
    assert sampler.sample() == 8.0
    cpu.value, wall.value = 4.5, 1.0
    assert sampler.sample() == 1.0
    assert sampler.average() == 4.5


def test_busy_cores_are_clamped_and_survive_a_zero_interval():
    cpu, wall = _Clock(), _Clock()
    sampler = CpuUsageSampler(cpu, wall, cpu_count=4)
    cpu.value, wall.value = 10.0, 1.0
    assert sampler.sample() == 4.0
    assert sampler.sample() == 4.0
    assert CpuUsageSampler(cpu, wall, cpu_count=4).average() == 0.0


def test_logical_cpu_count_is_positive():
    assert logical_cpu_count() >= 1


def test_readout_forms_show_cpu_use():
    mib = 1024**2
    full = format_generation_measurements(279 * mib, 309 * mib, 12.34, (3, 8), (3.24, 32))
    assert full == "RAM 279 MiB | Peak 309 MiB\nCPU 3.2/32 | Blocks 3/8 | 12.3 s"
    idle = format_generation_measurements(279 * mib, 309 * mib, 0.0, None, (0.0, 32))
    assert idle == "RAM 279 MiB | Peak 309 MiB\nCPU 0.0/32 | 0.0 s"
    assert format_generation_measurements_compact(279 * mib, 12.34, (3.24, 32)) == "RAM 279 MiB\nCPU 3/32 | 12.3 s"
    assert format_generation_measurements_tiny(1536 * mib, 12.34, (3.6, 32)) == "1.5 GiB\nCPU 4"


def test_controller_reports_live_then_average_cores(qt_application):
    from unittest.mock import Mock

    from PySide6.QtWidgets import QWidget

    from ui_components.chunked_generation_controller import ChunkedGenerationController

    window = QWidget()
    window._schedule_left_panel_state_save = Mock()
    window.plotter = None
    controller = ChunkedGenerationController(window)
    assert "CPU 0.0/" in controller.panel.toolTip()
    controller.start(Mock(generation_id=1))
    cpu, wall = _Clock(), _Clock()
    controller.cpu = CpuUsageSampler(cpu, wall, cpu_count=32)
    cpu.value, wall.value = 6.0, 1.0
    controller.update_measurements()
    assert "CPU 6.0/32" in controller.panel.toolTip()
    cpu.value, wall.value = 7.0, 2.0
    controller.finish()
    assert "CPU 3.5/32" in controller.panel.toolTip()
    window.close()
