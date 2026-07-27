from __future__ import annotations

import argparse
from dataclasses import dataclass
from time import perf_counter

from browser.api.application import create_web_application
from browser.api.binary_mesh import encode_preview_mesh
from browser.api.preview_request import parse_preview_request


DEFAULT_MAX_LATENCY_MS = 1_500.0
DEFAULT_MAX_PAYLOAD_BYTES = 2_000_000
DEFAULT_ITERATIONS = 3


@dataclass(frozen=True)
class BenchmarkResult:
    """One real shared-engine browser preview measurement."""

    latency_ms: float
    serialization_ms: float
    payload_bytes: int
    vertex_count: int
    face_count: int


def benchmark_preview() -> BenchmarkResult:
    """Measure the default browser preview and its JSON payload."""
    application = create_web_application()
    request = parse_preview_request(_payload(), application.previews.family_catalog).value
    started = perf_counter()
    result = application.previews.generate(request)
    latency_ms = (perf_counter() - started) * 1000.0
    if not result.is_success or result.value is None:
        raise RuntimeError(result.error or "Browser preview benchmark failed.")
    return _with_serialization(result.value, latency_ms)


def main() -> int:
    """Run repeatable browser preview measurements and enforce budgets."""
    arguments = _arguments()
    results = [benchmark_preview() for _ in range(arguments.iterations)]
    for index, result in enumerate(results, start=1):
        print(_result_line(index, result))
    return _exit_code(results, arguments.max_latency_ms, arguments.max_payload_bytes)


def _with_serialization(mesh, latency_ms: float) -> BenchmarkResult:
    started = perf_counter()
    body = encode_preview_mesh(mesh)
    serialization_ms = (perf_counter() - started) * 1000.0
    return BenchmarkResult(
        latency_ms, serialization_ms, len(body), len(mesh.vertices) // 3, len(mesh.indices) // 3,
    )


def _payload() -> dict[str, object]:
    return {
        "family": "tpms", "structure": "Gyroid", "morphology": "Solid",
        "mode": "Normal", "modeParameters": {}, "length": 4, "width": 4,
        "height": 4, "cellSize": 2, "density": 30, "meshSize": 0.07,
    }


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Benchmark the default browser preview.")
    parser.add_argument("--iterations", type=int, default=DEFAULT_ITERATIONS)
    parser.add_argument("--max-latency-ms", type=float, default=DEFAULT_MAX_LATENCY_MS)
    parser.add_argument("--max-payload-bytes", type=int, default=DEFAULT_MAX_PAYLOAD_BYTES)
    return parser.parse_args()


def _result_line(index: int, result: BenchmarkResult) -> str:
    return (
        f"run={index} generation_ms={result.latency_ms:.1f} "
        f"serialization_ms={result.serialization_ms:.1f} bytes={result.payload_bytes} "
        f"vertices={result.vertex_count} faces={result.face_count}"
    )


def _exit_code(results: list[BenchmarkResult], max_ms: float, max_bytes: int) -> int:
    slow = max(result.latency_ms + result.serialization_ms for result in results) > max_ms
    large = max(result.payload_bytes for result in results) > max_bytes
    return 1 if slow or large else 0


if __name__ == "__main__":
    raise SystemExit(main())
