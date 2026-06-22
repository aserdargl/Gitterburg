"""Compare two UI screenshot directories.

This uses Qt image loading so the repository does not need Pillow or OpenCV.
It reports missing files, size differences, and simple pixel-difference stats.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def _pngs(path: Path) -> dict[str, Path]:
    return {item.name: item for item in sorted(path.glob("*.png"))}


def _compare_images(expected_path: Path, actual_path: Path, pixel_threshold: int) -> dict:
    from PySide6.QtGui import QImage

    expected = QImage(str(expected_path))
    actual = QImage(str(actual_path))
    if expected.isNull() or actual.isNull():
        return {"status": "load_error"}
    if expected.size() != actual.size():
        return {
            "status": "size_mismatch",
            "expected_size": [expected.width(), expected.height()],
            "actual_size": [actual.width(), actual.height()],
        }

    expected = expected.convertToFormat(QImage.Format.Format_RGBA8888)
    actual = actual.convertToFormat(QImage.Format.Format_RGBA8888)
    width = expected.width()
    height = expected.height()
    total_pixels = width * height
    changed = 0
    total_delta = 0
    max_delta = 0
    expected_bytes = memoryview(expected.constBits())[: expected.sizeInBytes()]
    actual_bytes = memoryview(actual.constBits())[: actual.sizeInBytes()]
    expected_stride = expected.bytesPerLine()
    actual_stride = actual.bytesPerLine()

    for y in range(height):
        expected_row = y * expected_stride
        actual_row = y * actual_stride
        for x in range(width):
            expected_index = expected_row + (x * 4)
            actual_index = actual_row + (x * 4)
            delta = 0
            for channel in range(4):
                delta += abs(expected_bytes[expected_index + channel] - actual_bytes[actual_index + channel])
            total_delta += delta
            max_delta = max(max_delta, delta)
            if delta > pixel_threshold:
                changed += 1

    return {
        "status": "compared",
        "changed_pixels": changed,
        "changed_ratio": changed / total_pixels if total_pixels else 0.0,
        "mean_delta": total_delta / total_pixels if total_pixels else 0.0,
        "max_delta": max_delta,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("expected", help="Baseline screenshot directory.")
    parser.add_argument("actual", help="New screenshot directory.")
    parser.add_argument("--pixel-threshold", type=int, default=12, help="Per-pixel channel-sum delta threshold.")
    parser.add_argument("--changed-ratio", type=float, default=0.002, help="Allowed changed-pixel ratio per image.")
    parser.add_argument("--mean-delta", type=float, default=1.0, help="Allowed mean channel-sum delta per image.")
    parser.add_argument("--json", dest="json_output", help="Optional JSON report path.")
    args = parser.parse_args(argv)

    expected_dir = Path(args.expected)
    actual_dir = Path(args.actual)
    if not expected_dir.exists():
        raise SystemExit(f"Baseline directory does not exist: {expected_dir}")
    if not actual_dir.exists():
        raise SystemExit(f"Actual directory does not exist: {actual_dir}")

    expected = _pngs(expected_dir)
    actual = _pngs(actual_dir)
    expected_names = set(expected)
    actual_names = set(actual)

    report = {
        "missing": sorted(expected_names - actual_names),
        "extra": sorted(actual_names - expected_names),
        "images": {},
        "failed": [],
    }

    for name in sorted(expected_names & actual_names):
        result = _compare_images(expected[name], actual[name], args.pixel_threshold)
        report["images"][name] = result
        failed = False
        if result["status"] != "compared":
            failed = True
        elif result["changed_ratio"] > args.changed_ratio and result["mean_delta"] > args.mean_delta:
            failed = True
        if failed:
            report["failed"].append(name)

    if args.json_output:
        Path(args.json_output).write_text(json.dumps(report, indent=2), encoding="utf-8")

    if report["missing"]:
        print("Missing screenshots:")
        for name in report["missing"]:
            print(f"  {name}")
    if report["extra"]:
        print("Extra screenshots:")
        for name in report["extra"]:
            print(f"  {name}")
    for name in report["failed"]:
        result = report["images"][name]
        print(f"Changed: {name} -> {result}")

    if report["missing"] or report["failed"]:
        return 1
    print(f"Compared {len(report['images'])} screenshot(s); no blocking differences.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
