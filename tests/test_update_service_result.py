from __future__ import annotations

import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from typing import cast

import services.update_service as update_service
import services.update_installer_launcher as update_installer_launcher
import services.update_installer_writer as update_installer_writer
from services.update_service import UpdateInfo, UpdateService
from services.update_clients import ReleaseFeedClientProtocol
from services.update_clients import UrllibReleaseFeedClient
from services.update_service_constants import INSTALLER_DOWNLOAD_CHUNK_SIZE
from services.update_service_constants import UPDATE_HELPER_SCRIPT_NAME


class _FakeReleaseClient(ReleaseFeedClientProtocol):
    def __init__(self, payload: dict | None = None, binary: bytes = b"abc") -> None:
        self.payload = payload or {}
        self.binary = binary
        self.download_binary_to_path_called = False

    def fetch_latest_release(self, url: str, timeout: float) -> dict:
        return self.payload

    def download_binary_to_path(self, url: str, target_path: Path, timeout: float) -> Path:
        self.download_binary_to_path_called = True
        target_path.write_bytes(self.binary)
        return target_path


class _StreamingResponse:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload
        self.read_sizes: list[int] = []

    def __enter__(self) -> "_StreamingResponse":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self, size: int = -1) -> bytes:
        self.read_sizes.append(size)
        if not self.payload:
            return b""
        chunk = self.payload[:size]
        self.payload = self.payload[size:]
        return chunk


def _new_release_payload() -> dict:
    return {
        "tag_name": "v2.0",
        "name": "v2.0",
        "assets": [{"name": "V2.0 SetUp_Gitterburg.exe", "browser_download_url": "https://example.com/v2"}],
        "html_url": "https://example.com",
        "body": "New release.",
    }


