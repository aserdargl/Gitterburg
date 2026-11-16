"""Privacy, delivery and opt-out regressions without external requests."""

from datetime import datetime, timedelta, timezone
import json
from unittest.mock import Mock
from uuid import UUID

import pytest
from PySide6.QtWidgets import QCheckBox, QMainWindow, QMessageBox

from services.result import Result
from services.usage_tracking import PostHogUsageTransport, UsageTrackingService
from services.usage_tracking_constants import POSTHOG_CAPTURE_URL, USAGE_EVENT_NAME
from services.usage_tracking_store import SharedInstallationIdentity, UsageTrackingStore
from ui_components.usage_tracking import UsageTrackingController, attach_usage_tracking, build_usage_settings


@pytest.fixture
def usage(tmp_path, monkeypatch):
    monkeypatch.delenv("GITTERBURG_DISABLE_TELEMETRY", raising=False)
    store = UsageTrackingStore(tmp_path / "usage.sqlite3")
    transport = Mock()
    transport.send.return_value = Result.ok(None)
    clock = Mock(return_value=datetime(2026, 11, 4, 13, tzinfo=timezone.utc))
    service = UsageTrackingService(store, transport, clock)
    return service, store, transport, clock


def test_default_enabled_and_explicit_opt_out(usage):
    service, store, transport, _ = usage
    assert service.enabled().value is True
    store.set_enabled(False)
    assert service.record_activity("1.1").value is False
    transport.send.assert_not_called()


def test_daily_limit_survives_service_restart(usage):
    service, store, transport, clock = usage
    service.set_enabled(True)
    assert service.record_activity("1.1").value is True
    restarted = UsageTrackingService(UsageTrackingStore(store.path), transport, clock)
    assert restarted.record_activity("1.1").value is False
    assert transport.send.call_count == 1
    clock.return_value += timedelta(days=1)
    assert restarted.record_activity("1.2").value is True
    first, second = [call.args[0] for call in transport.send.call_args_list]
    assert first["distinct_id"] == second["distinct_id"]
    assert first["uuid"] != second["uuid"]
    assert second["properties"]["app_version"] == "1.2"


def test_payload_contains_only_declared_data(usage):
    service, _, transport, _ = usage
    service.set_enabled(True)
    service.record_activity("1.1")
    payload = transport.send.call_args.args[0]
    assert set(payload) == {"api_key", "event", "distinct_id", "uuid", "timestamp", "properties"}
    assert payload["event"] == USAGE_EVENT_NAME
    UUID(payload["distinct_id"])
    UUID(payload["uuid"])
    assert payload["timestamp"] == "2026-11-04T00:00:00Z"
    assert payload["properties"] == {
        "app": "Gitterburg", "app_version": "1.1", "usage_day": "2026-11-04",
        "$set": {"app": "Gitterburg", "app_version": "1.1"},
        "$process_person_profile": True, "location_scope": "country",
    }


def test_network_failure_retries_same_event_identity(usage):
    service, _, transport, _ = usage
    service.set_enabled(True)
    transport.send.return_value = Result.fail("Offline")
    assert not service.record_activity("1.1").is_success
    first = transport.send.call_args.args[0]
    transport.send.return_value = Result.ok(None)
    assert service.record_activity("1.1").value is True
    assert transport.send.call_args.args[0] == first


def test_opt_out_stops_delivery_without_resetting_identity(usage):
    service, _, transport, clock = usage
    service.set_enabled(True)
    service.record_activity("1.1")
    first_id = transport.send.call_args.args[0]["distinct_id"]
    clock.return_value += timedelta(days=1)
    service.set_enabled(False)
    assert service.record_activity("1.1").value is False
    assert transport.send.call_count == 1
    service.set_enabled(True)
    service.record_activity("1.1")
    assert transport.send.call_args.args[0]["distinct_id"] == first_id


def test_environment_opt_out_does_not_touch_storage(usage, monkeypatch):
    service, store, transport, _ = usage
    monkeypatch.setenv("GITTERBURG_DISABLE_TELEMETRY", "1")
    assert service.enabled().value is False
    assert service.record_activity("1.1").value is False
    assert not store.path.exists()
    transport.send.assert_not_called()


def test_corrupt_database_fails_closed(usage):
    service, store, transport, _ = usage
    store.path.write_bytes(b"not a database")
    assert not service.enabled().is_success
    assert not service.record_activity("1.1").is_success
    transport.send.assert_not_called()


