"""Command-line entrypoint for the Rust performance matrix."""

from __future__ import annotations

import argparse

from browser.tools.rust_performance_constants import (
    DEFAULT_ITERATIONS,
    MINIMUM_ITERATIONS,
    UNAVAILABLE_VALUE,
)
from browser.tools.rust_performance_matrix import ScenarioComparison, run_performance_matrix
from browser.tools.rust_performance_scenarios import build_performance_scenarios


def main() -> int:
    """Run the production performance matrix and print compact result rows."""
    arguments = _arguments()
    scenarios = build_performance_scenarios()
    if not scenarios.is_success or scenarios.value is None:
        print(f"error={scenarios.error}")
        return 1
    matrix = run_performance_matrix(scenarios.value, arguments.iterations)
    if not matrix.is_success or matrix.value is None:
        print(f"error={matrix.error}")
        return 1
    for comparison in matrix.value:
        print(_result_line(comparison))
    return 0 if all(item.equivalent is not False for item in matrix.value) else 1


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compare Python and Rust generation paths.")
    parser.add_argument("--iterations", type=_positive_integer, default=DEFAULT_ITERATIONS)
    return parser.parse_args()


def _positive_integer(value: str) -> int:
    parsed = int(value)
    if parsed < MINIMUM_ITERATIONS:
        raise argparse.ArgumentTypeError("iterations must be positive")
    return parsed


def _result_line(comparison: ScenarioComparison) -> str:
    rust_ms = UNAVAILABLE_VALUE if comparison.rust is None else f"{comparison.rust.median_ms:.1f}"
    speedup = UNAVAILABLE_VALUE if comparison.speedup is None else f"{comparison.speedup:.2f}x"
    equivalent = UNAVAILABLE_VALUE if comparison.equivalent is None else str(comparison.equivalent).lower()
    return (
        f"scenario={comparison.scenario} python_ms={comparison.python.median_ms:.1f} "
        f"rust_ms={rust_ms} speedup={speedup} equivalent={equivalent}"
    )


if __name__ == "__main__":
    raise SystemExit(main())

