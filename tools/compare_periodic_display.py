"""Summarize cold display benchmarks and identical-camera image differences."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image


def image_difference(left, right):
    """Report RGB MAE/RMSE in byte levels, with no alignment or masking."""
    first = np.asarray(Image.open(left).convert("RGB"), dtype=np.float64)
    second = np.asarray(Image.open(right).convert("RGB"), dtype=np.float64)
    if first.shape != second.shape:
        raise ValueError("Images must have identical dimensions")
    delta = np.abs(first - second)
    return dict(rgb_mae=float(delta.mean()), rgb_rmse=float(np.sqrt((delta ** 2).mean())),
                mae_fraction_of_255=float(delta.mean() / 255),
                pixels_above_12_fraction=float(np.mean(delta.max(axis=2) > 12)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    results = {}
    for length in (16, 32):
        runs = {kind: json.loads((args.directory / f"{length}-{kind}.json").read_text())
                for kind in ("normal", "instanced")}
        if runs["normal"]["sha256"] != runs["instanced"]["sha256"]:
            raise ValueError("Instancing changed generated chunks")
        results[length] = dict(runs=runs, image_difference={
            reference: image_difference(args.directory / f"{length}-instanced.png",
                                        args.directory / f"{length}-{reference}.png")
            for reference in ("normal", "normal-full")})
    payload = json.dumps(results, indent=2) + "\n"
    (args.directory / "comparison.json").write_text(payload, encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