def test_transport_uses_fixed_eu_host_and_bounded_timeout():
    opener = Mock()
    opener.return_value.__enter__ = Mock(return_value=Mock(status=200, read=Mock(return_value=b'{"status":"Ok"}')))
    opener.return_value.__exit__ = Mock(return_value=False)
    result = PostHogUsageTransport(opener).send({"event": "test"})
    assert result.is_success
    request = opener.call_args.args[0]
    assert request.full_url == POSTHOG_CAPTURE_URL
    assert json.loads(request.data) == {"event": "test"}
    assert opener.call_args.kwargs["timeout"] == 4


def test_transport_network_error_returns_failure():
    result = PostHogUsageTransport(Mock(side_effect=OSError("offline"))).send({})
    assert not result.is_success


@pytest.mark.parametrize("body", [b'{"status":0}', b'null', b'not-json'])
def test_rejected_capture_is_not_acknowledged(body):
    opener = Mock()
    opener.return_value.__enter__ = Mock(return_value=Mock(status=200, read=Mock(return_value=body)))
    opener.return_value.__exit__ = Mock(return_value=False)
    assert not PostHogUsageTransport(opener).send({}).is_success


def test_clock_rollback_does_not_create_a_historical_active_day(usage):
    service, _, transport, clock = usage
    assert service.record_activity("1.1").value is True
    clock.return_value -= timedelta(days=1)
    assert service.record_activity("1.1").value is False
    assert transport.send.call_count == 1


def test_first_run_starts_without_permission_prompt(usage, monkeypatch):
    service, _, _, _ = usage
    window = QMainWindow()
    controller = UsageTrackingController(window, service, "1.1")
    prompt = Mock(side_effect=AssertionError("Unexpected permission prompt"))
    monkeypatch.setattr(QMessageBox, "question", prompt)
    monkeypatch.setattr(controller, "record_activity", Mock())
    controller.start()
    assert service.enabled().value is True
    prompt.assert_not_called()
    controller._timer.stop()
    window.close()


def test_saved_choice_does_not_prompt_again(usage, monkeypatch):
    service, _, _, _ = usage
    service.set_enabled(False)
    window = QMainWindow()
    controller = UsageTrackingController(window, service, "1.1")
    prompt = Mock(side_effect=AssertionError("Unexpected prompt"))
    monkeypatch.setattr(QMessageBox, "question", prompt)
    monkeypatch.setattr(controller, "record_activity", Mock())
    controller.start()
    prompt.assert_not_called()
    controller._timer.stop()
    window.close()


def test_settings_toggle_persists_without_network(usage, monkeypatch):
    service, _, transport, _ = usage
    monkeypatch.setattr("ui_components.usage_tracking.build_usage_service", lambda: service)
    window = QMainWindow()
    group = build_usage_settings(window, window)
    checkbox = group.findChild(QCheckBox, "anonymousUsageEnabled")
    assert checkbox.isChecked()
    checkbox.setChecked(False)
    checkbox.setChecked(True)
    assert service.enabled().value is True
    checkbox.setChecked(False)
    assert service.enabled().value is False
    transport.send.assert_not_called()
    window.close()


def test_other_brand_does_not_attach_tracking(monkeypatch):
    monkeypatch.setattr("ui_components.usage_tracking.active_brand", lambda: Mock(key="kafes"))
    window = QMainWindow()
    attach_usage_tracking(window, "1.1")
    assert not hasattr(window, "usage_tracking_controller")
    window.close()


def test_windows_profiles_share_one_computer_identity(tmp_path):
    identity = SharedInstallationIdentity(tmp_path / "shared" / "installation_id")
    first = UsageTrackingStore(tmp_path / "profile_one.sqlite3", identity)
    second = UsageTrackingStore(tmp_path / "profile_two.sqlite3", identity)
    assert first.prepare_delivery("2026-11-04") == second.prepare_delivery("2026-11-04")
    first_id, _ = first.prepare_delivery("2026-11-04")
    assert second.prepare_delivery("2026-11-05")[0] == first_id


def test_corrupt_shared_identity_does_not_send(tmp_path):
    identity_path = tmp_path / "identity"
    identity_path.write_text("invalid", encoding="ascii")
    store = UsageTrackingStore(tmp_path / "usage.sqlite3", SharedInstallationIdentity(identity_path))
    transport = Mock()
    service = UsageTrackingService(store, transport)
    assert not service.record_activity("1.1").is_success
    transport.send.assert_not_called()
