"""Settings coalescing, bounded flushing and close-during-work regressions."""
from threading import Event
from time import perf_counter, sleep

from services.serial_settings_writer import SerialSettingsWriter
from tests.qt_heartbeat import measure_operation


def test_settings_serial_coalescing_and_flush(qt_application):
    writer = SerialSettingsWriter()
    started, release = Event(), Event()
    writes = []

    def write(value):
        if value == 0:
            started.set()
            release.wait(2)
        sleep(.3)
        writes.append(value)

    writer.submit("settings", 0, write)
    assert started.wait(1)

    def start():
        for value in range(1, 101):
            writer.submit("settings", value, write)
        assert writer.pending_snapshot("settings") == 100
        release.set()

    maximum, p95 = measure_operation(start, writer.is_idle)
    assert maximum < 100
    assert writes == [0, 100]
    assert writer.flush()
    print(f"settings writes: max={maximum:.1f}, p95={p95:.1f} ms")


def test_shutdown_flush_is_bounded_and_eventually_persists():
    writer = SerialSettingsWriter()
    writes = []
    writer.submit("settings", 42, lambda value: (sleep(.3), writes.append(value)))
    started = perf_counter()
    assert not writer.flush(.03)
    assert perf_counter() - started < .1
    maximum, p95 = measure_operation(lambda: None, writer.is_idle)
    assert maximum < 100
    assert writes == [42]
    print(f"shutdown drain: max={maximum:.1f}, p95={p95:.1f} ms")
