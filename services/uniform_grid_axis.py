"""Lazy uniform coordinates for extremely long model axes."""

from collections.abc import Sequence

import numpy as np


class UniformGridAxis(Sequence):
    """Match float32 linspace coordinates while allocating only requested slices."""

    def __init__(self, length, count):
        self.length = float(length)
        self.count = int(count)
        self.step = self.length / (self.count - 1)

    def __len__(self):
        return self.count

    def __getitem__(self, index):
        if isinstance(index, slice):
            indices = np.arange(*index.indices(self.count), dtype=np.float64)
            values = indices * self.step
            values[indices == self.count - 1] = self.length
            return values.astype(np.float32)
        if index < 0:
            index += self.count
        if not 0 <= index < self.count:
            raise IndexError(index)
        return np.float32(self.length if index == self.count - 1 else index * self.step)

    def min(self, **kwargs):
        return np.float32(0.0)

    def max(self, **kwargs):
        return np.float32(self.length)
