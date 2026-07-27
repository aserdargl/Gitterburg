from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import perf_counter
from typing import Any

from browser.api.constants import (
    API_PREFIX,
    BROWSER_PERFORMANCE_LOG_NAME,
    BROWSER_SLOW_REQUEST_MS,
    DEFAULT_HOST,
    DEFAULT_PORT,
    EXPIRED_HTTP_DATE,
    FIXED_BROWSER_HOST,
    NO_CACHE_PRAGMA,
    NO_STORE_CACHE_CONTROL,
    SERVER_TIMING_HEADER,
)
from browser.api.performance_monitor import (
    ApiPerformanceMonitor,
    RequestPerformance,
    file_log_writer,
)
from browser.api.router import ApiResponse, WebApiRouter


class GitterburgWebRequestHandler(SimpleHTTPRequestHandler):
    """Serves the built web client and delegates versioned API requests."""

    router: WebApiRouter
    static_directory: Path
    performance_monitor: ApiPerformanceMonitor

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, directory=str(self.static_directory), **kwargs)

    def do_GET(self) -> None:
        """Serve API data or a web application asset."""
        if self.path.startswith(API_PREFIX):
            self._run_api_request(lambda: self.router.get(self.path))
            return
        self._serve_web_asset()

    def do_POST(self) -> None:
        """Read JSON and dispatch a web engine command."""
        payload = self._read_json()
        if payload is None:
            self._run_api_request(lambda: ApiResponse(400, {"error": "Invalid JSON body."}))
            return
        self._run_api_request(lambda: self.router.post(self.path, payload))

    def do_OPTIONS(self) -> None:
        """Return development-friendly CORS preflight headers."""
        self.send_response(204)
        self._write_common_headers()
        self.end_headers()

    def end_headers(self) -> None:
        """Prevent an older web bundle from surviving a local rebuild."""
        self.send_header("Cache-Control", NO_STORE_CACHE_CONTROL)
        self.send_header("Pragma", NO_CACHE_PRAGMA)
        self.send_header("Expires", EXPIRED_HTTP_DATE)
        super().end_headers()

    def log_message(self, _format: str, *_args: Any) -> None:
        """Keep the hidden local server independent from console streams."""

    def _serve_web_asset(self) -> None:
        target = self.static_directory / self.path.lstrip("/")
        if self.path == "/" or not target.exists():
            self.path = "/index.html"
        super().do_GET()

    def _read_json(self) -> Any | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, json.JSONDecodeError, UnicodeDecodeError):
            return None

    def _run_api_request(self, handler: Callable[[], ApiResponse]) -> None:
        started = self.performance_monitor.start()
        response = handler()
        handler_ms = self.performance_monitor.elapsed_ms(started)
        self._write_api_response(response, handler_ms)

    def _write_api_response(self, response: ApiResponse, handler_ms: float) -> None:
        serialization_started = self.performance_monitor.start()
        body = _response_body(response.payload)
        serialization_ms = self.performance_monitor.elapsed_ms(serialization_started)
        self.send_response(response.status)
        self._write_common_headers()
        self.send_header("Content-Type", response.content_type)
        self.send_header(SERVER_TIMING_HEADER, _server_timing(handler_ms, serialization_ms))
        self._write_filename_header(response)
        response_bytes = _response_size(response, body)
        self.send_header("Content-Length", str(response_bytes))
        self.end_headers()
        write_started = self.performance_monitor.start()
        self._write_response_content(response, body)
        write_ms = self.performance_monitor.elapsed_ms(write_started)
        self._record_performance(
            response, handler_ms, serialization_ms, write_ms, response_bytes,
        )

    def _write_response_content(self, response: ApiResponse, body: bytes) -> None:
        if response.file_path is None:
            self.wfile.write(body)
            return
        try:
            with response.file_path.open("rb") as source:
                shutil.copyfileobj(source, self.wfile)
        finally:
            if response.remove_file_after_send:
                response.file_path.unlink(missing_ok=True)

    def _write_filename_header(self, response: ApiResponse) -> None:
        if response.filename:
            self.send_header("Content-Disposition", f'attachment; filename="{response.filename}"')

    def _record_performance(
        self,
        response: ApiResponse,
        handler_ms: float,
        serialization_ms: float,
        write_ms: float,
        response_bytes: int,
    ) -> None:
        performance = RequestPerformance(
            self.path, response.status, handler_ms, serialization_ms, write_ms, response_bytes,
        )
        self.performance_monitor.record(performance)

    def _write_common_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "http://localhost:5173")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")


def serve_web_application(router: WebApiRouter, static_directory: Path, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None:
    """Start the local browser adapter without changing desktop startup."""
    monitor = _performance_monitor()
    dependencies = {"router": router, "static_directory": static_directory, "performance_monitor": monitor}
    handler = type("ConfiguredWebHandler", (GitterburgWebRequestHandler,), dependencies)
    server = ThreadingHTTPServer((host, port), handler)
    print(f"Gitterburg Web: http://{FIXED_BROWSER_HOST}:{port}/")
    server.serve_forever()


def _response_body(payload: dict[str, Any] | bytes) -> bytes:
    if isinstance(payload, bytes):
        return payload
    return json.dumps(payload, separators=(",", ":")).encode("utf-8")


def _response_size(response: ApiResponse, body: bytes) -> int:
    if response.file_path is None:
        return len(body)
    return response.file_path.stat().st_size


def _performance_monitor() -> ApiPerformanceMonitor:
    root = Path(__file__).resolve().parents[2]
    writer = file_log_writer(root / "artifacts" / BROWSER_PERFORMANCE_LOG_NAME)
    return ApiPerformanceMonitor(perf_counter, writer, BROWSER_SLOW_REQUEST_MS)


def _server_timing(handler_ms: float, serialization_ms: float) -> str:
    return f"app;dur={handler_ms:.1f}, serialize;dur={serialization_ms:.1f}"