class UpdateServiceResultTest(unittest.TestCase):
    """Result-based update service tests."""

    def test_get_latest_update_no_update_returns_success_none(self) -> None:
        client = _FakeReleaseClient({
            "tag_name": "v1.0",
            "name": "v1.0",
            "assets": [{"name": "V1.0 SetUp_Gitterburg.exe", "browser_download_url": "https://example.com/v1"}],
            "html_url": "https://example.com",
            "body": "No-op release.",
        })
        result = update_service.get_latest_update("1.1", feed_client=client)
        self.assertTrue(result.is_success)
        self.assertIsNone(result.value)

    def test_get_latest_update_newer_returns_success(self) -> None:
        client = _FakeReleaseClient(_new_release_payload())
        result = update_service.get_latest_update("1.0", feed_client=client)
        self.assertTrue(result.is_success)
        update = result.value
        self.assertIsNotNone(update)
        update = cast(UpdateInfo, update)
        self.assertEqual("2.0", update.version)

    def test_get_latest_update_uses_sequence_when_version_is_same(self) -> None:
        payload = _new_release_payload()
        payload["tag_name"] = "v2.0"
        payload["body"] = "Gitterburg V2.0 setup release.\n\nupdateSequence: 18"
        client = _FakeReleaseClient(payload)
        result = update_service.get_latest_update("2.0", 17, feed_client=client)
        self.assertTrue(result.is_success)
        update = cast(UpdateInfo, result.value)
        self.assertEqual(18, update.update_sequence)

    def test_same_version_without_higher_sequence_returns_none(self) -> None:
        payload = _new_release_payload()
        payload["tag_name"] = "v2.0"
        payload["body"] = "Gitterburg V2.0 setup release.\n\nupdateSequence: 18"
        client = _FakeReleaseClient(payload)
        result = update_service.get_latest_update("2.0", 18, feed_client=client)
        self.assertTrue(result.is_success)
        self.assertIsNone(result.value)

    def test_sequence_metadata_blocks_old_version_only_path(self) -> None:
        payload = _new_release_payload()
        payload["tag_name"] = "v9.0"
        payload["body"] = "Gitterburg V9.0 setup release.\n\nupdateSequence: 18"
        client = _FakeReleaseClient(payload)
        result = update_service.get_latest_update("2.0", 19, feed_client=client)
        self.assertTrue(result.is_success)
        self.assertIsNone(result.value)

    def test_update_service_uses_injected_client(self) -> None:
        service = UpdateService(_FakeReleaseClient(_new_release_payload()))
        result = service.get_latest_update("1.0")
        self.assertTrue(result.is_success)
        self.assertIsNotNone(result.value)

    def test_legacy_function_delegates_to_update_service(self) -> None:
        from unittest.mock import patch
        from services.result import Result
        client = _FakeReleaseClient()
        expected = Result.ok(None)
        with patch.object(UpdateService, "get_latest_update", return_value=expected) as check:
            actual = update_service.get_latest_update("1.0", feed_client=client)
        self.assertIs(expected, actual)
        check.assert_called_once()
        self.assertEqual("1.0", check.call_args.args[0])

    def test_get_latest_update_missing_setup_returns_failure(self) -> None:
        client = _FakeReleaseClient({
            "tag_name": "v2.0",
            "name": "v2.0",
            "assets": [{"name": "Gitterburg-2.0.msi", "browser_download_url": "https://example.com/v2"}],
            "html_url": "https://example.com",
            "body": "Missing setup exe.",
        })
        result = update_service.get_latest_update("1.0", feed_client=client)
        self.assertFalse(result.is_success)
        self.assertIsInstance(result.error, str)

    def test_installer_digest_selects_an_arbitrarily_named_executable(self) -> None:
        payload = _new_release_payload()
        digest = sha256(b"abc").hexdigest()
        payload["body"] += f"\r\ninstallerSha256: {digest}\r\n"
        payload["assets"].append({
            "name": "1.1.Paderborn.Gitterburg.EXE",
            "browser_download_url": "https://example.com/renamed",
            "digest": f"sha256:{digest}",
        })
        service = UpdateService(_FakeReleaseClient(payload))
        update = service.get_latest_update("1.0").value
        assert update is not None
        self.assertEqual("https://example.com/renamed", update.installer_url)

        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory, patch.object(
            update_installer_writer, "work_directory", return_value=Path(directory)
        ):
            self.assertTrue(service.download_installer(update).is_success)
            failed = UpdateService(_FakeReleaseClient(binary=b"wrong")).download_installer(update)
            self.assertFalse(failed.is_success)
            self.assertFalse((Path(directory) / "GitterburgUpdates" / update.installer_name).exists())

    def test_legacy_release_requires_a_single_executable(self) -> None:
        payload = _new_release_payload()
        payload["assets"][0]["name"] = "1.1.Paderborn.Gitterburg.exe"
        self.assertTrue(UpdateService(_FakeReleaseClient(payload)).get_latest_update("1.0").is_success)
        payload["assets"].append({"name": "tools.exe"})
        self.assertFalse(UpdateService(_FakeReleaseClient(payload)).get_latest_update("1.0").is_success)
        payload["assets"].pop()
        payload["body"] += "\ninstallerSha256: " + "0" * 64
        self.assertFalse(UpdateService(_FakeReleaseClient(payload)).get_latest_update("1.0").is_success)

    def test_download_installer_returns_result(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            original_work_directory = update_installer_writer.work_directory
            update_installer_writer.work_directory = lambda: Path(temp_dir)
            try:
                payload = update_service.UpdateInfo(
                    version="2.0",
                    tag_name="v2.0",
                    page_url="https://example.com",
                    installer_url="https://example.com/V2.0 SetUp_Gitterburg.exe",
                    installer_name="V2.0 SetUp_Gitterburg.exe",
                    release_notes="",
                )
                client = _FakeReleaseClient()
                result = update_service.download_installer(payload, feed_client=client)
                self.assertTrue(result.is_success)
                path = result.value
                self.assertIsNotNone(path)
                path = cast(Path, path)
                self.assertEqual(Path(temp_dir) / "GitterburgUpdates" / payload.installer_name, path)
                self.assertTrue(path.exists())
                self.assertTrue(client.download_binary_to_path_called)
            finally:
                update_installer_writer.work_directory = original_work_directory

    def test_download_installer_removes_previous_setup_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            original_work_directory = update_installer_writer.work_directory
            update_installer_writer.work_directory = lambda: Path(temp_dir)
            try:
                old_path = Path(temp_dir) / "GitterburgUpdates" / "V1.0 SetUp_Gitterburg.exe"
                old_path.parent.mkdir(parents=True, exist_ok=True)
                old_path.write_bytes(b"old")
                payload = update_service.UpdateInfo(
                    version="2.0",
                    tag_name="v2.0",
                    page_url="https://example.com",
                    installer_url="https://example.com/V2.0 SetUp_Gitterburg.exe",
                    installer_name="V2.0 SetUp_Gitterburg.exe",
                    release_notes="",
                )
                result = update_service.download_installer(payload, feed_client=_FakeReleaseClient())
                self.assertTrue(result.is_success)
                self.assertFalse(old_path.exists())
                self.assertTrue(cast(Path, result.value).exists())
            finally:
                update_installer_writer.work_directory = original_work_directory

    def test_old_full_binary_download_path_is_removed(self) -> None:
        client = UrllibReleaseFeedClient()
        self.assertFalse(hasattr(client, "fetch_binary"))
        self.assertFalse(hasattr(update_service, "fetch_binary"))
        self.assertTrue(callable(client.download_binary_to_path))

    def test_urllib_downloader_streams_installer_in_chunks(self) -> None:
        response = _StreamingResponse(b"abcdef")
        client = UrllibReleaseFeedClient(request_factory=lambda url, headers: url, urlopen=lambda *_a, **_k: response)
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir) / "setup.exe"
            result = client.download_binary_to_path("https://example.com/setup.exe", target, timeout=1.0)
        self.assertEqual(target, result)
        self.assertIn(INSTALLER_DOWNLOAD_CHUNK_SIZE, response.read_sizes)
        self.assertNotIn(-1, response.read_sizes)

    def test_update_helper_waits_for_parent_before_setup(self) -> None:
        installer = Path("C:/Temp/V3.4 SetUp_Gitterburg.exe")
        script = update_installer_launcher.update_helper_script(installer, 1234)
        self.assertIn("Get-Process -Id $parentPid", script)
        self.assertIn("Start-Sleep", script)
        self.assertIn("Start-Process -FilePath", script)
        self.assertLess(script.index("Get-Process"), script.index("Start-Process"))

    def test_update_helper_path_uses_temp_update_folder(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            original_work_directory = update_installer_launcher.work_directory
            update_installer_launcher.work_directory = lambda: Path(temp_dir)
            try:
                helper_path = update_installer_launcher.update_helper_script_path()
                self.assertEqual(UPDATE_HELPER_SCRIPT_NAME, helper_path.name)
                self.assertTrue(helper_path.parent.exists())
                self.assertEqual(Path(temp_dir) / "GitterburgUpdates", helper_path.parent)
            finally:
                update_installer_launcher.work_directory = original_work_directory


if __name__ == "__main__":
    unittest.main()
